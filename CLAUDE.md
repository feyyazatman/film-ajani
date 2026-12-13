# Film Ajanı: geliştirici notları

Bu dosya **depoda çalışan geliştirici** içindir. Uygulamadaki ajanın kendi talimatları `ajan/CLAUDE.md`
dosyasındadır. İkisini karıştırma.

**Konum:** Proje kökü bu dosyanın bulunduğu klasördür; komutlar buradan çalıştırılır. Üst klasörlere ikinci bir
CLAUDE.md koyma: Claude Code onları da yükler.

| Ne | Nerede |
|---|---|
| Kaynak kod | `film_ajani/`, giriş noktası `masaustu.py` |
| Arayüz | `film_ajani/app/ui/` |
| Uygulama ajanının talimatları | `ajan/` |
| Geliştirici yapıları | `.claude/` (ara durum: `.claude/.state/`, git dışı) |
| Testler / CI | `tests/`, `.github/workflows/` |
| Derleme | `FilmAjani.spec`, `requirements*.txt` → `build/`, `dist/` (git dışı) |
| Hafıza, ayarlar, günlükler | depoda değil: `%APPDATA%\FilmAjani\` |

## Model iş bölümü (geliştirici oturumu)

Token maliyetini düşük tutmak için:

- **Opus:** mimari kararlar, yeni araç/skill/alt ajan tasarımı, hook ve izolasyon değişiklikleri, veritabanı
  şeması, bu dosyadaki kurallar. Plan modunda yapılır (`/model opusplan`: planda Opus, uygulamada Sonnet).
- **Sonnet:** kurulum, terminal işleri, test, build, onaylanmış planın uygulanması, küçük hata düzeltmeleri.
  Bu işler için alt ajan açılırsa `model: "sonnet"` verilir; salt arama için `Explore` alt ajanı yeter.
- Sonnet ile çalışırken mimariyi etkileyen bir karar çıkarsa dur ve plan moduna geç.

Bu kural yalnızca geliştirme oturumu içindir. Uygulamadaki ajanın modeli (`settings.model`, varsayılan
`sonnet`; `ajan/.claude/agents/` alt ajanları `haiku`) ayrı bir konudur.

## Geliştirici yapıları (`.claude/`)

`ajan/.claude/` uygulamadaki ajanındır; kökteki `.claude/` yalnızca geliştirme oturumunundur.

- Skills: `code-quality-check` (test + tutarlılık listesi), `exe-build-verify` (derle ve doğrula).
- Alt ajanlar: `test-runner`, `code-reviewer` (sonnet, düzenleme aracı yok).
- Hook'lar: `block-destructive.ps1` (PreToolUse), `require-tests.ps1` (Stop).

**Döngü sınırları** (yeni döngü eklerken sınır ve durma koşulu zorunlu):

| Döngü | Sınır |
|---|---|
| Uygulama ajanı, mesaj başına | `runtime.MAX_TURNS` = 40, aşılınca Türkçe uyarı |
| Alt ajanlar | frontmatter `maxTurns` |
| Oylama | `tools.MAX_VOTING_ROUNDS` = 3 |
| Arama sayfa doldurma | `tools.MAX_SOURCE_PAGES` = 10 |
| Stop hook'ları (uygulama ve geliştirici) | `stop_hook_active` ise bırakır: en fazla 1 engel |
| Derle-doğrula | 3 başarısız deneme, sonra çıkış 3 |

## Mimari

```
masaustu.py                 PyInstaller giriş noktası
film_ajani/app/
  gui.py                    pywebview penceresi + JS köprüsü (Bridge), oylama, izleme listesi takibi
  ui/                       Arayüz: index.html, app.css, app.js, fonts/ (Instrument Serif, OFL)
  account.py                `claude auth status --json` ile hesap kontrolü; API anahtarı ortamdan silinir
  runtime.py                Claude Agent SDK oturumu (arka plan iş parçacığı) + süreç içi MCP sunucusu `film`
  hooks.py                  PreToolUse / PostToolUse / PostToolUseFailure / UserPromptSubmit / Stop / Subagent hook'ları
  paths.py                  %APPDATA%\FilmAjani: veritabanı, ayarlar, günlükler, ajan çalışma klasörü
ajan/                       Ajanın çalışma klasörü (her açılışta %APPDATA%\FilmAjani\ajan'a kopyalanır)
  CLAUDE.md                 Ajanın kimliği ve değişmez kuralları
  .claude/skills/           grup-film-secimi, izleme-listesi, hafiza-ve-profil, film-festivalleri
  .claude/agents/           film-arastirmaci, uzlasma-analisti (model: haiku)
  .claude/settings.json     Yerleşik araçlar için ek yasak listesi
film_ajani/tools.py         15 aracın şeması ve uygulaması (ToolRegistry); deterministik kurallar burada
  __main__.py               `python -m film_ajani.app` girişi
film_ajani/constraints.py   Aday doğrulama (süre, yasak tür, platform, izlenmiş)
film_ajani/genres.py        TMDB tür kimlikleri ile Türkçe/İngilizce ad eşlemesi
film_ajani/voting.py        İnsan onayı: `Voter` arayüzü ve oy sayımı (`tally`)
film_ajani/sources/base.py  `MovieSource` arayüzü; tmdb.py (gerçek, anahtarla), mock.py (anahtarsız örnek veri)
film_ajani/memory.py        SQLite hafıza
film_ajani/sources/ratings.py IMDb (resmî veri dosyası, haftada bir) + Rotten Tomatoes (sayfa okuma, 7 gün önbellek) puanları
film_ajani/festivals.py     Türkiye film festivalleri listesi (ajanın internete erişimi yok; yılda bir güncelle)
film_ajani/watcher.py       İzleme listesi kontrolü (uygulama açılışta ve 6 saatte bir çağırır)
```

### Ajan döngüsü

`gui.Bridge` → `AgentRuntime.send` → `ClaudeSDKClient` (arka plan asyncio iş parçacığı) → hook'lar → `film`
MCP araçları (`film-db` iş parçacığı) → olaylar arayüze. Seçenekler `runtime.AgentRuntime._options()` içindedir.
Stop hook'u (`uzlasma_kontrolu`) uzlaşmasız bitirmeyi bir kez engeller.

## Kurallar

- **Kimlik bilgisine dokunma.** Hesap yalnızca `claude auth status` ile sorulur, giriş `claude auth login` ile
  Claude Code'un kendi akışında yapılır. Uygulama `~/.claude` içindeki dosyaları okumaz. Abonelik girişi
  yalnızca kişisel kullanım içindir: bu uygulamayı başkalarına dağıtmak için API anahtarı yöntemine geçmek gerekir
  (Anthropic kuralları: code.claude.com/docs/en/legal-and-compliance).
- **İzolasyon:** `setting_sources=["project"]`, `strict_mcp_config=True`, `tools=["Agent","Skill"]` ve
  `ENABLE_CLAUDEAI_MCP_SERVERS=false`. Ek olarak `arac_bekcisi` hook'u yalnızca `mcp__film__*`, Agent ve
  Skill araçlarına izin verir. Kullanıcının kendi CLAUDE.md'si, hook'ları ve MCP sunucuları ajana sızmamalı.
- **Kurallar kodda kalır:** Kısıt kontrolü `constraints.py` / `tools.py` içindedir. Prompt'a güvenip kontrolü
  oradan kaldırma.
- **SQLite tek iş parçacığında:** Tüm araç çağrıları `AgentRuntime._db` yürütücüsünde çalışır. Arayüz hafızaya
  `runtime.run_db(...)` ile erişir. İzleme listesi takibi kendi bağlantısını açar.
- **Alt ajanlar ön planda:** `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` olmadan alt ajanlar arka planda başlar ve
  ana ajan oylamadan önce turu bitirir.
- **Arayüz köprüsü:** JS → Python çağrıları `gui.Bridge` metotlarıdır (alt çizgili alanlar JS'e açılmaz). Python → JS
  olayları `FilmAjaniApp.post` ile kuyruğa girer ve tek iş parçacığından `FA.on(tür, veri)` olarak gönderilir.
  Araç çıktıları arayüze gönderilmez (yalnızca hatalar ve `grup_oylamasi`). TMDB anahtarının tamamı JS'e gitmez.
- Yeni araç eklerken: `TOOL_SCHEMAS` + `_t_<ad>` metodu + gerekirse `hooks.MAIN_AGENT_ONLY` + `ui/app.js` `NOW_LABELS`
  (sahne arkasında yalnızca `app/stages.py` içindeki 4 aşama görünür; araç başına adım ekleme) + `ajan/CLAUDE.md` tablosu + alt ajan `tools:` listesi. Yeni skill: `runtime.SKILLS` listesine de ekle.

- **Puanlar yardımcı bilgidir:** Rotten Tomatoes'un API'si yok; sayfa okunur (kullanıcının seçimi, RT koşulları
  otomatik okumayı yasaklıyor). İstekleri artırma, önbelleği kısaltma. Sayfa yapısı değişirse `parse_rt_page`
  boş döner ve uygulama puansız çalışmaya devam eder; hata `claude_stderr.log` dosyasına yazılır.
- **Platform dışı öneri** yalnızca kullanıcı ayarıdır (`platform_disi_oner`). Ajan bunu açıp kapatamaz.

## Ortam kurulumu

Yerelde Python 3.13, CI'da (`.github/workflows/tests.yml`) 3.12 kullanılır; kod ikisinde de çalışmalı.
`.venv` makineye özeldir: proje başka bilgisayara kopyalanırsa `.venv` ve `build\` silinip yeniden kurulur.

```powershell
py -3.13 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-build.txt   # çalışma + test + PyInstaller
```

## Build (.exe)

`exe-build-verify` skill'ini kullan (temizler, derler, `--self-test` ve pencere denetimi yapar).
Çıktı `dist\FilmAjani\` klasörüdür; spec dışına veri dosyası eklenirse `datas` listesine de ekle.
`app/selftest.py` Claude'a mesaj göndermeden bağlantıyı ve tüm araçları doğrular.

## Komutlar

```powershell
.venv\Scripts\python -m pytest -q                          # testler (Claude kullanmaz)
.venv\Scripts\python -m film_ajani.app                     # uygulamayı geliştirme modunda aç
$env:FILM_AJANI_DEBUG=1; .venv\Scripts\python -m film_ajani.app   # WebView geliştirici araçlarıyla
```

Gerçek ajanla yapılan her deneme kullanıcının Claude kullanım sınırından düşer. Arayüzsüz denemelerde
`SimulatedVoter` ve örnek veri (`MockSource`) kullan.
