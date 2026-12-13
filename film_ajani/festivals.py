"""Türkiye'deki başlıca film festivalleri.

Ajanın internete erişimi yok; festival bilgisi buradan gelir. Tarihler her yıl değişir. Bu yüzden her festivalin
**genellikle** yapıldığı aylar ve doğrulanmış son tarihi ayrı tutulur. Yeni bir yılın tarihleri açıklanınca
`son_tarih` ve `son_yil` alanlarını güncelle; doğrulamadığın bilgiyi ekleme.

Son gözden geçirme: Aralık 2026 (2026 tarihleri haber kaynaklarından doğrulandı).
"""

from __future__ import annotations

from datetime import date

GUNCELLEME = "Aralık 2026"

AYLAR = ["ocak", "şubat", "mart", "nisan", "mayıs", "haziran", "temmuz", "ağustos", "eylül", "ekim", "kasım", "aralık"]

# aylar: festivalin genellikle yapıldığı aylar (1-12). son_tarih yalnızca doğrulanmış tarihler içindir.
FESTIVALLER: list[dict] = [
    {
        "ad": "İstanbul Film Festivali", "sehirler": ["İstanbul"], "aylar": [4],
        "kapsam": "Türkiye'nin en köklü uluslararası festivali; ulusal ve uluslararası yarışmalar, Altın Lale ödülleri",
        "duzenleyen": "İKSV", "site": "film.iksv.org", "son_yil": 2026, "son_tarih": "9–19 Nisan 2026",
    },
    {
        "ad": "Filmekimi", "sehirler": ["İstanbul", "Ankara", "İzmir", "Mersin"], "aylar": [10],
        "kapsam": "Dünya festivallerinde (Cannes, Venedik, Berlin) öne çıkan filmlerden kısa bir seçki",
        "duzenleyen": "İKSV", "site": "filmekimi.iksv.org", "son_yil": 2026,
        "son_tarih": "9–25 Ekim 2026 (İstanbul 9–18, Ankara 15–18, İzmir ve Mersin 22–25 Ekim)",
    },
    {
        "ad": "Antalya Altın Portakal Film Festivali", "sehirler": ["Antalya"], "aylar": [10],
        "kapsam": "Türk sinemasının en eski ulusal yarışması; ulusal ve uluslararası uzun metraj yarışmaları",
        "duzenleyen": "Antalya Büyükşehir Belediyesi", "son_yil": 2026, "son_tarih": "24–31 Ekim 2026",
    },
    {
        "ad": "Adana Altın Koza Film Festivali", "sehirler": ["Adana"], "aylar": [9, 10],
        "kapsam": "Ulusal uzun metraj ve kısa film yarışmaları",
        "duzenleyen": "Adana Büyükşehir Belediyesi", "son_yil": 2026, "son_tarih": "26 Eylül – 4 Ekim 2026",
    },
    {
        "ad": "Ankara Film Festivali", "sehirler": ["Ankara"], "aylar": [11],
        "kapsam": "Ulusal yarışmalı festival; ayı yıllara göre değişebiliyor",
        "son_yil": 2026, "son_tarih": "12–20 Kasım 2026",
    },
    {
        "ad": "Boğaziçi Film Festivali", "sehirler": ["İstanbul"], "aylar": [11],
        "kapsam": "Ulusal ve uluslararası yarışmalar, kısa film ve belgesel bölümleri",
        "duzenleyen": "Boğaziçi Kültür Sanat Vakfı", "son_yil": 2026, "son_tarih": "8–15 Kasım 2026",
    },
    {
        "ad": "!f İstanbul Bağımsız Filmler Festivali", "sehirler": ["İstanbul", "Ankara", "İzmir"], "aylar": [2],
        "kapsam": "Bağımsız ve sıra dışı filmler; bazı filmler çevrimiçi de gösterilir",
        "site": "ifistanbul.com",
    },
    {
        "ad": "Akbank Kısa Film Festivali", "sehirler": ["İstanbul"], "aylar": [3],
        "kapsam": "Kısa filmler; ulusal ve uluslararası seçkiler",
    },
    {
        "ad": "Documentarist İstanbul Belgesel Günleri", "sehirler": ["İstanbul"], "aylar": [6],
        "kapsam": "Belgesel filmler",
    },
    {
        "ad": "Uçan Süpürge Uluslararası Kadın Filmleri Festivali", "sehirler": ["Ankara"], "aylar": [5],
        "kapsam": "Kadın yönetmenlerin filmleri ve toplumsal cinsiyet temalı filmler",
    },
    {
        "ad": "Ayvalık Uluslararası Film Festivali", "sehirler": ["Ayvalık"], "aylar": [9],
        "kapsam": "Yaz sonu açık hava gösterimleri ve yarışmalar",
    },
]


def _norm(s: str) -> str:
    return s.strip().replace("İ", "i").replace("I", "ı").casefold()


def _ay_no(ay: int | str) -> int:
    if isinstance(ay, int) or str(ay).isdigit():
        n = int(ay)
        if 1 <= n <= 12:
            return n
    else:
        name = _norm(str(ay))
        if name in AYLAR:
            return AYLAR.index(name) + 1
    raise ValueError(f"Geçersiz ay: {ay}. 1-12 arası bir sayı ya da Türkçe ay adı ver.")


def _kac_ay_sonra(f: dict, bugun: date) -> int:
    """Festivalin olağan ayına bu aydan itibaren kaç ay var (0 = bu ay)."""
    return min((a - bugun.month) % 12 for a in f["aylar"])


def _bicim(f: dict, bugun: date) -> dict:
    out = {
        "ad": f["ad"],
        "sehirler": f["sehirler"],
        "genellikle": " – ".join(AYLAR[a - 1] for a in f["aylar"]),
        "kapsam": f["kapsam"],
    }
    for k in ("duzenleyen", "site"):
        if f.get(k):
            out[k] = f[k]
    if f.get("son_tarih"):
        out["son_dogrulanan_tarih"] = f["son_tarih"]
    if f.get("son_yil") == bugun.year and max(f["aylar"]) < bugun.month:
        out["durum"] = f"{bugun.year} festivali bitti; gelecek yılın tarihi bu listede henüz yok"
    elif f.get("son_yil") == bugun.year:
        out["durum"] = "bu yılın tarihi doğrulandı"
    else:
        out["durum"] = "kesin tarih bu listede yok; yalnızca olağan ayı biliniyor"
    return out


def festivaller(ay: int | str | None = None, sehir: str | None = None, bugun: date | None = None) -> dict:
    bugun = bugun or date.today()
    liste = FESTIVALLER
    if sehir:
        s = _norm(sehir)
        liste = [f for f in liste if any(_norm(x) == s for x in f["sehirler"])]
        if not liste:
            bilinen = sorted({x for f in FESTIVALLER for x in f["sehirler"]})
            return {"festivaller": [], "not": f"{sehir} için kayıtlı festival yok. Kayıtlı şehirler: {', '.join(bilinen)}"}
    if ay is not None:
        n = _ay_no(ay)
        liste = [f for f in liste if n in f["aylar"]]
    liste = sorted(liste, key=lambda f: (_kac_ay_sonra(f, bugun), f["ad"]))
    return {
        "bugun": bugun.isoformat(),
        "festivaller": [_bicim(f, bugun) for f in liste],
        "siralama": "bu aydan başlayarak en yakın olandan uzağa",
        "not": (
            f"Liste {GUNCELLEME} itibarıyla. Festival tarihleri her yıl değişir; 'genellikle' yalnızca olağan aydır. "
            "Kesin tarih ve program için kullanıcıyı festivalin resmi duyurularına yönlendir."
        ),
    }
