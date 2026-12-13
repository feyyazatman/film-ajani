# Derleme ve çalıştırma hataları

| Belirti | Neden / çözüm |
|---|---|
| `PermissionError` veya `dist` silinemiyor | `FilmAjani.exe` açık. Kullanıcıdan kapatmasını iste. |
| Self-test `ModuleNotFoundError` | `FilmAjani.spec` → `hiddenimports` / `collect_all`. |
| Self-test `ui` veya `ajan` dosyası yok | spec → `datas` listesine ekle. |
| Self-test hesap hatası | Claude Code girişi yok: kullanıcı `claude auth login` çalıştırmalı. |
| Self-test `film` sunucusu bağlı değil | `runtime._build_server` ve `tools.TOOL_SCHEMAS`. |
| Pencere başlığı "Unhandled exception" | `console=False`; ayrıntı hata kutusunda ve `%APPDATA%\FilmAjani\kayitlar\`. |

Çıktı: `dist\FilmAjani\` (klasör halinde, exe tek başına taşınmaz).
