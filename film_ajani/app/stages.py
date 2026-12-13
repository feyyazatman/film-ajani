"""Sahne arkası paneli: düşük düzey ajan olaylarını dört ana aşamaya indirger.

Her aşama bir kullanıcı mesajında en fazla bir kez üretilir. Sonraki aşamaya ulaşıldıysa öncekiler de
tamamlanmıştır: aday doğrulama oturum kuralları olmadan, oylama da doğrulanmış aday olmadan çalışmaz (tools.py).
"""

from __future__ import annotations

import json
import threading

STAGES = ("profil", "aday", "oylama", "karar")
PROFILE_TOOLS = {"grup_profili_getir", "izlenenleri_getir", "oturum_kisitlarini_ayarla"}


class StageTracker:
    def __init__(self) -> None:
        self._reached = 0  # STAGES içinde şimdiye kadar üretilen aşama sayısı
        self._lock = threading.Lock()  # olaylar ajan ve veritabanı iş parçacıklarından gelir

    def reset(self) -> None:
        """Yeni kullanıcı mesajı: aşamalar baştan sayılır."""
        with self._lock:
            self._reached = 0

    def advance(self, kind: str, data: dict) -> list[str]:
        """Olayla birlikte yeni ulaşılan aşamaları sırayla döner (yoksa boş liste)."""
        stage = _stage_of(kind, data)
        if stage is None:
            return []
        with self._lock:
            end = STAGES.index(stage) + 1
            new = list(STAGES[self._reached:end])
            self._reached = max(self._reached, end)
        return new


def _stage_of(kind: str, data: dict) -> str | None:
    if kind == "vote_request":
        return "oylama"
    if kind != "tool_result" or data.get("is_error"):
        return None
    name = data.get("name")
    if name in PROFILE_TOOLS:
        return "profil"
    if name not in ("adaylari_kontrol_et", "grup_oylamasi"):
        return None
    try:
        result = json.loads(data.get("output") or "")
    except ValueError:
        return None
    if name == "adaylari_kontrol_et":
        return "aday" if result.get("uygun_adet") else None
    return "karar" if result.get("uzlasma") and result.get("kazanan") else None
