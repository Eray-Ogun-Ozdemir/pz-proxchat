"""Lua modunun yazdığı konum dosyasını okur."""

from __future__ import annotations

import json
import time
from pathlib import Path

from .grouping import PlayerPos


def read_positions(path: Path, stale_seconds: float) -> list[PlayerPos] | None:
    """Oyuncu konumlarını döndürür.

    Dosya yoksa, okunamıyorsa veya `stale_seconds`'tan uzun süredir
    güncellenmemişse (oyun kapalı) None döner.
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
        # Oyun dosyayı tam o anda yazıyor olabilir; bu turu atla.
        raise PartialRead from None

    players = []
    for p in data.get("players", []):
        try:
            players.append(
                PlayerPos(
                    name=str(p["name"]).strip().lower(),
                    x=float(p["x"]),
                    y=float(p["y"]),
                    z=float(p.get("z", 0)),
                    dead=bool(p.get("dead", False)),
                )
            )
        except (KeyError, TypeError, ValueError):
            continue
    return players


class PartialRead(Exception):
    """Dosya yarım yazılmış; bir sonraki turda tekrar denenmeli."""
