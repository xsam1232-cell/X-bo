import logging
import os
import socket
import threading

from aiohttp import web

import cards
import config
import harvest
import keys
import proxy
import storage
import stripe_api

log = logging.getLogger("web")
PORT = int(os.getenv("PORT", str(config.PORT)) or config.PORT)

TOOLS = [
    {"name": "pool_status", "description": "pool + proxy counts",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "harvest_now", "description": "run one harvest wave",
     "inputSchema": {"type": "object", "properties": {}}},
    {"name": "balance", "description": "credit balance",
     "inputSchema": {"type": "object", "properties": {"uid": {"type": "string"}},
                     "required": ["uid"]}},
    {"name": "check_card", "description": "check one card",
     "inputSchema": {"type": "object", "properties": {"card": {"type": "string"}},
                     "required": ["card"]}},
]


async def idx(_):
    return web.json_response({"bot": config.BOT_NAME, "build": config.BUILD,
                              "pending": keys.count(1), "live": keys.count(2),
                              "proxy": len(proxy.POOL), "mcp": "/mcp"})


async def health(_):
    return web.json_response({"ok": True, "build": config.BUILD})


def _ok(i, r):
    return {"jsonrpc": "2.0", "id": i, "result": r}


async def _tool(name, args):
    if name == "pool_status":
        return f"pending={keys.count(1)} live={keys.count(2)} proxy={len(proxy.POOL)}"
    if name == "harvest_now":
        return f"queued={await harvest.wave()}"
    if name == "balance":
        return f"balance={storage.balance(str(args.get('uid', '0')))}"
    if name == "check_card":
        c = cards.parse(args.get("card", ""))
        k = keys.rotate()
        if not c:
            return "invalid card"
        if not k:
            return "no key"
        r = await stripe_api.check(c, k, await proxy.pick() or None)
        return f"{r['status']} {r['code']} {r['msg']}"
    raise KeyError(name)


async def mcp(req: web.Request):
    if config.MCP_TOKEN and req.headers.get("X-Api-Key") != config.MCP_TOKEN:
        return web.json_response({"error": "unauthorized"}, status=401)
    try:
        body = await req.json()
    except Exception:
        return web.json_response({"error": "bad json"}, status=400)
    i, m = body.get("id"), body.get("method")
    if m == "initialize":
        return web.json_response(_ok(i, {
            "protocolVersion": "2024-11-05",
            "serverInfo": {"name": config.BOT_NAME, "version": config.BUILD},
            "capabilities": {"tools": {}}}))
    if m == "tools/list":
        return web.json_response(_ok(i, {"tools": TOOLS}))
    if m == "tools/call":
        p = body.get("params") or {}
        try:
            txt = await _tool(p.get("name", ""), p.get("arguments") or {})
        except KeyError:
            return web.json_response({"jsonrpc": "2.0", "id": i,
                                      "error": {"code": -32601, "message": "unknown tool"}})
        except Exception as e:
            txt = f"error: {e}"
        return web.json_response(_ok(i, {"content": [{"type": "text", "text": txt}]}))
    return web.json_response({"jsonrpc": "2.0", "id": i,
                              "error": {"code": -32601, "message": "unknown method"}})


def _app():
    a = web.Application()
    a.router.add_get("/", idx)
    a.router.add_get("/health", health)
    a.router.add_post("/mcp", mcp)
    return a


def _run(port):
    try:
        web.run_app(_app(), host="0.0.0.0", port=port, print=None)
    except Exception as e:
        log.error("bind %s: %s", port, e)


def start():
    port = PORT
    for off in range(20):
        try:
            s = socket.socket()
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("0.0.0.0", PORT + off))
            s.close()
            port = PORT + off
            break
        except OSError:
            continue
    log.info("web on %d", port)
    threading.Thread(target=_run, args=(port,), daemon=True).start()