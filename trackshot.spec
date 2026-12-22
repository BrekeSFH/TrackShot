# -*- mode: python ; coding: utf-8 -*-
"""Empaquetado de Trackshot con PyInstaller.

    .venv\\Scripts\\pyinstaller.exe trackshot.spec --noconfirm
"""

from pathlib import Path

ROOT = Path(SPECPATH)
VENDOR = ROOT / "vendor" / "ffmpeg"

if not (VENDOR / "ffmpeg.exe").is_file():
    raise SystemExit(
        "Falta vendor/ffmpeg. Ejecutá antes:  .venv\\Scripts\\python.exe tools\\fetch_ffmpeg.py"
    )

# ffmpeg viaja en su propia subcarpeta; encoder.bundled_dir() la busca ahí.
datas = [
    (str(VENDOR / name), "ffmpeg")
    for name in ("ffmpeg.exe", "ffprobe.exe", "LICENSE", "README.txt", "VERSION.txt")
]
# La tipografía de la interfaz: theme.py la busca junto a sí mismo, en trackshot/fonts.
datas += [
    (str(ROOT / "trackshot" / "fonts" / name), "trackshot/fonts")
    for name in ("DepartureMono-Regular.otf", "OFL-DepartureMono.txt")
]
datas += [
    (str(ROOT / "LICENSE"), "."),
    (str(ROOT / "README.md"), "."),
    (str(ROOT / "THIRD-PARTY.md"), "."),
]

a = Analysis(
    ["run.py"],
    pathex=[str(ROOT)],
    binaries=[],
    datas=datas,
    hiddenimports=["PIL._tkinter_finder"],
    hookspath=[],
    runtime_hooks=[],
    excludes=[
        "numpy", "scipy", "pandas", "matplotlib", "pytest",
        "PyInstaller", "setuptools", "pip",
        "PIL.ImageQt", "PIL.ImageShow",
    ],
    noarchive=False,
    optimize=1,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Trackshot",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,  # app de bandeja: sin ventana de consola
    disable_windowed_traceback=False,
    icon=str(ROOT / "assets" / "trackshot.ico"),
    version=str(ROOT / "packaging" / "version_info.txt"),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="Trackshot",
)
