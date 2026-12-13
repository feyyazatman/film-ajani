"""Geliştirici hook'ları (.claude/hooks) ve döngü sınırları. Hook testleri Windows ister."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
windows = pytest.mark.skipif(sys.platform != "win32", reason="PowerShell hook'u")


def _guard(command: str) -> bool:
    """True: hook komutu engelledi."""
    proc = subprocess.run(
        ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
         str(ROOT / ".claude" / "hooks" / "block-destructive.ps1")],
        input=json.dumps({"tool_name": "PowerShell", "tool_input": {"command": command}}),
        capture_output=True, text=True, timeout=30,
    )
    return proc.returncode == 2 or '"deny"' in proc.stdout


@windows
@pytest.mark.parametrize("command", [
    r"Remove-Item -Recurse -Force C:\ ",
    r"Remove-Item -Recurse -Force .git",
    r"rm -rf /",
    r"rd /s /q ..\film-ajani",
    r"Remove-Item -Recurse dist, tests",
    r"Get-ChildItem . | Remove-Item -Recurse -Force",
    r"git reset --hard HEAD~1",
    r"git push origin main --force",
])
def test_tehlikeli_komut_engellenir(command):
    assert _guard(command)


@windows
@pytest.mark.parametrize("command", [
    r"Remove-Item -Recurse -Force .venv -Confirm:$false",
    r"Remove-Item -Recurse -Force dist, build -ErrorAction SilentlyContinue",
    r"Remove-Item notlar.txt",
    r"git push --force-with-lease",
    r".venv\Scripts\python -m pytest -q",
])
def test_guvenli_komut_gecer(command):
    assert not _guard(command)


def test_her_alt_ajanin_tur_siniri_var():
    files = [*ROOT.glob(".claude/agents/*.md"), *ROOT.glob("ajan/.claude/agents/*.md")]
    assert len(files) == 4
    for f in files:
        assert "\nmaxTurns:" in f.read_text(encoding="utf-8"), f.name


def test_ajan_dongusunun_tur_siniri_var():
    from film_ajani.app import runtime

    assert 0 < runtime.MAX_TURNS <= 60
    assert "max_turns=MAX_TURNS" in Path(runtime.__file__).read_text(encoding="utf-8")
