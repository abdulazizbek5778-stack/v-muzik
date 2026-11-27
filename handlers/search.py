import hashlib
import html
import logging
import shutil
from aiogram import Router, F
from aiogram.types import Message, CallbackQuery, FSInputFile, URLInputFile

from config import Config
from database import Database
from keyboards import language_keyboard, tracks_keyboard, audio_player_keyboard
from locales import t
from services import (
    MusicAPIService,
    MusicAPIError,
    MusicConfigError,
    TrackInfo,
    AudioDownloader,
    AudioDownloadError,
)

logger = logging.getLogger(__name__)
router = Router()

# Callback data 64 bayt limitidan oshmasligi uchun qisqa ID -> so'rov xaritasi
_query_map: dict[str, str] = {}


def _make_search_id(query: str) -> str:
    """So'rov uchun qisqa 10 belgili ID yaratadi."""
    normalized = query.strip().lower()
    sid = hashlib.md5(normalized.encode("utf-8")).hexdigest()[:10]
    _query_map[sid] = normalized
    return sid


def _format_results_text(
    tracks: list[TrackInfo],
    query: str,
    start_idx: int,
    total: int,
    lang: str,
) -> str:
    """Qo'shiqlar ro'yxatini chiroyli, tartibli va emoji bilan formatlaydi."""
    shown_end = start_idx + len(tracks) - 1
    lines = [
        t(
            lang,
            "results_header",
            query=html.escape(query),
            shown=f"{start_idx}-{shown_end}",
            total=total,
        )
    ]

    for idx, track in enumerate(tracks, start=start_idx):
        genre = track.genre or t(lang, "unknown_genre")
        year = track.year or t(lang, "unknown_year")
        description = track.description or t(
            lang,
            "default_description",
            album=track.album,
            duration=track.duration_str,
        )

        lines.append(
            t(
                lang,
                "track_item",
                idx=idx,
                title=html.escape(track.title),
                artist=html.escape(track.artist),
                genre=html.escape(genre),
                year=html.escape(year),
                description=html.escape(description),
            )
        )

    return "\n\n".join(lines)


async def _run_search(
    message: Message,
    query: str,
    lang: str,
    music_api: MusicAPIService,
    config: Config,
) -> None:
    """Qidiruvni bajarib, natijalarni va tugmalarni yuboradi."""
    wait_msg = await message.answer(t(lang, "searching", query=html.escape(query)))

    try:
        all_tracks = await music_api.search_tracks(query)
    except MusicConfigError:
        await wait_msg.edit_text(t(lang, "error_config"))
        return
    except MusicAPIError as exc:
        logger.warning("Music API xatosi: %s", exc)
        await wait_msg.edit_text(t(lang, "error_api"))
        return
    except Exception as exc:
        logger.exception("Kutilmagan xato: %s", exc)
        await wait_msg.edit_text(t(lang, "error_unknown"))
        return

    if not all_tracks:
        await wait_msg.edit_text(t(lang, "not_found", query=html.escape(query)))
        return

    per_page = config.results_per_page  # 5 dan 10 gacha (standart 6)
    page_tracks = all_tracks[:per_page]
    has_more = len(all_tracks) > per_page
    search_id = _make_search_id(query)

    text = _format_results_text(
        tracks=page_tracks,
        query=query,
        start_idx=1,
        total=len(all_tracks),
        lang=lang,
    )
    kb = tracks_keyboard(
        tracks=page_tracks,
        start_idx=1,
        lang=lang,
        search_id=search_id,
        has_more=has_more,
        next_offset=per_page,
    )
    await wait_msg.edit_text(text, reply_markup=kb, disable_web_page_preview=True)


@router.message(F.text & ~F.text.startswith("/"))
async def handle_music_search(
    message: Message,
    db: Database,
    music_api: MusicAPIService,
    config: Config,
) -> None:
    """Foydalanuvchi yuborgan qo'shiq yoki ijrochi nomi bo'yicha qidiradi."""
    lang = await db.get_user_language(message.from_user.id)
    if lang is None:
        await message.answer(
            t("uz", "select_lang_first"),
            reply_markup=language_keyboard(),
        )
        return

    query = (message.text or "").strip()
    if not query:
        await message.answer(t(lang, "empty_query"))
        return

    await _run_search(message, query, lang, music_api, config)


@router.message(F.audio)
async def handle_audio_search(
    message: Message,
    db: Database,
    music_api: MusicAPIService,
    config: Config,
) -> None:
    """Foydalanuvchi botga audio tashlasa, uning ijrochisi/nomi bo'yicha 5-6 ta qo'shiq topadi."""
    lang = await db.get_user_language(message.from_user.id)
    if lang is None:
        await message.answer(
            t("uz", "select_lang_first"),
            reply_markup=language_keyboard(),
        )
        return

    audio = message.audio
    query = (audio.performer or audio.title or audio.file_name or "").strip()
    # Fayl kengaytmasini (.mp3, .m4a) olib tashlaymiz
    for ext in (".mp3", ".m4a", ".ogg", ".wav", ".flac"):
        if query.lower().endswith(ext):
            query = query[: -len(ext)].strip()

    if not query:
        await message.answer(t(lang, "empty_query"))
        return

    await _run_search(message, query, lang, music_api, config)


@router.callback_query(F.data.startswith("listen:"))
async def handle_listen_track(
    callback: CallbackQuery,
    db: Database,
    music_api: MusicAPIService,
    downloader: AudioDownloader,
) -> None:
    """'Tinglash' tugmasi bosilganda qo'shiq audiosini botning o'zidan yuboradi."""
    lang = await db.get_user_language(callback.from_user.id) or "uz"

    try:
        _, search_id, idx_str = callback.data.split(":", 2)
        track_idx = int(idx_str)
    except ValueError:
        await callback.answer(t(lang, "error_unknown"), show_alert=True)
        return

    query = _query_map.get(search_id)
    if not query:
        await callback.answer(t(lang, "no_more_results"), show_alert=True)
        return

    all_tracks = await music_api.search_tracks(query)
    if track_idx < 0 or track_idx >= len(all_tracks):
        await callback.answer(t(lang, "no_more_results"), show_alert=True)
        return

    track = all_tracks[track_idx]
    caption = t(
        lang,
        "audio_caption",
        title=html.escape(track.title),
        artist=html.escape(track.artist),
        genre=html.escape(track.genre or t(lang, "unknown_genre")),
        year=html.escape(track.year or t(lang, "unknown_year")),
    )

    # 1. Keshda Telegram file_id bo'lsa, darhol yuboramiz
    cached_id = downloader.get_cached_file_id(track.artist, track.title)
    player_kb = audio_player_keyboard(lang, search_id, track_idx)
    if cached_id:
        await callback.message.answer_audio(
            audio=cached_id,
            title=track.title,
            performer=track.artist,
            caption=caption,
            reply_markup=player_kb,
        )
        await callback.answer()
        return

    await callback.answer("⏳")
    status_msg = await callback.message.answer(
        t(
            lang,
            "loading_audio",
            artist=html.escape(track.artist),
            title=html.escape(track.title),
        )
    )

    temp_dir: str | None = None
    try:
        file_path, temp_dir = await downloader.download(track.artist, track.title)
        sent = await callback.message.answer_audio(
            audio=FSInputFile(file_path),
            title=track.title,
            performer=track.artist,
            caption=caption,
            reply_markup=player_kb,
        )
        if sent.audio:
            downloader.save_file_id(track.artist, track.title, sent.audio.file_id)
        await status_msg.delete()
    except AudioDownloadError:
        # Agar yt-dlp yuklay olmasa va preview_url bo'lsa, undan foydalanamiz
        if track.preview_url:
            try:
                await callback.message.answer_audio(
                    audio=URLInputFile(track.preview_url, filename=f"{track.title}.m4a"),
                    title=track.title,
                    performer=track.artist,
                    caption=caption,
                    reply_markup=player_kb,
                )
                await status_msg.delete()
                return
            except Exception:
                pass
        await status_msg.edit_text(t(lang, "audio_error"))
    except Exception as exc:
        logger.exception("Audio yuborishda xato: %s", exc)
        await status_msg.edit_text(t(lang, "audio_error"))
    finally:
        if temp_dir:
            shutil.rmtree(temp_dir, ignore_errors=True)


@router.callback_query(F.data.startswith("more:"))
async def handle_more_results(
    callback: CallbackQuery,
    db: Database,
    music_api: MusicAPIService,
    config: Config,
) -> None:
    """'Yana' tugmasi bosilganda keyingi qo'shiqlarni ko'rsatadi."""
    lang = await db.get_user_language(callback.from_user.id) or "uz"

    try:
        _, search_id, offset_str = callback.data.split(":", 2)
        offset = int(offset_str)
    except ValueError:
        await callback.answer(t(lang, "error_unknown"), show_alert=True)
        return

    query = _query_map.get(search_id)
    if not query:
        await callback.answer(t(lang, "no_more_results"), show_alert=True)
        return

    try:
        all_tracks = await music_api.search_tracks(query)
    except MusicAPIError:
        await callback.answer(t(lang, "error_api"), show_alert=True)
        return
    except Exception:
        await callback.answer(t(lang, "error_unknown"), show_alert=True)
        return

    per_page = config.results_per_page
    page_tracks = all_tracks[offset : offset + per_page]

    if not page_tracks:
        await callback.answer(t(lang, "no_more_results"), show_alert=True)
        return

    next_offset = offset + len(page_tracks)
    has_more = next_offset < len(all_tracks)

    text = _format_results_text(
        tracks=page_tracks,
        query=query,
        start_idx=offset + 1,
        total=len(all_tracks),
        lang=lang,
    )
    kb = tracks_keyboard(
        tracks=page_tracks,
        start_idx=offset + 1,
        lang=lang,
        search_id=search_id,
        has_more=has_more,
        next_offset=next_offset,
    )

    await callback.message.answer(text, reply_markup=kb, disable_web_page_preview=True)
    await callback.answer()


@router.message()
async def handle_non_text(message: Message, db: Database) -> None:
    """Matn va audio bo'lmagan xabarlar (stiker, rasm va h.k.) uchun tushunarli javob."""
    lang = await db.get_user_language(message.from_user.id)
    if lang is None:
        await message.answer(
            t("uz", "select_lang_first"),
            reply_markup=language_keyboard(),
        )
        return
    await message.answer(t(lang, "empty_query"))
