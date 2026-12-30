import aiohttp

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124.0 Safari/537.36"
T = aiohttp.ClientTimeout(total=40)
_S = None


class Res:
    __slots__ = ("status", "text")

    def __init__(self, status, text):
        self.status = status
        self.text = text

    def json(self):
        import json
        try:
            return json.loads(self.text)
        except Exception:
            return {}


async def _sess() -> aiohttp.ClientSession:
    global _S
    if _S is None or _S.closed:
        _S = aiohttp.ClientSession(
            timeout=T,
            headers={"User-Agent": UA},
            connector=aiohttp.TCPConnector(limit=0, ttl_dns_cache=300),
        )
    return _S


async def get(url, proxy=None, timeout=None) -> Res:
    s = await _sess()
    kw = {"proxy": f"http://{proxy}"} if proxy else {}
    if timeout:
        kw["timeout"] = aiohttp.ClientTimeout(total=timeout)
    async with s.get(url, **kw) as r:
        return Res(r.status, await r.text(errors="ignore"))


async def post(url, data, key=None, proxy=None, timeout=None) -> Res:
    s = await _sess()
    kw = {"proxy": f"http://{proxy}"} if proxy else {}
    if key:
        kw["headers"] = {"Authorization": f"Bearer {key}"}
    if timeout:
        kw["timeout"] = aiohttp.ClientTimeout(total=timeout)
    async with s.post(url, data=data, **kw) as r:
        return Res(r.status, await r.text(errors="ignore"))


async def close() -> None:
    global _S
    if _S and not _S.closed:
        await _S.close()