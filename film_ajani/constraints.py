"""Oturum kısıtları ve deterministik doğrulama.

LLM'in "bu film kurallara uyuyor" demesine güvenmek yerine her aday kodla
kontrol edilir. Ajan kuralları ihlal eden bir filmi oylamaya sunamaz.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .genres import genre_ids, genre_names
from .memory import Memory
from .sources import MovieSource, provider_matches


@dataclass
class Session:
    uyeler: list[str] = field(default_factory=list)
    max_sure: int | None = None
    haric_turler: list[str] = field(default_factory=list)
    zorunlu_turler: list[str] = field(default_factory=list)  # film bunlardan en az birini taşımalı
    yil_min: int | None = None
    yil_max: int | None = None
    platformlar: list[str] = field(default_factory=list)
    tekrar_izleme_olur: bool = False
    platform_disi_olur: bool = False  # kullanıcı ayarı: grubun platformlarında olmayan filmler de önerilebilir
    ayarlandi: bool = False

    def to_dict(self) -> dict:
        d = asdict(self)
        d.pop("ayarlandi")
        return d


def blocked_genre_ids(session: Session, memory: Memory) -> dict[int, list[str]]:
    """Yasak tür kimliği -> neden (oturum veya hangi üyenin sevmediği)."""
    out: dict[int, list[str]] = {}
    for gid in genre_ids(session.haric_turler):
        out.setdefault(gid, []).append("oturum kısıtı")
    for uye in session.uyeler:
        prof = memory.get_member(uye)
        if not prof:
            continue
        for name in prof["sevmedigi_turler"]:
            try:
                gid = genre_ids([name])[0]
            except ValueError:
                continue
            out.setdefault(gid, []).append(f"{prof['ad']} sevmiyor")
    return out


def check_candidate(film_id: int, session: Session, memory: Memory, source: MovieSource) -> dict:
    """Tek bir adayı kontrol eder. {'film_id', 'baslik', 'uygun', 'ihlaller', ...}"""
    detail = source.details(film_id)
    prov = source.providers(film_id)
    ihlaller: list[str] = []

    if session.max_sure and detail.get("sure_dk") and detail["sure_dk"] > session.max_sure:
        ihlaller.append(f"süre {detail['sure_dk']} dk > sınır {session.max_sure} dk")

    yil = detail.get("yil")
    if session.yil_min and (not yil or yil < session.yil_min):
        ihlaller.append(f"yıl {yil or 'bilinmiyor'} < en az {session.yil_min}")
    if session.yil_max and (not yil or yil > session.yil_max):
        ihlaller.append(f"yıl {yil or 'bilinmiyor'} > en çok {session.yil_max}")

    zorunlu = set(genre_ids(session.zorunlu_turler))
    if zorunlu and not zorunlu & set(detail["tur_idleri"]):
        ihlaller.append(f"istenen türlerden değil ({', '.join(session.zorunlu_turler)})")

    blocked = blocked_genre_ids(session, memory)
    for gid in detail["tur_idleri"]:
        if gid in blocked:
            ihlaller.append(f"tür '{genre_names([gid])[0]}' yasak ({', '.join(blocked[gid])})")

    erisilebilir = prov["abonelik"]
    platform_notu = None
    if session.platformlar:
        erisilebilir = provider_matches(prov["abonelik"], session.platformlar)
        if not erisilebilir:
            yerler = _where(prov)
            if session.platform_disi_olur:
                platform_notu = yerler
            else:
                ihlaller.append(f"grubun platformlarında yok (grup: {', '.join(session.platformlar)}; {yerler})")
    elif session.platform_disi_olur and not prov["abonelik"]:
        platform_notu = _where(prov)

    if not session.tekrar_izleme_olur:
        izleyenler = memory.watched_ids(session.uyeler).get(film_id, [])
        if izleyenler:
            ihlaller.append(f"daha önce izleyen var: {', '.join(izleyenler)}")

    return {
        "film_id": film_id,
        "baslik": detail["baslik"],
        **({"tr_baslik": detail["tr_baslik"]} if detail.get("tr_baslik") else {}),
        "yil": detail.get("yil"),
        "sure_dk": detail.get("sure_dk"),
        "turler": genre_names(detail["tur_idleri"]),
        "izlenebilecegi_yer": erisilebilir,
        **({"platform_disi": True, "platform_notu": platform_notu} if platform_notu else {}),
        "uygun": not ihlaller,
        "ihlaller": ihlaller,
    }


def _where(prov: dict) -> str:
    parts = []
    if prov["abonelik"]:
        parts.append(f"Türkiye'de abonelikle: {', '.join(prov['abonelik'])}")
    if prov["kiralik"]:
        parts.append(f"kiralık: {', '.join(prov['kiralik'])}")
    if prov["satin_al"] and not prov["kiralik"]:
        parts.append(f"satın alma: {', '.join(prov['satin_al'])}")
    return "; ".join(parts) or "Türkiye'de hiçbir platformda yok"
