from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton
from locales import t
from services.music_api import TrackInfo


def language_keyboard() -> InlineKeyboardMarkup:
    """3 ta tilni tanlash uchun inline tugmalar."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(text="🇺🇿 O'zbekcha", callback_data="lang:uz"),
                InlineKeyboardButton(text="🇷🇺 Русский", callback_data="lang:ru"),
                InlineKeyboardButton(text="🇬🇧 English", callback_data="lang:en"),
            ]
        ]
    )


def tracks_keyboard(
    tracks: list[TrackInfo],
    start_idx: int,
    lang: str,
    search_id: str,
    has_more: bool,
    next_offset: int,
) -> InlineKeyboardMarkup:
    """
    Qidiruv natijalari uchun 2 ustunli 'Tinglash' tugmalari,
    pastda 'Yana variantlar' va 'Bosh menyu' tugmalari.
    """
    rows: list[list[InlineKeyboardButton]] = []
    current_row: list[InlineKeyboardButton] = []

    for i, track in enumerate(tracks, start=start_idx):
        short_title = track.title if len(track.title) <= 15 else track.title[:13] + ".."
        btn_text = t(lang, "btn_listen", idx=i, title=short_title)
        current_row.append(
            InlineKeyboardButton(
                text=btn_text,
                callback_data=f"listen:{search_id}:{i - 1}",
            )
        )
        if len(current_row) == 2:
            rows.append(current_row)
            current_row = []

    if current_row:
        rows.append(current_row)

    footer: list[InlineKeyboardButton] = []
    if has_more:
        footer.append(
            InlineKeyboardButton(
                text=t(lang, "btn_more"),
                callback_data=f"more:{search_id}:{next_offset}",
            )
        )
    footer.append(
        InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="main_menu")
    )
    rows.append(footer)

    return InlineKeyboardMarkup(inline_keyboard=rows)


def audio_player_keyboard(
    lang: str, search_id: str, track_idx: int
) -> InlineKeyboardMarkup:
    """Yuborilgan audio ostidagi boshqaruv tugmalari."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_replay"),
                    callback_data=f"listen:{search_id}:{track_idx}",
                ),
                InlineKeyboardButton(
                    text=t(lang, "btn_main_menu"),
                    callback_data="main_menu",
                ),
            ]
        ]
    )


def cancel_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Bekor qilish tugmasi."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t(lang, "btn_cancel"), callback_data="cancel_add")]
        ]
    )


def keep_or_cancel_keyboard(lang: str) -> InlineKeyboardMarkup:
    """Joriy nom/ijrochini qoldirish yoki bekor qilish tugmalari."""
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_keep_auto"), callback_data="add_keep_auto"
                )
            ],
            [
                InlineKeyboardButton(
                    text=t(lang, "btn_cancel"), callback_data="cancel_add"
                )
            ],
        ]
    )


def library_keyboard(
    tracks: list[dict],
    lang: str,
    offset: int,
    total: int,
    page_size: int = 8,
) -> InlineKeyboardMarkup:
    """Saqlangan musiqalar ro'yxati uchun inline tugmalar."""
    rows: list[list[InlineKeyboardButton]] = []
    for tr in tracks:
        title = tr["title"]
        artist = tr["artist"]
        label = f"🎵 {title} — {artist}"
        if len(label) > 36:
            label = label[:33] + "..."
        rows.append(
            [InlineKeyboardButton(text=label, callback_data=f"lib_play:{tr['id']}")]
        )

    footer: list[InlineKeyboardButton] = []
    if offset + len(tracks) < total:
        footer.append(
            InlineKeyboardButton(
                text=t(lang, "btn_more"),
                callback_data=f"lib_more:{offset + page_size}",
            )
        )
    footer.append(
        InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="main_menu")
    )
    rows.append(footer)
    return InlineKeyboardMarkup(inline_keyboard=rows)


def custom_track_keyboard(
    track_id: int, can_delete: bool, lang: str
) -> InlineKeyboardMarkup:
    """Saqlangan audio ostidagi tugmalar."""
    row: list[InlineKeyboardButton] = []
    if can_delete:
        row.append(
            InlineKeyboardButton(
                text=t(lang, "btn_delete"),
                callback_data=f"lib_del:{track_id}",
            )
        )
    row.append(
        InlineKeyboardButton(text=t(lang, "btn_main_menu"), callback_data="main_menu")
    )
    return InlineKeyboardMarkup(inline_keyboard=[row])
