"""Uygulamanın dosya yolları: paketlenmiş kaynaklar, kullanıcı verisi, ayarlar."""

from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path

APP_NAME = "FilmAjani"


def resource_dir() -> Path:
    """Paketlenmiş exe'de PyInstaller klasörü, geliştirmede depo kökü."""
    if getattr(sys, "frozen", False):
        return Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    return Path(__file__).resolve().parents[2]


def data_dir() -> Path:
    base = Path(os.environ.get("APPDATA") or Path.home() / ".config")
    d = base / APP_NAME
    d.mkdir(parents=True, exist_ok=True)
    return d


def db_path() -> Path:
    return data_dir() / "film_ajani.db"


def log_path() -> Path:
    d = data_dir() / "kayitlar"
    d.mkdir(exist_ok=True)
    return d / "arac_gunlugu.jsonl"


def prepare_workspace() -> Path:
    """Ajanın çalışma klasörünü (CLAUDE.md, skill'ler, alt ajanlar) kullanıcı verisine kopyalar.

    Ajan her zaman bu kopyada çalışır: üst klasörlerde başka bir CLAUDE.md olmaz ve
    paketlenmiş sürümdeki dosyalar her açılışta tazelenir.
    """
    src = resource_dir() / "ajan"
    dst = data_dir() / "ajan"
    # Açık başka bir kopya (ya da artık kalmış bir Claude Code süreci) klasörü tutuyorsa Windows silmeye
    # izin vermez: silinebileni sil, kalanın üzerine yaz; uygulama bu yüzden açılamaz hale gelmesin.
    shutil.rmtree(dst, ignore_errors=True)
    shutil.copytree(src, dst, dirs_exist_ok=True)
    return dst


# --- Ayarlar ---------------------------------------------------------------
DEFAULT_SETTINGS = {"tmdb_api_key": "", "model": "sonnet", "bolge": "TR"}


def load_settings() -> dict:
    p = data_dir() / "ayarlar.json"
    if p.exists():
        try:
            return {**DEFAULT_SETTINGS, **json.loads(p.read_text(encoding="utf-8"))}
        except (OSError, json.JSONDecodeError):
            pass
    return dict(DEFAULT_SETTINGS)


def save_settings(settings: dict) -> None:
    p = data_dir() / "ayarlar.json"
    p.write_text(json.dumps(settings, ensure_ascii=False, indent=2), encoding="utf-8")
