"""Oylama/uzlaşma akışı: kesin kurallar, ayrı alternatifler, tur sayacı ve tek son mesaj."""

from __future__ import annotations

import asyncio
import json
from types import SimpleNamespace

from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock

from film_ajani.app.hooks import AgentHooks
from film_ajani.app.runtime import AgentRuntime
from film_ajani.tools import MAX_VOTING_ROUNDS
from tests.conftest import ScriptedVoter

ADAYLAR = [{"film_id": 15, "neden": "a"}, {"film_id": 13, "neden": "b"}]


def call(registry, name, **args):
    out, err = registry.execute(name, args)
    return json.loads(out), err


def setup(registry, **rules):
    data, err = call(registry, "oturum_kisitlarini_ayarla", uyeler=["Ayşe", "Mehmet"], **rules)
    assert not err, data


def test_yil_ve_zorunlu_tur_kesin_kuraldir(registry):
    setup(registry, yil_min=2015, zorunlu_turler=["komedi"])
    # arama parametresi oturum kuralını gevşetemez
    found, _ = call(registry, "film_kesfet", yil_min=1900, dahil_turler=["dram"])
    assert found["sonuclar"]
    assert all(f["yil"] >= 2015 and "komedi" in f["turler"] for f in found["sonuclar"])
    check, _ = call(registry, "adaylari_kontrol_et", film_idler=[1])  # Inception: 2010, komedi değil
    ihlal = " ".join(check["kontroller"][0]["ihlaller"])
    assert "yıl 2010" in ihlal and "istenen türlerden değil" in ihlal


def test_alternatifler_yalnizca_kurala_takilanlari_gosterir(registry):
    setup(registry, yil_min=2015)
    uygun = call(registry, "film_kesfet")[0]["sonuclar"][0]["film_id"]
    data, err = call(registry, "alternatifleri_goster", film_idler=[1, uygun])
    assert not err
    assert [a["film_id"] for a in data["alternatifler"]] == [1]
    assert data["alternatifler"][0]["ihlaller"] and len(data["atlanan"]) == 1


def test_kural_degisimi_tur_sayacini_sifirlamaz(registry):
    setup(registry)
    registry.voter = ScriptedVoter([{"Ayşe": None, "Mehmet": 1}])
    data, err = call(registry, "grup_oylamasi", adaylar=ADAYLAR)
    assert not err, data
    assert data["kalan_tur"] == MAX_VOTING_ROUNDS - 1
    setup(registry, max_sure=150)
    assert registry.voting_rounds == 1


def test_hicbiri_notu_istek_olarak_doner(registry):
    setup(registry)
    registry.voter = lambda u, a: {"Ayşe": {"secim": None, "yorum": "Daha yeni"}, "Mehmet": {"secim": 15, "yorum": ""}}
    data, _ = call(registry, "grup_oylamasi", adaylar=ADAYLAR)
    assert data["istekler"] == {"Ayşe": "Daha yeni"}


def test_karardan_sonraki_yeni_mesaj_turlari_yeniler(registry, tmp_path):
    setup(registry)
    registry.voter = ScriptedVoter([{"Ayşe": 0, "Mehmet": 0}])
    assert call(registry, "grup_oylamasi", adaylar=ADAYLAR)[0]["uzlasma"] and registry.voting_rounds == 1

    async def run_db(fn):
        return fn()

    hooks = AgentHooks(lambda k, d: None, run_db, lambda: registry, tmp_path / "log.jsonl")
    asyncio.run(hooks.hafiza_baglami({}, None, {}))
    assert registry.voting_rounds == 0 and not registry.session.ayarlandi


def test_yalnizca_son_mesaj_gosterilir():
    events = []
    say = lambda text: AssistantMessage(content=[TextBlock(text=text)], model="m")  # noqa: E731

    class FakeClient:
        async def query(self, text):
            pass

        async def receive_response(self):
            yield say("Kimse anlaşamadı.")
            yield say("Karar: tek mesaj.")
            yield ResultMessage(subtype="success", duration_ms=1, duration_api_ms=1, is_error=False,
                                num_turns=2, session_id="s", result="Karar: tek mesaj.")

    fake = SimpleNamespace(_client=FakeClient(), emit=lambda k, d: events.append((k, d)), busy=False)
    asyncio.run(AgentRuntime._send(fake, "x"))
    assert [d["text"] for k, d in events if k == "assistant"] == ["Karar: tek mesaj."]
