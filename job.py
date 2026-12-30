import asyncio
import time

from aiogram.types import BufferedInputFile, Message

import binapi
import config
import keys
import proxy
import report
import storage
import stripe_api

JOBS: dict[int, "Job"] = {}


class Job:
    def __init__(self, m: Message, kind: str, items: list[dict], rate: float):
        self.m = m
        self.uid = m.from_user.id
        self.kind = kind
        self.items = items
        self.total = len(items)
        self.rate = rate
        self.done = 0
        self.live: list[str] = []
        self.otp: list[str] = []
        self.dead: list[str] = []
        self.t0 = time.time()
        self.status = None
        self.tick = None
        self.task = None
        self.stopped = False
        self.last = None
        self.result = None
        self.px = ""
        self.key = ""

    def bill(self) -> float:
        return round(self.done * self.rate, 2)

    def text(self) -> str:
        el = max(1.0, time.time() - self.t0)
        return (
            f"{report.TOP}\n⏳ <b>Processing</b>\n{report.MID}\n"
            f"┠ {self.done}/{self.total}\n"
            f"┠ 🟢 {len(self.live)} · 🟡 {len(self.otp)} · 🔴 {len(self.dead)}\n"
            f"┠ ⚡ {int(self.done / el)}/s\n"
            f"┖ ⛔ /stop\n{report.END}"
        )

    async def _ticker(self):
        try:
            while True:
                await asyncio.sleep(3)
                if self.status:
                    try:
                        await self.status.edit_text(self.text())
                    except Exception:
                        pass
        except asyncio.CancelledError:
            pass

    async def _bucket(self, c: dict, r: dict):
        tag = ""
        if r.get("status") in ("live", "retry", "blocked"):
            try:
                tag = binapi.tag(await binapi.lookup(c["bin"]))
            except Exception:
                tag = ""
        line = f"{c['s']}  {r.get('code') or '-'}" + (f"  | {tag}" if tag else "")
        st = r.get("status")
        if st == "live":
            self.live.append(line)
        elif st == "retry":
            self.otp.append(line)
        else:
            self.dead.append(line)

    async def _checks(self):
        sem = asyncio.Semaphore(config.CHK_PARALLEL)

        async def one(c: dict):
            async with sem:
                if storage.bin_blocked(c["bin"]):
                    self.dead.append(f"{c['s']}  bin_blocked")
                    self.done += 1
                    await storage.bump(self.uid, "chk", "dead")
                    return
                key = keys.rotate()
                if not key:
                    self.dead.append(f"{c['s']}  nokey")
                    self.done += 1
                    return
                px = await proxy.pick()
                r = await stripe_api.check(c, key, px or None)
                if r.get("code") == "badkey":
                    await keys.remove(key)
                await self._bucket(c, r)
                if self.total == 1:
                    self.last = (c, r, key, px)
                self.done += 1
                await storage.bump(self.uid, "chk", r.get("status"))
                if self.done % 20 == 0:
                    await storage.flush()

        await asyncio.gather(*(one(c) for c in self.items))
        await storage.flush()

    async def _kills(self):
        c = self.items[0]
        pool = keys.pool()[: config.KILL_KEYS]
        self.px = await proxy.pick()
        self.result = await stripe_api.kill_full(c, self.px or None, pool, config.KILL_ROUNDS)
        try:
            self.result["bin"] = binapi.tag(await binapi.lookup(c["bin"]))
        except Exception:
            self.result["bin"] = ""
        if self.result.get("code") != "nokey":
            self.done = 1
            self.key = pool[0] if pool else ""
        await storage.bump(self.uid, "kill",
                           "killed" if self.result.get("killed") else self.result.get("status", "err"))
        await storage.flush()

    async def run(self):
        self.status = await self.m.answer(self.text())
        self.tick = asyncio.create_task(self._ticker())
        try:
            if self.kind == "chk":
                await self._checks()
            else:
                await self._kills()
            await self._finish()
        except asyncio.CancelledError:
            self.stopped = True
            try:
                await storage.flush()
            except Exception:
                pass
            await self._finish()
        finally:
            if self.tick:
                self.tick.cancel()
            JOBS.pop(self.uid, None)

    async def _finish(self):
        if self.tick:
            self.tick.cancel()
        try:
            if self.status:
                await self.status.delete()
        except Exception:
            pass

        try:
            cost = self.bill()
            if cost:
                await storage.charge(self.uid, cost)
        except Exception:
            cost = 0.0

        try:
            if self.kind == "kill":
                if self.result is None:
                    await self.m.answer("⛔ stopped")
                    return
                await self.m.answer(report.card_block(
                    "🔪 <b>KILL</b>", self.items[0]["s"], self.m.from_user,
                    self.px, self.result, self.key, cost))
                return

            if self.total == 1:
                if not self.last:
                    await self.m.answer("⛔ stopped — koi result nahi")
                    return
                c, r, key, px = self.last
                await self.m.answer(report.card_block(
                    "✅ <b>CHECK</b>", c["s"], self.m.from_user, px, r, key, cost))
                return

            data = report.build_file(self.live, self.otp, self.dead, self.stopped)
            name = f"result_{self.uid}_{int(time.time())}.txt"
            top_bins = report.bin_summary(self.live, self.otp, self.dead).splitlines()[:5]
            await self.m.answer_document(
                BufferedInputFile(data, filename=name),
                caption=(f"📄 <b>Result</b>\n🟢 live {len(self.live)}\n"
                         f"🟡 otp {len(self.otp)}\n🔴 dead {len(self.dead)}\n"
                         f"🪙 -{cost:g}\n" + ("⛔ stopped\n" if self.stopped else "")
                         + (("🏦 " + ", ".join(x.split()[0] for x in top_bins) + "\n") if top_bins else "")
                         + f"🕒 {report.ts()}"),
            )
        except Exception as e:
            await self.m.answer(f"🛠 result error: <code>{e}</code>")


def start_job(m: Message, kind: str, items: list[dict], rate: float) -> bool:
    if m.from_user.id in JOBS:
        return False
    j = Job(m, kind, items, rate)
    JOBS[j.uid] = j
    j.task = asyncio.create_task(j.run())
    return True


async def busy_mw(handler, event, data):
    m = event if isinstance(event, Message) else None
    if m and (m.text or "").startswith("/"):
        name = (m.text or "").split()[0].lstrip("/").split("@")[0].lower()
        if name not in ("stop", "build", "done") and m.from_user.id in JOBS:
            await m.answer("⏳ <b>Processing chal raha hai</b>\n⛔ /stop se roko")
            return
    return await handler(event, data)


async def stop(uid: int) -> bool:
    j = JOBS.get(uid)
    if not j or not j.task:
        return False
    j.task.cancel()
    return True