"""Discord kullanıcısı <-> oyun içi kullanıcı adı eşlemesi (JSON dosyasında)."""

from __future__ import annotations

import json
from pathlib import Path


class LinkStore:
    def __init__(self, path: Path):
        self.path = path
        self._by_discord: dict[int, str] = {}
        self.load()

    def load(self) -> None:
        if not self.path.exists():
            self._by_discord = {}
            return
        raw = json.loads(self.path.read_text(encoding="utf-8"))
        self._by_discord = {int(k): str(v).lower() for k, v in raw.items()}

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        data = {str(k): v for k, v in sorted(self._by_discord.items())}
        tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(self.path)

    def link(self, discord_id: int, game_name: str) -> int | None:
        """Bağlar. Oyun adı başka bir hesaba bağlıysa o hesabın ID'sini döndürür (bağlamaz)."""
        name = game_name.strip().lower()
        owner = self.owner_of(name)
        if owner is not None and owner != discord_id:
            return owner
        self._by_discord[discord_id] = name
        self.save()
        return None

    def force_link(self, discord_id: int, game_name: str) -> None:
        name = game_name.strip().lower()
        for k in [k for k, v in self._by_discord.items() if v == name]:
            del self._by_discord[k]
        self._by_discord[discord_id] = name
        self.save()

    def unlink(self, discord_id: int) -> bool:
        if self._by_discord.pop(discord_id, None) is None:
            return False
        self.save()
        return True

    def game_name(self, discord_id: int) -> str | None:
        return self._by_discord.get(discord_id)

    def owner_of(self, game_name: str) -> int | None:
        name = game_name.strip().lower()
        for k, v in self._by_discord.items():
            if v == name:
                return k
        return None
