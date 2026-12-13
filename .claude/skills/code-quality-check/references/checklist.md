# Tutarlılık listesi

**Yeni/değişen araç:** `tools.TOOL_SCHEMAS` + `_t_<ad>` · gerekirse `hooks.MAIN_AGENT_ONLY` ·
`ui/app.js` `TOOL_LABELS` · `ajan/CLAUDE.md` tablosu · alt ajan `tools:` listesi.

**Yeni uygulama skill'i:** `ajan/.claude/skills/<ad>/SKILL.md` · `runtime.SKILLS`.

**Yeni uygulama alt ajanı:** `ajan/.claude/agents/<ad>.md` (`maxTurns` zorunlu) · `hooks.SUBAGENTS`.

**Değişmezler:**
- `setting_sources=["project"]`, `strict_mcp_config=True`, `tools=["Agent","Skill"]` korunur.
- Kısıt kontrolü kodda (`constraints.py`, `tools.py`), prompt'a bırakılmaz.
- SQLite yalnızca `film-db` iş parçacığında.
- Sınırlar: `runtime.MAX_TURNS`, `tools.MAX_VOTING_ROUNDS`, alt ajan `maxTurns`, Stop hook'u tek uyarı.
- Kimlik bilgisi okunmaz; TMDB anahtarının tamamı JS'e gitmez.
