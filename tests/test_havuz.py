"""Arama havuzu: her istek tüm katalogda aranır, eski öneri ve kurallar havuzu daraltmaz."""

from __future__ import annotations

import asyncio
import json

import httpx

from film_ajani.app.hooks import AgentHooks
from film_ajani.sources.tmdb import TMDBSource
from tests.conftest import ScriptedVoter


def call(registry, name, **args):
    out, err = registry.execute(name, args)
    data = json.loads(out)
    assert not err, data
    return data


def ids(registry, **filters):
    return [f["film_id"] for f in call(registry, "film_kesfet", **filters)["sonuclar"]]


def new_message(registry, tmp_path):
    async def run_db(fn):
        return fn()

    hooks = AgentHooks(lambda k, d: None, run_db, lambda: registry, tmp_path / "log.jsonl")
    return asyncio.run(hooks.hafiza_baglami({}, None, {}))["hookSpecificOutput"]["additionalContext"]


def vote(registry, film_ids, choice):
    registry.voter = ScriptedVoter([{"Ayşe": choice, "Mehmet": choice}])
    return call(registry, "grup_oylamasi", adaylar=[{"film_id": i, "neden": "x"} for i in film_ids])


def test_onceki_istegin_yil_kurali_sonrakine_sizmaz(registry, tmp_path):
    call(registry, "oturum_kisitlarini_ayarla", uyeler=["Ayşe", "Mehmet"], yil_min=2015)
    first = ids(registry)
    assert vote(registry, first[:2], 0)["uzlasma"]
    context = new_message(registry, tmp_path)
    assert "silindi" in context and "yil_min" not in context
    assert any(f["yil"] < 2015 for f in call(registry, "film_kesfet")["sonuclar"])


def test_karar_cikmadan_yeni_mesaj_kurallari_korur(registry, tmp_path):
    call(registry, "oturum_kisitlarini_ayarla", uyeler=["Ayşe", "Mehmet"], yil_min=2015)
    new_message(registry, tmp_path)
    assert registry.session.yil_min == 2015


def test_sunulan_filmler_tekrar_cikmaz_ama_havuz_daralmaz(registry):
    before = ids(registry)
    call(registry, "oturum_kisitlarini_ayarla", uyeler=["Ayşe", "Mehmet"], tekrar_izleme_olur=True,
         platformlar=["Netflix", "Amazon Prime Video", "Disney Plus", "HBO Max", "MUBI"])
    shown = ids(registry)[:3]
    vote(registry, shown, None)
    after = ids(registry)
    assert not set(after) & set(shown)
    assert len(after) == len(before) == 10  # boşalan yerler katalogun devamından doldu

    registry.reset_session()
    assert ids(registry) == before


def test_hepsi_sunulduysa_bos_donmez(registry):
    everything = []
    for page in (1, 2, 3):
        everything += ids(registry, sayfa=page)
    registry.offered = set(everything)
    assert ids(registry)


def test_ornek_katalog_uyarisi(registry):
    assert "TMDB" in call(registry, "film_kesfet")["katalog_notu"]


def test_tmdb_kesif_sayfasi_kesilmez():
    def handler(request):
        return httpx.Response(200, json={"results": [{"id": i, "title": f"F{i}"} for i in range(20)]})

    source = TMDBSource("x", transport=httpx.MockTransport(handler))
    assert len(source.discover()) == 20
