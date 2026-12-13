"""Anahtarsız çalışma ve tekrarlanabilir değerlendirme için örnek veri.

UYARI: Platform bilgileri gösterim amaçlıdır, gerçek Türkiye kataloğunu yansıtmaz.
Film kimlikleri TMDB kimlikleri değildir.
"""

from __future__ import annotations

import copy

from .base import MovieDetail, MovieSource, MovieSummary, Providers

N, P, D, H, M = "Netflix", "Amazon Prime Video", "Disney Plus", "HBO Max", "MUBI"

# (id, başlık, yıl, tür_idleri, süre, puan, platformlar, özet)
_FILMS = [
    (1, "Inception", 2010, [28, 878, 12], 148, 8.4, [N, H], "Rüyaların içine sızan bir hırsız tersine bir iş üstlenir."),
    (2, "Paddington 2", 2017, [12, 35, 10751], 103, 7.6, [N], "Nazik bir ayı, haksız yere suçlandığı hırsızlığı aydınlatmaya çalışır."),
    (3, "Knives Out", 2019, [35, 80, 9648], 130, 7.8, [P], "Zengin bir yazarın ölümünü eksantrik bir dedektif araştırır."),
    (4, "The Grand Budapest Hotel", 2014, [35, 18], 99, 8.0, [D], "Efsanevi bir otel görevlisi ve çırağı bir tablo uğruna maceraya atılır."),
    (5, "Get Out", 2017, [9648, 53, 27], 104, 7.6, [N], "Kız arkadaşının ailesini ziyaret eden genç, tuhaf bir düzen keşfeder."),
    (6, "Hereditary", 2018, [27, 9648, 53], 127, 7.3, [M], "Büyükannenin ölümünden sonra bir aile karanlık sırlarla yüzleşir."),
    (7, "Spirited Away", 2001, [16, 10751, 14], 125, 8.5, [N], "Ruhlar dünyasına düşen bir kız ailesini kurtarmaya çalışır."),
    (8, "Coco", 2017, [16, 10751, 14, 10402], 105, 8.2, [D], "Müzisyen olmak isteyen bir çocuk ölüler diyarına yolculuk eder."),
    (9, "La La Land", 2016, [35, 18, 10749, 10402], 128, 7.9, [P], "Bir caz piyanisti ve oyuncu adayı hayallerle aşk arasında kalır."),
    (10, "Mad Max: Fury Road", 2015, [28, 12, 878], 120, 7.6, [H], "Çölde nefes kesen bir kaçış ve kovalamaca."),
    (11, "Zodiac", 2007, [80, 18, 9648, 53], 157, 7.5, [N], "Bir karikatürist yıllarca çözülemeyen bir seri cinayet davasına takılır."),
    (12, "Prisoners", 2013, [18, 53, 80], 153, 8.1, [P], "Kızı kaybolan bir baba adaleti kendi eline almaya karar verir."),
    (13, "The Intouchables", 2011, [18, 35], 113, 8.3, [N], "Felçli bir milyoner ile bakıcısı arasında beklenmedik bir dostluk."),
    (14, "Amélie", 2001, [35, 10749], 122, 7.9, [M], "Utangaç bir garson etrafındakilerin hayatını gizlice güzelleştirir."),
    (15, "Arrival", 2016, [18, 878, 9648], 116, 7.6, [N], "Bir dilbilimci, Dünya'ya gelen yaratıklarla iletişim kurmaya çalışır."),
    (16, "Whiplash", 2014, [18, 10402], 107, 8.4, [N], "Genç bir davulcu acımasız bir hocanın baskısıyla sınırlarını zorlar."),
    (17, "Parasite", 2019, [35, 53, 18], 133, 8.5, [P], "Yoksul bir aile zengin bir evin içine adım adım sızar."),
    (18, "The Truman Show", 1998, [35, 18], 103, 8.1, [P], "Bir adam bütün hayatının bir TV şovu olduğunu fark etmeye başlar."),
    (19, "Hot Fuzz", 2007, [80, 28, 35], 121, 7.5, [N], "Fazla başarılı bir polis sakin bir kasabaya sürülür."),
    (20, "Edge of Tomorrow", 2014, [28, 878], 113, 7.6, [H], "Bir asker aynı savaş gününü tekrar tekrar yaşar."),
    (21, "Up", 2009, [16, 35, 10751, 12], 96, 7.9, [D], "Huysuz bir yaşlı adam evini balonlarla uçurup yola çıkar."),
    (22, "Babam ve Oğlum", 2005, [18, 10751], 108, 8.3, [N], "Bir baba ve oğul, köydeki aile evinde geçmişle hesaplaşır."),
    (23, "Kış Uykusu", 2014, [18], 196, 7.6, [M], "Kapadokya'da bir otel sahibinin çevresiyle gerilen ilişkileri."),
    (24, "Ex Machina", 2014, [18, 878], 108, 7.6, [N], "Bir programcı, yapay zekâlı bir robotun bilincini sınamaya davet edilir."),
    (25, "The Martian", 2015, [18, 12, 878], 144, 7.7, [D], "Mars'ta tek başına kalan bir astronot hayatta kalmanın yolunu arar."),
    (26, "Fargo", 1996, [80, 18, 53], 98, 7.8, [P], "Borç batağındaki bir adamın planı karlı bir kasabada kontrolden çıkar."),
    (27, "A Quiet Place", 2018, [27, 18, 878], 90, 7.4, [P], "Sese duyarlı yaratıklardan saklanan bir aile sessizce yaşamaya çalışır."),
    (28, "Dune: Part Two", 2024, [878, 12], 167, 8.2, [H], "Genç bir varis çöl halkıyla birlikte intikam yoluna girer."),
    (29, "Past Lives", 2023, [18, 10749], 106, 7.8, [M], "Çocukluk arkadaşı iki kişi yıllar sonra New York'ta yeniden buluşur."),
    (30, "Anatomy of a Fall", 2023, [80, 18, 53], 152, 7.7, [], "Bir yazar, kocasının şüpheli ölümü nedeniyle yargılanır."),
]

_CATALOG = {N: 8, P: 119, D: 337, H: 1899, M: 11, "Apple TV Plus": 350}


class MockSource(MovieSource):
    """Bellekte çalışan TMDB benzeri kaynak."""

    def __init__(self, region: str = "TR", max_results: int = 10) -> None:
        self.region = region
        self.max_results = max_results
        self._films = {
            f[0]: {
                "id": f[0], "baslik": f[1], "yil": f[2], "tur_idleri": f[3],
                "sure_dk": f[4], "puan": f[5], "platformlar": list(f[6]), "ozet": f[7],
            }
            for f in _FILMS
        }

    # Testlerde/demoda "film platforma geldi" senaryosu için
    def set_providers(self, movie_id: int, providers: list[str]) -> None:
        self._films[movie_id]["platformlar"] = list(providers)

    def _get(self, movie_id: int) -> dict:
        if movie_id not in self._films:
            raise KeyError(f"Film bulunamadı: {movie_id}")
        return self._films[movie_id]

    @staticmethod
    def _summary(f: dict) -> MovieSummary:
        return {k: copy.copy(f[k]) for k in ("id", "baslik", "yil", "tur_idleri", "puan")}  # type: ignore[return-value]

    def search(self, query: str, year: int | None = None) -> list[MovieSummary]:
        q = query.lower().strip()
        hits = [f for f in self._films.values() if q in f["baslik"].lower()]
        if year:
            hits = [f for f in hits if f["yil"] == year]
        return [self._summary(f) for f in hits[: self.max_results]]

    def details(self, movie_id: int) -> MovieDetail:
        f = self._get(movie_id)
        return {**self._summary(f), "sure_dk": f["sure_dk"], "ozet": f["ozet"]}  # type: ignore[return-value]

    def providers(self, movie_id: int) -> Providers:
        return {"abonelik": list(self._get(movie_id)["platformlar"]), "kiralik": [], "satin_al": []}

    def recommendations(self, movie_id: int) -> list[MovieSummary]:
        base = set(self._get(movie_id)["tur_idleri"])

        def score(f: dict) -> float:
            g = set(f["tur_idleri"])
            return len(base & g) / len(base | g) + f["puan"] / 100

        others = [f for f in self._films.values() if f["id"] != movie_id and base & set(f["tur_idleri"])]
        others.sort(key=score, reverse=True)
        return [self._summary(f) for f in others[: self.max_results]]

    def discover(
        self,
        include_genres=None,
        exclude_genres=None,
        max_runtime=None,
        provider_ids=None,
        min_rating=None,
        year_from=None,
        year_to=None,
        page: int = 1,
    ) -> list[MovieSummary]:
        id_to_name = {v: k for k, v in _CATALOG.items()}
        wanted = {id_to_name[p] for p in (provider_ids or []) if p in id_to_name}
        res = []
        for f in self._films.values():
            g = set(f["tur_idleri"])
            if include_genres and not g & set(include_genres):
                continue
            if exclude_genres and g & set(exclude_genres):
                continue
            if max_runtime and f["sure_dk"] > max_runtime:
                continue
            if provider_ids and not wanted & set(f["platformlar"]):
                continue
            if min_rating and f["puan"] < min_rating:
                continue
            if year_from and f["yil"] < year_from:
                continue
            if year_to and f["yil"] > year_to:
                continue
            res.append(f)
        res.sort(key=lambda f: f["puan"], reverse=True)
        start = (page - 1) * self.max_results
        return [self._summary(f) for f in res[start : start + self.max_results]]

    def provider_catalog(self) -> dict[str, int]:
        return dict(_CATALOG)
