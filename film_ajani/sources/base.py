"""Film veri kaynağı arayüzü.

Gerçek TMDB istemcisi ve örnek (mock) veri aynı arayüzü uygular;
böylece ajan, testler ve değerlendirmeler kaynaktan bağımsız çalışır.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import NotRequired, TypedDict


class MovieSummary(TypedDict):
    id: int
    baslik: str            # orijinal ad (Latin alfabesinde değilse İngilizce ya da Türkçe ad)
    tr_baslik: NotRequired[str]  # Türkçe adı farklıysa
    yil: int | None
    tur_idleri: list[int]
    puan: float


class MovieDetail(MovieSummary):
    sure_dk: int | None
    ozet: str
    imdb_id: NotRequired[str | None]
    ingilizce_baslik: NotRequired[str | None]  # Rotten Tomatoes araması için


class Providers(TypedDict):
    abonelik: list[str]
    kiralik: list[str]
    satin_al: list[str]


class MovieSource(ABC):
    region: str = "TR"

    @abstractmethod
    def search(self, query: str, year: int | None = None) -> list[MovieSummary]: ...

    @abstractmethod
    def details(self, movie_id: int) -> MovieDetail: ...

    @abstractmethod
    def providers(self, movie_id: int) -> Providers: ...

    @abstractmethod
    def recommendations(self, movie_id: int) -> list[MovieSummary]: ...

    @abstractmethod
    def discover(
        self,
        include_genres: list[int] | None = None,
        exclude_genres: list[int] | None = None,
        max_runtime: int | None = None,
        provider_ids: list[int] | None = None,
        min_rating: float | None = None,
        year_from: int | None = None,
        year_to: int | None = None,
        page: int = 1,
    ) -> list[MovieSummary]: ...

    @abstractmethod
    def provider_catalog(self) -> dict[str, int]:
        """Bölgedeki platform adı -> TMDB platform kimliği."""

    def resolve_providers(self, names: list[str] | None) -> tuple[list[int], list[str]]:
        """Platform adlarını kimliğe çevirir. (bulunan_idler, bulunamayan_adlar)"""
        if not names:
            return [], []
        catalog = self.provider_catalog()
        norm_catalog = {_norm(k): v for k, v in catalog.items()}
        found, missing = [], []
        for name in names:
            key = _norm(name)
            pid = norm_catalog.get(key)
            if pid is None:
                # kısmi eşleşme: "prime" -> "Amazon Prime Video"
                matches = [v for k, v in norm_catalog.items() if key in k or k in key]
                pid = matches[0] if matches else None
            if pid is None:
                missing.append(name)
            else:
                found.append(pid)
        return found, missing


def is_latin(text: str) -> bool:
    """Latin alfabesiyle (Türkçe, Fransızca vb. harfler dahil) yazılmış mı?"""
    return all(not ch.isalpha() or ord(ch) < 0x250 for ch in text)


def pick_title(original: str | None, local: str | None, english: str | None = None) -> str:
    """Gösterilecek ad: orijinal ad; Latin alfabesinde değilse (ör. Japonca) İngilizce ya da Türkçe ad."""
    if original and is_latin(original):
        return original
    return english or local or original or "?"


def _norm(text: str) -> str:
    return "".join(ch for ch in text.lower() if ch.isalnum())


def provider_matches(available: list[str], wanted: list[str]) -> list[str]:
    """Filmin platformlarından istenenlerle eşleşenleri döner (esnek ad eşleşmesi)."""
    hits = []
    for a in available:
        na = _norm(a)
        for w in wanted:
            nw = _norm(w)
            if nw and (nw in na or na in nw):
                hits.append(a)
                break
    return hits
