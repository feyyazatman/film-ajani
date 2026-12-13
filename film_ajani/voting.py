"""İnsan onayı (human-in-the-loop): grup oylaması.

Ajan adayları önerir; karar insanlarındır. CLI'da gerçek kişiler oy verir,
değerlendirmelerde ise kuralları belli simüle edilmiş seçmenler kullanılır.
"""

from __future__ import annotations

from collections import Counter
from typing import Protocol

from .genres import genre_ids
from .sources import MovieSource


class Voter(Protocol):
    def __call__(self, uyeler: list[str], adaylar: list[dict]) -> dict[str, dict]:
        """Her üye için {'secim': film_id | None, 'yorum': str} döner."""


def tally(oylar: dict[str, dict], adaylar: list[dict]) -> dict:
    """Oyları sayar; salt çoğunluk (yarıdan fazla) varsa kazananı belirler."""
    counts = Counter(v["secim"] for v in oylar.values() if v.get("secim") is not None)
    toplam = len(oylar)
    kazanan = None
    if counts:
        film_id, n = counts.most_common(1)[0]
        tied = [f for f, c in counts.items() if c == n]
        if n > toplam / 2 and len(tied) == 1:
            kazanan = film_id
    baslik = {a["film_id"]: a["baslik"] for a in adaylar}
    return {
        "oylar": oylar,
        "sayim": {baslik.get(f, str(f)): c for f, c in counts.most_common()},
        "hicbiri_diyen": [u for u, v in oylar.items() if v.get("secim") is None],
        "uzlasma": kazanan is not None,
        "kazanan": {"film_id": kazanan, "baslik": baslik.get(kazanan)} if kazanan else None,
    }


class SimulatedVoter:
    """Değerlendirme için: her üyenin gizli zevkine göre oy verir.

    tastes = {"ayşe": {"sever": ["komedi"], "sevmez": ["korku"]}, ...}
    Sevdiği tür başına +1 puan; sevmediği türde aday elenir.
    En iyi adayın puanı 0 ise "hiçbiri" der ve ne istediğini yorumda söyler.
    """

    def __init__(self, tastes: dict[str, dict], source: MovieSource) -> None:
        self.tastes = {k.casefold(): v for k, v in tastes.items()}
        self.source = source
        self.rounds = 0

    def __call__(self, uyeler: list[str], adaylar: list[dict]) -> dict[str, dict]:
        self.rounds += 1
        oylar = {}
        for uye in uyeler:
            t = self.tastes.get(uye.casefold(), {"sever": [], "sevmez": []})
            likes, dislikes = set(genre_ids(t.get("sever"))), set(genre_ids(t.get("sevmez")))
            best, best_score = None, 0
            for a in adaylar:
                g = set(self.source.details(a["film_id"])["tur_idleri"])
                if g & dislikes:
                    continue
                score = len(g & likes)
                if score > best_score:
                    best, best_score = a["film_id"], score
            yorum = "" if best else f"Hiçbiri bana göre değil, daha çok {', '.join(t.get('sever') or ['farklı bir şey'])} isterim."
            oylar[uye] = {"secim": best, "yorum": yorum}
        return oylar
