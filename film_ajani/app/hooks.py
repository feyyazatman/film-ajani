"""Ajanın hook'ları: Claude Code yaşam döngüsüne bağlanan Python fonksiyonları.

| Olay              | Hook               | Ne yapar                                                          |
|-------------------|--------------------|-------------------------------------------------------------------|
| PreToolUse        | arac_bekcisi       | Yalnızca film araçlarına izin verir; alt ajanlar oylama/profil işine karışamaz |
| PostToolUse       | arac_gunlugu       | Her araç çağrısını arayüze ve günlük dosyasına yazar             |
| PostToolUseFailure| arac_hatasi        | Başarısız araç çağrısını arayüzde gösterir                       |
| UserPromptSubmit  | hafiza_baglami     | Her mesaja tarih, kayıtlı kişiler ve izleme listesi özetini ekler |
| Stop              | uzlasma_kontrolu   | Alt ajan bitmeden, ya da uzlaşma yokken ve oylama hakkı varken ajanın sessizce bitirmesini engeller |
| SubagentStart/Stop| alt_ajan_izleyici  | Alt ajanların çalıştığını arayüzde gösterir                      |
"""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable

from claude_agent_sdk import HookMatcher

MCP_PREFIX = "mcp__film__"
ALLOWED_BUILTINS = {"Agent", "Task", "Skill"}
# Alt ajanlar yalnızca arama/doğrulama yapar; insan onayı ve hafıza yazma ana ajanındır.
MAIN_AGENT_ONLY = {"grup_oylamasi", "uye_profili_guncelle", "tercih_kaydet", "izleme_listesine_ekle",
                   "oturum_kisitlarini_ayarla", "alternatifleri_goster"}
SUBAGENTS = {"film-arastirmaci", "uzlasma-analisti"}

Emit = Callable[[str, dict], None]
RunDb = Callable[[Callable[[], Any]], Awaitable[Any]]


def _deny(reason: str) -> dict:
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                   "permissionDecision": "deny",
                                   "permissionDecisionReason": reason}}


def short_name(tool_name: str) -> str:
    return tool_name.removeprefix(MCP_PREFIX)


class AgentHooks:
    def __init__(self, emit: Emit, run_db: RunDb, registry_getter: Callable[[], Any], log_file: Path) -> None:
        self.emit = emit
        self.run_db = run_db
        self.registry = registry_getter
        self.log_file = log_file
        self.turn_vote_start = 0  # bu kullanıcı mesajı başladığında kaç oylama yapılmıştı

    # --- PreToolUse ---------------------------------------------------------
    async def arac_bekcisi(self, inp: dict, tool_use_id: str | None, ctx: Any) -> dict:
        name = inp.get("tool_name", "")
        agent = inp.get("agent_type")
        if not (name.startswith(MCP_PREFIX) or name in ALLOWED_BUILTINS):
            self.emit("blocked", {"name": name, "agent": agent})
            return _deny(f"{name} bu uygulamada kapalı. Yalnızca film araçlarını kullan.")
        if agent and short_name(name) in MAIN_AGENT_ONLY:
            return _deny(f"{short_name(name)} yalnızca ana ajan tarafından çağrılabilir. Sonucunu ana ajana bildir.")
        if name in ("Agent", "Task"):
            args = dict(inp.get("tool_input") or {})
            kind = args.get("subagent_type")
            if kind not in SUBAGENTS:
                return _deny(f"Yalnızca şu alt ajanlar kullanılabilir: {', '.join(sorted(SUBAGENTS))}.")
            if args.get("run_in_background"):
                # Sonuç oylamadan önce gerekli: alt ajan her zaman ön planda çalışır ve beklenir.
                args["run_in_background"] = False
                return {"hookSpecificOutput": {"hookEventName": "PreToolUse",
                                               "permissionDecision": "allow",
                                               "updatedInput": args}}
        if name.startswith(MCP_PREFIX):
            self.emit("tool_call", {"name": short_name(name), "input": inp.get("tool_input", {}), "agent": agent})
        return {}

    # --- PostToolUse --------------------------------------------------------
    async def arac_gunlugu(self, inp: dict, tool_use_id: str | None, ctx: Any) -> dict:
        name = inp.get("tool_name", "")
        if not name.startswith(MCP_PREFIX):
            return {}
        output = _tool_text(inp.get("tool_response"))
        is_error = '"hata"' in output[:40]
        self.emit("tool_result", {"name": short_name(name), "output": output, "is_error": is_error,
                                  "agent": inp.get("agent_type")})
        record = {
            "zaman": datetime.now().isoformat(timespec="seconds"),
            "arac": short_name(name),
            "ajan": inp.get("agent_type") or "ana",
            "girdi": inp.get("tool_input"),
            "hata": is_error,
            "sure_ms": inp.get("duration_ms"),
        }
        try:
            with self.log_file.open("a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False, default=str) + "\n")
        except OSError:
            pass
        return {}

    async def arac_hatasi(self, inp: dict, tool_use_id: str | None, ctx: Any) -> dict:
        name = inp.get("tool_name", "")
        if name.startswith(MCP_PREFIX):
            self.emit("tool_result", {"name": short_name(name), "output": str(inp.get("error", "")),
                                      "is_error": True, "agent": inp.get("agent_type")})
        return {}

    # --- UserPromptSubmit ---------------------------------------------------
    async def hafiza_baglami(self, inp: dict, tool_use_id: str | None, ctx: Any) -> dict:
        def snapshot() -> str:
            reg = self.registry()
            mem = reg.memory
            # Karar verildikten ya da turlar bittikten sonraki mesaj yeni istektir: eski kurallar silinir
            closed = reg.begin_user_message()
            uyeler = []
            for ad in mem.list_members():
                p = mem.get_member(ad) or {}
                uyeler.append(
                    f"{ad} (sever: {', '.join(p.get('sevdigi_turler') or []) or '-'}; "
                    f"sevmez: {', '.join(p.get('sevmedigi_turler') or []) or '-'}; "
                    f"platform: {', '.join(p.get('platformlar') or []) or '?'})"
                )
            bekleyen = [w["baslik"] for w in mem.pending_watchlist()]
            self.turn_vote_start = len(reg.vote_log)
            satirlar = [
                f"Bugün: {datetime.now():%d.%m.%Y %A}.",
                "Kayıtlı kişiler: " + ("; ".join(uyeler) if uyeler else "henüz yok") + ".",
            ]
            if bekleyen:
                satirlar.append("İzleme listesinde bekleyen: " + ", ".join(bekleyen) + ".")
            if closed:
                satirlar.append("Önceki istek kapandı, kuralları (süre, yıl, tür, platform) silindi. Kullanıcı açıkça "
                                "istemedikçe onları yeni aramaya taşıma.")
            if reg.session.ayarlandi:
                satirlar.append("Açık oturum: " + json.dumps(reg.session.to_dict(), ensure_ascii=False))
            return "\n".join(satirlar)

        context = await self.run_db(snapshot)
        return {"hookSpecificOutput": {"hookEventName": "UserPromptSubmit", "additionalContext": context}}

    # --- Stop ---------------------------------------------------------------
    async def uzlasma_kontrolu(self, inp: dict, tool_use_id: str | None, ctx: Any) -> dict:
        if inp.get("stop_hook_active"):
            return {}  # bir kez uyardık; döngüye sokma
        if inp.get("background_tasks"):
            return {"decision": "block",
                    "reason": "Bir alt ajan hâlâ çalışıyor. Sonucunu bekle ve işi bitir; kullanıcıya yarım cevap verme."}
        reg = self.registry()
        turn_votes = reg.vote_log[self.turn_vote_start:]
        if not turn_votes:
            return {}
        last = turn_votes[-1]
        last_msg = (inp.get("last_assistant_message") or "").strip()
        if last.get("uzlasma") or last.get("kalan_tur", 0) <= 0 or last_msg.endswith("?"):
            return {}
        self.emit("hook", {"text": "Uzlaşma çıkmadı, ajan yeni adaylarla devam ediyor"})
        return {
            "decision": "block",
            "reason": (
                "Son oylamada uzlaşma çıkmadı ve grubun oylama turu var. Önceki metnin gösterilmeyecek; son mesajın tek başına eksiksiz olsun. Yorumlara göre (gerekirse uzlasma-analisti ile) "
                "yeni adaylar bulup tekrar oylat; ya da kullanıcıya nasıl devam etmek istediğini sor."
            ),
        }

    # --- SubagentStart / SubagentStop ---------------------------------------
    async def alt_ajan_basladi(self, inp: dict, tool_use_id: str | None, ctx: Any) -> dict:
        self.emit("subagent", {"agent": inp.get("agent_type"), "state": "start"})
        return {}

    async def alt_ajan_bitti(self, inp: dict, tool_use_id: str | None, ctx: Any) -> dict:
        self.emit("subagent", {"agent": inp.get("agent_type"), "state": "stop"})
        return {}

    def as_options(self) -> dict:
        return {
            "PreToolUse": [HookMatcher(hooks=[self.arac_bekcisi])],
            "PostToolUse": [HookMatcher(hooks=[self.arac_gunlugu])],
            "PostToolUseFailure": [HookMatcher(hooks=[self.arac_hatasi])],
            "UserPromptSubmit": [HookMatcher(hooks=[self.hafiza_baglami])],
            "Stop": [HookMatcher(hooks=[self.uzlasma_kontrolu])],
            "SubagentStart": [HookMatcher(hooks=[self.alt_ajan_basladi])],
            "SubagentStop": [HookMatcher(hooks=[self.alt_ajan_bitti])],
        }


def _tool_text(resp: Any) -> str:
    """MCP araç cevabından metni çıkarır (liste/sözlük/metin biçimleri)."""
    if isinstance(resp, str):
        return resp
    if isinstance(resp, dict):
        if "content" in resp:
            return _tool_text(resp["content"])
        if "text" in resp:
            return str(resp["text"])
    if isinstance(resp, list):
        return "\n".join(_tool_text(x) for x in resp)
    return json.dumps(resp, ensure_ascii=False, default=str)
