"""Ajanın kullanabileceği araçlar: JSON şemaları + Python uygulamaları."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable

from .festivals import festivaller
from .constraints import Session, blocked_genre_ids, check_candidate
from .genres import GENRE_NAMES, genre_ids, genre_names
from .memory import DURUMLAR, Memory
from .sources import MockSource, MovieSource, provider_matches
from .voting import Voter, tally

MAX_VOTING_ROUNDS = 3
RESULTS_PER_PAGE = 10
MAX_SOURCE_PAGES = 10  # dışlananların yerini doldururken taranacak en fazla kaynak sayfası
_GENRE_LIST = ", ".join(GENRE_NAMES.values())

TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "name": "grup_profili_getir",
        "description": (
            "Verilen kişilerin kayıtlı profillerini (sevdiği/sevmediği türler, abone olduğu platformlar, notlar) "
            "ve son izlediklerini getirir. Her yeni grup isteğinde İLK bu aracı çağır. "
            "Kaydı olmayan kişiler 'bilinmeyen_uyeler' listesinde döner."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"uyeler": {"type": "array", "items": {"type": "string"}, "description": "Kişi adları"}},
            "required": ["uyeler"],
        },
    },
    {
        "name": "uye_profili_guncelle",
        "description": (
            "Bir kişinin kalıcı profilini oluşturur ya da günceller. Yalnızca kullanıcının açıkça söylediği, "
            "kalıcı tercihler için kullan (ör. 'Mehmet korku sevmez', 'Zeynep'in Netflix'i var'). "
            "Bu akşama özel istekler için oturum_kisitlarini_ayarla kullan. Verilmeyen alanlar korunur. "
            f"Geçerli türler: {_GENRE_LIST}."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ad": {"type": "string"},
                "sevdigi_turler": {"type": "array", "items": {"type": "string"}},
                "sevmedigi_turler": {"type": "array", "items": {"type": "string"}},
                "platformlar": {"type": "array", "items": {"type": "string"}, "description": "ör. Netflix, Amazon Prime Video, Disney Plus, HBO Max, MUBI"},
                "notlar": {"type": "string"},
            },
            "required": ["ad"],
        },
    },
    {
        "name": "oturum_kisitlarini_ayarla",
        "description": (
            "Bu izleme oturumunun kesin kurallarını ayarlar: kimler izleyecek, en fazla süre, yıl aralığı, zorunlu ve "
            "istenmeyen türler, kullanılabilecek platformlar. Kullanıcının şart koştuğu yıl ve tür burada verilir. Üyelerin profilindeki sevmediği türler otomatik olarak yasaklanır. "
            "platformlar verilmezse üyelerin profillerindeki platformların birleşimi kullanılır. "
            "Aday doğrulama ve oylama bu kurallara göre yapılır."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "uyeler": {"type": "array", "items": {"type": "string"}},
                "max_sure": {"type": "integer", "description": "Dakika cinsinden en fazla süre"},
                "haric_turler": {"type": "array", "items": {"type": "string"}},
                "zorunlu_turler": {"type": "array", "items": {"type": "string"},
                                   "description": "Film bunlardan en az birini taşımalı ('komedi olsun')"},
                "yil_min": {"type": "integer", "description": "En eski yapım yılı ('2000 sonrası' = 2000)"},
                "yil_max": {"type": "integer"},
                "platformlar": {"type": "array", "items": {"type": "string"}},
                "tekrar_izleme_olur": {"type": "boolean", "description": "Birinin daha önce izlediği film önerilebilir mi? Varsayılan: hayır"},
            },
            "required": ["uyeler"],
        },
    },
    {
        "name": "film_kesfet",
        "description": (
            "Filtrelere göre Türkiye'deki film kataloğunda arama yapar (popülerliğe göre). Boş bırakılan "
            "max_sure / haric_turler / platformlar alanları için oturum kısıtları kullanılır. dahil_turler "
            "VEYA mantığıyla çalışır. Sonuç bulunamazsa filtreleri gevşet (ör. min_puan'ı düşür, yıl aralığını kaldır, "
            f"farklı türler dene) ya da sayfa=2 iste. Geçerli türler: {_GENRE_LIST}."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "dahil_turler": {"type": "array", "items": {"type": "string"}},
                "haric_turler": {"type": "array", "items": {"type": "string"}},
                "max_sure": {"type": "integer"},
                "platformlar": {"type": "array", "items": {"type": "string"}},
                "min_puan": {"type": "number", "description": "0-10 arası TMDB puanı"},
                "yil_min": {"type": "integer"},
                "yil_max": {"type": "integer"},
                "sayfa": {"type": "integer", "minimum": 1},
            },
        },
    },
    {
        "name": "film_ara",
        "description": "Adıyla film arar. Kullanıcı belirli bir filmden söz ettiğinde kimliğini bulmak için kullan.",
        "input_schema": {
            "type": "object",
            "properties": {"sorgu": {"type": "string"}, "yil": {"type": "integer"}},
            "required": ["sorgu"],
        },
    },
    {
        "name": "benzer_filmler",
        "description": "Bir filme benzeyen filmleri getirir. Grubun ortak sevdiği bir filmden yola çıkmak için kullanışlı.",
        "input_schema": {
            "type": "object",
            "properties": {"film_id": {"type": "integer"}},
            "required": ["film_id"],
        },
    },
    {
        "name": "film_detay",
        "description": (
            "Bir filmin orijinal adı, süresi, türleri, özeti, Türkiye'deki platformları ve puanları: IMDb, Rotten "
            "Tomatoes Tomatometer (eleştirmen) ve Popcornmeter (izleyici) ile 100 üzerinden ortalamaları."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"film_id": {"type": "integer"}},
            "required": ["film_id"],
        },
    },
    {
        "name": "turkiyede_nerede_izlenir",
        "description": (
            "Bir filmin Türkiye'de nerede izlenebildiğini söyler: abonelikle (Netflix, Prime Video...), kiralık "
            "veya satın alarak. Hiçbir abonelik platformunda yoksa izleme_listesine_ekle önerilir."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"film_id": {"type": "integer"}},
            "required": ["film_id"],
        },
    },
    {
        "name": "izlenenleri_getir",
        "description": (
            "Kişilerin izleme geçmişini getirir: kim neyi izledi, neyi beğendi, neyi beğenmedi. "
            "Beğenilen filmler benzer_filmler için iyi bir başlangıç noktasıdır."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"uyeler": {"type": "array", "items": {"type": "string"}, "minItems": 1}},
            "required": ["uyeler"],
        },
    },
    {
        "name": "adaylari_kontrol_et",
        "description": (
            "Aday filmleri oturum kurallarına göre KODLA doğrular: süre, yasak türler, grubun platformları, "
            "daha önce izlenmiş mi. Oylamaya sunmadan önce mutlaka çağır; 'uygun': false olanları ele."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"film_idler": {"type": "array", "items": {"type": "integer"}, "minItems": 1, "maxItems": 10}},
            "required": ["film_idler"],
        },
    },
    {
        "name": "grup_oylamasi",
        "description": (
            "2-5 uygun adayı gruba sunar ve her üyenin oyunu toplar (insan onayı). Kurallara uymayan aday varsa "
            "oylama başlamaz ve hata döner. Salt çoğunluk yoksa 'uzlasma': false döner; o zaman yorumlara bakıp "
            "yeni adaylar bul. 'kimse_ikna_olmadi': true dönerse sunulan adayların hepsi bu oturumda elenir; "
            f"tamamen yeni bir liste hazırla. Grubun {MAX_VOTING_ROUNDS} oylama turu vardır ('kalan_tur')."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "adaylar": {
                    "type": "array",
                    "minItems": 2,
                    "maxItems": 5,
                    "items": {
                        "type": "object",
                        "properties": {
                            "film_id": {"type": "integer"},
                            "neden": {"type": "string", "description": "Bu grup için neden uygun (tek cümle)"},
                        },
                        "required": ["film_id", "neden"],
                    },
                }
            },
            "required": ["adaylar"],
        },
    },
    {
        "name": "alternatifleri_goster",
        "description": (
            "Kurallara UYMAYAN en fazla 3 filmi, ana önerilerden ayrı bir 'Kural esnetilirse' bölümünde kullanıcıya "
            "gösterir. Yalnızca uygun aday kalmadığında ya da oylama turları bittiğinde ve esnetme önereceksen çağır. "
            "Kurallara uyan ve grubun reddettiği filmler gösterilmez. Kartları kullanıcı görür; metinde tekrar sayma."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"film_idler": {"type": "array", "items": {"type": "integer"}, "minItems": 1, "maxItems": 3}},
            "required": ["film_idler"],
        },
    },
    {
        "name": "tercih_kaydet",
        "description": (
            "Bir kişinin bir film hakkındaki durumunu kaydeder: izledi, begendi veya begenmedi. "
            "Kullanıcı bir filmi izlediğini ya da beğenip beğenmediğini söylediğinde kullan."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "uye": {"type": "string"},
                "film_id": {"type": "integer"},
                "durum": {"type": "string", "enum": list(DURUMLAR)},
            },
            "required": ["uye", "film_id", "durum"],
        },
    },
    {
        "name": "izleme_listesine_ekle",
        "description": (
            "Türkiye'de şu an hiçbir abonelik platformunda olmayan bir filmi takibe alır. Film bir platforma gelince "
            "arka plandaki takipçi (watcher) ilgili kişileri bilgilendirir."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "film_id": {"type": "integer"},
                "uyeler": {"type": "array", "items": {"type": "string"}},
            },
            "required": ["film_id", "uyeler"],
        },
    },
    {
        "name": "film_festivalleri",
        "description": (
            "Türkiye'deki başlıca film festivallerini listeler: şehir, genellikle yapıldığı ay, kapsam ve doğrulanmış "
            "son tarih. Bugünden itibaren en yakın olandan sıralar. Ay ya da şehre göre süzülebilir. Tarihler her yıl "
            "değiştiği için yalnızca dönen bilgiyi kullan, tarih uydurma."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "ay": {"type": "integer", "minimum": 1, "maximum": 12, "description": "Yalnızca bu ayda yapılanlar (1-12)"},
                "sehir": {"type": "string", "description": "Yalnızca bu şehirdekiler, ör. İstanbul"},
            },
        },
    },
]


class ToolError(Exception):
    """Ajana is_error=True ile geri dönen, düzeltilebilir hata."""


@dataclass
class ToolRegistry:
    source: MovieSource
    memory: Memory
    voter: Voter
    session: Session = field(default_factory=Session)
    voting_rounds: int = 0
    vote_log: list[dict] = field(default_factory=list)
    rejected: dict[int, str] = field(default_factory=dict)  # film_id -> başlık (grup bu oturumda reddetti)
    ratings: Any = None  # sources.ratings.Ratings; yoksa (testler) puan eklenmez
    platform_disi: bool = False  # kullanıcı ayarı (Ayarlar): ajan değiştiremez
    offered: set[int] = field(default_factory=set)  # oylamaya sunulmuş filmler: aramada tekrar çıkmaz
    request_closed: bool = False  # karar verildi ya da turlar bitti: sonraki mesaj yeni istektir

    @property
    def schemas(self) -> list[dict]:
        return TOOL_SCHEMAS

    def reset_session(self) -> None:
        self.session = Session()
        self.voting_rounds = 0
        self.vote_log = []
        self.rejected = {}
        self.offered = set()
        self.request_closed = False

    def begin_user_message(self) -> bool:
        """Önceki istek kapandıysa kurallarını ve tur sayacını siler (yıl/tür şartı sonraki isteğe taşınmaz)."""
        if not self.request_closed:
            return False
        self.session = Session()
        self.voting_rounds = 0
        self.request_closed = False
        return True

    def execute(self, name: str, args: dict) -> tuple[str, bool]:
        """Aracı çalıştırır; (json_metin, hata_mı) döner. Hatalar ajana geri bildirilir."""
        handler: Callable[..., Any] | None = getattr(self, f"_t_{name}", None)
        if handler is None:
            return json.dumps({"hata": f"Bilinmeyen araç: {name}"}, ensure_ascii=False), True
        try:
            result = handler(**args)
            return json.dumps(result, ensure_ascii=False, default=str), False
        except (ToolError, ValueError, KeyError) as exc:
            msg = exc.args[0] if exc.args else str(exc)
            return json.dumps({"hata": str(msg)}, ensure_ascii=False), True
        except TypeError as exc:  # yanlış/eksik parametre
            return json.dumps({"hata": f"Geçersiz parametre: {exc}"}, ensure_ascii=False), True
        except Exception as exc:  # ağ vb. beklenmeyen hatalar
            return json.dumps({"hata": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False), True

    # --- yardımcılar ---------------------------------------------------------
    def _require_session(self) -> None:
        if not self.session.ayarlandi:
            raise ToolError("Önce oturum_kisitlarini_ayarla aracını çağır.")

    def _fmt(self, items: list[dict]) -> list[dict]:
        watched = self.memory.watched_ids(self.session.uyeler) if self.session.uyeler else {}
        out = []
        for m in items:
            row = {
                "film_id": m["id"],
                "baslik": m["baslik"],
                "yil": m["yil"],
                "turler": genre_names(m["tur_idleri"]),
                "puan": m["puan"],
            }
            if m["id"] in watched:
                row["izleyenler"] = watched[m["id"]]
            out.append(row)
        return out

    def _without_rejected(self, items: list[dict]) -> list[dict]:
        return [m for m in items if m["id"] not in self.rejected]

    def _search_catalog(self, page: int, **filters: Any) -> list[dict]:
        """Tüm katalogda arar. Elenen ve daha önce sunulan filmler sayfayı boşaltmaz, yerleri sonraki
        kaynak sayfalarından doldurulur. Yeni hiçbir şey kalmadıysa daha önce sunulanlar geri verilir."""
        end = page * RESULTS_PER_PAGE
        fresh: list[dict] = []
        again: list[dict] = []
        for source_page in range(1, MAX_SOURCE_PAGES + 1):
            batch = self.source.discover(page=source_page, **filters)
            if not batch:
                break
            for m in self._without_rejected(batch):
                (again if m["id"] in self.offered else fresh).append(m)
            if len(fresh) >= end:
                break
        return (fresh or again)[end - RESULTS_PER_PAGE : end]

    def _catalog_note(self) -> dict:
        if not isinstance(self.source, MockSource):
            return {}
        return {"katalog_notu": "Bu, 30 filmlik ÖRNEK katalogdur. Sonuç az ya da boşsa kullanıcıya gerçek "
                               "katalog için Ayarlar'dan TMDB anahtarı eklemesini söyle."}

    def _mark_rejected(self, check: dict) -> dict:
        if check["film_id"] in self.rejected:
            check = {**check, "uygun": False, "ihlaller": [*check["ihlaller"], "grup bu oturumda reddetti"]}
        return check

    def _puanlar(self, film_ids: list[int]) -> dict[int, dict]:
        """IMDb, Tomatometer, Popcornmeter ve ortalama. Puan kaynağına ulaşılamazsa boş döner, aracı bozmaz."""
        if not self.ratings or not film_ids:
            return {}
        films = []
        for fid in film_ids:
            d = self.source.details(fid)
            films.append({"film_id": fid, "title": d.get("ingilizce_baslik") or d["baslik"], "year": d.get("yil"),
                          "imdb_id": d.get("imdb_id")})
        try:
            return self.ratings.for_films(films)
        except Exception:  # noqa: BLE001  puanlar yardımcı bilgi; oylamayı engellememeli
            return {}

    # --- araçlar -------------------------------------------------------------
    def _t_grup_profili_getir(self, uyeler: list[str]) -> dict:
        profiller, bilinmeyen = [], []
        for u in uyeler:
            p = self.memory.get_member(u)
            if p is None:
                bilinmeyen.append(u)
                continue
            p["son_izledikleri"] = self.memory.history(u)[:10]
            profiller.append(p)
        return {"profiller": profiller, "bilinmeyen_uyeler": bilinmeyen}

    def _t_uye_profili_guncelle(self, ad: str, sevdigi_turler=None, sevmedigi_turler=None, platformlar=None, notlar=None) -> dict:
        for lst in (sevdigi_turler, sevmedigi_turler):
            genre_ids(lst)  # geçersiz tür varsa ValueError -> ajana geri bildirilir
        return self.memory.upsert_member(ad, sevdigi_turler, sevmedigi_turler, platformlar, notlar)

    def _t_oturum_kisitlarini_ayarla(self, uyeler, max_sure=None, haric_turler=None, platformlar=None, tekrar_izleme_olur=False,
                                        zorunlu_turler=None, yil_min=None, yil_max=None) -> dict:
        if not uyeler:
            raise ToolError("En az bir üye gerekli.")
        genre_ids(haric_turler)
        genre_ids(zorunlu_turler)
        if yil_min and yil_max and yil_min > yil_max:
            raise ToolError("yil_min, yil_max'tan büyük olamaz.")
        if platformlar is None:
            merged: list[str] = []
            for u in uyeler:
                p = self.memory.get_member(u)
                for plat in (p or {}).get("platformlar", []):
                    if plat not in merged:
                        merged.append(plat)
            platformlar = merged
        self.session = Session(
            uyeler=list(uyeler),
            max_sure=max_sure,
            haric_turler=list(haric_turler or []),
            zorunlu_turler=list(zorunlu_turler or []),
            yil_min=yil_min,
            yil_max=yil_max,
            platformlar=list(platformlar),
            tekrar_izleme_olur=bool(tekrar_izleme_olur),
            platform_disi_olur=self.platform_disi,
            ayarlandi=True,
        )
        self.request_closed = False
        blocked = blocked_genre_ids(self.session, self.memory)
        uyari = None
        if self.platform_disi:
            uyari = ("Kullanıcı ayarı açık: grubun platformlarında olmayan filmler de önerilebilir. Bu filmleri "
                     "oylamada ve cevapta 'platformunuzda yok' diye açıkça belirt; nerede izlenebileceğini söyle.")
        elif not platformlar:
            uyari = "Hiç platform bilinmiyor; platform filtresi uygulanmayacak. Gerekirse kullanıcıya sor."
        return {
            "oturum": self.session.to_dict(),
            "yasak_turler": {genre_names([g])[0]: nedenler for g, nedenler in blocked.items()},
            "uyari": uyari,
        }

    def _t_film_kesfet(self, dahil_turler=None, haric_turler=None, max_sure=None, platformlar=None,
                       min_puan=None, yil_min=None, yil_max=None, sayfa=1) -> dict:
        s = self.session
        exclude = set(genre_ids(haric_turler))
        if s.ayarlandi:
            exclude |= set(blocked_genre_ids(s, self.memory))
        plat_names = platformlar if platformlar is not None else (
            s.platformlar if s.ayarlandi and not s.platform_disi_olur else [])
        provider_ids, missing = self.source.resolve_providers(plat_names)
        # Oturum kuralı arama parametresiyle gevşetilemez, yalnızca daraltılabilir
        max_sure = min(filter(None, (max_sure, s.max_sure)), default=None)
        yil_min = max(filter(None, (yil_min, s.yil_min)), default=None)
        yil_max = min(filter(None, (yil_max, s.yil_max)), default=None)
        include = genre_ids(dahil_turler)
        zorunlu = genre_ids(s.zorunlu_turler)
        if zorunlu:
            include = [g for g in include if g in zorunlu] or zorunlu
        results = self._search_catalog(
            sayfa or 1,
            include_genres=include or None,
            exclude_genres=sorted(exclude) or None,
            max_runtime=max_sure,
            provider_ids=provider_ids or None,
            min_rating=min_puan,
            year_from=yil_min,
            year_to=yil_max,
        )
        out: dict[str, Any] = {"sonuclar": self._fmt(results), "adet": len(results), **self._catalog_note()}
        if missing:
            out["taninmayan_platformlar"] = missing
        if not results:
            out["ipucu"] = "Sonuç yok. Filtreleri gevşetmeyi dene."
        return out

    def _t_film_ara(self, sorgu: str, yil=None) -> dict:
        return {"sonuclar": self._fmt(self.source.search(sorgu, yil)), **self._catalog_note()}

    def _t_benzer_filmler(self, film_id: int) -> dict:
        similar = self._without_rejected(self.source.recommendations(film_id))
        fresh = [m for m in similar if m["id"] not in self.offered]
        return {"sonuclar": self._fmt(fresh or similar)}

    def _t_film_detay(self, film_id: int) -> dict:
        d = self.source.details(film_id)
        return {
            "film_id": d["id"],
            "baslik": d["baslik"],
            "yil": d["yil"],
            "sure_dk": d["sure_dk"],
            "turler": genre_names(d["tur_idleri"]),
            "tmdb_puani": d["puan"],
            "puanlar": self._puanlar([film_id]).get(film_id),
            "ozet": d["ozet"],
            "turkiye_platformlari": self.source.providers(film_id),
            **({"tr_baslik": d["tr_baslik"]} if d.get("tr_baslik") else {}),
        }

    def _t_adaylari_kontrol_et(self, film_idler: list[int]) -> dict:
        self._require_session()
        checks = [self._mark_rejected(check_candidate(fid, self.session, self.memory, self.source)) for fid in film_idler]
        return {"kontroller": checks, "uygun_adet": sum(c["uygun"] for c in checks)}

    def _t_alternatifleri_goster(self, film_idler: list[int]) -> dict:
        self._require_session()
        alternatifler, atlanan = [], []
        for fid in film_idler[:3]:
            c = check_candidate(fid, self.session, self.memory, self.source)
            if fid in self.rejected:
                atlanan.append(f"{c['baslik']}: grup reddetti")
            elif c["uygun"]:
                atlanan.append(f"{c['baslik']}: kurallara uyuyor, oylamaya sun")
            else:
                alternatifler.append(c)
        return {"alternatifler": alternatifler, "atlanan": atlanan}

    def _t_grup_oylamasi(self, adaylar: list[dict]) -> dict:
        self._require_session()
        if not 2 <= len(adaylar) <= 5:
            raise ToolError("Oylamaya 2-5 aday sunulmalı.")
        if self.voting_rounds >= MAX_VOTING_ROUNDS:
            raise ToolError(
                f"Grubun {MAX_VOTING_ROUNDS} oylama turu doldu. Tek bir mesajla en çok oy alan filmi öner "
                "ve kararı kullanıcıya bırak."
            )
        checked = []
        for a in adaylar:
            c = self._mark_rejected(check_candidate(a["film_id"], self.session, self.memory, self.source))
            if not c["uygun"]:
                raise ToolError(
                    f"'{c['baslik']}' kurallara uymuyor: {'; '.join(c['ihlaller'])}. Oylama başlatılmadı."
                )
            checked.append({**c, "neden": a.get("neden", "")})
        puanlar = self._puanlar([c["film_id"] for c in checked])
        for c in checked:
            if puanlar.get(c["film_id"]):
                c["puanlar"] = puanlar[c["film_id"]]
        self.voting_rounds += 1
        self.offered.update(c["film_id"] for c in checked)
        oylar = self.voter(self.session.uyeler, checked)
        result = tally(oylar, checked)
        result["tur"] = self.voting_rounds
        result["kalan_tur"] = MAX_VOTING_ROUNDS - self.voting_rounds
        result["istekler"] = {u: v["yorum"] for u, v in oylar.items() if v.get("secim") is None and v.get("yorum")}
        if oylar and all(v.get("secim") is None for v in oylar.values()):
            for c in checked:
                self.rejected[c["film_id"]] = c["baslik"]
            result["kimse_ikna_olmadi"] = True
            result["not"] = "Kimse ikna olmadı: bu adaylar elendi, aramalarda bir daha çıkmayacak. Yeni bir liste hazırla."
        self.vote_log.append(result)
        self.request_closed = result["uzlasma"] or result["kalan_tur"] == 0
        return result

    def _t_turkiyede_nerede_izlenir(self, film_id: int) -> dict:
        d = self.source.details(film_id)
        prov = self.source.providers(film_id)
        out = {
            "film_id": film_id,
            "baslik": d["baslik"],
            "abonelik": prov["abonelik"],
            "kiralik": prov["kiralik"],
            "satin_al": prov["satin_al"],
        }
        if self.session.platformlar:
            out["grubun_platformlarinda"] = provider_matches(prov["abonelik"], self.session.platformlar)
        if not prov["abonelik"]:
            out["ipucu"] = "Türkiye'de hiçbir abonelik platformunda yok; izleme_listesine_ekle ile takibe alınabilir."
        return out

    def _t_izlenenleri_getir(self, uyeler: list[str]) -> dict:
        out = {}
        for u in uyeler:
            gecmis = self.memory.history(u)
            out[u] = {
                "izledi": [g["baslik"] for g in gecmis if g["durum"] == "izledi"],
                "begendi": [{"film_id": g["film_id"], "baslik": g["baslik"]} for g in gecmis if g["durum"] == "begendi"],
                "begenmedi": [{"film_id": g["film_id"], "baslik": g["baslik"]} for g in gecmis if g["durum"] == "begenmedi"],
            }
        return {"gecmis": out}

    def _t_tercih_kaydet(self, uye: str, film_id: int, durum: str) -> dict:
        d = self.source.details(film_id)
        self.memory.record_watch(uye, film_id, d["baslik"], durum)
        return {"kaydedildi": True, "uye": uye, "baslik": d["baslik"], "durum": durum}

    def _t_izleme_listesine_ekle(self, film_id: int, uyeler: list[str]) -> dict:
        d = self.source.details(film_id)
        prov = self.source.providers(film_id)
        if prov["abonelik"]:
            return {
                "eklenmedi": True,
                "neden": f"Film zaten Türkiye'de abonelikle izlenebiliyor: {', '.join(prov['abonelik'])}",
            }
        self.memory.add_to_watchlist(film_id, d["baslik"], uyeler)
        return {"eklendi": True, "baslik": d["baslik"], "uyeler": uyeler}

    def _t_film_festivalleri(self, ay=None, sehir=None) -> dict:
        return festivaller(ay=ay, sehir=sehir)
