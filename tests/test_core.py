import json

import pytest

from film_ajani.constraints import Session, check_candidate
from film_ajani.genres import genre_id, genre_ids
from film_ajani.voting import SimulatedVoter, tally
from film_ajani.watcher import check_watchlist


# --- Türler ---------------------------------------------------------------------
@pytest.mark.parametrize("name,gid", [
    ("korku", 27), ("Korku", 27), ("bilim kurgu", 878), ("Bilim-Kurgu", 878),
    ("sci-fi", 878), ("suç", 80), ("suc", 80), ("Gerilim", 53), ("romance", 10749),
])
def test_genre_names(name, gid):
    assert genre_id(name) == gid


def test_unknown_genre_lists_valid_ones():
    with pytest.raises(ValueError, match="Geçerli türler"):
        genre_ids(["uzay western operası"])


# --- Hafıza ---------------------------------------------------------------------
def test_upsert_keeps_unspecified_fields(memory):
    memory.upsert_member("Ayşe", ["komedi"], ["korku"], ["Netflix"])
    memory.upsert_member("ayşe", platformlar=["Netflix", "MUBI"])  # büyük/küçük harf duyarsız
    p = memory.get_member("AYŞE")
    assert p["sevdigi_turler"] == ["komedi"]
    assert p["platformlar"] == ["Netflix", "MUBI"]


def test_watch_history_and_watchlist(memory):
    memory.record_watch("Mehmet", 1, "Inception", "begendi")
    assert memory.watched_ids(["Mehmet", "Ayşe"]) == {1: ["mehmet"]}
    with pytest.raises(ValueError):
        memory.record_watch("Mehmet", 2, "X", "bayıldı")
    memory.add_to_watchlist(30, "Anatomy of a Fall", ["Ayşe"])
    memory.add_to_watchlist(30, "Anatomy of a Fall", ["Zeynep"])
    pending = memory.pending_watchlist()
    assert len(pending) == 1 and pending[0]["uyeler"] == ["ayşe", "zeynep"]


# --- Kısıt doğrulama --------------------------------------------------------------
def test_check_candidate_reports_every_violation(memory, source):
    memory.upsert_member("Ayşe", [], ["korku"], ["Netflix"])
    memory.record_watch("Ayşe", 6, "Hereditary", "izledi")
    s = Session(uyeler=["Ayşe"], max_sure=120, platformlar=["Netflix"], ayarlandi=True)
    c = check_candidate(6, s, memory, source)  # Hereditary: 127 dk, korku, MUBI, izlendi
    assert not c["uygun"]
    joined = " | ".join(c["ihlaller"])
    assert "süre 127" in joined and "korku" in joined and "platform" in joined and "izleyen" in joined


def test_check_candidate_ok(memory, source):
    s = Session(uyeler=["Ayşe"], max_sure=120, platformlar=["netflix"], ayarlandi=True)
    c = check_candidate(2, s, memory, source)  # Paddington 2
    assert c["uygun"] and c["izlenebilecegi_yer"] == ["Netflix"]


# --- Oylama ---------------------------------------------------------------------
def test_tally_majority_and_tie():
    adaylar = [{"film_id": 1, "baslik": "A"}, {"film_id": 2, "baslik": "B"}]
    r = tally({"a": {"secim": 1}, "b": {"secim": 1}, "c": {"secim": 2}}, adaylar)
    assert r["uzlasma"] and r["kazanan"]["film_id"] == 1
    r = tally({"a": {"secim": 1}, "b": {"secim": 2}}, adaylar)
    assert not r["uzlasma"]
    r = tally({"a": {"secim": 1}, "b": {"secim": None}}, adaylar)
    assert not r["uzlasma"] and r["hicbiri_diyen"] == ["b"]


def test_simulated_voter_rejects_disliked_genres(source):
    v = SimulatedVoter({"Ayşe": {"sever": ["gizem"], "sevmez": ["korku"]}}, source)
    oylar = v(["Ayşe"], [{"film_id": 5, "baslik": "Get Out"}, {"film_id": 3, "baslik": "Knives Out"}])
    assert oylar["Ayşe"]["secim"] == 3  # Get Out korku içerdiği için elenir


# --- Araçlar --------------------------------------------------------------------
def run(registry, name, **args):
    out, err = registry.execute(name, args)
    return json.loads(out), err


def test_unknown_tool_and_bad_args(registry):
    assert run(registry, "yok_boyle_arac")[1]
    out, err = run(registry, "film_detay", filmid=1)
    assert err and "Geçersiz parametre" in out["hata"]


def test_session_merges_profile_platforms_and_dislikes(registry):
    out, err = run(registry, "oturum_kisitlarini_ayarla", uyeler=["Ayşe", "Mehmet"], max_sure=120)
    assert not err
    assert out["oturum"]["platformlar"] == ["Netflix", "HBO Max"]
    assert "korku" in out["yasak_turler"]


def test_discover_uses_session_defaults(registry):
    run(registry, "oturum_kisitlarini_ayarla", uyeler=["Ayşe", "Mehmet"], max_sure=120)
    out, _ = run(registry, "film_kesfet")
    ids = {r["film_id"] for r in out["sonuclar"]}
    assert 5 not in ids        # Get Out: korku (Ayşe sevmez)
    assert 1 not in ids        # Inception: 148 dk
    assert 3 not in ids        # Knives Out: yalnızca Prime
    assert 2 in ids            # Paddington 2


def test_vote_requires_session_and_valid_candidates(registry):
    out, err = run(registry, "grup_oylamasi", adaylar=[{"film_id": 2, "neden": "x"}, {"film_id": 13, "neden": "y"}])
    assert err and "oturum" in out["hata"]
    run(registry, "oturum_kisitlarini_ayarla", uyeler=["Ayşe", "Mehmet"], max_sure=120)
    out, err = run(registry, "grup_oylamasi", adaylar=[{"film_id": 2, "neden": "x"}, {"film_id": 1, "neden": "y"}])
    assert err and "Inception" in out["hata"] and registry.voting_rounds == 0
    out, err = run(registry, "grup_oylamasi", adaylar=[{"film_id": 2, "neden": "x"}, {"film_id": 13, "neden": "y"}])
    assert not err and out["uzlasma"] and out["kazanan"]["baslik"] == "Paddington 2"


def test_vote_round_limit(registry):
    run(registry, "oturum_kisitlarini_ayarla", uyeler=["Ayşe", "Mehmet"])
    aday = [{"film_id": 2, "neden": "x"}, {"film_id": 13, "neden": "y"}]
    for _ in range(3):
        assert not run(registry, "grup_oylamasi", adaylar=aday)[1]
    out, err = run(registry, "grup_oylamasi", adaylar=aday)
    assert err and "oylama turu doldu" in out["hata"]


def test_watchlist_only_for_unavailable_films(registry):
    out, _ = run(registry, "izleme_listesine_ekle", film_id=2, uyeler=["Ayşe"])
    assert out.get("eklenmedi")
    out, _ = run(registry, "izleme_listesine_ekle", film_id=30, uyeler=["Ayşe"])
    assert out.get("eklendi")


def test_watcher_notifies_when_film_arrives(memory, source):
    memory.add_to_watchlist(30, "Anatomy of a Fall", ["Ayşe"])
    events = []
    assert check_watchlist(memory, source, events.append) == []
    source.set_providers(30, ["MUBI"])
    arrived = check_watchlist(memory, source, events.append)
    assert len(arrived) == 1 and events[0]["platformlar"] == ["MUBI"]
    assert check_watchlist(memory, source, events.append) == []  # ikinci kez bildirmez
