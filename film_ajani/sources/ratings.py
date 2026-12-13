"""Film puanları: IMDb, Rotten Tomatoes Tomatometer (eleştirmen) ve Popcornmeter (izleyici).

- **IMDb:** IMDb'nin kişisel ve ticari olmayan kullanım için yayımladığı `title.ratings.tsv.gz` dosyası
  (https://developer.imdb.com/non-commercial-datasets/). Haftada bir indirilir, yerel SQLite'a yazılır.
- **Rotten Tomatoes:** Herkese açık bir API yok; film sayfası okunur. Kullanıcı bunu, RT kullanım koşullarının
  otomatik okumayı yasakladığını ve sayfa yapısı değişince bozulabileceğini bilerek seçti. Bu yüzden istekler
  az tutulur: her film için en fazla iki sayfa, sonuç 7 gün (bulunamadıysa 1 gün) önbellekte kalır.
  Okuma başarısız olursa puan boş döner; uygulama çalışmaya devam eder.

Ortalama 100 üzerinden hesaplanır (IMDb × 10) ve yalnızca bulunan puanlarla yapılır.
"""

from __future__ import annotations

import gzip
import io
import json
import re
import sqlite3
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from html import unescape
from pathlib import Path
from typing import Callable

import httpx

from .tmdb import _ssl_verify

IMDB_URL = "https://datasets.imdbws.com/title.ratings.tsv.gz"
RT_BASE = "https://www.rottentomatoes.com"
IMDB_MAX_AGE = 7 * 86400
RT_TTL, RT_MISS_TTL = 7 * 86400, 86400
_UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130.0 Safari/537.36"

_SCHEMA = """
CREATE TABLE IF NOT EXISTS imdb (tconst TEXT PRIMARY KEY, puan REAL, oy INTEGER) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS rt (film_id INTEGER PRIMARY KEY, veri TEXT, zaman REAL);
"""


def _norm(s: str) -> str:
    s = re.sub(r"^(the|a|an)\s+", "", unescape(s).strip().lower())
    return re.sub(r"[^a-z0-9]", "", s.replace("&", "and"))


def _pct(s: str | int | None) -> int | None:
    if s is None:
        return None
    m = re.search(r"\d+", str(s))
    return int(m.group()) if m else None


def average(imdb: float | None, tomatometer: int | None, popcornmeter: int | None) -> int | None:
    vals = [v for v in (imdb * 10 if imdb is not None else None, tomatometer, popcornmeter) if v is not None]
    return round(sum(vals) / len(vals)) if vals else None


# --- Rotten Tomatoes sayfa çözümleme (testlerde doğrudan sınanır) ---------------
def parse_rt_search(html: str, title: str, year: int | None) -> str | None:
    """Arama sayfasından filmin adresini seçer: yıl ±1 içinde, adı en iyi eşleşen."""
    want = _norm(title)
    best: tuple[int, str] | None = None
    for row in re.findall(r"<search-page-media-row(.*?)</search-page-media-row>", html, re.S):
        url = re.search(r'href="(https://www\.rottentomatoes\.com/m/[^"]+)"', row)
        name = re.search(r'data-qa="info-name"[^>]*>\s*(.*?)\s*</a>', row, re.S)
        ry = re.search(r'release-year="(\d{4})"', row)
        if not url or not name:
            continue
        ry_i = int(ry.group(1)) if ry else None
        if year and ry_i and abs(ry_i - year) > 1:
            continue
        got = _norm(name.group(1))
        same_year = bool(year and ry_i == year)
        if got == want:
            score = 3 + same_year
        elif same_year and want and got and (want in got or got in want) and min(len(want), len(got)) >= 0.8 * max(len(want), len(got)):
            score = 2  # ör. "Amelie" / "Amelie Poulain" değil, "Spider-Man: Homecoming" / "Spider-Man Homecoming"
        else:
            continue
        if best is None or score > best[0]:
            best = (score, url.group(1))
    return best[1] if best else None


def parse_rt_page(html: str) -> dict:
    m = re.search(r'<script[^>]*id="media-scorecard-json"[^>]*>(.*?)</script>', html, re.S)
    if not m:
        return {}
    try:
        d = json.loads(m.group(1))
    except json.JSONDecodeError:
        return {}
    return {
        "tomatometer": _pct((d.get("criticsScore") or {}).get("scorePercent")),
        "popcornmeter": _pct((d.get("audienceScore") or {}).get("scorePercent")),
    }


class Ratings:
    def __init__(self, db_file: Path, transport: httpx.BaseTransport | None = None,
                 log: Callable[[str], None] | None = None) -> None:
        self.db_file = Path(db_file)
        self._http = httpx.Client(timeout=15, follow_redirects=True, transport=transport, verify=_ssl_verify(),
                                  headers={"User-Agent": _UA, "Accept-Language": "en-US,en;q=0.9"})
        self._log = log or (lambda _m: None)
        self._imdb_lock = threading.Lock()
        with self._db() as c:
            c.executescript(_SCHEMA)

    @contextmanager
    def _db(self):
        """Her işlem kendi bağlantısını açar (araçlar, arka plan indirme ve paralel RT sorguları ayrı iş parçacıklarında)."""
        c = sqlite3.connect(str(self.db_file), timeout=30)
        c.row_factory = sqlite3.Row
        try:
            with c:
                yield c
        finally:
            c.close()

    # --- IMDb -----------------------------------------------------------------
    def imdb_ready(self) -> bool:
        with self._db() as c:
            row = c.execute("SELECT v FROM meta WHERE k = 'imdb_zaman'").fetchone()
        return bool(row)

    def refresh_imdb(self, force: bool = False) -> bool:
        """IMDb puan dosyası eskiyse indirir (arka planda çağrılır). Başarılıysa True."""
        with self._imdb_lock:
            with self._db() as c:
                row = c.execute("SELECT v FROM meta WHERE k = 'imdb_zaman'").fetchone()
            if row and not force and time.time() - float(row["v"]) < IMDB_MAX_AGE:
                return True
            try:
                resp = self._http.get(IMDB_URL, timeout=120)
                resp.raise_for_status()

                def rows():
                    with gzip.open(io.BytesIO(resp.content), "rt", encoding="utf-8") as f:
                        next(f, None)  # başlık satırı
                        for line in f:
                            t, r, v = line.rstrip("\n").split("\t")
                            yield t, float(r), int(v)

                with self._db() as c:  # tek işlem: yarıda kalırsa eski veri korunur
                    c.execute("DELETE FROM imdb")
                    c.executemany("INSERT INTO imdb VALUES (?, ?, ?)", rows())
                    c.execute("INSERT OR REPLACE INTO meta VALUES ('imdb_zaman', ?)", (str(time.time()),))
            except Exception as exc:  # ağ, dosya biçimi
                self._log(f"IMDb puanları indirilemedi: {exc}")
                return False
            return True

    def imdb(self, imdb_id: str | None) -> float | None:
        if not imdb_id:
            return None
        with self._db() as c:
            row = c.execute("SELECT puan FROM imdb WHERE tconst = ?", (imdb_id,)).fetchone()
        return row["puan"] if row else None

    # --- Rotten Tomatoes -------------------------------------------------------
    def rotten_tomatoes(self, film_id: int, title: str | None, year: int | None) -> dict:
        with self._db() as c:
            row = c.execute("SELECT veri, zaman FROM rt WHERE film_id = ?", (film_id,)).fetchone()
        if row:
            data = json.loads(row["veri"])
            ttl = RT_TTL if data.get("tomatometer") is not None or data.get("popcornmeter") is not None else RT_MISS_TTL
            if time.time() - row["zaman"] < ttl:
                return data
        data = self._fetch_rt(title, year) if title else {}
        if data is None:  # ağ hatası: önbelleğe yazma, sonra tekrar denenir
            return {}
        with self._db() as c:
            c.execute("INSERT OR REPLACE INTO rt VALUES (?, ?, ?)", (film_id, json.dumps(data), time.time()))
        return data

    def _fetch_rt(self, title: str, year: int | None) -> dict | None:
        try:
            r = self._http.get(f"{RT_BASE}/search", params={"search": title})
            if r.status_code != 200:
                self._log(f"Rotten Tomatoes araması {r.status_code}: {title}")
                return None
            url = parse_rt_search(r.text, title, year)
            if not url:
                return {}
            p = self._http.get(url)
            if p.status_code != 200:
                self._log(f"Rotten Tomatoes sayfası {p.status_code}: {url}")
                return None
            data = parse_rt_page(p.text)
            if not data:
                self._log(f"Rotten Tomatoes sayfasında puan bulunamadı (sayfa yapısı değişmiş olabilir): {url}")
            return {**data, "rt_adres": url} if data else {}
        except httpx.HTTPError as exc:
            self._log(f"Rotten Tomatoes'a ulaşılamadı: {exc}")
            return None

    # --- Hepsi -----------------------------------------------------------------
    def for_film(self, film_id: int, title: str | None, year: int | None, imdb_id: str | None) -> dict:
        rt = self.rotten_tomatoes(film_id, title, year)
        out = {
            "imdb": self.imdb(imdb_id),
            "tomatometer": rt.get("tomatometer"),
            "popcornmeter": rt.get("popcornmeter"),
        }
        out["ortalama"] = average(out["imdb"], out["tomatometer"], out["popcornmeter"])
        if out["imdb"] is None and imdb_id and not self.imdb_ready():
            out["not"] = "IMDb puanları henüz indiriliyor"
        return out

    def for_films(self, films: list[dict]) -> dict[int, dict]:
        """films: [{film_id, title, year, imdb_id}] → film_id: puanlar. Birkaç film paralel sorulur."""
        with ThreadPoolExecutor(max_workers=3) as ex:
            results = ex.map(lambda f: self.for_film(f["film_id"], f.get("title"), f.get("year"), f.get("imdb_id")), films)
            return {f["film_id"]: r for f, r in zip(films, results)}
