# PyInstaller tarifi:  .venv\Scripts\pyinstaller FilmAjani.spec --noconfirm
# Çıktı: dist\FilmAjani\FilmAjani.exe (klasör halinde; Claude Code ~300 MB olduğu için tek dosya yerine
# klasör kullanılır, böylece uygulama her açılışta yeniden açılmaz/çıkarılmaz).
from PyInstaller.utils.hooks import collect_all, collect_submodules

# Arayüz (HTML/CSS/JS + yazı tipi) ve ajanın çalışma klasörü
datas = [("ajan", "ajan"), ("film_ajani/app/film.ico", "film_ajani/app"), ("film_ajani/app/ui", "film_ajani/app/ui")]
binaries = []
hiddenimports = collect_submodules("film_ajani")

for pkg in ("claude_agent_sdk", "mcp"):
    # mcp.cli ayrı bir komut satırı aracıdır (typer ister); uygulamada kullanılmaz
    d, b, h = collect_all(pkg, filter_submodules=lambda name: not name.startswith("mcp.cli"))
    datas += d
    binaries += b
    hiddenimports += h

a = Analysis(
    ["masaustu.py"],
    pathex=[],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    excludes=["anthropic", "pytest", "PIL", "tkinter", "PyQt5", "PyQt6", "PySide2", "PySide6", "gi", "cefpython3"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="FilmAjani",
    icon="film_ajani/app/film.ico",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="FilmAjani", upx=False)
