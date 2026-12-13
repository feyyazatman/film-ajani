"""Sahne arkası aşamaları: düşük düzey olaylar dört aşamaya iner, tekrar üretilmez."""

from __future__ import annotations

import json

from film_ajani.app.stages import STAGES, StageTracker


def result(name, output=None, is_error=False):
    return "tool_result", {"name": name, "output": json.dumps(output or {}), "is_error": is_error}


def test_tekrarlanan_adimlar_tek_asama():
    t = StageTracker()
    assert t.advance(*result("grup_profili_getir")) == ["profil"]
    assert t.advance(*result("oturum_kisitlarini_ayarla")) == []
    for name in ("film_kesfet", "benzer_filmler", "film_detay"):
        assert t.advance(*result(name)) == []
    assert t.advance(*result("adaylari_kontrol_et", {"uygun_adet": 3})) == ["aday"]
    assert t.advance("vote_request", {}) == ["oylama"]
    assert t.advance("vote_request", {}) == []  # ikinci tur yeni satır açmaz
    win = {"uzlasma": True, "kazanan": {"film_id": 15}}
    assert t.advance(*result("grup_oylamasi", win)) == ["karar"]


def test_sonraki_asama_oncekileri_tamamlar_ve_reset():
    t = StageTracker()
    assert t.advance("vote_request", {}) == list(STAGES[:3])
    t.reset()
    assert t.advance(*result("izlenenleri_getir")) == ["profil"]


def test_hata_ve_uzlasmasiz_sonuc_asama_uretmez():
    t = StageTracker()
    assert t.advance(*result("oturum_kisitlarini_ayarla", is_error=True)) == []
    assert t.advance(*result("adaylari_kontrol_et", {"uygun_adet": 0})) == []
    assert t.advance(*result("grup_oylamasi", {"uzlasma": False, "kazanan": None})) == []
    assert t.advance("tool_call", {"name": "grup_profili_getir"}) == []


def test_kopru_yalnizca_asama_ve_kart_olaylarini_gonderir(tmp_path, monkeypatch):
    from film_ajani.app import gui, paths

    monkeypatch.setattr(paths, "data_dir", lambda: tmp_path)
    monkeypatch.setattr(paths, "load_settings", lambda: {})
    app = gui.FilmAjaniApp()  # pencere yok: olaylar kuyrukta incelenir
    sent = []
    monkeypatch.setattr(app._out, "put", sent.append)

    app.post(*result("grup_profili_getir"))
    app.post(*result("film_kesfet", is_error=True))
    app.post("blocked", {"name": "Bash"})
    assert sent == [("stage", {"asama": "profil"})]
    app.post(*result("alternatifleri_goster", {"alternatifler": []}))
    assert sent[-1][0] == "tool_result"
