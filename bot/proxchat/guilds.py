"""Discord sunucusu (guild) başına kayıtlar: kurulum durumu, relay anahtarı,
mesafe ayarları ve Discord hesabı <-> oyun adı eşlemeleri.

Tek bir JSON dosyasında tutulur. Relay anahtarlarının yalnızca SHA-256 özeti
saklanır; anahtarın kendisi sadece oluşturulduğu anda gösterilir.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import secrets
from pathlib import Path
from typing import Any

KEY_PREFIX = "pzp_"


def _hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


class GuildStore:
    def __init__(self, path: Path):
        self.path = path
        self._guilds: dict[int, dict[str, Any]] = {}
        self._by_hash: dict[str, int] = {}
        self.load()

    # ------------------------------------------------------------ persistence

    def load(self) -> None:
        if self.path.exists():
            raw = json.loads(self.path.read_text(encoding="utf-8"))
            self._guilds = {int(k): v for k, v in raw.items()}
        else:
            self._guilds = {}
        self._reindex()

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        data = {str(k): v for k, v in sorted(self._guilds.items())}
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def _reindex(self) -> None:
        self._by_hash = {g["key_hash"]: gid for gid, g in self._guilds.items() if g.get("key_hash")}

    def _rec(self, guild_id: int) -> dict[str, Any]:
        return self._guilds.setdefault(guild_id, {"links": {}, "settings": {}})

    # ------------------------------------------------------------------ setup

    def is_setup(self, guild_id: int) -> bool:
        return bool(self._guilds.get(guild_id, {}).get("setup"))

    def mark_setup(self, guild_id: int) -> None:
        self._rec(guild_id)["setup"] = True
        self.save()

    def remove(self, guild_id: int) -> None:
        if self._guilds.pop(guild_id, None) is not None:
            self._reindex()
            self.save()

    def setup_guild_ids(self) -> list[int]:
        return [gid for gid, g in self._guilds.items() if g.get("setup")]

    # ------------------------------------------------------------------- keys

    def has_key(self, guild_id: int) -> bool:
        return bool(self._guilds.get(guild_id, {}).get("key_hash"))

    def new_key(self, guild_id: int) -> str:
        """Yeni relay anahtarı üretir (eskisi geçersiz olur) ve düz halini döndürür."""
        key = KEY_PREFIX + secrets.token_urlsafe(32)
        self._rec(guild_id)["key_hash"] = _hash_key(key)
        self._reindex()
        self.save()
        return key

    def guild_for_key(self, key: str) -> int | None:
        h = _hash_key(key.strip())
        for stored, gid in self._by_hash.items():
            if hmac.compare_digest(stored, h):
                return gid
        return None

    # --------------------------------------------------------------- settings

    def settings(self, guild_id: int) -> dict[str, float]:
        return dict(self._guilds.get(guild_id, {}).get("settings", {}))

    def update_settings(self, guild_id: int, **values: float | None) -> dict[str, float]:
        s = self._rec(guild_id).setdefault("settings", {})
        for k, v in values.items():
            if v is not None:
                s[k] = float(v)
        self.save()
        return dict(s)

    # ------------------------------------------------------------------ links

    def _links(self, guild_id: int) -> dict[str, str]:
        return self._rec(guild_id).setdefault("links", {})

    def game_name(self, guild_id: int, discord_id: int) -> str | None:
        return self._guilds.get(guild_id, {}).get("links", {}).get(str(discord_id))

    def owner_of(self, guild_id: int, game_name: str) -> int | None:
        name = game_name.strip().lower()
        for k, v in self._guilds.get(guild_id, {}).get("links", {}).items():
            if v == name:
                return int(k)
        return None

    def link(self, guild_id: int, discord_id: int, game_name: str) -> int | None:
        """Bağlar. Oyun adı bu sunucuda başkasına bağlıysa onun ID'sini döndürür (bağlamaz)."""
        name = game_name.strip().lower()
        owner = self.owner_of(guild_id, name)
        if owner is not None and owner != discord_id:
            return owner
        self._links(guild_id)[str(discord_id)] = name
        self.save()
        return None

    def force_link(self, guild_id: int, discord_id: int, game_name: str) -> None:
        name = game_name.strip().lower()
        links = self._links(guild_id)
        for k in [k for k, v in links.items() if v == name]:
            del links[k]
        links[str(discord_id)] = name
        self.save()

    def unlink(self, guild_id: int, discord_id: int) -> bool:
        if self._links(guild_id).pop(str(discord_id), None) is None:
            return False
        self.save()
        return True
