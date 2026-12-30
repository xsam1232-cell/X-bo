from collections import Counter
from datetime import datetime, timezone

import config

TOP = "┏━━━━━━━━━━━━━━━━━━━"
MID = "┠───────────────────"
END = "┗━━━━━━━━━━━━━━━━━━━"

BADGE = {
    "live": "🟢 <b>LIVE / CHARGED</b>",
    "dead": "🔴 <b>DEAD</b>",
    "blocked": "🟠 <b>ALREADY BLOCKED</b>",
    "retry": "🟡 <b>OTP REQUIRED</b>",
    "err": "⚫ <b>ERROR</b>",
}


def ts() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")


def _who(o) -> str:
    return "@" + (getattr(o, "username", None) or str(getattr(o, "id", "?")))


def _tail(px: str, ms: int, key: str) -> str:
    tail = key[-4:] if len(key) > 18 else ""
    return (f"{MID}\n🌐 {px or 'direct'}\n🔑 {key[:14]}…{tail}\n"
            f"⚡ {ms} ms\n🕒 {ts()}\n🤖 {config.BOT_NAME}\n{END}")


def card_block(kind: str, card: str, owner, px: str, r: dict, key: str, cost: float) -> str:
    st = r.get("status", "err")
    extra = ""
    if "killed" in r:
        extra = "\n🔪 <b>KILLED ✅</b>" if r["killed"] else "\n🔪 <b>NOT KILLED ❌</b>"
    tag = r.get("bin", "")
    return (
        f"{TOP}\n👑 {_who(owner)}\n{MID}\n{kind}\n{MID}\n"
        f"💳 <code>{card}</code>\n🏦 {card[:6]}\n"
        + (f"🏛 {tag}\n" if tag else "")
        + f"{BADGE.get(st, BADGE['err'])}\n"
        f"📟 {r.get('code') or '-'}\n💬 {(r.get('msg') or '-')[:120]}\n"
        f"🪙 -{cost:g}{extra}\n" + _tail(px, r.get("ms", 0), key)
    )


def bin_summary(live: list, otp: list, dead: list) -> str:
    c: Counter = Counter()
    for group, rows in (("live", live), ("otp", otp), ("dead", dead)):
        for line in rows:
            b = line.split("  ")[0].split("|")[0][:6]
            c[(b, group)] += 1
    bins = sorted({b for b, _ in c},
                  key=lambda b: -sum(c[(b, k)] for k in ("live", "otp", "dead")))
    out = [f"{b}  live={c[(b, 'live')]} otp={c[(b, 'otp')]} dead={c[(b, 'dead')]}"
           for b in bins[:20]]
    return "\n".join(out) or "-"


def build_file(live: list, otp: list, dead: list, stopped: bool = False) -> bytes:
    head = [f"# {config.BOT_NAME} — result", f"# {ts()}",
            f"# live={len(live)} otp={len(otp)} dead={len(dead)}",
            f"# stopped={stopped}", ""]
    body = ["===== BIN SUMMARY =====", bin_summary(live, otp, dead), ""]
    body += ["===== LIVE CARDS ====="] + (live or ["-"]) + [""]
    body += ["===== OTP REQUIRED ====="] + (otp or ["-"]) + [""]
    body += ["===== DEAD / UNKNOWN ====="] + (dead or ["-"]) + [""]
    return "\n".join(head + body).encode("utf-8")