import asyncio
import logging
import traceback

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import ErrorEvent

import antisleep
import config
import harvest
import http_client
import proxy
import storage
import webserver
import weekly
from callbacks import router as cb_router
from handlers_admin import router as admin_router
from handlers_user import router as user_router

logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(name)s %(message)s")
log = logging.getLogger("main")


def build() -> Dispatcher:
    dp = Dispatcher(storage=MemoryStorage())
    dp.include_router(admin_router)
    dp.include_router(user_router)
    dp.include_router(cb_router)

    @dp.errors()
    async def on_error(event: ErrorEvent) -> bool:
        e = event.exception
        tb = traceback.format_exception(type(e), e, e.__traceback__)
        line = ""
        for row in reversed(tb):
            if "handlers_" in row or "job.py" in row or "callbacks.py" in row:
                line = row.strip()
                break
        if not line and len(tb) > 1:
            line = tb[-2].strip()
        log.error("ERR %s: %s || %s", type(e).__name__, e, line)
        try:
            upd = event.update
            msg = upd.message or (upd.callback_query.message if upd.callback_query else None)
            if msg:
                await msg.answer(f"🛠 <code>{type(e).__name__}: {e}</code>\n<code>{line[:300]}</code>")
        except Exception:
            pass
        return True

    return dp


async def _drop(bot):
    for i in range(6):
        try:
            await bot.delete_webhook(drop_pending_updates=True)
            return
        except Exception as ex:
            if "409" in str(ex):
                await asyncio.sleep(3 + i * 2)
                continue
            log.warning("webhook: %s", ex)
            return


def pipeline():
    for i in range(config.HARVEST_WORKERS):
        asyncio.create_task(harvest._worker(i))
    asyncio.create_task(harvest.bootstrap())
    asyncio.create_task(harvest.loop())
    asyncio.create_task(harvest.revalidate())
    asyncio.create_task(proxy.loop())


async def main():
    if not config.BOT_TOKEN:
        raise SystemExit("BOT_TOKEN missing")
    bot = Bot(config.BOT_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dp = build()
    await storage.init()
    pipeline()
    webserver.start()
    antisleep.start(bot)
    weekly.start()
    await _drop(bot)
    log.info("=== %s %s ===", config.BUILD, config.BUILD_TS)
    try:
        await dp.start_polling(bot, allowed_updates=dp.resolve_used_update_types())
    finally:
        await http_client.close()


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except (KeyboardInterrupt, SystemExit):
        pass