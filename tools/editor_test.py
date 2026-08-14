"""Maneja la ventana del ensamblador por código: lista, reordenar, quitar y exportar.

    .venv\\Scripts\\python.exe tools\\editor_test.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trackshot import editor as editor_mod  # noqa: E402
from trackshot import win32c as w  # noqa: E402
from trackshot.assembler import CUT, FADE, probe_clip  # noqa: E402
from trackshot.config import Config  # noqa: E402
from trackshot.editor import AssemblerWindow  # noqa: E402
from trackshot.encoder import CREATE_NO_WINDOW, find_ffmpeg  # noqa: E402


def make_clip(path: Path, color: str, seconds: float) -> None:
    subprocess.run(
        [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", f"color=c={color}:s=960x540:r=15:d={seconds}",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)],
        check=True, creationflags=CREATE_NO_WINDOW,
    )


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'ok' if ok else 'FALLA'}] {label}{'  ' + detail if detail else ''}")
    return ok


def pump(root: tk.Tk, seconds: float) -> None:
    end = time.time() + seconds
    while time.time() < end:
        root.update()
        time.sleep(0.03)


def main() -> int:
    w.enable_dpi_awareness()
    passed = True
    tmp = Path(tempfile.mkdtemp())
    names = ["red", "green", "blue"]
    for color, seconds in zip(names, (3.0, 4.0, 3.0)):
        make_clip(tmp / f"{color}.mp4", color, seconds)
    clips = [probe_clip(tmp / f"{c}.mp4") for c in names]

    root = tk.Tk()
    root.withdraw()
    config = Config()
    config.set("output.directory", str(tmp))
    config.save = lambda: None

    win = AssemblerWindow(root, config)
    win.win.withdraw()  # la prueba no necesita mostrarla

    print("\n1. Lista vacía")
    passed &= check("botón guardar deshabilitado",
                    "disabled" in win.btn_save.state())

    print("\n2. Con capturas cargadas")
    win.clips = list(clips)
    win.transitions = [CUT, FADE]
    win.selected = 0
    win._rebuild_list()
    passed &= check("una transición menos que capturas",
                    len(win.transitions) == len(win.clips) - 1)
    passed &= check("guardar habilitado", "disabled" not in win.btn_save.state())
    # 3+4+3 = 10, menos 0,5 del único fundido = 9,5 s, que se muestra redondeado.
    summary = win.summary.cget("text")
    passed &= check("el resumen muestra duración y tamaño",
                    "0:10" in summary and "960×540" in summary, summary)

    print("\n3. Miniaturas")
    for clip in clips:
        win._make_thumb(clip.path)
    pump(root, 1.5)
    passed &= check("una miniatura por captura", len(win.thumbs) == 3,
                    f"{len(win.thumbs)} de 3")

    print("\n4. Reordenar y quitar")
    win.selected = 0
    win._move(1)
    passed &= check("bajar mueve la captura",
                    win.clips[1].path.name == "red.mp4" and win.selected == 1,
                    win.clips[1].path.name)
    win.selected = 0
    win._move(-1)
    passed &= check("subir en el borde no rompe", win.selected == 0)
    win.selected = 1
    win._remove()
    passed &= check("quedan 2 capturas y 1 transición",
                    len(win.clips) == 2 and len(win.transitions) == 1,
                    f"{len(win.clips)} capturas, {len(win.transitions)} transiciones")

    print("\n5. Exportar")
    win.clips = list(clips)
    win.transitions = [CUT, FADE]
    win._rebuild_list()
    target = tmp / "final.mp4"
    editor_mod.filedialog.asksaveasfilename = lambda **_kw: str(target)
    editor_mod.messagebox.askyesno = lambda *_a, **_kw: False
    win.bookend.set(True)
    win.fade.set(0.5)
    win._export()
    deadline = time.time() + 90
    while win._exporting and time.time() < deadline:
        root.update()
        time.sleep(0.05)
    passed &= check("terminó de exportar", not win._exporting)
    passed &= check("el archivo existe", target.exists())
    if target.exists():
        info = probe_clip(target)
        # 3+4+3 = 10, menos 0,5 del único fundido.
        passed &= check("duración final correcta", abs(info.duration - 9.5) < 0.4,
                        f"{info.duration:.2f}s de 9.5s")
        passed &= check("tamaño correcto", (info.width, info.height) == (960, 540),
                        f"{info.width}x{info.height}")
        passed &= check("el estado avisa que terminó", "Listo" in win._status.get(),
                        win._status.get())

    print("\n6. Cargar un procedimiento entero")
    session = tmp / "alta-de-usuario"
    session.mkdir()
    # A propósito 1, 2 y 10: si ordenara como texto, el 10 quedaría segundo.
    for index in (1, 2, 10):
        make_clip(session / f"alta-de-usuario-{index:02d}.mp4", "gray", 2.0)
    win.clips = []
    win.transitions = []
    win.session_name = None
    win.load_session_by_slug("alta-de-usuario")
    pump(root, 0.5)
    passed &= check("carga las 3 tomas", len(win.clips) == 3, f"{len(win.clips)}")
    passed &= check("en orden natural",
                    [c.path.stem[-2:] for c in win.clips] == ["01", "02", "10"],
                    str([c.path.name for c in win.clips]))
    passed &= check("todas por corte al principio",
                    win.transitions == [CUT, CUT], str(win.transitions))
    passed &= check("recuerda el nombre para el video final",
                    win.session_name == "alta-de-usuario", str(win.session_name))

    win._close()
    root.destroy()
    print("\n" + ("TODO OK" if passed else "HUBO FALLAS"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
