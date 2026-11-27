import os
import asyncio
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage

from config import load_config
from database import Database
from handlers import start_router, add_music_router, search_router
from services import MusicAPIService, AudioDownloader


from aiogram.client.session.aiohttp import AiohttpSession

proxy_url = os.getenv("HTTPS_PROXY") or os.getenv("https_proxy")
session = AiohttpSession(proxy=proxy_url) if proxy_url else AiohttpSession()




# Loglash sozlamalari
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
logger = logging.getLogger(__name__)


async def main() -> None:
    """Botni sozlaydi, bazani ishga tushiradi va pollingni boshlaydi."""
    config = load_config()

    db = Database(config.db_path)
    await db.init()

    music_api = MusicAPIService(config)
    downloader = AudioDownloader()

    bot = Bot(
        token=config.bot_token,
        session=session,
        default=DefaultBotProperties(parse_mode=ParseMode.HTML),
    )
    dp = Dispatcher(storage=MemoryStorage())

    # Dependency injection: handlerlarga db, music_api, downloader va config uzatiladi
    dp["db"] = db
    dp["music_api"] = music_api
    dp["downloader"] = downloader
    dp["config"] = config

    # Routerlarni ulash (start va add_music birinchi turishi kerak)
    dp.include_router(start_router)
    dp.include_router(add_music_router)
    dp.include_router(search_router)

    logger.info("Musiqa qidiruv boti ishga tushmoqda...")
    try:
        await bot.delete_webhook(drop_pending_updates=True)
        await dp.start_polling(bot)
    finally:
        await music_api.close()
        await bot.session.close()


if __name__ == "__main__":
    asyncio.run(main())
