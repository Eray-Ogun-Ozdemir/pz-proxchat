"""Yakınlık gruplaması: Discord'dan bağımsız, saf mantık (test edilebilir)."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Hashable, Iterable, Mapping


@dataclass(frozen=True)
class PlayerPos:
    name: str  # oyun içi kullanıcı adı, küçük harfe çevrilmiş
    x: float
    y: float
    z: float
    dead: bool = False


def distance(a: PlayerPos, b: PlayerPos, floor_penalty: float) -> float:
    """Kare (tile) cinsinden mesafe. Her kat farkı `floor_penalty` kare sayılır."""
    dz = abs(a.z - b.z) * floor_penalty
    return math.sqrt((a.x - b.x) ** 2 + (a.y - b.y) ** 2 + dz**2)


def cluster_players(
    players: Iterable[PlayerPos],
    join_distance: float,
    leave_distance: float,
    floor_penalty: float,
    previous_group: Mapping[str, Hashable] | None = None,
) -> list[set[str]]:
    """Canlı oyuncuları zincirleme (A~B, B~C => A,B,C) gruplar.

    Histerezis: iki oyuncu şu an aynı gruptaysa `leave_distance`'a kadar
    bağlı kalır; yeni bağlanmak için `join_distance` içinde olmaları gerekir.
    Böylece sınırda duran oyuncular kanallar arasında gidip gelmez.

    Dönüş: her biri oyuncu adlarından oluşan gruplar (tekliler dahil),
    büyükten küçüğe ve ada göre sıralı.
    """
    previous_group = previous_group or {}
    alive = sorted((p for p in players if not p.dead), key=lambda p: p.name)

    parent = {p.name: p.name for p in alive}

    def find(n: str) -> str:
        while parent[n] != n:
            parent[n] = parent[parent[n]]
            n = parent[n]
        return n

    def union(a: str, b: str) -> None:
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[max(ra, rb)] = min(ra, rb)

    for i, a in enumerate(alive):
        for b in alive[i + 1 :]:
            d = distance(a, b, floor_penalty)
            ga, gb = previous_group.get(a.name), previous_group.get(b.name)
            together_before = ga is not None and ga == gb
            limit = leave_distance if together_before else join_distance
            if d <= limit:
                union(a.name, b.name)

    groups: dict[str, set[str]] = {}
    for p in alive:
        groups.setdefault(find(p.name), set()).add(p.name)
    return sorted(groups.values(), key=lambda g: (-len(g), sorted(g)))


def assign_channels(
    groups: list[set[str]],
    current_channel: Mapping[str, Hashable],
    channel_pool: Iterable[Hashable],
) -> list[Hashable | None]:
    """Her gruba havuzdan bir kanal seç; mümkün olduğunca az kişi taşınsın.

    Bir grup, üyelerinin en çok bulunduğu kanalı alır (açgözlü, büyük gruplar
    önce). Uygun kanal yoksa boş bir havuz kanalı verilir; o da yoksa None
    döner (çağıran yeni kanal açmalı).
    """
    pool = list(channel_pool)
    taken: set[Hashable] = set()
    result: list[Hashable | None] = [None] * len(groups)

    # Önce üyelerin halihazırda bulunduğu kanallarla eşleştir.
    candidates = []
    for gi, group in enumerate(groups):
        counts: dict[Hashable, int] = {}
        for name in group:
            ch = current_channel.get(name)
            if ch is not None and ch in pool:
                counts[ch] = counts.get(ch, 0) + 1
        for ch, c in counts.items():
            candidates.append((-c, gi, str(ch), ch))
    for _neg, gi, _key, ch in sorted(candidates):
        if result[gi] is None and ch not in taken:
            result[gi] = ch
            taken.add(ch)

    # Kalan gruplara boştaki havuz kanallarını ver.
    free = [ch for ch in pool if ch not in taken]
    for gi in range(len(groups)):
        if result[gi] is None and free:
            result[gi] = free.pop(0)
    return result
