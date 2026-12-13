"""Masaüstü uygulamasının Claude'a bağlanmadan test edilebilen parçaları."""

from __future__ import annotations

import asyncio
import json
import subprocess
from types import SimpleNamespace

import pytest

from film_ajani.app import account
from film_ajani.app.hooks import AgentHooks
from tests.conftest import ScriptedVoter


def run(coro):
    return asyncio.run(coro)


# --- Yeni araçlar ve "kimse ikna olmadı" -------------------------------------------
def _setup(registry):
    out, err = registry.execute("oturum_kisitlarini_ayarla", {"uyeler": ["Ayşe", "Mehmet"], "max_sure": 130})
    assert not err, out


def test_turkiyede_nerede_izlenir(registry):
    _setup(registry)
    out, err = registry.execute("turkiyede_nerede_izlenir", {"film_id": 15})
    data = json.loads(out)
    assert not err and data["abonelik"] == ["Netflix"] and data["grubun_platformlarinda"] == ["Netflix"]

    out, _ = registry.execute("turkiyede_nerede_izlenir", {"film_id": 30})  # Anatomy of a Fall: hiçbir yerde yok
    assert "izleme_listesine_ekle" in json.loads(out)["ipucu"]


def test_izlenenleri_getir(registry, memory):
    memory.record_watch("Ayşe", 15, "Arrival", "begendi")
    memory.record_watch("Ayşe", 5, "Get Out", "izledi")
    data = json.loads(registry.execute("izlenenleri_getir", {"uyeler": ["Ayşe", "Mehmet"]})[0])["gecmis"]
    assert data["Ayşe"]["begendi"] == [{"film_id": 15, "baslik": "Arrival"}]
    assert data["Ayşe"]["izledi"] == ["Get Out"]
    assert data["Mehmet"] == {"izledi": [], "begendi": [], "begenmedi": []}


def test_kimse_ikna_olmadi_adaylari_eler(registry):
    _setup(registry)
    registry.voter = ScriptedVoter([{"Ayşe": None, "Mehmet": None}])
    out, err = registry.execute("grup_oylamasi", {"adaylar": [{"film_id": 15, "neden": "a"},
                                                              {"film_id": 13, "neden": "b"}]})
    data = json.loads(out)
    assert not err and data["kimse_ikna_olmadi"] and not data["uzlasma"]
    assert set(registry.rejected) == {15, 13}

    # Elenenler aramalarda çıkmaz, doğrulamada uygunsuz sayılır ve tekrar oylatılamaz
    found = {f["film_id"] for f in json.loads(registry.execute("film_kesfet", {})[0])["sonuclar"]}
    assert not found & {15, 13}
    check = json.loads(registry.execute("adaylari_kontrol_et", {"film_idler": [15]})[0])["kontroller"][0]
    assert not check["uygun"] and "grup bu oturumda reddetti" in check["ihlaller"]
    out, err = registry.execute("grup_oylamasi", {"adaylar": [{"film_id": 15, "neden": "a"},
                                                              {"film_id": 2, "neden": "b"}]})
    assert err and "Oylama başlatılmadı" in out

    registry.reset_session()
    assert registry.rejected == {}


def test_kismi_ret_eleme_yapmaz(registry):
    _setup(registry)
    registry.voter = ScriptedVoter([{"Ayşe": 0, "Mehmet": None}])
    data = json.loads(registry.execute("grup_oylamasi", {"adaylar": [{"film_id": 15, "neden": "a"},
                                                                     {"film_id": 13, "neden": "b"}]})[0])
    assert "kimse_ikna_olmadi" not in data and registry.rejected == {}


# --- Hook'lar ----------------------------------------------------------------------
@pytest.fixture
def hooks(registry, tmp_path):
    events = []

    async def run_db(fn):
        return fn()

    h = AgentHooks(lambda k, d: events.append((k, d)), run_db, lambda: registry, tmp_path / "log.jsonl")
    h.events = events
    return h


def _decision(out):
    return (out.get("hookSpecificOutput") or {}).get("permissionDecision")


def test_bekci_yalnizca_film_araclarina_izin_verir(hooks):
    assert run(hooks.arac_bekcisi({"tool_name": "Bash", "tool_input": {"command": "dir"}}, None, {})) and \
        _decision(run(hooks.arac_bekcisi({"tool_name": "Bash", "tool_input": {}}, None, {}))) == "deny"
    assert _decision(run(hooks.arac_bekcisi({"tool_name": "mcp__gmail__send", "tool_input": {}}, None, {}))) == "deny"
    assert run(hooks.arac_bekcisi({"tool_name": "mcp__film__film_kesfet", "tool_input": {}}, None, {})) == {}
    assert ("tool_call", {"name": "film_kesfet", "input": {}, "agent": None}) in hooks.events


def test_alt_ajan_oylama_yapamaz(hooks):
    out = run(hooks.arac_bekcisi({"tool_name": "mcp__film__grup_oylamasi", "tool_input": {},
                                  "agent_type": "film-arastirmaci"}, None, {}))
    assert _decision(out) == "deny"
    out = run(hooks.arac_bekcisi({"tool_name": "mcp__film__film_kesfet", "tool_input": {},
                                  "agent_type": "film-arastirmaci"}, None, {}))
    assert out == {}


def test_yalnizca_kendi_alt_ajanlarimiz_ve_on_planda(hooks):
    out = run(hooks.arac_bekcisi({"tool_name": "Task", "tool_input": {"subagent_type": "general-purpose"}}, None, {}))
    assert _decision(out) == "deny"
    out = run(hooks.arac_bekcisi({"tool_name": "Agent", "tool_input": {
        "subagent_type": "film-arastirmaci", "prompt": "x", "run_in_background": True}}, None, {}))
    assert out["hookSpecificOutput"]["updatedInput"]["run_in_background"] is False


def test_gunluk_dosyaya_yazar(hooks):
    run(hooks.arac_gunlugu({"tool_name": "mcp__film__film_ara", "tool_input": {"sorgu": "Arrival"},
                            "tool_response": [{"type": "text", "text": '{"sonuclar": []}'}]}, None, {}))
    line = json.loads(hooks.log_file.read_text(encoding="utf-8").strip())
    assert line["arac"] == "film_ara" and line["ajan"] == "ana" and line["hata"] is False


def test_hafiza_baglami(hooks, registry):
    out = run(hooks.hafiza_baglami({"prompt": "merhaba"}, None, {}))
    ctx = out["hookSpecificOutput"]["additionalContext"]
    assert "ayşe" in ctx and "Netflix" in ctx and "Bugün" in ctx


def test_uzlasma_kontrolu(hooks, registry):
    stop = {"stop_hook_active": False, "last_assistant_message": "Kimse anlaşamadı."}
    assert run(hooks.uzlasma_kontrolu(stop, None, {})) == {}  # bu turda oylama yok

    registry.vote_log.append({"uzlasma": False, "kalan_tur": 2})
    assert run(hooks.uzlasma_kontrolu(stop, None, {}))["decision"] == "block"
    assert run(hooks.uzlasma_kontrolu({**stop, "stop_hook_active": True}, None, {})) == {}
    assert run(hooks.uzlasma_kontrolu({**stop, "last_assistant_message": "Ne yapalım?"}, None, {})) == {}

    registry.vote_log.append({"uzlasma": True, "kalan_tur": 1})
    assert run(hooks.uzlasma_kontrolu(stop, None, {})) == {}

    assert run(hooks.uzlasma_kontrolu({"stop_hook_active": False, "background_tasks": [{"id": "1"}]},
                                      None, {}))["decision"] == "block"


# --- Hesap kontrolü ------------------------------------------------------------------
def _fake_run(payload):
    def fake(*args, **kwargs):
        return SimpleNamespace(stdout=json.dumps(payload), returncode=0)
    return fake


def test_hesap_bulundu(monkeypatch):
    monkeypatch.setattr(subprocess, "run", _fake_run({
        "loggedIn": True, "authMethod": "claude.ai", "subscriptionType": "pro", "email": "gizli@example.com"}))
    st = account.check_account(cli="claude")
    assert st.found and st.plan == "Pro" and not st.message
    assert "gizli" not in repr(st)  # e-posta saklanmaz


def test_hesap_yok(monkeypatch):
    monkeypatch.setattr(subprocess, "run", _fake_run({"loggedIn": False}))
    assert not account.check_account(cli="claude").found


def test_api_anahtari_ortamdan_cikarilir(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "x")
    account.use_subscription_only()
    import os
    assert "ANTHROPIC_API_KEY" not in os.environ


def test_kisi_silme(memory):
    memory.upsert_member("Ayşe", ["komedi"], [], ["Netflix"])
    memory.upsert_member("Can", [], [], [])
    memory.record_watch("Ayşe", 7, "Geliş", "izledi")
    memory.add_to_watchlist(9, "Kuru Otlar", ["Ayşe"])
    memory.add_to_watchlist(10, "Anatomi", ["Ayşe", "Can"])

    assert memory.delete_member("AYŞE")
    assert memory.list_members() == ["can"]
    assert memory.history("Ayşe") == []
    assert [(w["film_id"], w["uyeler"]) for w in memory.pending_watchlist()] == [(10, ["can"])]
    assert not memory.delete_member("Ayşe")


def test_film_festivalleri():
    from datetime import date

    from film_ajani.festivals import festivaller

    d = festivaller(bugun=date(2026, 12, 11))
    adlar = [f["ad"] for f in d["festivaller"]]
    assert adlar[0] == "!f İstanbul Bağımsız Filmler Festivali"   # aralıktan sonra ilk: şubat
    assert adlar[-1] in {"Ankara Film Festivali", "Boğaziçi Film Festivali"}  # en uzak: kasım
    portakal = next(f for f in d["festivaller"] if "Altın Portakal" in f["ad"])
    assert portakal["son_dogrulanan_tarih"] == "24–31 Ekim 2026" and "bitti" in portakal["durum"]

    ekim = festivaller(ay=10, bugun=date(2026, 9, 1))["festivaller"]
    assert {f["ad"] for f in ekim} >= {"Filmekimi", "Antalya Altın Portakal Film Festivali", "Adana Altın Koza Film Festivali"}
    assert next(f for f in ekim if f["ad"] == "Filmekimi")["durum"] == "bu yılın tarihi doğrulandı"

    assert all("İzmir" in f["sehirler"] for f in festivaller(sehir="izmir")["festivaller"])
    assert festivaller(sehir="Rize")["festivaller"] == []


def test_festival_araci_kayitli(registry):
    out, err = registry.execute("film_festivalleri", {"ay": 13})
    assert err and "Geçersiz ay" in out
    out, err = registry.execute("film_festivalleri", {"sehir": "Antalya"})
    assert not err and "Altın Portakal" in out


def test_calisma_klasoru_kilitliyken_de_hazirlanir(monkeypatch, tmp_path):
    from film_ajani.app import paths

    monkeypatch.setenv("APPDATA", str(tmp_path))
    dst = paths.prepare_workspace()
    monkeypatch.chdir(dst)  # Windows'ta başka süreç tutuyormuş gibi: klasör silinemez
    assert (paths.prepare_workspace() / "CLAUDE.md").exists()
