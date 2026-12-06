"""Relay'lerin konum gönderdiği HTTP API (aiohttp; discord.py ile birlikte gelir).

POST /v1/positions
    Authorization: Bearer <relay anahtarı>
    Gövde: Lua modunun yazdığı JSON ({"players": [...]})
GET /health
"""

from __future__ import annotations

import logging

from aiohttp import web

from .guilds import GuildStore
from .positions import PositionCache, parse_players

log = logging.getLogger("proxchat.api")

MAX_BODY = 64 * 1024


def create_app(store: GuildStore, cache: PositionCache) -> web.Application:
    async def positions(request: web.Request) -> web.Response:
        auth = request.headers.get("Authorization", "")
        if not auth.startswith("Bearer "):
            return web.json_response({"ok": False, "error": "anahtar yok"}, status=401)
        guild_id = store.guild_for_key(auth[len("Bearer "):])
        if guild_id is None:
            return web.json_response({"ok": False, "error": "geçersiz anahtar"}, status=401)
        try:
            data = await request.json()
            players = parse_players(data)
        except web.HTTPRequestEntityTooLarge:
            raise
        except ValueError as e:
            return web.json_response({"ok": False, "error": f"geçersiz veri: {e}"}, status=400)
        cache.put(guild_id, players)
        return web.json_response({"ok": True, "players": len(players)})

    async def health(_request: web.Request) -> web.Response:
        return web.json_response({"ok": True})

    app = web.Application(client_max_size=MAX_BODY)
    app.router.add_post("/v1/positions", positions)
    app.router.add_get("/health", health)
    return app


async def start_api(store: GuildStore, cache: PositionCache, host: str, port: int) -> web.AppRunner:
    runner = web.AppRunner(create_app(store, cache), access_log=None)
    await runner.setup()
    await web.TCPSite(runner, host, port).start()
    log.info("Konum API'si dinleniyor: http://%s:%s", host, port)
    return runner
