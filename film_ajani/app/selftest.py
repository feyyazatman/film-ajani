"""Paketlenmiş uygulamanın penceresiz öz denetimi: `FilmAjani.exe --self-test sonuc.json`.

Gerçek açılış yolunu yürütür (kaynaklar, çalışma klasörü, veritabanı, hesap, Claude Code bağlantısı, `film`
MCP sunucusu) ama Claude'a mesaj göndermez; kullanım sınırından düşmez.
"""

from __future__ import annotations

import asyncio
import json
import traceback
from pathlib import Path

from ..tools import TOOL_SCHEMAS
from . import paths
from .account import check_account, find_cli, use_subscription_only
from .hooks import SUBAGENTS
from .runtime import AgentRuntime


def run_selftest(out_file: str) -> int:
    result: dict = {"ok": False, "adimlar": []}
    runtime: AgentRuntime | None = None

    def step(name: str, ok: bool, detail: str = "") -> None:
        result["adimlar"].append({"ad": name, "ok": ok, "ayrinti": detail})
        if not ok:
            raise RuntimeError(f"{name}: {detail}")

    try:
        use_subscription_only()
        ui = paths.resource_dir() / "film_ajani" / "app" / "ui"
        missing = [n for n in ("index.html", "app.js", "app.css") if not (ui / n).exists()]
        step("arayuz_dosyalari", not missing, ", ".join(missing))

        import webview.platforms.edgechromium  # noqa: F401  (pythonnet + WebView2 paketlendi mi)

        step("webview", True)

        cli = find_cli()
        account = check_account(cli)
        step("hesap", account.found, account.message or account.summary)

        runtime = AgentRuntime(
            workspace=paths.prepare_workspace(),
            db_file=paths.db_path(),
            log_file=paths.log_path(),
            settings=paths.load_settings(),
            voter=lambda uyeler, adaylar: {},
            emit=lambda kind, data: None,
            cli_path=cli,
        )
        runtime.start().result(timeout=120)
        step("claude_baglantisi", True)

        async def status() -> dict:
            for _ in range(30):  # sunucu bağlantısı için en fazla 15 sn
                found = await runtime._client.get_mcp_status()
                film = next((s for s in found["mcpServers"] if s["name"] == "film"), {})
                if film.get("status") not in (None, "pending"):  # ilk anda liste boş olabilir
                    return film
                await asyncio.sleep(0.5)
            return film

        film = runtime._submit(status()).result(timeout=60)
        count = len(film.get("tools") or [])
        step("film_araclari", film.get("status") == "connected" and count == len(TOOL_SCHEMAS),
             f"durum={film.get('status')} arac={count}/{len(TOOL_SCHEMAS)}")

        info = runtime._submit(runtime._client.get_server_info()).result(timeout=30) or {}
        agents = {a.get("name") for a in info.get("agents", [])}
        step("alt_ajanlar", SUBAGENTS <= agents, ", ".join(sorted(SUBAGENTS - agents)))

        members = runtime.run_db(lambda reg: reg.memory.list_members()).result(timeout=15)
        step("veritabani", True, f"{len(members)} kayitli kisi")
        result["ok"] = True
    except Exception:
        result["hata"] = traceback.format_exc()
    finally:
        if runtime is not None:
            runtime.shutdown()
        Path(out_file).write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0 if result["ok"] else 1
