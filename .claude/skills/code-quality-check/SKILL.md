---
name: code-quality-check
description: Film Ajanı kodunu doğrular (derleme kontrolü + pytest). film_ajani/, tests/ veya ajan/ altında bir dosya değiştirdikten sonra, iş bitti demeden önce ya da kullanıcı test, kalite kontrolü veya kod incelemesi istediğinde kullan.
---

# Kod kalite kontrolü

1. Çalıştır:
   ```powershell
   powershell -NoProfile -ExecutionPolicy Bypass -File "${CLAUDE_SKILL_DIR}/scripts/quality-check.ps1"
   ```
2. Başarısızsa kök nedeni düzelt ve tekrar çalıştır. **En fazla 3 deneme**; üçüncüde de geçmezse dur,
   son hatayı kullanıcıya bildir. Testi silerek veya gevşeterek geçirme.
3. Araç, skill, alt ajan veya hook değiştiyse [references/checklist.md](references/checklist.md) listesini uygula.

Bağımsız inceleme istenirse `code-reviewer`, yalnızca test sonucu gerekiyorsa `test-runner` alt ajanını kullan.
