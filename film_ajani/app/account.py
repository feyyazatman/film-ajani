"""Bilgisayardaki Claude hesabını bulma.

Kimlik bilgilerine hiç dokunulmaz: Claude Code'un kendi `claude auth status` komutu sorulur,
giriş de Claude Code'un kendi akışıyla (`claude auth login`) yapılır.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

# Uygulama abonelikle çalışır: bu değişkenler tanımlıysa Claude Code API faturalandırmasına geçer.
_API_ENV_VARS = ("ANTHROPIC_API_KEY", "ANTHROPIC_AUTH_TOKEN")

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_NEW_CONSOLE = getattr(subprocess, "CREATE_NEW_CONSOLE", 0)

_PLANS = {"pro": "Pro", "max": "Max", "ultra": "Ultra", "team": "Team", "enterprise": "Enterprise", "free": "Free"}


def use_subscription_only() -> None:
    """Bu süreçten başlayan Claude Code'un API anahtarıyla değil, hesap girişiyle çalışmasını sağlar."""
    for var in _API_ENV_VARS:
        os.environ.pop(var, None)


def find_cli() -> str | None:
    """Claude Agent SDK ile gelen Claude Code; yoksa bilgisayarda kurulu olan."""
    try:
        import claude_agent_sdk

        name = "claude.exe" if sys.platform == "win32" else "claude"
        bundled = Path(claude_agent_sdk.__file__).parent / "_bundled" / name
        if bundled.exists():
            return str(bundled)
    except ImportError:
        pass
    return shutil.which("claude")


@dataclass
class AccountStatus:
    found: bool
    plan: str | None = None
    method: str | None = None
    message: str = ""

    @property
    def summary(self) -> str:
        if not self.found:
            return "Claude hesabı bulunamadı"
        return f"Claude hesabınız bulundu · {self.plan or self.method or 'giriş yapılmış'}"


def check_account(cli: str | None = None, timeout: float = 45) -> AccountStatus:
    cli = cli or find_cli()
    if not cli:
        return AccountStatus(False, message="Claude Code bulunamadı. Uygulama paketi eksik olabilir.")
    try:
        proc = subprocess.run(
            [cli, "auth", "status", "--json"],
            capture_output=True, text=True, encoding="utf-8", errors="replace",
            timeout=timeout, creationflags=_NO_WINDOW,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        return AccountStatus(False, message=f"Claude Code çalıştırılamadı: {exc}")
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        return AccountStatus(False, message="Claude Code'dan beklenmeyen cevap geldi.")

    # Yalnızca gereken alanlar okunur; e-posta ve kurum bilgileri saklanmaz.
    if not data.get("loggedIn"):
        return AccountStatus(False, message="Bu bilgisayarda Claude'a giriş yapılmamış.")
    plan = _PLANS.get(str(data.get("subscriptionType") or "").lower())
    method = data.get("authMethod")
    status = AccountStatus(True, plan=plan, method=method)
    if method and method != "claude.ai":
        status.message = (
            f"Giriş yöntemi '{method}'. Bu yöntem Claude aboneliğinizden değil, ayrı faturalandırılabilir."
        )
    return status


def open_login(cli: str | None = None) -> bool:
    """Claude Code'un kendi giriş ekranını yeni bir pencerede açar (tarayıcıda onay istenir)."""
    cli = cli or find_cli()
    if not cli:
        return False
    subprocess.Popen([cli, "auth", "login"], creationflags=_NEW_CONSOLE)
    return True
