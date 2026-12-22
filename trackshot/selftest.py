"""Autodiagnóstico: verifica que todo lo que la app necesita esté disponible.

Sirve para comprobar un build empaquetado y para diagnosticar una instalación
que no anda:

    Trackshot.exe --diagnostico
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import win32c as w
from .encoder import CREATE_NO_WINDOW, Encoder, bundled_dir, find_ffmpeg, find_ffprobe

_results: list[tuple[bool, str, str]] = []


def _check(ok: bool, label: str, detail: str = "") -> bool:
    _results.append((ok, label, detail))
    print(f"  [{'ok' if ok else 'FALLA'}] {label}{'  ' + detail if detail else ''}")
    return ok


def run() -> bool:
    print(f"\nTrackshot — diagnóstico\n{'=' * 40}")
    print(f"  empaquetado: {'sí' if getattr(sys, 'frozen', False) else 'no (código fuente)'}")
    print(f"  python: {sys.version.split()[0]}")

    print("\n1. FFmpeg")
    try:
        ffmpeg = find_ffmpeg()
        version = subprocess.run(
            [ffmpeg, "-hide_banner", "-version"], capture_output=True, text=True,
            creationflags=CREATE_NO_WINDOW,
        ).stdout.splitlines()[0]
        _check(True, "ffmpeg", ffmpeg)
        _check(True, "versión", version[:70])
    except Exception as exc:  # noqa: BLE001
        _check(False, "ffmpeg", str(exc))
        return False

    own = bundled_dir()
    _check(True, "origen", "copia propia de la app" if own else "instalado en el sistema")

    try:
        probe = find_ffprobe()
        _check(Path(probe).is_file(), "ffprobe", probe)
    except Exception as exc:  # noqa: BLE001
        _check(False, "ffprobe", str(exc))

    print("\n2. Interfaz")
    try:
        import tkinter as tk

        root = tk.Tk()
        root.withdraw()
        _check(True, "tkinter", f"Tcl/Tk {root.tk.call('info', 'patchlevel')}")
        root.destroy()
    except Exception as exc:  # noqa: BLE001
        _check(False, "tkinter", str(exc))

    try:
        from PIL import Image, ImageTk  # noqa: F401

        _check(True, "Pillow", Image.__version__)
    except Exception as exc:  # noqa: BLE001
        _check(False, "Pillow / ImageTk", str(exc))

    try:
        import pystray  # noqa: F401

        _check(True, "pystray", "disponible")
    except Exception as exc:  # noqa: BLE001
        _check(False, "pystray", str(exc))

    from . import theme

    # Sin la fuente la app anda igual (cae a Consolas), pero si falta en el
    # paquete es un error de empaquetado y conviene que el diagnóstico lo cante.
    _check(theme.load_fonts(), "tipografía", f"{theme.FAMILY}  ({theme.FONT_FILE})")

    print("\n3. Captura de pantalla")
    w.enable_dpi_awareness()
    vx, vy, vw, vh = w.virtual_screen()
    _check(vw > 0 and vh > 0, "escritorio", f"{vw}x{vh}")
    try:
        from .capture import Grabber

        with Grabber(320, 180) as grabber:
            start = time.perf_counter()
            frame = grabber.grab(vx, vy)
            ms = (time.perf_counter() - start) * 1000
        _check(len(frame) == 320 * 180 * 4 and any(frame), "captura GDI", f"{ms:.1f} ms")
    except Exception as exc:  # noqa: BLE001
        _check(False, "captura GDI", str(exc))

    print("\n4. Grabación de prueba")
    try:
        with tempfile.TemporaryDirectory() as tmp:
            from .capture import Grabber

            target = Path(tmp) / "test.mp4"
            with Grabber(320, 180) as grabber:
                encoder = Encoder(target, 320, 180, 10)
                for _ in range(10):
                    encoder.write(grabber.grab(vx, vy))
                code = encoder.close()
            size = target.stat().st_size if target.exists() else 0
            _check(code == 0 and size > 0, "video de 1 segundo", f"{size} bytes")
    except Exception as exc:  # noqa: BLE001
        _check(False, "video de prueba", str(exc))

    failed = [label for ok, label, _ in _results if not ok]
    print(f"\n{'=' * 40}")
    if failed:
        print(f"HAY PROBLEMAS: {', '.join(failed)}")
    else:
        print("TODO OK — Trackshot puede funcionar en esta máquina.")
    return not failed


def main() -> int:
    return 0 if run() else 1
