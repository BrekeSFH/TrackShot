"""Prueba el ciclo real: definir área arrastrando → grabar al soltar → Esc guarda.

Levanta Trackshot como proceso aparte y lo maneja con teclado y mouse sintéticos,
verificando que ffmpeg arranque recién al soltar el botón y no antes.

Usa F9 en vez de Impr Pant porque la inyección sintética de VK_SNAPSHOT no es
confiable (y porque Greenshot suele tener tomada esa tecla).

    .venv\\Scripts\\python.exe tools\\flow_test.py
"""

from __future__ import annotations

import ctypes
import json
import math
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT = Path(__file__).resolve().parent.parent
CONFIG = Path(os.environ["APPDATA"]) / "Trackshot" / "config.json"
BACKUP = CONFIG.with_suffix(".json.flowtest-backup")
OUT_DIR = Path.home() / "Videos" / "Trackshot"

user32 = ctypes.windll.user32
VK_F9, VK_ESCAPE = 0x78, 0x1B
MOUSEEVENTF_LEFTDOWN, MOUSEEVENTF_LEFTUP = 0x0002, 0x0004

# Arrastre deliberadamente 2:1, para comprobar que se fuerza a 16:9.
DRAG_FROM, DRAG_TO = (400, 260), (1000, 560)
EXPECTED_ASPECT = 16 / 9


def tap(*vks: int) -> None:
    for vk in vks:
        user32.keybd_event(vk, 0, 0, 0)
    time.sleep(0.05)
    for vk in reversed(vks):
        user32.keybd_event(vk, 0, 2, 0)


def drag(start: tuple[int, int], end: tuple[int, int], steps: int = 25) -> None:
    user32.SetCursorPos(*start)
    time.sleep(0.3)
    user32.mouse_event(MOUSEEVENTF_LEFTDOWN, 0, 0, 0, 0)
    time.sleep(0.15)
    for i in range(1, steps + 1):
        user32.SetCursorPos(
            int(start[0] + (end[0] - start[0]) * i / steps),
            int(start[1] + (end[1] - start[1]) * i / steps),
        )
        time.sleep(0.02)
    time.sleep(0.2)
    user32.mouse_event(MOUSEEVENTF_LEFTUP, 0, 0, 0, 0)


def ffmpeg_running() -> bool:
    out = subprocess.run(
        ["tasklist", "/FI", "IMAGENAME eq ffmpeg.exe", "/NH"],
        capture_output=True, text=True,
    ).stdout
    return "ffmpeg.exe" in out


def ffmpeg_path() -> str:
    """Ruta del ffmpeg que está corriendo: revela si usa el suyo o el del sistema."""
    out = subprocess.run(
        ["powershell", "-NoProfile", "-Command",
         "(Get-CimInstance Win32_Process -Filter \"Name='ffmpeg.exe'\" "
         "| Select-Object -First 1).ExecutablePath"],
        capture_output=True, text=True,
    ).stdout
    return out.strip()


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'ok' if ok else 'FALLA'}] {label}{'  ' + detail if detail else ''}")
    return ok


def orbit(seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        a = time.time() * 2.2
        user32.SetCursorPos(int(800 + 380 * math.cos(a)), int(450 + 250 * math.sin(a)))
        time.sleep(0.02)


def probe(video: Path) -> tuple[int, int]:
    from trackshot.encoder import find_ffmpeg

    ffprobe = str(Path(find_ffmpeg()).with_name("ffprobe.exe"))
    out = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries", "stream=width,height",
         "-of", "json", str(video)],
        capture_output=True, text=True, creationflags=0x08000000,
    ).stdout
    stream = json.loads(out)["streams"][0]
    return int(stream["width"]), int(stream["height"])


def main() -> int:
    passed = True
    if CONFIG.exists():
        shutil.copy2(CONFIG, BACKUP)
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps({
        "region": {"width": 960, "height": 540, "aspect": "16:9"},
        "video": {"fps": 15, "format": "mp4"},
        "behavior": {"notify": False},
        "overlay": {"show_bounds": True},
        "hotkeys": {
            "record_follow": "F9", "record_last_size": "Shift+F9",
            "record_window": "Alt+F9", "record_fullscreen": "Ctrl+F9",
            "stop": "Escape", "stop_alt": "",
        },
    }, indent=2), encoding="utf-8")

    # Con un argumento se prueba el .exe empaquetado en vez del código fuente.
    packaged = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else None
    command = [str(packaged)] if packaged else [
        str(ROOT / ".venv" / "Scripts" / "python.exe"), "-m", "trackshot"
    ]
    print(f"Probando: {' '.join(command)}")

    before = set(OUT_DIR.glob("*")) if OUT_DIR.exists() else set()
    app = subprocess.Popen(
        command, cwd=str(packaged.parent if packaged else ROOT),
        stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True,
    )
    try:
        time.sleep(7)
        passed &= check("la app arrancó", app.poll() is None)
        passed &= check("no hay ffmpeg antes de empezar", not ffmpeg_running())

        print("\n1. Abrir el selector (F9)")
        tap(VK_F9)
        time.sleep(2.0)
        passed &= check("el selector no graba por sí solo", not ffmpeg_running())

        print("\n2. Definir el área arrastrando")
        drag(DRAG_FROM, DRAG_TO)
        time.sleep(2.5)
        passed &= check("empezó a grabar al soltar, sin apretar nada más",
                        ffmpeg_running())
        used = ffmpeg_path()
        if packaged:
            passed &= check("usa el ffmpeg que trae la app",
                            str(packaged.parent).lower() in used.lower(), used)
        else:
            print(f"       ffmpeg en uso: {used}")
        orbit(4)

        print("\n3. Detener con Escape")
        tap(VK_ESCAPE)
        time.sleep(5)
        passed &= check("ffmpeg terminó", not ffmpeg_running())

        after = set(OUT_DIR.glob("*")) if OUT_DIR.exists() else set()
        new = sorted(after - before)
        passed &= check("se guardó un archivo", len(new) == 1,
                        new[0].name if new else "ninguno")

        if new:
            width, height = probe(new[0])
            ratio = width / height
            passed &= check(
                "el video quedó en 16:9 pese al arrastre 2:1",
                abs(ratio - EXPECTED_ASPECT) < 0.02,
                f"{width}x{height} = {ratio:.3f}",
            )
            passed &= check("lados pares (H.264)", width % 2 == 0 and height % 2 == 0)

            print("\n4. Cancelar el selector con Esc no debe grabar nada")
            tap(VK_F9)
            time.sleep(2.0)
            tap(VK_ESCAPE)
            time.sleep(2.5)
            passed &= check("nada grabando", not ffmpeg_running())
            passed &= check("no se creó archivo extra",
                            len(set(OUT_DIR.glob("*")) - after) == 0)
            for f in new:
                f.unlink(missing_ok=True)
    finally:
        app.terminate()
        try:
            app.wait(timeout=10)
        except subprocess.TimeoutExpired:
            app.kill()
        if BACKUP.exists():
            shutil.move(str(BACKUP), str(CONFIG))
        else:
            CONFIG.unlink(missing_ok=True)

    stderr = (app.stderr.read() if app.stderr else "") or ""
    if stderr.strip():
        print("\nstderr de la app:\n" + stderr)
        passed = False

    print("\n" + ("TODO OK" if passed else "HUBO FALLAS"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
