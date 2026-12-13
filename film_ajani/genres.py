"""TMDB film türleri ve Türkçe/İngilizce ad eşlemesi.

TMDB tür kimlikleri sabittir; ajan türleri isimle verir, biz kimliğe çeviririz.
"""

from __future__ import annotations

import unicodedata

# kimlik -> Türkçe görünen ad
GENRE_NAMES: dict[int, str] = {
    28: "aksiyon",
    12: "macera",
    16: "animasyon",
    35: "komedi",
    80: "suç",
    99: "belgesel",
    18: "dram",
    10751: "aile",
    14: "fantastik",
    36: "tarih",
    27: "korku",
    10402: "müzik",
    9648: "gizem",
    10749: "romantik",
    878: "bilim kurgu",
    10770: "tv filmi",
    53: "gerilim",
    10752: "savaş",
    37: "vahşi batı",
}

# Ek eş anlamlılar (İngilizce ve yaygın yazımlar)
_ALIASES: dict[str, int] = {
    "action": 28,
    "adventure": 12,
    "animation": 16,
    "comedy": 35,
    "crime": 80,
    "documentary": 99,
    "drama": 18,
    "family": 10751,
    "fantasy": 14,
    "history": 36,
    "horror": 27,
    "music": 10402,
    "mystery": 9648,
    "romance": 10749,
    "science fiction": 878,
    "sci-fi": 878,
    "scifi": 878,
    "bilimkurgu": 878,
    "thriller": 53,
    "war": 10752,
    "western": 37,
    "western/kovboy": 37,
    "romantizm": 10749,
    "çizgi film": 16,
    "korku-gerilim": 27,
}


def _norm(text: str) -> str:
    """Küçük harf, Türkçe karakterleri sadeleştir, tire/boşlukları tekle."""
    text = text.strip().replace("İ", "i").replace("I", "ı").lower()
    text = text.replace("-", " ").replace("_", " ")
    text = " ".join(text.split())
    return text


def _ascii(text: str) -> str:
    table = str.maketrans("çğıöşü", "cgiosu")
    text = text.translate(table)
    return unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()


_LOOKUP: dict[str, int] = {}
for gid, name in GENRE_NAMES.items():
    _LOOKUP[_norm(name)] = gid
    _LOOKUP[_ascii(_norm(name))] = gid
for alias, gid in _ALIASES.items():
    _LOOKUP[_norm(alias)] = gid
    _LOOKUP[_ascii(_norm(alias))] = gid


def genre_id(name: str) -> int:
    """Tür adını TMDB kimliğine çevirir. Bilinmiyorsa ValueError."""
    key = _norm(name)
    gid = _LOOKUP.get(key) or _LOOKUP.get(_ascii(key))
    if gid is None:
        valid = ", ".join(sorted(GENRE_NAMES.values()))
        raise ValueError(f"Bilinmeyen tür: '{name}'. Geçerli türler: {valid}")
    return gid


def genre_ids(names: list[str] | None) -> list[int]:
    return [genre_id(n) for n in (names or [])]


def genre_names(ids: list[int]) -> list[str]:
    return [GENRE_NAMES.get(i, str(i)) for i in ids]
