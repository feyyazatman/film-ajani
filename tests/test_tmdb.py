"""TMDB istemcisini ağa çıkmadan, sahte HTTP yanıtlarıyla test eder."""

import httpx
import pytest

from film_ajani.sources import TMDBError, TMDBSource


def make(handler, key="abc123"):
    return TMDBSource(key, transport=httpx.MockTransport(handler))


def test_discover_builds_tmdb_query():
    seen = {}

    def handler(req: httpx.Request):
        seen.update(dict(req.url.params))
        seen["path"] = req.url.path
        return httpx.Response(200, json={"results": [
            {"id": 7, "title": "Film", "release_date": "2014-05-01", "genre_ids": [18], "vote_average": 7.84},
        ]})

    res = make(handler).discover(include_genres=[18, 35], exclude_genres=[27], max_runtime=120,
                                  provider_ids=[8, 119], min_rating=7)
    assert seen["path"] == "/3/discover/movie"
    assert seen["with_genres"] == "18|35" and seen["without_genres"] == "27"
    assert seen["with_runtime.lte"] == "120" and seen["watch_region"] == "TR"
    assert seen["with_watch_providers"] == "8|119" and seen["with_watch_monetization_types"] == "flatrate"
    assert seen["api_key"] == "abc123" and seen["language"] == "tr-TR"
    assert res == [{"id": 7, "baslik": "Film", "yil": 2014, "tur_idleri": [18], "puan": 7.8}]


def test_bearer_token_and_providers_parsing():
    def handler(req: httpx.Request):
        assert req.headers["Authorization"] == "Bearer eyJtoken"
        assert "api_key" not in req.url.params
        return httpx.Response(200, json={"results": {
            "TR": {"flatrate": [{"provider_name": "Netflix"}], "rent": [{"provider_name": "Apple TV"}]},
            "US": {"flatrate": [{"provider_name": "Hulu"}]},
        }})

    p = make(handler, key="eyJtoken").providers(1)
    assert p == {"abonelik": ["Netflix"], "kiralik": ["Apple TV"], "satin_al": []}


def test_provider_name_resolution():
    def handler(req):
        return httpx.Response(200, json={"results": [
            {"provider_name": "Netflix", "provider_id": 8},
            {"provider_name": "Amazon Prime Video", "provider_id": 119},
        ]})

    ids, missing = make(handler).resolve_providers(["netflix", "Prime", "Exxen"])
    assert ids == [8, 119] and missing == ["Exxen"]


def test_invalid_key_gives_clear_error():
    with pytest.raises(TMDBError, match="anahtarı geçersiz"):
        make(lambda req: httpx.Response(401)).search("x")
