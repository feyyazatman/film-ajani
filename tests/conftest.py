from __future__ import annotations

import pytest

from film_ajani.memory import Memory
from film_ajani.sources import MockSource
from film_ajani.tools import ToolRegistry


@pytest.fixture
def memory(tmp_path):
    m = Memory(tmp_path / "test.db")
    yield m
    m.close()


@pytest.fixture
def source():
    return MockSource()


class ScriptedVoter:
    """Her çağrıda sıradaki oy setini döner; adaylar listesine göre seçim yapar."""

    def __init__(self, picks: list[dict[str, int | None]]):
        self.picks = picks
        self.calls: list[list[dict]] = []

    def __call__(self, uyeler, adaylar):
        self.calls.append(adaylar)
        plan = self.picks[min(len(self.calls) - 1, len(self.picks) - 1)]
        out = {}
        for u in uyeler:
            idx = plan.get(u)
            out[u] = {"secim": adaylar[idx]["film_id"] if idx is not None else None, "yorum": ""}
        return out


@pytest.fixture
def registry(source, memory):
    memory.upsert_member("Ayşe", ["komedi"], ["korku"], ["Netflix"])
    memory.upsert_member("Mehmet", ["bilim kurgu"], [], ["Netflix", "HBO Max"])
    return ToolRegistry(source=source, memory=memory, voter=ScriptedVoter([{"Ayşe": 0, "Mehmet": 0}]))

