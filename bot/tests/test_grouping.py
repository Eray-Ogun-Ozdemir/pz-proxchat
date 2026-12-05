import json
import os
import time

import pytest

from proxchat.grouping import PlayerPos, assign_channels, cluster_players
from proxchat.positions import PartialRead, read_positions


def P(name, x, y, z=0, dead=False):
    return PlayerPos(name, x, y, z, dead)


def groups(players, prev=None, join=20, leave=26, floor=8):
    return [sorted(g) for g in cluster_players(players, join, leave, floor, prev)]


def test_close_players_share_group():
    assert groups([P("a", 0, 0), P("b", 10, 0)]) == [["a", "b"]]


def test_far_players_split():
    assert groups([P("a", 0, 0), P("b", 100, 0)]) == [["a"], ["b"]]


def test_chaining():
    # a-b 15, b-c 15, a-c 30: zincirleme ile hepsi aynı grupta
    assert groups([P("a", 0, 0), P("b", 15, 0), P("c", 30, 0)]) == [["a", "b", "c"]]


def test_dead_players_excluded():
    assert groups([P("a", 0, 0), P("b", 1, 0, dead=True)]) == [["a"]]


def test_floor_penalty():
    # Aynı x,y ama 3 kat fark = 24 kare > 20
    assert groups([P("a", 0, 0, 0), P("b", 0, 0, 3)]) == [["a"], ["b"]]


def test_hysteresis_keeps_existing_group():
    players = [P("a", 0, 0), P("b", 23, 0)]
    assert groups(players) == [["a"], ["b"]]  # yeni: 23 > 20
    assert groups(players, prev={"a": 1, "b": 1}) == [["a", "b"]]  # zaten birlikte: 23 <= 26
    assert groups([P("a", 0, 0), P("b", 30, 0)], prev={"a": 1, "b": 1}) == [["a"], ["b"]]


def test_assign_prefers_current_channel():
    gs = [{"a", "b"}, {"c", "d"}]
    current = {"a": 200, "b": 200, "c": 100}
    assert assign_channels(gs, current, [100, 200]) == [200, 100]


def test_assign_uses_free_then_none():
    gs = [{"a", "b"}, {"c", "d"}, {"e", "f"}]
    assert assign_channels(gs, {"c": 5}, [5, 6]) == [6, 5, None]


def test_assign_no_double_use():
    gs = [{"a", "b"}, {"c", "d"}]
    current = {"a": 1, "b": 1, "c": 1, "d": 1}  # gruplar bölündü
    res = assign_channels(gs, current, [1])
    assert sorted(res, key=str) == [1, None]


def test_read_positions(tmp_path):
    f = tmp_path / "pos.json"
    f.write_text(json.dumps({"players": [{"name": "Eray", "x": 1, "y": 2, "z": 0, "dead": False}]}))
    assert read_positions(f, 10) == [P("eray", 1, 2)]


def test_read_positions_missing_and_stale(tmp_path):
    f = tmp_path / "pos.json"
    assert read_positions(f, 10) is None
    f.write_text('{"players":[]}')
    old = time.time() - 60
    os.utime(f, (old, old))
    assert read_positions(f, 10) is None


def test_read_positions_partial(tmp_path):
    f = tmp_path / "pos.json"
    f.write_text('{"players":[{"name":')
    with pytest.raises(PartialRead):
        read_positions(f, 10)
