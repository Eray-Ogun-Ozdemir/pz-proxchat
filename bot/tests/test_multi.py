import asyncio
import json

import pytest
from aiohttp.test_utils import TestClient, TestServer

from proxchat.api import create_app
from proxchat.grouping import PlayerPos
from proxchat.guilds import GuildStore
from proxchat.positions import PositionCache, parse_players


def test_parse_players_skips_bad_entries():
    data = {"players": [{"name": " Eray ", "x": 1, "y": 2}, {"name": "x"}, "bozuk", {"name": "", "x": 0, "y": 0}]}
    assert parse_players(data) == [PlayerPos("eray", 1, 2, 0, False)]


def test_parse_players_rejects_wrong_shape():
    with pytest.raises(ValueError):
        parse_players([1, 2])
    with pytest.raises(ValueError):
        parse_players({"players": [{}] * 1000})


def test_cache_staleness():
    c = PositionCache()
    c.put(1, [PlayerPos("a", 0, 0, 0)], now=100)
    assert c.get(1, 10, now=105) is not None
    assert c.get(1, 10, now=111) is None
    assert c.get(2, 10, now=105) is None


def test_guild_store_keys_and_links(tmp_path):
    s = GuildStore(tmp_path / "g.json")
    k1 = s.new_key(1)
    k2 = s.new_key(2)
    assert s.guild_for_key(k1) == 1 and s.guild_for_key(k2) == 2
    assert s.guild_for_key("pzp_yanlis") is None
    # anahtarın kendisi diske yazılmaz
    assert k1 not in (tmp_path / "g.json").read_text()

    k1b = s.new_key(1)
    assert s.guild_for_key(k1) is None and s.guild_for_key(k1b) == 1

    # aynı oyun adı farklı sunucularda farklı kişilere bağlanabilir
    assert s.link(1, 100, "Eray") is None
    assert s.link(2, 200, "eray") is None
    assert s.link(1, 300, "eray") == 100
    assert s.game_name(1, 100) == "eray" and s.game_name(2, 200) == "eray"

    s2 = GuildStore(tmp_path / "g.json")  # yeniden yükle
    assert s2.guild_for_key(k1b) == 1 and s2.game_name(1, 100) == "eray"


def test_settings(tmp_path):
    s = GuildStore(tmp_path / "g.json")
    s.update_settings(5, join_distance=30, leave_distance=None)
    assert s.settings(5) == {"join_distance": 30.0}


def test_api(tmp_path):
    store = GuildStore(tmp_path / "g.json")
    cache = PositionCache()
    key = store.new_key(42)

    async def run():
        async with TestClient(TestServer(create_app(store, cache))) as client:
            body = json.dumps({"players": [{"name": "A", "x": 1, "y": 1, "z": 0, "dead": False}]})
            r = await client.post("/v1/positions", data=body)
            assert r.status == 401
            r = await client.post("/v1/positions", data=body, headers={"Authorization": "Bearer yanlis"})
            assert r.status == 401
            r = await client.post("/v1/positions", data=body, headers={"Authorization": f"Bearer {key}"})
            assert r.status == 200 and (await r.json())["players"] == 1
            r = await client.post("/v1/positions", data="{bozuk", headers={"Authorization": f"Bearer {key}"})
            assert r.status == 400
            r = await client.post("/v1/positions", data="x" * 70000, headers={"Authorization": f"Bearer {key}"})
            assert r.status == 413
            r = await client.get("/health")
            assert r.status == 200

    asyncio.run(run())
    assert cache.get(42, 10) == [PlayerPos("a", 1, 1, 0, False)]
