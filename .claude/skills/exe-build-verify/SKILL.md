---
name: exe-build-verify
description: FilmAjani.exe'yi temiz derler ve çalıştığını doğrular. Kullanıcı exe, build, paketleme veya sürüm istediğinde; FilmAjani.spec, requirements*.txt, masaustu.py veya paketlenen dosyalar (ajan/, ui/) değiştiğinde kullan.
---

# Exe derle ve doğrula

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_SKILL_DIR}/scripts/build-verify.ps1"
```

Betik `dist\` ve `build\` klasörlerini siler, derler, `--self-test` çalıştırır ve pencerenin açıldığını denetler.
Gerçek Claude mesajı göndermez.

- Çıkış 0: başarılı.
- Çıkış 1: kök nedeni düzelt, betiği tekrar çalıştır.
- Çıkış 3: **3 başarısız deneme doldu. Tekrar deneme**, kullanıcıya son hatayı bildir.
  Sayaç yalnızca kullanıcı isterse `-Reset` ile sıfırlanır.

Hata alırsan: [references/troubleshooting.md](references/troubleshooting.md).
