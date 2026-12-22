"""Verifica que el marco de límites se vea en pantalla pero NO salga en el video.

Graba en modo seguir-puntero con el marco activo y el cursor en movimiento (que es
cuando el marco puede solaparse con el encuadre nuevo), y después revisa todos los
frames buscando el color de acento.

    .venv\\Scripts\\python.exe tools\\overlay_test.py
"""

from __future__ import annotations

import math
import subprocess
import sys
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from trackshot import win32c as w  # noqa: E402
from trackshot.config import Config  # noqa: E402
from trackshot.encoder import find_ffmpeg  # noqa: E402
from trackshot.overlay import COLOR_ARMED, BoundsOverlay  # noqa: E402
from trackshot.recorder import Recorder  # noqa: E402

ACCENT = tuple(int(COLOR_ARMED[i:i + 2], 16) for i in (1, 3, 5))  # el color por defecto del marco
TOLERANCE = 40
RECORD_MS = 7000
CREATE_NO_WINDOW = 0x08000000


def near_accent(pixel: tuple[int, ...]) -> bool:
    return all(abs(pixel[i] - ACCENT[i]) <= TOLERANCE for i in range(3))


def main() -> int:
    w.enable_dpi_awareness()
    passed = True

    root = tk.Tk()
    root.withdraw()

    tmp = tempfile.mkdtemp()
    config = Config()
    config.set("output.directory", tmp)
    config.set("region.width", 640)
    config.set("region.height", 360)
    config.set("video.fps", 15)
    config.save = lambda: None

    result: dict = {}
    recorder = Recorder(config, on_finish=lambda p, e: result.update(path=p, error=e))
    overlay = BoundsOverlay(root)

    def follow_frame() -> None:
        """Mantiene el marco pegado al encuadre, como hace la app."""
        region = recorder.current_region
        if region is not None and overlay.win is not None:
            overlay.set_region(region)
        if overlay.win is not None:
            root.after(33, follow_frame)

    origin = w.cursor_state()[:2]

    def move_cursor() -> None:
        """Movimiento amplio: obliga a la cámara a perseguir y al marco a moverse."""
        end = time.time() + RECORD_MS / 1000 - 0.5
        while time.time() < end:
            a = time.time() * 2.2
            w.user32.SetCursorPos(int(800 + 420 * math.cos(a)), int(450 + 280 * math.sin(a)))
            time.sleep(0.02)

    def stop() -> None:
        recorder.stop()
        overlay.hide()
        w.user32.SetCursorPos(*origin)

    recorder.start("follow")
    overlay.show()
    follow_frame()
    threading.Thread(target=move_cursor, daemon=True).start()
    root.after(RECORD_MS, stop)
    root.after(RECORD_MS + 4000, root.quit)
    root.mainloop()

    print("\n1. Ventana del marco")
    print(f"  [{'ok' if overlay.excluded_from_capture else 'FALLA'}] "
          f"excluida de la captura por Windows")
    passed &= overlay.excluded_from_capture

    for _ in range(100):
        if "path" in result:
            break
        time.sleep(0.1)
    root.destroy()

    print("\n2. Grabación")
    if result.get("error") or not result.get("path"):
        print(f"  [FALLA] {result.get('error')}")
        return 1
    video = Path(result["path"])
    print(f"  [ok] {video.name}  {video.stat().st_size / 1024:.0f} KB")

    print("\n3. Revisión de frames")
    frames_dir = Path(tmp) / "frames"
    frames_dir.mkdir(exist_ok=True)
    subprocess.run(
        [find_ffmpeg(), "-v", "error", "-y", "-i", str(video),
         str(frames_dir / "f%04d.png")],
        check=True, creationflags=CREATE_NO_WINDOW,
    )
    frames = sorted(frames_dir.glob("*.png"))
    print(f"  {len(frames)} frames extraídos")

    worst, worst_frame = 0, None
    for frame in frames:
        raw = Image.open(frame).convert("RGB").tobytes()
        hits = sum(
            1 for i in range(0, len(raw), 3) if near_accent(raw[i:i + 3])
        )
        if hits > worst:
            worst, worst_frame = hits, frame.name

    # Un puñado de píxeles puede venir del contenido real de la pantalla; una
    # línea del marco serían miles.
    clean = worst < 500
    print(f"  [{'ok' if clean else 'FALLA'}] pico de píxeles color marco: "
          f"{worst}{'  en ' + worst_frame if worst_frame else ''}")
    passed &= clean

    print("\n" + ("TODO OK — el marco se ve en pantalla y no en el video"
                  if passed else "HUBO FALLAS"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
