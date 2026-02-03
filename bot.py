import asyncio
from aiogram import Bot, Dispatcher
from aiogram.fsm.storage.memory import MemoryStorage

from app.config import settings
from app.db import init_db, seed_if_empty
from app.routers import common, exercises, workouts, progress, membership

async def main():
    await init_db()
    await seed_if_empty()

    bot = Bot(settings.BOT_TOKEN)
    dp = Dispatcher(storage=MemoryStorage())

    dp.include_router(common.router)
    dp.include_router(exercises.router)
    dp.include_router(workouts.router)
    dp.include_router(progress.router)
    dp.include_router(membership.router)

    print("✅ Bot is running...")
    await dp.start_polling(bot)

if __name__ == "__main__":
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        print("Stopped.")
