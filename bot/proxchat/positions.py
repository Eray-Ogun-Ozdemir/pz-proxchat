"""Oyuncu konumları: Lua modunun JSON'unu çözümleme, yerel dosya okuma ve
relay'den (internet üzerinden) gelen konumları önbellekte tutma."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any

from .grouping import PlayerPos

MAX_PLAYERS = 256
MAX_NAME_LEN = 64


class PartialRead(Exception):
    """Dosya yarım yazılmış; bir sonraki turda tekrar denenmeli."""


def parse_players(data: Any) -> list[PlayerPos]:
    """Lua modunun yazdığı JSON nesnesinden oyuncu listesi çıkarır.

    Bozuk girdiler atlanır; yapı tamamen yanlışsa ValueError fırlatır.
    """
    if not isinstance(data, dict) or not isinstance(data.get("players", []), list):
        raise ValueError("beklenen biçim: {\"players\": [...]}")
    raw = data.get("players", [])
    if len(raw) > MAX_PLAYERS:
        raise ValueError(f"en fazla {MAX_PLAYERS} oyuncu gönderilebilir")
    players = []
    for p in raw:
        try:
            name = str(p["name"]).strip().lower()
            if not name or len(name) > MAX_NAME_LEN:
                continue
            players.append(
                PlayerPos(
                    name=name,
                    x=float(p["x"]),
                    y=float(p["y"]),
                    z=float(p.get("z", 0)),
                    dead=bool(p.get("dead", False)),
                )
            )
        except (KeyError, TypeError, ValueError, AttributeError):
            continue
    return players


def read_positions(path: Path, stale_seconds: float) -> list[PlayerPos] | None:
    """Yerel konum dosyasını okur (bot oyunla aynı bilgisayardaysa).

    Dosya yoksa veya `stale_seconds`'tan uzun süredir güncellenmemişse
    (oyun kapalı) None döner. Yarım yazılmışsa PartialRead fırlatır.
    """
    try:
        mtime = path.stat().st_mtime
    except OSError:
        return None
    if time.time() - mtime > stale_seconds:
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise PartialRead from None
    try:
        return parse_players(data)
    except ValueError:
        raise PartialRead from None


class PositionCache:
    """Relay'lerden gelen son konumlar, Discord sunucusu (guild) başına."""

    def __init__(self) -> None:
        self._data: dict[int, tuple[float, list[PlayerPos]]] = {}

    def put(self, guild_id: int, players: list[PlayerPos], now: float | None = None) -> None:
        self._data[guild_id] = (time.time() if now is None else now, players)

    def get(self, guild_id: int, stale_seconds: float, now: float | None = None) -> list[PlayerPos] | None:
        entry = self._data.get(guild_id)
        if entry is None:
            return None
        received, players = entry
        if (time.time() if now is None else now) - received > stale_seconds:
            return None
        return players

    def last_seen(self, guild_id: int) -> float | None:
        entry = self._data.get(guild_id)
        return entry[0] if entry else None
