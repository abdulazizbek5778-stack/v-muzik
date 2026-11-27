import asyncio
import logging
import tempfile
from pathlib import Path
import yt_dlp

logger = logging.getLogger(__name__)


class AudioDownloadError(Exception):
    """Audio yuklashda xatolik yuz berganda chiqadi."""


class AudioDownloader:
    """
    yt-dlp orqali qo'shiqni YouTube'dan faqat audio (m4a/webm) formatida
    vaqtinchalik faylga yuklab beradi.
    """

    def __init__(self) -> None:
        self._file_id_cache: dict[str, str] = {}

    @staticmethod
    def _cache_key(artist: str, title: str) -> str:
        return f"{artist.strip().lower()}::{title.strip().lower()}"

    def get_cached_file_id(self, artist: str, title: str) -> str | None:
        return self._file_id_cache.get(self._cache_key(artist, title))

    def save_file_id(self, artist: str, title: str, file_id: str) -> None:
        self._file_id_cache[self._cache_key(artist, title)] = file_id

    @staticmethod
    def _download_sync(search_query: str, out_dir: str) -> Path:
        out_tmpl = str(Path(out_dir) / "%(id)s.%(ext)s")
        ydl_opts = {
            "format": "bestaudio[ext=m4a]/bestaudio[filesize<45M]/bestaudio",
            "outtmpl": out_tmpl,
            "noplaylist": True,
            "quiet": True,
            "no_warnings": True,
            "default_search": "ytsearch1",
            "max_filesize": 48 * 1024 * 1024,  # Telegram bot limiti: 50 MB
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(search_query, download=True)
            if "entries" in info and info["entries"]:
                info = info["entries"][0]
            filename = ydl.prepare_filename(info)
            path = Path(filename)
            if not path.exists():
                # Boshqa kengaytma bilan saqlangan bo'lishi mumkin
                files = list(Path(out_dir).glob("*"))
                if not files:
                    raise AudioDownloadError("Audio fayl yuklanmadi.")
                path = files[0]
            return path

    async def download(self, artist: str, title: str) -> tuple[Path, str]:
        """
        Qo'shiqni yuklab (fayl_yoli, temp_papka_yoli) qaytaradi.
        Fayl yuborilgandan keyin temp papkani o'chirish kerak.
        """
        temp_dir = tempfile.mkdtemp(prefix="vmuzik_")
        query = f"{artist} - {title} audio"
        try:
            file_path = await asyncio.to_thread(self._download_sync, query, temp_dir)
            return file_path, temp_dir
        except Exception as exc:
            logger.warning("yt-dlp yuklashda xato (%s): %s", query, exc)
            raise AudioDownloadError(str(exc)) from exc
