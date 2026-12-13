"""Film Ajanı masaüstü arayüzü (pywebview + WebView2).

Arayüz `ui/` klasöründeki HTML/CSS/JS'tir. Python tarafı iki yönlü bir köprüdür:
- JS → Python: `window.pywebview.api.<metot>` (aşağıdaki `Bridge` sınıfı)
- Python → JS: `FA.on(tür, veri)`; olaylar tek bir iş parçacığından sırayla gönderilir.

Akış: açılış → Claude hesabı aranır → bulunursa ajan başlar → sohbet.
Oylama (insan onayı) arayüzde yapılır; izleme listesi arka planda takip edilir.
"""

from __future__ import annotations

import itertools
import json
import os
import queue
import threading
from concurrent.futures import Future
from typing import Any

import webview

from ..genres import GENRE_NAMES
from ..memory import Memory
from ..tools import MAX_VOTING_ROUNDS
from ..watcher import check_watchlist
from . import paths
from .account import check_account, find_cli, open_login
from .runtime import AgentRuntime, make_source
from .stages import StageTracker

WATCH_INTERVAL_S = 6 * 60 * 60  # izleme listesi: 6 saatte bir
PLATFORMS = ["Netflix", "Amazon Prime Video", "Disney Plus", "HBO Max", "MUBI", "Apple TV Plus"]
# JS'e yalnızca arayüzün kullandığı olaylar gider; araç çıktıları büyük olabilir.
FORWARD_OUTPUT = {"grup_oylamasi", "alternatifleri_goster"}


DEMO_MEMBERS = [
    {"ad": "Ayşe", "sevdigi_turler": ["komedi", "gizem"], "sevmedigi_turler": ["korku"], "platformlar": ["Netflix"]},
    {"ad": "Mehmet", "sevdigi_turler": ["bilim kurgu", "aksiyon"], "sevmedigi_turler": [], "platformlar": ["Netflix", "HBO Max"]},
    {"ad": "Zeynep", "sevdigi_turler": ["dram", "gizem"], "sevmedigi_turler": ["animasyon"], "platformlar": ["Amazon Prime Video"]},
]


class GUIVoter:
    """Oylamayı arayüzde yapar. Ajanın veritabanı iş parçacığından çağrılır ve oylar gelene kadar bekler."""

    def __init__(self, app: "FilmAjaniApp") -> None:
        self.app = app

    def __call__(self, uyeler: list[str], adaylar: list[dict]) -> dict[str, dict]:
        return self.app.request_vote(uyeler, adaylar).result()


class FilmAjaniApp:
    """Uygulama durumu. JS'e açılmaz (pywebview yalnızca Bridge'i görür)."""

    def __init__(self) -> None:
        self.settings = paths.load_settings()
        self.runtime: AgentRuntime | None = None
        self.window: Any = None
        self.votes: dict[int, Future] = {}
        self._vote_ids = itertools.count(1)
        self.stages = StageTracker()
        self._out: queue.Queue = queue.Queue()
        self._closing = False
        self._watch_timer: threading.Timer | None = None
        self.stderr_log = paths.data_dir() / "kayitlar" / "claude_stderr.log"
        self.stderr_log.parent.mkdir(parents=True, exist_ok=True)
        threading.Thread(target=self._dispatch, name="film-ui", daemon=True).start()

    # --- Python → JS ------------------------------------------------------------
    def post(self, kind: str, data: dict | None = None) -> None:
        """Herhangi bir iş parçacığından arayüze olay gönderir (çalışma zamanının emit'i)."""
        data = data or {}
        if kind == "debug":
            self._log(data.get("text", ""))
            return
        if kind == "init":
            return
        stages = self.stages.advance(kind, data)
        if kind == "tool_call":
            data = {"name": data.get("name")}  # yalnızca sohbetteki "şu an ne yapılıyor" satırı için
        if kind == "ready":
            data = {**data, "tmdb": self._tmdb_set(), "model": self.settings.get("model") or "sonnet"}
        if kind == "blocked":
            self._log(f"izin verilmeyen araç engellendi: {data.get('name')}")
            return
        if kind == "tool_result" and data.get("is_error"):
            self._log(f"araç hatası ({data.get('name')}): {str(data.get('output'))[:300]}")
        # Araç sonuçlarından yalnızca sohbette kart çizenler JS'e gider
        if kind != "tool_result" or (not data.get("is_error") and data.get("name") in FORWARD_OUTPUT):
            self._out.put((kind, data))
        for stage in stages:
            self._out.put(("stage", {"asama": stage}))

    def _dispatch(self) -> None:
        while True:
            kind, data = self._out.get()
            if self.window is None or self._closing:
                continue
            payload = json.dumps(data, ensure_ascii=False, default=str)
            try:
                self.window.evaluate_js(f"window.FA && FA.on({json.dumps(kind)}, {payload})")
            except Exception as exc:  # pencere kapanırken vb.
                self._log(f"arayüz olayı gönderilemedi ({kind}): {exc}")

    def _log(self, text: str) -> None:
        try:
            with self.stderr_log.open("a", encoding="utf-8") as f:
                f.write(text.rstrip() + "\n")
        except OSError:
            pass

    def _tmdb_set(self) -> bool:
        return bool((self.settings.get("tmdb_api_key") or "").strip())

    # --- Ajan ---------------------------------------------------------------------
    def start_runtime(self) -> None:
        if self.runtime is not None:
            return
        try:
            self.runtime = AgentRuntime(
                workspace=paths.prepare_workspace(),
                db_file=paths.db_path(),
                log_file=paths.log_path(),
                settings=self.settings,
                voter=GUIVoter(self),
                emit=self.post,
                cli_path=find_cli(),
            )
            self.runtime.start().result(timeout=180)
        except Exception as exc:
            self.runtime = None
            self.post("fatal", {"text": f"{type(exc).__name__}: {exc}"})
            return
        self._schedule_watch(2)

    def request_vote(self, uyeler: list[str], adaylar: list[dict]) -> Future:
        fut: Future = Future()
        if self._closing:
            fut.set_result({})
            return fut
        vid = next(self._vote_ids)
        self.votes[vid] = fut
        self.post("vote_request", {"id": vid, "tur": self.runtime.voting_round, "toplam_tur": MAX_VOTING_ROUNDS, "uyeler": uyeler, "adaylar": adaylar})
        return fut

    def new_session(self, note: str = "") -> None:
        if not self.runtime:
            return

        def finished(f: Future) -> None:
            if f.exception():
                self.post("error", {"text": f"Yeni oturum açılamadı: {f.exception()}"})
            self.post("session", {"note": note, "model": self.settings.get("model") or "sonnet"})

        self.runtime.new_session().add_done_callback(finished)

    # --- İzleme listesi takibi (uzun süreli görev) ------------------------------------
    def _schedule_watch(self, delay: float) -> None:
        if self._closing:
            return
        self._watch_timer = threading.Timer(delay, self._check_watch)
        self._watch_timer.daemon = True
        self._watch_timer.start()

    def _check_watch(self) -> None:
        mem = Memory(paths.db_path())
        try:
            arrived = check_watchlist(mem, make_source(self.settings), lambda e: self.post("watch_arrived", e))
            self.post("watch_checked", {"gelen": len(arrived)})
            if arrived and self.window is not None:
                try:
                    self.window.restore()
                except Exception:
                    pass
        except Exception as exc:
            self._log(f"izleme listesi kontrolü: {exc}")
        finally:
            mem.close()
            self._schedule_watch(WATCH_INTERVAL_S)

    # --- Kapanış --------------------------------------------------------------------
    def on_closing(self) -> None:
        self._closing = True
        if self._watch_timer:
            self._watch_timer.cancel()
        for fut in self.votes.values():  # oy bekleyen iş parçacığı takılı kalmasın
            if not fut.done():
                fut.set_result({})
        if self.runtime:
            threading.Thread(target=self.runtime.shutdown, daemon=True).start()


class Bridge:
    """JS'in çağırabildiği metotlar. Her çağrı pywebview'in kendi iş parçacığında çalışır."""

    def __init__(self, app: FilmAjaniApp) -> None:
        self._app = app  # alt çizgili: pywebview JS'e açmaz

    # Açılış
    def account(self) -> dict:
        cli = find_cli()
        st = check_account(cli)
        return {"cli": bool(cli), "found": st.found, "plan": st.plan, "method": st.method, "message": st.message}

    def login(self) -> bool:
        return open_login()

    def start(self) -> None:
        threading.Thread(target=self._app.start_runtime, daemon=True).start()

    # Sohbet
    def send(self, text: str) -> None:
        rt = self._app.runtime
        if rt and not rt.busy and text.strip():
            self._app.stages.reset()
            rt.send(text.strip())

    def stop(self) -> None:
        if self._app.runtime:
            self._app.runtime.interrupt()

    def new_session(self) -> None:
        self._app.new_session()

    def vote(self, vote_id: int, oylar: dict) -> None:
        fut = self._app.votes.pop(int(vote_id), None)
        if fut and not fut.done():
            fut.set_result({u: {"secim": v.get("secim"), "yorum": v.get("yorum") or ""} for u, v in oylar.items()})

    # Hafıza
    def side(self) -> dict | None:
        rt = self._app.runtime
        if not rt:
            return None

        def read(reg) -> dict:
            mem = reg.memory
            return {"uyeler": [mem.get_member(a) for a in mem.list_members()], "izleme": mem.pending_watchlist()}

        return rt.run_db(read).result(timeout=15)

    def catalog(self) -> dict:
        return {"genres": sorted(set(GENRE_NAMES.values()) - {"tv filmi"}), "platforms": PLATFORMS}

    def member(self, name: str) -> dict | None:
        rt = self._app.runtime
        return rt.run_db(lambda reg: reg.memory.get_member(name)).result(timeout=10) if rt else None

    def save_member(self, name: str, likes: list, dislikes: list, platforms: list) -> dict:
        rt = self._app.runtime
        name = (name or "").strip()
        if not rt or not name:
            return {"error": "Bir ad yazın."}
        if rt.busy:
            return {"error": "Ajan çalışırken kişiler düzenlenemez."}
        if set(likes) & set(dislikes):
            return {"error": "Bir tür hem sevilen hem sevilmeyen olamaz."}
        rt.run_db(lambda reg: reg.memory.upsert_member(name, likes, dislikes, platforms)).result(timeout=10)
        return {"ok": True}

    def delete_member(self, name: str) -> dict:
        rt = self._app.runtime
        name = (name or "").strip()
        if not rt or not name:
            return {"error": "Kişi bulunamadı."}
        if rt.busy:
            return {"error": "Ajan çalışırken kişiler silinemez."}
        ok = rt.run_db(lambda reg: reg.memory.delete_member(name)).result(timeout=10)
        return {"ok": True} if ok else {"error": "Kişi bulunamadı."}

    def add_demo(self) -> bool:
        rt = self._app.runtime
        if not rt:
            return False

        def add(reg) -> None:
            for m in DEMO_MEMBERS:
                reg.memory.upsert_member(**m)

        rt.run_db(add).result(timeout=10)
        return True

    # Ayarlar
    def settings(self) -> dict:
        key = (self._app.settings.get("tmdb_api_key") or "").strip()
        return {
            "tmdb_set": bool(key),
            "tmdb_hint": f"…{key[-4:]}" if len(key) > 8 else "kayıtlı",  # anahtarın tamamı arayüze gönderilmez
            "model": self._app.settings.get("model") or "sonnet",
            "platform_disi": bool(self._app.settings.get("platform_disi_oner")),
            "data_dir": str(paths.data_dir()),
        }

    def save_settings(self, tmdb_key: str | None, model: str, platform_disi: bool | None = None) -> dict:
        app = self._app
        old = app.settings
        new = dict(old)
        if tmdb_key is not None:  # None: değiştirilmedi
            new["tmdb_api_key"] = tmdb_key.strip()
        if model in ("sonnet", "opus", "haiku"):
            new["model"] = model
        if platform_disi is not None:
            new["platform_disi_oner"] = bool(platform_disi)
        app.settings = new
        paths.save_settings(new)
        changed = any(old.get(k) != new.get(k) for k in ("tmdb_api_key", "model", "platform_disi_oner"))
        rt = app.runtime
        if rt and changed and not rt.busy:
            rt.settings = new
            def apply(reg) -> None:
                reg.source = make_source(new)
                reg.platform_disi = bool(new.get("platform_disi_oner"))

            rt.run_db(apply).result(timeout=10)
            app.new_session("Ayarlar kaydedildi, yeni oturum açıldı")
            return {"tmdb_set": app._tmdb_set(), "restarted": True}
        return {"tmdb_set": app._tmdb_set(), "restarted": False}

    def open_data_dir(self) -> None:
        os.startfile(paths.data_dir())  # noqa: S606 (yalnızca kendi veri klasörümüz)


def _ui_index() -> str:
    return str(paths.resource_dir() / "film_ajani" / "app" / "ui" / "index.html")


def run(debug: bool = False) -> None:
    from .account import use_subscription_only

    use_subscription_only()
    app = FilmAjaniApp()
    window = webview.create_window(
        "Film Ajanı",
        url=_ui_index(),
        js_api=Bridge(app),
        width=1280,
        height=820,
        min_size=(980, 640),
        background_color="#0e0f12",
        text_select=True,
    )
    app.window = window
    window.events.closing += app.on_closing
    webview.start(
        gui="edgechromium",
        http_server=True,
        debug=debug or bool(os.environ.get("FILM_AJANI_DEBUG")),
        private_mode=True,
        icon=str(paths.resource_dir() / "film_ajani" / "app" / "film.ico"),
    )
