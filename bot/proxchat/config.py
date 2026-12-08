"""config.toml okuyucu."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class LocalSource:
    """Bot oyunla aynı bilgisayarda çalışıyorsa: relay olmadan dosyadan oku."""

    guild_id: int
    positions_file: Path


@dataclass
class Config:
    token: str
    api_enabled: bool
    api_host: str
    api_port: int
    public_url: str
    category_name: str
    lobby_channel_name: str
    lonely_channel_name: str
    group_channel_prefix: str
    spare_channels: int
    stale_seconds: float
    join_distance: float
    leave_distance: float
    floor_penalty: float
    update_interval_seconds: float
    data_file: Path
    local_sources: list[LocalSource] = field(default_factory=list)


def load_config(path: Path) -> Config:
    with path.open("rb") as f:
        raw = tomllib.load(f)
    d = raw.get("discord", {})
    a = raw.get("api", {})
    c = raw.get("channels", {})
    p = raw.get("proximity", {})
    base = path.parent

    token = os.environ.get("DISCORD_TOKEN") or d.get("token", "")
    if not token or token.startswith("BURAYA"):
        raise SystemExit("Discord bot token'ı yok: config.toml'a yaz veya DISCORD_TOKEN ortam değişkenini ayarla.")

    join = float(p.get("join_distance", 20))
    leave = max(join, float(p.get("leave_distance", 26)))

    locals_ = [
        LocalSource(int(x["guild_id"]), Path(os.path.expanduser(x["positions_file"])))
        for x in raw.get("local", [])
    ]

    return Config(
        token=token,
        api_enabled=bool(a.get("enabled", True)),
        api_host=str(a.get("host", "127.0.0.1")),
        api_port=int(os.environ.get("PORT") or a.get("port", 8080)),
        public_url=str(a.get("public_url", "")).rstrip("/"),
        category_name=c.get("category_name", "Yakınlık Sohbeti"),
        lobby_channel_name=c.get("lobby_channel_name", "🧟 Lobi"),
        lonely_channel_name=c.get("lonely_channel_name", "🔇 Yalnız"),
        group_channel_prefix=c.get("group_channel_prefix", "📍 Grup"),
        spare_channels=int(c.get("spare_channels", 1)),
        stale_seconds=float(p.get("stale_seconds", 10)),
        join_distance=join,
        leave_distance=leave,
        floor_penalty=float(p.get("floor_penalty", 8)),
        update_interval_seconds=max(1.0, float(p.get("update_interval_seconds", 2))),
        data_file=(base / d.get("data_file", "data/guilds.json")).resolve(),
        local_sources=locals_,
    )
