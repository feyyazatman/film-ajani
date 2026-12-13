"""The Movie Database (TMDB) v3 API istemcisi.

Anahtar: https://www.themoviedb.org/settings/api adresinden ücretsiz alınır.
Hem v3 "API Key" hem de v4 "Read Access Token" (eyJ... ile başlar) desteklenir.

Platform bilgisi TMDB'nin "watch providers" verisinden gelir (JustWatch kaynaklı).
Bu veriyi gösteren uygulamalar JustWatch'a atıf yapmalıdır.
"""

from __future__ import annotations

import ssl
import time

import httpx

from .base import MovieDetail, MovieSource, MovieSummary, Providers, pick_title

BASE_URL = "https://api.themoviedb.org/3"


class TMDBError(RuntimeError):
    pass


def _ssl_verify() -> ssl.SSLContext | bool:
    """İşletim sisteminin güvendiği sertifikaları kullanır.

    Şirket ağlarında HTTPS trafiği kurumun kendi sertifikasıyla denetlenebilir; bu sertifika Windows'a
    tanıtılmıştır ama Python'un kendi listesinde yoktur. truststore varsa doğrulama Windows deposuyla yapılır
    (doğrulama kapatılmaz).
    """
    try:
        import truststore

        return truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    except ImportError:
        return True


class TMDBSource(MovieSource):
    def __init__(
        self,
        api_key: str,
        region: str = "TR",
        language: str = "tr-TR",
        timeout: float = 10.0,
        max_results: int = 10,
        transport: httpx.BaseTransport | None = None,  # testlerde sahte HTTP için
    ) -> None:
        self.region = region
        self.language = language
        self.max_results = max_results
        headers = {"accept": "application/json"}
        self._params: dict[str, str] = {}
        if api_key.startswith("eyJ"):
            headers["Authorization"] = f"Bearer {api_key}"
        else:
            self._params["api_key"] = api_key
        self._http = httpx.Client(base_url=BASE_URL, headers=headers, timeout=timeout, transport=transport,
                                  verify=_ssl_verify())
        self._catalog: dict[str, int] | None = None
        self._details: dict[int, MovieDetail] = {}  # aynı oturumda aynı film defalarca sorulur

    # --- HTTP -------------------------------------------------------------
    def _get(self, path: str, params: dict | None = None, retries: int = 3) -> dict:
        query = {**self._params, "language": self.language, **(params or {})}
        query = {k: v for k, v in query.items() if v is not None}
        delay = 1.0
        for attempt in range(retries):
            try:
                resp = self._http.get(path, params=query)
            except httpx.HTTPError as exc:
                if attempt == retries - 1:
                    raise TMDBError(f"TMDB'ye ulaşılamadı: {exc}") from exc
                time.sleep(delay)
                delay *= 2
                continue
            if resp.status_code == 429 and attempt < retries - 1:
                time.sleep(float(resp.headers.get("Retry-After", delay)))
                delay *= 2
                continue
            if resp.status_code == 401:
                raise TMDBError("TMDB anahtarı geçersiz (401). TMDB_API_KEY değerini kontrol et.")
            if resp.status_code == 404:
                raise TMDBError(f"Bulunamadı: {path}")
            if resp.status_code >= 400:
                raise TMDBError(f"TMDB hatası {resp.status_code}: {resp.text[:200]}")
            return resp.json()
        raise TMDBError("TMDB isteği tekrar denemelere rağmen başarısız oldu.")

    # --- Dönüştürücüler -----------------------------------------------------
    @staticmethod
    def _year(date: str | None) -> int | None:
        return int(date[:4]) if date and len(date) >= 4 and date[:4].isdigit() else None

    def _summary(self, item: dict, english: str | None = None) -> MovieSummary:
        local = item.get("title")
        baslik = pick_title(item.get("original_title"), local, english)
        out: MovieSummary = {
            "id": item["id"],
            "baslik": baslik,
            "yil": self._year(item.get("release_date")),
            "tur_idleri": item.get("genre_ids") or [g["id"] for g in item.get("genres", [])],
            "puan": round(float(item.get("vote_average") or 0), 1),
        }
        if local and local != baslik:
            out["tr_baslik"] = local
        return out

    def _list(self, data: dict) -> list[MovieSummary]:
        return [self._summary(x) for x in data.get("results", [])[: self.max_results]]

    # --- Arayüz -------------------------------------------------------------
    def search(self, query: str, year: int | None = None) -> list[MovieSummary]:
        return self._list(self._get("/search/movie", {"query": query, "year": year}))

    def details(self, movie_id: int) -> MovieDetail:
        if movie_id in self._details:
            return dict(self._details[movie_id])  # type: ignore[return-value]
        d = self._get(f"/movie/{movie_id}", {"append_to_response": "translations"})
        english = next(
            (t.get("data", {}).get("title") for t in d.get("translations", {}).get("translations", [])
             if t.get("iso_639_1") == "en" and t.get("data", {}).get("title")),
            None,
        )
        if (d.get("original_language") == "en") and d.get("original_title"):
            english = d["original_title"]
        detail: MovieDetail = {
            **self._summary(d, english),
            "sure_dk": d.get("runtime") or None,
            "ozet": d.get("overview") or "",
            "imdb_id": d.get("imdb_id") or None,
            "ingilizce_baslik": english,
        }
        self._details[movie_id] = detail
        return dict(detail)  # type: ignore[return-value]

    def providers(self, movie_id: int) -> Providers:
        data = self._get(f"/movie/{movie_id}/watch/providers", {"language": None})
        region = data.get("results", {}).get(self.region, {})

        def names(key: str) -> list[str]:
            return [p["provider_name"] for p in region.get(key, [])]

        return {"abonelik": names("flatrate"), "kiralik": names("rent"), "satin_al": names("buy")}

    def recommendations(self, movie_id: int) -> list[MovieSummary]:
        return self._list(self._get(f"/movie/{movie_id}/recommendations"))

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
        params: dict = {
            "sort_by": "popularity.desc",
            "include_adult": "false",
            "page": page,
            "vote_count.gte": 200,  # az oylu filmlerin şişkin puanlarını ele
        }
        if include_genres:
            params["with_genres"] = "|".join(map(str, include_genres))  # | = VEYA
        if exclude_genres:
            params["without_genres"] = ",".join(map(str, exclude_genres))
        if max_runtime:
            params["with_runtime.lte"] = max_runtime
        if provider_ids:
            params["watch_region"] = self.region
            params["with_watch_providers"] = "|".join(map(str, provider_ids))
            params["with_watch_monetization_types"] = "flatrate"
        if min_rating:
            params["vote_average.gte"] = min_rating
        if year_from:
            params["primary_release_date.gte"] = f"{year_from}-01-01"
        if year_to:
            params["primary_release_date.lte"] = f"{year_to}-12-31"
        # Sayfanın tamamı döner: kesilirse kalan 10 film hiçbir sayfada görünmez
        return [self._summary(x) for x in self._get("/discover/movie", params).get("results", [])]

    def provider_catalog(self) -> dict[str, int]:
        if self._catalog is None:
            data = self._get("/watch/providers/movie", {"watch_region": self.region})
            self._catalog = {p["provider_name"]: p["provider_id"] for p in data.get("results", [])}
        return self._catalog
