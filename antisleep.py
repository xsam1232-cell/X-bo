import asyncio
import logging

import config
import http_client

log = logging.getLogger("sleep")


async def loop(bot) -> None:
    while True:
        try:
            await bot.get_me()
            if config.PING_URL:
                await http_client.get(config.PING_URL, timeout=15)
        except Exception as e:
            log.info("antisleep: %s", e)
        await asyncio.sleep(config.ANTISLEEP)


def start(bot) -> None:
    asyncio.create_task(loop(bot))