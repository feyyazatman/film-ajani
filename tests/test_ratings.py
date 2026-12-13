"""Puanlar ve orijinal adlar: ağa çıkmadan, sahte HTTP yanıtlarıyla."""

import gzip
import json

import httpx

from film_ajani.constraints import Session, check_candidate
from film_ajani.sources import TMDBSource
from film_ajani.sources.base import pick_title
from film_ajani.sources.ratings import Ratings, average, parse_rt_page, parse_rt_search

SEARCH = """
<search-page-media-row release-year="1996" tomatometer-score="60">
  <a href="https://www.rottentomatoes.com/m/the_arrival" data-qa="info-name" slot="title"> The Arrival </a>
</search-page-media-row>
<search-page-media-row release-year="2016" tomatometer-score="94">
  <a href="https://www.rottentomatoes.com/m/arrival_2016" data-qa="thumbnail-link"></a>
  <a href="https://www.rottentomatoes.com/m/arrival_2016" class="unset" data-qa="info-name" slot="title"> Arrival </a>
</search-page-media-row>
"""
PAGE = ('<script id="media-scorecard-json" data-json="mediaScorecard" type="application/json">'
        + json.dumps({"audienceScore": {"scorePercent": "83%"}, "criticsScore": {"scorePercent": "94%"}})
        + "</script>")


def test_rt_sayfa_cozumleme():
    assert parse_rt_search(SEARCH, "Arrival", 2016) == "https://www.rottentomatoes.com/m/arrival_2016"
    assert parse_rt_search(SEARCH, "The Arrival", 1996) == "https://www.rottentomatoes.com/m/the_arrival"
    assert parse_rt_search(SEARCH, "Arrival", 2005) is None  # yıl tutmuyor
    assert parse_rt_search(SEARCH, "Arrival Day", 2016) is None  # kısmi ve kısa eşleşme kabul edilmez
    assert parse_rt_search(SEARCH, "Bambaşka", 2016) is None
    assert parse_rt_page(PAGE) == {"tomatometer": 94, "popcornmeter": 83}
    assert parse_rt_page("<html>yapı değişmiş</html>") == {}


def test_ortalama():
    assert average(7.9, 94, 83) == 85
    assert average(None, 90, None) == 90
    assert average(None, None, None) is None


def test_puanlar_ve_onbellek(tmp_path):
    calls = []
    imdb = gzip.compress(b"tconst\taverageRating\tnumVotes\ntt2543164\t7.9\t800000\n")

    def handler(req: httpx.Request):
        calls.append(req.url.path)
        if req.url.host == "datasets.imdbws.com":
            return httpx.Response(200, content=imdb)
        if req.url.path == "/search":
            return httpx.Response(200, text=SEARCH)
        return httpx.Response(200, text=PAGE)

    r = Ratings(tmp_path / "puanlar.db", transport=httpx.MockTransport(handler))
    assert r.refresh_imdb()
    p = r.for_film(1, "Arrival", 2016, "tt2543164")
    assert p == {"imdb": 7.9, "tomatometer": 94, "popcornmeter": 83, "ortalama": 85}
    n = len(calls)
    assert r.for_film(1, "Arrival", 2016, "tt2543164") == p and len(calls) == n  # RT önbellekten
    assert r.refresh_imdb() and len(calls) == n  # IMDb dosyası taze, yeniden indirilmez


def test_rt_erisilemezse_puan_bos_ve_onbellege_yazilmaz(tmp_path):
    def handler(req):
        raise httpx.ConnectError("ağ yok")

    r = Ratings(tmp_path / "p.db", transport=httpx.MockTransport(handler))
    assert r.for_film(1, "Arrival", 2016, None)["ortalama"] is None
    assert not r.refresh_imdb()


def test_orijinal_ad_secimi():
    assert pick_title("Le Fabuleux Destin d'Amélie Poulain", "Amélie", "Amélie") == "Le Fabuleux Destin d'Amélie Poulain"
    assert pick_title("千と千尋の神隠し", "Ruhların Kaçışı", "Spirited Away") == "Spirited Away"
    assert pick_title("기생충", "Parazit", None) == "Parazit"
    assert pick_title("Kış Uykusu", "Kış Uykusu") == "Kış Uykusu"


def test_tmdb_detay_orijinal_ad_ve_imdb():
    def handler(req):
        assert req.url.params["append_to_response"] == "translations"
        return httpx.Response(200, json={
            "id": 329865, "title": "Geliş", "original_title": "Arrival", "original_language": "en",
            "release_date": "2016-11-10", "genres": [{"id": 878}], "vote_average": 7.6, "runtime": 116,
            "overview": "…", "imdb_id": "tt2543164", "translations": {"translations": []},
        })

    src = TMDBSource("k", transport=httpx.MockTransport(handler))
    d = src.details(329865)
    assert (d["baslik"], d["tr_baslik"], d["imdb_id"], d["ingilizce_baslik"]) == ("Arrival", "Geliş", "tt2543164", "Arrival")


def test_platform_disi_ayari(memory, source):
    s = Session(uyeler=["Ayşe"], platformlar=["Disney Plus"], ayarlandi=True)
    assert not check_candidate(2, s, memory, source)["uygun"]  # Paddington 2 yalnızca Netflix'te
    s.platform_disi_olur = True
    c = check_candidate(2, s, memory, source)
    assert c["uygun"] and c["platform_disi"] and "Netflix" in c["platform_notu"]


def test_platform_disi_kesifte_platform_suzmez(registry):
    registry.platform_disi = True
    registry.execute("oturum_kisitlarini_ayarla", {"uyeler": ["Ayşe"], "platformlar": ["MUBI"]})
    out, err = registry.execute("film_kesfet", {})
    platforms = {p for r in json.loads(out)["sonuclar"] for p in registry.source.providers(r["film_id"])["abonelik"]}
    assert not err and platforms - {"MUBI"}
