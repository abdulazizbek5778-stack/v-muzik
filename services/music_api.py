import base64
import html
import re
import time
import urllib.parse
from dataclasses import dataclass
import aiohttp

from config import Config
from .cache import TTLCache


class MusicConfigError(Exception):
    """API kalitlari sozlanmaganida chiqadigan xato."""


class MusicAPIError(Exception):
    """Tashqi musiqa API bilan ishlashda yuzaga keladigan xato."""


@dataclass
class TrackInfo:
    """Qo'shiq haqidagi asosiy ma'lumotlar modeli."""
    title: str
    artist: str
    genre: str | None
    year: str | None
    album: str
    duration_str: str
    description: str | None
    listen_url: str
    preview_url: str | None = None


class MusicAPIService:
    """Spotify API (asosiy) va Last.fm API orqali qo'shiq qidirish xizmati."""

    SPOTIFY_TOKEN_URL = "https://accounts.spotify.com/api/token"
    SPOTIFY_SEARCH_URL = "https://api.spotify.com/v1/search"
    SPOTIFY_ARTISTS_URL = "https://api.spotify.com/v1/artists"
    LASTFM_API_URL = "https://ws.audioscrobbler.com/2.0/"
    ITUNES_SEARCH_URL = "https://itunes.apple.com/search"

    def __init__(self, config: Config) -> None:
        self.config = config
        self.cache = TTLCache(ttl_seconds=config.cache_ttl_seconds)
        self._spotify_token: str | None = None
        self._spotify_token_expires: float = 0.0
        self._session: aiohttp.ClientSession | None = None

    async def _get_session(self) -> aiohttp.ClientSession:
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=15)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self) -> None:
        """HTTP sessiyani yopadi."""
        if self._session and not self._session.closed:
            await self._session.close()

    @staticmethod
    def _format_duration(ms: int | None) -> str:
        if not ms or ms <= 0:
            return "—"
        total_sec = ms // 1000
        minutes, seconds = divmod(total_sec, 60)
        return f"{minutes}:{seconds:02d}"

    @staticmethod
    def _youtube_search_url(artist: str, title: str) -> str:
        q = urllib.parse.quote_plus(f"{artist} - {title}")
        return f"https://www.youtube.com/results?search_query={q}"

    def _has_spotify(self) -> bool:
        return bool(
            self.config.spotify_client_id
            and self.config.spotify_client_secret
            and not self.config.spotify_client_id.startswith("your_")
        )

    def _has_lastfm(self) -> bool:
        return bool(
            self.config.lastfm_api_key
            and not self.config.lastfm_api_key.startswith("your_")
        )

    async def _get_spotify_token(self) -> str:
        """Spotify Client Credentials tokenini oladi va keshlaydi."""
        if self._spotify_token and time.monotonic() < self._spotify_token_expires:
            return self._spotify_token

        session = await self._get_session()
        creds = f"{self.config.spotify_client_id}:{self.config.spotify_client_secret}"
        b64_creds = base64.b64encode(creds.encode()).decode()

        try:
            async with session.post(
                self.SPOTIFY_TOKEN_URL,
                headers={"Authorization": f"Basic {b64_creds}"},
                data={"grant_type": "client_credentials"},
            ) as resp:
                if resp.status != 200:
                    raise MusicAPIError(f"Spotify auth xatosi: HTTP {resp.status}")
                payload = await resp.json()
                self._spotify_token = payload["access_token"]
                expires_in = int(payload.get("expires_in", 3600))
                self._spotify_token_expires = time.monotonic() + expires_in - 60
                return self._spotify_token
        except aiohttp.ClientError as exc:
            raise MusicAPIError(f"Spotify ulanish xatosi: {exc}") from exc

    async def _fetch_spotify_artist_genres(
        self, token: str, artist_ids: list[str]
    ) -> dict[str, str]:
        """Bir nechta ijrochilarning janrlarini bitta batch so'rovda oladi."""
        if not artist_ids:
            return {}
        session = await self._get_session()
        genres_map: dict[str, str] = {}
        unique_ids = list(dict.fromkeys(artist_ids))[:50]

        try:
            async with session.get(
                self.SPOTIFY_ARTISTS_URL,
                headers={"Authorization": f"Bearer {token}"},
                params={"ids": ",".join(unique_ids)},
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    for artist in data.get("artists", []) or []:
                        if not artist:
                            continue
                        genres = artist.get("genres") or []
                        if genres:
                            genres_map[artist["id"]] = ", ".join(g.title() for g in genres[:2])
        except aiohttp.ClientError:
            pass  # Janr topilmasa ham asosiy natija qaytaveradi
        return genres_map

    async def _search_spotify(self, query: str, limit: int = 25) -> list[TrackInfo]:
        """Spotify API orqali qo'shiqlarni qidiradi."""
        token = await self._get_spotify_token()
        session = await self._get_session()

        try:
            async with session.get(
                self.SPOTIFY_SEARCH_URL,
                headers={"Authorization": f"Bearer {token}"},
                params={"q": query, "type": "track", "limit": limit},
            ) as resp:
                if resp.status != 200:
                    raise MusicAPIError(f"Spotify qidiruv xatosi: HTTP {resp.status}")
                data = await resp.json()
        except aiohttp.ClientError as exc:
            raise MusicAPIError(f"Spotify tarmoq xatosi: {exc}") from exc

        items = data.get("tracks", {}).get("items", [])
        if not items:
            return []

        artist_ids = [
            item["artists"][0]["id"]
            for item in items
            if item.get("artists") and item["artists"][0].get("id")
        ]
        genres_map = await self._fetch_spotify_artist_genres(token, artist_ids)

        results: list[TrackInfo] = []
        for item in items:
            artists = item.get("artists") or []
            artist_names = ", ".join(a.get("name", "") for a in artists if a.get("name")) or "Unknown"
            primary_artist_id = artists[0].get("id") if artists else None

            album_obj = item.get("album") or {}
            album_name = album_obj.get("name") or "Single"
            release_date = album_obj.get("release_date") or ""
            year = release_date[:4] if len(release_date) >= 4 and release_date[:4].isdigit() else None

            spotify_url = (item.get("external_urls") or {}).get("spotify")
            listen_url = spotify_url or self._youtube_search_url(artist_names, item.get("name", ""))

            results.append(
                TrackInfo(
                    title=item.get("name", "Unknown"),
                    artist=artist_names,
                    genre=genres_map.get(primary_artist_id),
                    year=year,
                    album=album_name,
                    duration_str=self._format_duration(item.get("duration_ms")),
                    description=None,  # Handler tanlangan tilda standart tavsif yaratadi
                    listen_url=listen_url,
                )
            )
        return results

    async def _search_lastfm(self, query: str, limit: int = 20) -> list[TrackInfo]:
        """Last.fm API orqali qo'shiqlarni qidiradi (zaxira manba)."""
        session = await self._get_session()
        try:
            async with session.get(
                self.LASTFM_API_URL,
                params={
                    "method": "track.search",
                    "track": query,
                    "api_key": self.config.lastfm_api_key,
                    "format": "json",
                    "limit": limit,
                },
            ) as resp:
                if resp.status != 200:
                    raise MusicAPIError(f"Last.fm xatosi: HTTP {resp.status}")
                data = await resp.json()
        except aiohttp.ClientError as exc:
            raise MusicAPIError(f"Last.fm tarmoq xatosi: {exc}") from exc

        tracks = data.get("results", {}).get("trackmatches", {}).get("track", [])
        if not tracks:
            return []

        results: list[TrackInfo] = []
        for tr in tracks:
            title = tr.get("name", "Unknown")
            artist = tr.get("artist", "Unknown")
            genre = None
            description = None

            # Qo'shimcha ma'lumot (janr va tavsif) olish
            try:
                async with session.get(
                    self.LASTFM_API_URL,
                    params={
                        "method": "track.getInfo",
                        "artist": artist,
                        "track": title,
                        "api_key": self.config.lastfm_api_key,
                        "format": "json",
                    },
                ) as info_resp:
                    if info_resp.status == 200:
                        info_data = (await info_resp.json()).get("track", {})
                        tags = info_data.get("toptags", {}).get("tag", [])
                        if tags:
                            genre = ", ".join(t["name"].title() for t in tags[:2] if t.get("name"))
                        wiki = info_data.get("wiki", {}).get("summary", "")
                        if wiki:
                            clean = re.sub(r"<[^>]+>", "", html.unescape(wiki)).strip()
                            description = clean[:110] + ("..." if len(clean) > 110 else "")
            except aiohttp.ClientError:
                pass

            results.append(
                TrackInfo(
                    title=title,
                    artist=artist,
                    genre=genre,
                    year=None,
                    album="Single",
                    duration_str="—",
                    description=description,
                    listen_url=self._youtube_search_url(artist, title),
                )
            )
        return results

    async def _search_itunes(self, query: str, limit: int = 25) -> list[TrackInfo]:
        """iTunes Search API orqali qo'shiqlarni qidiradi (API kaliti talab qilmaydi)."""
        session = await self._get_session()
        try:
            async with session.get(
                self.ITUNES_SEARCH_URL,
                params={
                    "term": query,
                    "media": "music",
                    "entity": "song",
                    "limit": limit,
                },
            ) as resp:
                if resp.status != 200:
                    raise MusicAPIError(f"iTunes API xatosi: HTTP {resp.status}")
                # iTunes text/javascript content-type qaytarishi mumkin
                data = await resp.json(content_type=None)
        except aiohttp.ClientError as exc:
            raise MusicAPIError(f"iTunes tarmoq xatosi: {exc}") from exc

        items = data.get("results", [])
        if not items:
            return []

        results: list[TrackInfo] = []
        for item in items:
            title = item.get("trackName") or "Unknown"
            artist = item.get("artistName") or "Unknown"
            genre = item.get("primaryGenreName")
            release_date = item.get("releaseDate") or ""
            year = release_date[:4] if len(release_date) >= 4 and release_date[:4].isdigit() else None
            album = item.get("collectionName") or "Single"
            duration_str = self._format_duration(item.get("trackTimeMillis"))
            listen_url = self._youtube_search_url(artist, title)
            preview_url = item.get("previewUrl")

            results.append(
                TrackInfo(
                    title=title,
                    artist=artist,
                    genre=genre,
                    year=year,
                    album=album,
                    duration_str=duration_str,
                    description=None,
                    listen_url=listen_url,
                    preview_url=preview_url,
                )
            )
        return results

    async def search_tracks(self, query: str) -> list[TrackInfo]:
        """
        Qo'shiqlarni keshdan yoki API'dan qidiradi.
        Spotify -> Last.fm -> iTunes (kalitsiz) tartibida ishlaydi.
        Natijalar TTL keshda saqlanadi.
        """
        cached = self.cache.get(query)
        if cached is not None:
            return cached

        if self._has_spotify():
            tracks = await self._search_spotify(query)
        elif self._has_lastfm():
            tracks = await self._search_lastfm(query)
        else:
            tracks = await self._search_itunes(query)

        if tracks:
            self.cache.set(query, tracks)
        return tracks
