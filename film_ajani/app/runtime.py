"""Ajan çalışma zamanı: Claude Agent SDK oturumunu arka plan iş parçacığında yürütür.

- Claude'a bağlantıyı bilgisayardaki Claude Code kurar; hesap bilgisine bu kod dokunmaz.
- Film araçları süreç içi bir MCP sunucusu (`film`) olarak verilir; hepsi tek bir veritabanı
  iş parçacığında çalışır (SQLite bağlantısı iş parçacığına bağlıdır).
- CLAUDE.md, skill'ler ve alt ajanlar `ajan/` çalışma klasöründen yüklenir.
"""

from __future__ import annotations

import asyncio
import threading
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    ResultMessage,
    SystemMessage,
    TextBlock,
    create_sdk_mcp_server,
    tool,
)

from ..memory import Memory
from ..sources import MockSource, MovieSource, TMDBSource
from ..sources.ratings import Ratings
from ..tools import TOOL_SCHEMAS, ToolRegistry
from ..voting import Voter
from .hooks import AgentHooks

def _hide_child_consoles() -> None:
    """Windows'ta penceresiz exe'den başlatılan Claude Code'un boş bir konsol penceresi açmasını önler.

    SDK süreci anyio.open_process ile başlatır ve creationflags vermez; burada varsayılanı
    CREATE_NO_WINDOW yapıyoruz (yalnızca bu uygulamanın süreci etkilenir).
    """
    import subprocess
    import sys

    import anyio

    if sys.platform != "win32" or getattr(anyio.open_process, "_film_ajani", False):
        return
    original = anyio.open_process

    async def open_process(*args, **kwargs):
        kwargs.setdefault("creationflags", subprocess.CREATE_NO_WINDOW)
        return await original(*args, **kwargs)

    open_process._film_ajani = True  # type: ignore[attr-defined]
    anyio.open_process = open_process


_hide_child_consoles()

# Bir kullanıcı mesajında ana ajanın en fazla tur sayısı; aşılırsa SDK döngüyü keser (error_max_turns).
MAX_TURNS = 40
SKILLS = ["grup-film-secimi", "izleme-listesi", "hafiza-ve-profil", "film-festivalleri"]
SYSTEM_PROMPT = (
    "Sen Film Ajanı'sın: bir grubun birlikte izleyeceği filmi bulmasına yardım eden bir masaüstü uygulamasının "
    "ajanısın. Çalışma kuralların CLAUDE.md'de; iş akışları skill'lerde. Yalnızca `film` sunucusunun araçlarını, "
    "skill'leri ve alt ajanları kullanabilirsin. Kullanıcıyla Türkçe konuş."
)

Emit = Callable[[str, dict], None]


def make_source(settings: dict) -> MovieSource:
    key = (settings.get("tmdb_api_key") or "").strip()
    region = settings.get("bolge") or "TR"
    return TMDBSource(key, region=region) if key else MockSource(region=region)


class AgentRuntime:
    def __init__(
        self,
        workspace: Path,
        db_file: Path,
        log_file: Path,
        settings: dict,
        voter: Voter,
        emit: Emit,
        cli_path: str | None = None,
    ) -> None:
        self.workspace = workspace
        self.db_file = db_file
        self.settings = settings
        self.voter = voter
        self.emit = emit
        self.cli_path = cli_path
        self._db = ThreadPoolExecutor(max_workers=1, thread_name_prefix="film-db")
        self._registry: ToolRegistry | None = None
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, name="film-ajan", daemon=True)
        self._client: ClaudeSDKClient | None = None
        self.hooks = AgentHooks(emit, self._run_db, lambda: self._registry, log_file)
        self.busy = False

    # --- Veritabanı iş parçacığı ---------------------------------------------
    def _init_registry(self) -> None:
        self.ratings = Ratings(self.db_file.parent / "puanlar.db", log=lambda m: self.emit("debug", {"text": m}))
        self._registry = ToolRegistry(source=make_source(self.settings), memory=Memory(self.db_file), voter=self.voter,
                                      ratings=self.ratings, platform_disi=bool(self.settings.get("platform_disi_oner")))
        # IMDb puan dosyası (~9 MB) haftada bir arka planda yenilenir; ajanı bekletmez
        threading.Thread(target=self.ratings.refresh_imdb, name="imdb-puanlari", daemon=True).start()

    async def _run_db(self, fn: Callable[[], Any]) -> Any:
        return await asyncio.get_running_loop().run_in_executor(self._db, fn)

    # --- Araçlar -------------------------------------------------------------
    def _build_server(self):
        tools = []
        for schema in TOOL_SCHEMAS:
            name = schema["name"]

            async def handler(args: dict, _name: str = name) -> dict:
                output, is_error = await self._run_db(lambda: self._registry.execute(_name, dict(args)))
                return {"content": [{"type": "text", "text": output}], "is_error": is_error}

            tools.append(tool(name, schema["description"], schema["input_schema"])(handler))
        return create_sdk_mcp_server(name="film", version="1.0.0", tools=tools)

    def _options(self) -> ClaudeAgentOptions:
        allowed = [f"mcp__film__{s['name']}" for s in TOOL_SCHEMAS] + ["Agent", "Task"]
        return ClaudeAgentOptions(
            system_prompt=SYSTEM_PROMPT,
            cwd=str(self.workspace),
            setting_sources=["project"],  # yalnızca ajan/ klasörü: kullanıcının kendi CLAUDE.md ve hook'ları yüklenmez
            tools=["Agent", "Skill"],      # yerleşik araçlardan yalnızca alt ajan ve skill
            skills=SKILLS,
            allowed_tools=allowed,
            permission_mode="dontAsk",
            max_turns=MAX_TURNS,
            mcp_servers={"film": self._build_server()},
            strict_mcp_config=True,       # bilgisayardaki başka MCP sunucuları (e-posta vb.) bağlanmaz
            model=self.settings.get("model") or "sonnet",
            hooks=self.hooks.as_options(),
            cli_path=self.cli_path,
            env={
                "ENABLE_CLAUDEAI_MCP_SERVERS": "false",      # claude.ai bağlayıcıları (Gmail vb.) yüklenmez
                "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1",  # alt ajanlar ön planda: sonuç beklenir
            },
            stderr=lambda line: self.emit("debug", {"text": line}),
        )

    # --- Yaşam döngüsü ----------------------------------------------------------
    def start(self) -> Future:
        self._thread.start()
        self._db.submit(self._init_registry).result()
        return self._submit(self._connect())

    def _submit(self, coro) -> Future:
        return asyncio.run_coroutine_threadsafe(coro, self._loop)

    async def _connect(self) -> None:
        self._client = ClaudeSDKClient(options=self._options())
        await self._client.connect()
        self.emit("ready", {})

    def send(self, text: str) -> Future:
        return self._submit(self._send(text))

    async def _send(self, text: str) -> None:
        self.busy = True
        pending = ""  # yalnızca son metin gösterilir: ara metinler ve Stop hook'u öncesi taslak atılır
        try:
            if self._client is None:
                await self._connect()
            await self._client.query(text)
            async for msg in self._client.receive_response():
                if isinstance(msg, AssistantMessage) and msg.parent_tool_use_id is None:
                    parts = [b.text.strip() for b in msg.content if isinstance(b, TextBlock) and b.text.strip()]
                    pending = "\n\n".join(parts) or pending
                    if msg.error:
                        self.emit("error", {"text": f"Claude hatası: {msg.error}"})
                elif isinstance(msg, SystemMessage) and msg.subtype == "init":
                    self.emit("init", msg.data)
                elif isinstance(msg, ResultMessage):
                    if msg.subtype == "error_max_turns":
                        self.emit("error", {"text": f"Ajan bu istek için tur sınırına ({MAX_TURNS}) ulaştı ve durdu. "
                                                    "İsteği daraltıp tekrar deneyebilirsiniz."})
                    final = (msg.result or "").strip() or pending
                    if final:
                        self.emit("assistant", {"text": final})
                    pending = ""
                    self.emit("done", {"turns": msg.num_turns, "is_error": msg.is_error,
                                       "subtype": msg.subtype, "sure_sn": round(msg.duration_ms / 1000, 1)})
        except Exception as exc:  # bağlantı/hesap hataları arayüze gider
            if pending:
                self.emit("assistant", {"text": pending})
            self.emit("error", {"text": f"{type(exc).__name__}: {exc}"})
            self.emit("done", {"is_error": True})
        finally:
            self.busy = False

    def new_session(self) -> Future:
        return self._submit(self._new_session())

    async def _new_session(self) -> None:
        if self._client is not None:
            await self._client.disconnect()
            self._client = None
        await self._run_db(lambda: self._registry.reset_session())
        await self._connect()

    def interrupt(self) -> Future:
        async def _interrupt():
            if self._client is not None:
                await self._client.interrupt()
        return self._submit(_interrupt())

    @property
    def voting_round(self) -> int:
        """Devam eden oylamanın tur numarası (arayüz kendi sayacını tutmaz)."""
        return self._registry.voting_rounds if self._registry else 0

    def run_db(self, fn: Callable[[ToolRegistry], Any]) -> Future:
        """Arayüzün hafızayı okuyup yazması için (aynı veritabanı iş parçacığında)."""
        return self._db.submit(lambda: fn(self._registry))

    def shutdown(self) -> None:
        async def _close():
            if self._client is not None:
                await self._client.disconnect()
        try:
            self._submit(_close()).result(timeout=10)
        except Exception:
            pass
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._db.submit(lambda: self._registry and self._registry.memory.close())
        self._db.shutdown(wait=False)
