"""SQLite tabanlı kalıcı hafıza: üye profilleri, izleme geçmişi, izleme listesi."""

from __future__ import annotations

import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

DURUMLAR = ("izledi", "begendi", "begenmedi")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS uyeler (
    ad               TEXT PRIMARY KEY,
    sevdigi_turler   TEXT NOT NULL DEFAULT '[]',
    sevmedigi_turler TEXT NOT NULL DEFAULT '[]',
    platformlar      TEXT NOT NULL DEFAULT '[]',
    notlar           TEXT NOT NULL DEFAULT '',
    guncelleme       TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS izlenenler (
    uye      TEXT NOT NULL,
    film_id  INTEGER NOT NULL,
    baslik   TEXT NOT NULL,
    durum    TEXT NOT NULL CHECK (durum IN ('izledi', 'begendi', 'begenmedi')),
    tarih    TEXT NOT NULL,
    PRIMARY KEY (uye, film_id)
);
CREATE TABLE IF NOT EXISTS izleme_listesi (
    film_id    INTEGER PRIMARY KEY,
    baslik     TEXT NOT NULL,
    uyeler     TEXT NOT NULL DEFAULT '[]',
    eklenme    TEXT NOT NULL,
    bildirildi INTEGER NOT NULL DEFAULT 0,
    platformlar TEXT NOT NULL DEFAULT '[]'
);
"""


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _key(name: str) -> str:
    return name.strip().casefold()


class Memory:
    def __init__(self, path: str | Path = "film_ajani.db") -> None:
        self.conn = sqlite3.connect(str(path))
        self.conn.row_factory = sqlite3.Row
        self.conn.executescript(_SCHEMA)
        self.conn.commit()

    def close(self) -> None:
        self.conn.close()

    # --- Üyeler -----------------------------------------------------------
    def upsert_member(
        self,
        ad: str,
        sevdigi_turler: list[str] | None = None,
        sevmedigi_turler: list[str] | None = None,
        platformlar: list[str] | None = None,
        notlar: str | None = None,
    ) -> dict:
        """Verilen alanları günceller; verilmeyenler korunur."""
        current = self.get_member(ad) or {
            "ad": ad.strip(), "sevdigi_turler": [], "sevmedigi_turler": [], "platformlar": [], "notlar": "",
        }
        if sevdigi_turler is not None:
            current["sevdigi_turler"] = sevdigi_turler
        if sevmedigi_turler is not None:
            current["sevmedigi_turler"] = sevmedigi_turler
        if platformlar is not None:
            current["platformlar"] = platformlar
        if notlar is not None:
            current["notlar"] = notlar
        self.conn.execute(
            """INSERT INTO uyeler (ad, sevdigi_turler, sevmedigi_turler, platformlar, notlar, guncelleme)
               VALUES (?, ?, ?, ?, ?, ?)
               ON CONFLICT(ad) DO UPDATE SET
                 sevdigi_turler = excluded.sevdigi_turler,
                 sevmedigi_turler = excluded.sevmedigi_turler,
                 platformlar = excluded.platformlar,
                 notlar = excluded.notlar,
                 guncelleme = excluded.guncelleme""",
            (
                _key(ad),
                json.dumps(current["sevdigi_turler"], ensure_ascii=False),
                json.dumps(current["sevmedigi_turler"], ensure_ascii=False),
                json.dumps(current["platformlar"], ensure_ascii=False),
                current["notlar"],
                _now(),
            ),
        )
        self.conn.commit()
        return self.get_member(ad)  # type: ignore[return-value]

    def get_member(self, ad: str) -> dict | None:
        row = self.conn.execute("SELECT * FROM uyeler WHERE ad = ?", (_key(ad),)).fetchone()
        if row is None:
            return None
        return {
            "ad": row["ad"],
            "sevdigi_turler": json.loads(row["sevdigi_turler"]),
            "sevmedigi_turler": json.loads(row["sevmedigi_turler"]),
            "platformlar": json.loads(row["platformlar"]),
            "notlar": row["notlar"],
        }

    def list_members(self) -> list[str]:
        return [r["ad"] for r in self.conn.execute("SELECT ad FROM uyeler ORDER BY ad")]

    def delete_member(self, ad: str) -> bool:
        """Üyeyi, izleme geçmişini ve bekleyen izleme listesindeki adını siler."""
        key = _key(ad)
        cur = self.conn.execute("DELETE FROM uyeler WHERE ad = ?", (key,))
        self.conn.execute("DELETE FROM izlenenler WHERE uye = ?", (key,))
        for r in self.conn.execute("SELECT film_id, uyeler FROM izleme_listesi WHERE bildirildi = 0").fetchall():
            kalan = [u for u in json.loads(r["uyeler"]) if u != key]
            if not kalan:
                self.conn.execute("DELETE FROM izleme_listesi WHERE film_id = ?", (r["film_id"],))
            else:
                self.conn.execute(
                    "UPDATE izleme_listesi SET uyeler = ? WHERE film_id = ?",
                    (json.dumps(kalan, ensure_ascii=False), r["film_id"]),
                )
        self.conn.commit()
        return cur.rowcount > 0

    # --- İzleme geçmişi ---------------------------------------------------
    def record_watch(self, uye: str, film_id: int, baslik: str, durum: str) -> None:
        if durum not in DURUMLAR:
            raise ValueError(f"durum şunlardan biri olmalı: {', '.join(DURUMLAR)}")
        if self.get_member(uye) is None:
            self.upsert_member(uye)
        self.conn.execute(
            """INSERT INTO izlenenler (uye, film_id, baslik, durum, tarih) VALUES (?, ?, ?, ?, ?)
               ON CONFLICT(uye, film_id) DO UPDATE SET durum = excluded.durum, tarih = excluded.tarih""",
            (_key(uye), film_id, baslik, durum, _now()),
        )
        self.conn.commit()

    def history(self, uye: str) -> list[dict]:
        rows = self.conn.execute(
            "SELECT film_id, baslik, durum, tarih FROM izlenenler WHERE uye = ? ORDER BY tarih DESC",
            (_key(uye),),
        )
        return [dict(r) for r in rows]

    def watched_ids(self, uyeler: list[str]) -> dict[int, list[str]]:
        """film_id -> o filmi izlemiş üyeler."""
        if not uyeler:
            return {}
        keys = [_key(u) for u in uyeler]
        marks = ",".join("?" * len(keys))
        rows = self.conn.execute(
            f"SELECT film_id, uye FROM izlenenler WHERE uye IN ({marks})", keys
        )
        out: dict[int, list[str]] = {}
        for r in rows:
            out.setdefault(r["film_id"], []).append(r["uye"])
        return out

    # --- İzleme listesi (uzun süreli görev) --------------------------------
    def add_to_watchlist(self, film_id: int, baslik: str, uyeler: list[str]) -> None:
        existing = self.conn.execute(
            "SELECT uyeler FROM izleme_listesi WHERE film_id = ?", (film_id,)
        ).fetchone()
        merged = sorted(set(json.loads(existing["uyeler"]) if existing else []) | {_key(u) for u in uyeler})
        self.conn.execute(
            """INSERT INTO izleme_listesi (film_id, baslik, uyeler, eklenme, bildirildi) VALUES (?, ?, ?, ?, 0)
               ON CONFLICT(film_id) DO UPDATE SET uyeler = excluded.uyeler, bildirildi = 0""",
            (film_id, baslik, json.dumps(merged, ensure_ascii=False), _now()),
        )
        self.conn.commit()

    def pending_watchlist(self) -> list[dict]:
        rows = self.conn.execute(
            "SELECT film_id, baslik, uyeler, eklenme FROM izleme_listesi WHERE bildirildi = 0 ORDER BY eklenme"
        )
        return [{**dict(r), "uyeler": json.loads(r["uyeler"])} for r in rows]

    def mark_notified(self, film_id: int, platformlar: list[str]) -> None:
        self.conn.execute(
            "UPDATE izleme_listesi SET bildirildi = 1, platformlar = ? WHERE film_id = ?",
            (json.dumps(platformlar, ensure_ascii=False), film_id),
        )
        self.conn.commit()
