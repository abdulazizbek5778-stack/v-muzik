import aiosqlite


class Database:
    """Foydalanuvchilar tili va qo'shilgan musiqalarni SQLite bazasida saqlaydi."""

    def __init__(self, db_path: str) -> None:
        self.db_path = db_path

    async def init(self) -> None:
        """Jadvallarni yaratadi (agar mavjud bo'lmasa)."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS users (
                    user_id INTEGER PRIMARY KEY,
                    language TEXT NOT NULL,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            await db.execute(
                """
                CREATE TABLE IF NOT EXISTS custom_tracks (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    artist TEXT NOT NULL,
                    file_id TEXT NOT NULL,
                    added_by INTEGER NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )
                """
            )
            await db.commit()

    async def get_user_language(self, user_id: int) -> str | None:
        """Foydalanuvchi tanlagan tilni qaytaradi; tanlanmagan bo'lsa None."""
        async with aiosqlite.connect(self.db_path) as db:
            async with db.execute(
                "SELECT language FROM users WHERE user_id = ?",
                (user_id,),
            ) as cursor:
                row = await cursor.fetchone()
                return row[0] if row else None

    async def set_user_language(self, user_id: int, language: str) -> None:
        """Foydalanuvchi tilini bazaga saqlaydi yoki yangilaydi."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                """
                INSERT INTO users (user_id, language, updated_at)
                VALUES (?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id) DO UPDATE SET
                    language = excluded.language,
                    updated_at = CURRENT_TIMESTAMP
                """,
                (user_id, language),
            )
            await db.commit()

    async def add_custom_track(
        self, title: str, artist: str, file_id: str, added_by: int
    ) -> int:
        """Yangi musiqani bazaga saqlaydi va uning ID sini qaytaradi."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute(
                """
                INSERT INTO custom_tracks (title, artist, file_id, added_by)
                VALUES (?, ?, ?, ?)
                """,
                (title, artist, file_id, added_by),
            )
            await db.commit()
            return cursor.lastrowid

    async def get_custom_tracks(
        self, limit: int = 8, offset: int = 0
    ) -> tuple[list[dict], int]:
        """Saqlangan musiqalar ro'yxatini va umumiy sonini qaytaradi."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute("SELECT COUNT(*) FROM custom_tracks") as cur:
                total = (await cur.fetchone())[0]
            async with db.execute(
                """
                SELECT id, title, artist, file_id, added_by
                FROM custom_tracks
                ORDER BY id DESC
                LIMIT ? OFFSET ?
                """,
                (limit, offset),
            ) as cur:
                rows = [dict(r) for r in await cur.fetchall()]
                return rows, total

    async def get_custom_track(self, track_id: int) -> dict | None:
        """ID bo'yicha bitta saqlangan musiqani qaytaradi."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            async with db.execute(
                "SELECT id, title, artist, file_id, added_by FROM custom_tracks WHERE id = ?",
                (track_id,),
            ) as cur:
                row = await cur.fetchone()
                return dict(row) if row else None

    async def delete_custom_track(self, track_id: int, user_id: int) -> bool:
        """Foydalanuvchi o'zi qo'shgan musiqani o'chiradi."""
        async with aiosqlite.connect(self.db_path) as db:
            cur = await db.execute(
                "DELETE FROM custom_tracks WHERE id = ? AND added_by = ?",
                (track_id, user_id),
            )
            await db.commit()
            return cur.rowcount > 0
