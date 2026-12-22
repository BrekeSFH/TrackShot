"""Prueba de humo: graba unos segundos sin interfaz y verifica el archivo con ffprobe.

    .venv\\Scripts\\python.exe tools\\smoke_test.py
"""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trackshot import win32c as w  # noqa: E402
from trackshot.capture import Grabber  # noqa: E402
from trackshot.config import Config  # noqa: E402
from trackshot.encoder import find_ffmpeg  # noqa: E402
from trackshot.recorder import Recorder  # noqa: E402
from trackshot.tracker import LEASH, CameraTracker  # noqa: E402

SECONDS = 3.0
CREATE_NO_WINDOW = 0x08000000


def probe(path: Path) -> dict:
    # ffprobe vive junto a ffmpeg; el nombre del directorio también contiene
    # "ffmpeg", así que se arma desde la carpeta y no por reemplazo de texto.
    ffprobe = str(Path(find_ffmpeg()).with_name("ffprobe.exe"))
    out = subprocess.run(
        [ffprobe, "-v", "error", "-show_entries",
         "stream=codec_name,width,height,nb_frames:format=duration,size",
         "-of", "json", str(path)],
        capture_output=True, text=True, creationflags=CREATE_NO_WINDOW,
    )
    return json.loads(out.stdout or "{}")


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'ok' if ok else 'FALLA'}] {label}{'  ' + detail if detail else ''}")
    return ok


def main() -> int:
    w.enable_dpi_awareness()
    passed = True

    print("\n1. Entorno")
    passed &= check("ffmpeg encontrado", True, find_ffmpeg())
    vx, vy, vw, vh = w.virtual_screen()
    passed &= check("escritorio virtual", vw > 0 and vh > 0, f"{vw}x{vh} en ({vx},{vy})")
    cx, cy, hcursor, visible = w.cursor_state()
    passed &= check("estado del cursor", True, f"({cx},{cy}) visible={visible}")

    print("\n2. Captura GDI")
    with Grabber(320, 200, highlight_cursor=True) as grabber:
        t0 = time.perf_counter()
        frames = [grabber.grab(vx + 10, vy + 10) for _ in range(30)]
        ms = (time.perf_counter() - t0) / 30 * 1000
    passed &= check("tamaño del buffer", all(len(f) == 320 * 200 * 4 for f in frames))
    passed &= check("frames no vacíos", any(any(f) for f in frames))
    passed &= check("velocidad de captura", ms < 40, f"{ms:.1f} ms/frame")

    print("\n3. Seguimiento con zona muerta")
    tracker = CameraTracker(400, 300, (0, 0, 1920, 1080), dead_zone=0.4, smoothing=0.2)
    tracker.snap_to(960, 540)
    still = tracker.update(1000, 560)
    passed &= check("no se mueve dentro de la zona muerta", still == tracker.update(1000, 560))
    for _ in range(80):
        moved = tracker.update(1800, 900)
    passed &= check("persigue al cursor fuera de la zona muerta", moved != still, str(moved))
    clamped = all(0 <= moved[0] <= 1920 - 400 and 0 <= moved[1] <= 1080 - 300 for _ in [0])
    passed &= check("no se sale de la pantalla", clamped)

    # Un tirón de 700 px en un solo paso: el suavizado solo no llega, la correa sí.
    tracker = CameraTracker(400, 300, (0, 0, 1920, 1080), dead_zone=0.35, smoothing=0.18)
    tracker.snap_to(700, 540)
    x, y = tracker.update(1400, 540)
    margin = min(1400 - x, x + 400 - 1400)
    passed &= check("un tirón brusco no deja al cursor fuera del cuadro",
                    margin >= 400 * LEASH - 1, f"{margin} px del borde")

    # El mismo segundo de seguimiento a 15 y a 60 actualizaciones por segundo.
    ends = []
    for rate in (15, 60):
        tracker = CameraTracker(400, 300, (0, 0, 1920, 1080), dead_zone=0.35, smoothing=0.18)
        tracker.snap_to(700, 540)
        for _ in range(rate):
            end = tracker.update(900, 540, 1 / rate)
        ends.append(end[0])
    passed &= check("se siente igual a cualquier cadencia", abs(ends[0] - ends[1]) <= 2,
                    f"{ends[0]} vs {ends[1]}")

    print("\n4. Grabación completa (modo seguir puntero)")
    with tempfile.TemporaryDirectory() as tmp:
        config = Config()
        config.set("output.directory", tmp)
        config.set("region.width", 640)
        config.set("region.height", 360)
        config.set("video.fps", 15)
        config.save = lambda: None  # no tocar la config real del usuario

        result: dict = {}
        recorder = Recorder(config, on_finish=lambda p, e: result.update(path=p, error=e))
        recorder.start("follow")
        time.sleep(SECONDS)
        recorder.stop()
        for _ in range(200):
            if "path" in result:
                break
            time.sleep(0.1)

        passed &= check("terminó sin error", result.get("error") is None, str(result.get("error") or ""))
        path = result.get("path")
        passed &= check("archivo creado", bool(path and Path(path).exists()))
        if path and Path(path).exists():
            path = Path(path)
            info = probe(path)
            stream = (info.get("streams") or [{}])[0]
            duration = float(info.get("format", {}).get("duration", 0))
            size_kb = path.stat().st_size / 1024
            passed &= check("códec H.264", stream.get("codec_name") == "h264", str(stream.get("codec_name")))
            passed &= check("resolución 640x360",
                            (stream.get("width"), stream.get("height")) == (640, 360),
                            f"{stream.get('width')}x{stream.get('height')}")
            passed &= check("duración cercana a la real", abs(duration - SECONDS) < 1.0, f"{duration:.2f}s")
            passed &= check("archivo liviano", 0 < size_kb < 4000, f"{size_kb:.0f} KB")

    print("\n" + ("TODO OK" if passed else "HUBO FALLAS"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
