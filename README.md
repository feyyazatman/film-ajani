# 🎬 Film Ajanı — Grup için film seçen yapay zekâ ajanı

> "Üç kişiyiz, biri korku sevmiyor, biri 2 saatten uzun film istemiyor, ikimizin Netflix'i var."

Bir grubun **herkesin kabul edeceği** ve **Türkiye'de grubun platformlarında izlenebilen** bir filmde anlaşmasını sağlayan, Claude ile çalışan bir ajan. Ajan grubu tanıyor, kuralları koyuyor, aday topluyor, adayları kodla doğruluyor, **gruba oylatıyor** ve uzlaşma çıkmazsa stratejisini değiştirip yeniden deniyor.

<!-- Demo GIF'i: `vhs demo.tape` veya `asciinema rec` ile kaydedip buraya ekle -->
<!-- ![demo](docs/demo.gif) -->

## Neden "ajan"? Sabit bir pipeline değil

Bir öneri sistemi "şunu beğendin, buna benzeyenler şunlar" der ve biter. Bu proje ise bir hedefe (grubun uzlaşması) ulaşana kadar **ne yapacağına kendisi karar veren** bir döngüdür:

| Ajan kavramı | Projede karşılığı |
|---|---|
| **Tool use** | 11 araç: TMDB arama/keşif, platform sorgusu, profil, doğrulama, oylama, hafıza… |
| **Ajan döngüsü** | Model → araç çağrıları → sonuçlar → model… Adım sayısı ve sırası önceden belli değil |
| **Planı güncelleme** | Sonuç yoksa filtreleri gevşetir; oylamada uzlaşma çıkmazsa yorumlara göre tür değiştirir |
| **Hafıza** | SQLite: kişilerin zevkleri, platformları, izledikleri (oturumlar arası kalıcı) |
| **İnsan onayı (HITL)** | Son karar gruptadır: her üye oy verir, ajan yalnızca önerir |
| **Guardrail** | Adaylar LLM'e değil **koda** doğrulatılır; kuralı çiğneyen film oylamaya giremez |
| **Uzun süreli görev** | Türkiye'de olmayan film izleme listesine alınır, gelince takipçi haber verir |

## Mimari

```mermaid
flowchart LR
    U[Masaüstü uygulaması] -->|istek| A[Claude Agent SDK<br/>ajan döngüsü]
    A -->|araç çağrısı| T[ToolRegistry]
    T --> S[(TMDB API<br/>veya örnek veri)]
    T --> M[(SQLite hafıza<br/>profiller · geçmiş · izleme listesi)]
    T --> V{{Kısıt doğrulama<br/>deterministik}}
    T --> O[Grup oylaması<br/>insan onayı]
    O -->|oylar + yorumlar| A
    W[watcher.py<br/>6 saatte bir] --> M
    W --> S
    W -->|bildirim| N[Uygulama bildirimi]
```

### Bir isteğin tipik akışı (temsili örnek, örnek veriyle)

```
Sen> Ayşe, Mehmet ve Zeynep izleyecek, 2 saati geçmesin.
  🔧 grup_profili_getir(uyeler=[Ayşe, Mehmet, Zeynep])
  🔧 oturum_kisitlarini_ayarla(max_sure=120, ...)      → Ayşe korku, Zeynep animasyon sevmiyor
  🔧 film_kesfet(dahil_turler=[gizem, dram])            → 10 sonuç
  🔧 adaylari_kontrol_et([3, 15, 11, 17])               → Zodiac 157 dk ✗ elendi
  🔧 grup_oylamasi([Knives Out, Arrival, Parasite])     → uzlaşma yok, Zeynep "daha çok dram"
  🔧 benzer_filmler(15)                                 → strateji değişti
  🔧 grup_oylamasi([...])                               → ✅ uzlaşma
Ajan> Arrival'da anlaştınız! Netflix'te, 116 dakika…
```

## Araçlar

| Araç | Ne yapar |
|---|---|
| `grup_profili_getir` | Kişilerin zevklerini, platformlarını ve son izlediklerini getirir |
| `uye_profili_guncelle` | Kalıcı tercihleri kaydeder ("Mehmet korku sevmez") |
| `oturum_kisitlarini_ayarla` | Bu akşamın kuralları: üyeler, süre, yasak türler, platformlar |
| `film_kesfet` | Türe, süreye, platforma, puana göre Türkiye kataloğunda arar |
| `film_ara` | Adıyla film bulur |
| `benzer_filmler` | Bir filme benzeyenleri getirir |
| `film_detay` | Orijinal ad, süre, tür, özet, Türkiye'deki platformlar ve IMDb / Tomatometer / Popcornmeter puanları |
| `adaylari_kontrol_et` | Adayları kurallara göre **kodla** doğrular |
| `grup_oylamasi` | Adayları gruba oylatır (2–5 aday, en fazla 3 tur) |
| `tercih_kaydet` | izledi / beğendi / beğenmedi bilgisini hafızaya yazar |
| `izleme_listesine_ekle` | Türkiye'de olmayan filmi takibe alır |
| `film_festivalleri` | Türkiye'deki film festivallerini ay ve şehre göre listeler |

## Güvenilirlik tasarımı

- **LLM'e değil koda güven:** Süre, tür, platform ve "daha önce izlendi mi" kontrolleri `constraints.py` içinde deterministik. Kurallara uymayan aday `grup_oylamasi` tarafından reddedilir ve hata ajana geri bildirilir.
- **Hatalar düzeltilebilir:** Araç hataları `is_error: true` ile modele döner (ör. "Bilinmeyen tür: … Geçerli türler: …"), model parametreyi düzeltip yeniden dener.
- **Sınırlar:** En fazla 3 oylama turu.
- **Dayanıklılık:** TMDB çağrılarında üstel geri çekilmeli tekrar deneme (429/5xx).
- **Uydurma yok:** Film adı, süre ve platform bilgisi yalnızca araç sonuçlarından gelir.

## 🖥️ Masaüstü uygulaması

`FilmAjani.exe`, bilgisayarınızdaki **Claude hesabıyla** (Pro/Max, Claude Code girişi) çalışır.
Arka planda Claude Agent SDK, uygulamayla birlikte gelen Claude Code'u başlatır.

1. **Açılış:** Uygulama `claude auth status` ile hesabı arar ve **"✅ Claude hesabınız bulundu · Pro"** yazar.
   Hesap yoksa **Claude'a giriş yap** düğmesi Anthropic'in kendi giriş ekranını açar. Uygulama şifrenizi ya da
   oturum bilgilerinizi görmez.
2. **Sohbet:** "Ayşe ve Mehmet izleyecek, 2 saati geçmesin" gibi yazın. Sağ panelde ajanın hangi aracı ve
   hangi alt ajanı çalıştırdığı canlı görünür.
3. **Oylama:** Adaylar bir pencerede gelir. Herkes seçer, isterse yorum yazar. **Kimse ikna olmadı** düğmesine
   basılırsa o adaylar elenir ve ajan yeni bir liste hazırlar.
4. **İzleme listesi:** Türkiye'de olmayan filmler takibe alınır. Uygulama açılışta ve 6 saatte bir kontrol eder,
   film gelince haber verir.

Kullanım Claude planınızın limitinden düşer. Ayarlar'dan model seçebilirsiniz: sonnet (varsayılan), opus veya haiku.
Ücretsiz bir TMDB anahtarı eklerseniz 30 filmlik örnek veri yerine gerçek Türkiye kataloğu kullanılır.
Veriler `%APPDATA%\FilmAjani` klasöründe durur. Arayüz Windows'un WebView2 bileşeniyle çizilir
(Windows 10/11'de hazır gelir).

> Abonelik girişi **kişisel kullanım** içindir. Anthropic, geliştiricilerin kendi ürünlerinde kullanıcıların
> Claude aboneliği üzerinden istek yönlendirmesine izin vermez. Uygulamayı başkalarına dağıtacaksanız API anahtarı
> yöntemine geçin.

### Ajan tasarımı

| Parça | Nerede | Görevi |
|---|---|---|
| Ajan talimatları | `ajan/CLAUDE.md` | Kimlik, araç tablosu, değişmez kurallar |
| Skill'ler | `ajan/.claude/skills/` | `grup-film-secimi` (ana döngü), `izleme-listesi`, `hafiza-ve-profil` |
| Alt ajanlar | `ajan/.claude/agents/` | `film-arastirmaci`: aday bulur ve doğrular. `uzlasma-analisti`: başarısız oylamadan strateji çıkarır |
| Hook'lar | `film_ajani/app/hooks.py` | Araç bekçisi (yalnızca film araçları, alt ajan oylama yapamaz), araç günlüğü, hafıza bağlamı, uzlaşma kontrolü |
| Araçlar | `film_ajani/tools.py` | 13 araç: `film_ara`, `benzer_filmler`, `turkiyede_nerede_izlenir`, `izlenenleri_getir`, `grup_oylamasi`… |

### Exe'yi derlemek

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements-build.txt
.venv\Scripts\pyinstaller FilmAjani.spec --noconfirm   # → dist\FilmAjani\FilmAjani.exe
```

Exe bir klasör halinde gelir (`dist\FilmAjani\`, yaklaşık 350 MB, çoğu Claude Code). Klasörü istediğiniz yere
taşıyıp `FilmAjani.exe` için masaüstü kısayolu oluşturabilirsiniz.

## Testler

Claude kullanmaz; araçlar, kurallar, hafıza ve hook'lar örnek veriyle test edilir.

```powershell
.venv\Scripts\python -m pytest -q
```

## Proje yapısı

```
masaustu.py           # PyInstaller giriş noktası
ajan/                 # Ajanın CLAUDE.md'si, skill'leri, alt ajanları ve ayarları
film_ajani/
├── app/              # Masaüstü uygulaması: pencere, Claude Agent SDK oturumu, hook'lar, arayüz (ui/)
├── tools.py          # Araçların şemaları ve uygulamaları
├── constraints.py    # Deterministik kısıt doğrulama
├── voting.py         # Oylama sayımı ve test için simüle seçmenler
├── memory.py         # SQLite hafıza
├── watcher.py        # İzleme listesi kontrolü (uzun süreli görev)
├── genres.py         # Türkçe/İngilizce tür adı ↔ TMDB kimliği
└── sources/
    ├── base.py       # Veri kaynağı arayüzü
    ├── tmdb.py       # TMDB v3 istemcisi
    └── mock.py       # Örnek veri (30 film)
tests/                # pytest testleri
```

## Sınırlamalar ve geliştirme fikirleri

- Oylama şu an tek bilgisayardaki pencerede yapılıyor. Bir sonraki adım: her üyeye telefondan oy linki gönderen bir web arayüzü veya Telegram/WhatsApp botu.
- Profil zevkleri tür düzeyinde; film düzeyinde beğeni geçmişinden gömme (embedding) tabanlı benzerlik eklenebilir.
- Platform verisi TMDB/JustWatch'tan gelir ve gecikmeli güncellenebilir.

## Atıf

Film verileri [TMDB](https://www.themoviedb.org) API'sinden alınır; bu ürün TMDB tarafından onaylanmış veya sertifikalandırılmış değildir. Platform bilgileri [JustWatch](https://www.justwatch.com) kaynaklıdır. IMDb puanları IMDb'nin kişisel ve ticari olmayan kullanım için yayımladığı veri dosyasından alınır (Information courtesy of IMDb, https://www.imdb.com). Tomatometer ve Popcornmeter puanları [Rotten Tomatoes](https://www.rottentomatoes.com) sayfalarından okunur; bu özellik yalnızca kişisel kullanım içindir. Örnek veri modundaki platform bilgileri gösterim amaçlıdır ve gerçek kataloğu yansıtmaz.

## Lisans

MIT
