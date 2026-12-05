"""config.toml okuyucu."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass
from pathlib import Path


@dataclass
class Config:
    token: str
    guild_id: int
    category_name: str
    lobby_channel_name: str
    lonely_channel_name: str
    group_channel_prefix: str
    spare_channels: int
    positions_file: Path
    stale_seconds: float
    join_distance: float
    leave_distance: float
    floor_penalty: float
    update_interval_seconds: float
    links_file: Path


def load_config(path: Path) -> Config:
    with path.open("rb") as f:
        raw = tomllib.load(f)
    d, g, p = raw.get("discord", {}), raw.get("game", {}), raw.get("proximity", {})
    base = path.parent

    token = os.environ.get("DISCORD_TOKEN") or d.get("token", "")
    if not token or token.startswith("BURAYA"):
        raise SystemExit("Discord bot token'ı yok: config.toml'a yaz veya DISCORD_TOKEN ortam değişkenini ayarla.")
    if not d.get("guild_id"):
        raise SystemExit("config.toml içinde discord.guild_id (sunucu ID'si) gerekli.")

    join = float(p.get("join_distance", 20))
    leave = max(join, float(p.get("leave_distance", 26)))

    return Config(
        token=token,
        guild_id=int(d["guild_id"]),
        category_name=d.get("category_name", "Yakınlık Sohbeti"),
        lobby_channel_name=d.get("lobby_channel_name", "🧟 Lobi"),
        lonely_channel_name=d.get("lonely_channel_name", "🔇 Yalnız"),
        group_channel_prefix=d.get("group_channel_prefix", "📍 Grup"),
        spare_channels=int(d.get("spare_channels", 1)),
        positions_file=Path(os.path.expanduser(g.get("positions_file", "~/Zomboid/Lua/pzproxchat_positions.json"))),
        stale_seconds=float(g.get("stale_seconds", 10)),
        join_distance=join,
        leave_distance=leave,
        floor_penalty=float(p.get("floor_penalty", 8)),
        update_interval_seconds=max(1.0, float(p.get("update_interval_seconds", 2))),
        links_file=(base / d.get("links_file", "data/links.json")).resolve(),
    )
