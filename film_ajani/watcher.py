"""Uzun süreli görev: izleme listesindeki filmler Türkiye'de bir platforma geldi mi?

Ajan bir filmi listeye ekler; masaüstü uygulaması açılışta ve açık kaldıkça 6 saatte bir
`check_watchlist` çağırır ve film geldiğinde arayüzde bildirim gösterir.
"""

from __future__ import annotations

from typing import Callable

from .memory import Memory
from .sources import MovieSource

Notifier = Callable[[dict], None]


def check_watchlist(memory: Memory, source: MovieSource, notify: Notifier) -> list[dict]:
    """Bekleyen filmleri kontrol eder, gelenleri bildirir ve işaretler."""
    arrived = []
    for item in memory.pending_watchlist():
        try:
            platforms = source.providers(item["film_id"])["abonelik"]
        except Exception as exc:  # tek bir film hatası diğerlerini durdurmasın
            print(f"⚠️  {item['baslik']} kontrol edilemedi: {exc}")
            continue
        if platforms:
            event = {**item, "platformlar": platforms}
            notify(event)
            memory.mark_notified(item["film_id"], platforms)
            arrived.append(event)
    return arrived

