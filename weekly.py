import asyncio
import logging

import storage

log = logging.getLogger("weekly")


async def loop() -> None:
    while True:
        try:
            n = await storage.weekly_tick()
            if n:
                log.info("weekly granted to %d users", n)
        except Exception as e:
            log.warning("weekly: %s", e)
        await asyncio.sleep(600)


def start() -> None:
    asyncio.create_task(loop())