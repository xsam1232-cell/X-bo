import time

import config
import http_client
import proxy

CACHE: dict[str, tuple[float, dict]] = {}

SRC = [
    "https://lookup.binlist.net/{b}",
    "https://data.handyapi.com/bin/{b}",
]


def _norm(js: dict) -> dict:
    if not isinstance(js, dict):
        return {}
    bank = js.get("bank") or {}
    country = js.get("country") or js.get("Country") or {}
    return {
        "scheme": (js.get("scheme") or js.get("Scheme") or "").upper()[:12],
        "type": (js.get("type") or js.get("CardType") or "").upper()[:10],
        "bank": (bank.get("name") if isinstance(bank, dict) else "") or js.get("Issuer") or "",
        "country": (country.get("name") if isinstance(country, dict) else "") or country.get("Name") or "",
    }


async def lookup(bin6: str) -> dict:
    hit = CACHE.get(bin6)
    if hit and time.time() - hit[0] < config.BIN_TTL:
        return hit[1]
    out: dict = {}
    for u in SRC:
        px = await proxy.pick()
        try:
            r = await http_client.get(u.format(b=bin6), proxy=px or None, timeout=9)
        except Exception:
            if px:
                proxy.drop(px)
            continue
        if r.status != 200:
            continue
        info = _norm(r.json())
        if info.get("scheme") or info.get("bank"):
            out = info
            break
    CACHE[bin6] = (time.time(), out)
    return out


def tag(info: dict) -> str:
    if not info:
        return ""
    parts = [info.get("scheme", ""), info.get("type", ""), info.get("bank", ""), info.get("country", "")]
    return " · ".join(p for p in parts if p)[:70]