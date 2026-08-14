"""Verifica el ensamblado: duraciones, camino rápido, fundidos reales y letterbox.

    .venv\\Scripts\\python.exe tools\\assemble_test.py
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from PIL import Image  # noqa: E402

from trackshot.assembler import (  # noqa: E402
    CUT, FADE, Clip, assemble, can_stream_copy, choose_canvas, probe_clip, total_duration,
)
from trackshot.encoder import CREATE_NO_WINDOW, find_ffmpeg  # noqa: E402

COLORS = ["red", "green", "blue"]


def make_clip(path: Path, color: str, seconds: float, size: str = "960x540") -> None:
    subprocess.run(
        [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
         "-f", "lavfi", "-i", f"color=c={color}:s={size}:r=15:d={seconds}",
         "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", str(path)],
        check=True, creationflags=CREATE_NO_WINDOW,
    )


def frame_rgb(video: Path, at: float) -> tuple[int, int, int]:
    """Color medio del centro del frame en ese instante."""
    with tempfile.TemporaryDirectory() as tmp:
        shot = Path(tmp) / "f.png"
        subprocess.run(
            [find_ffmpeg(), "-hide_banner", "-loglevel", "error", "-y",
             "-ss", str(at), "-i", str(video), "-frames:v", "1", str(shot)],
            check=True, creationflags=CREATE_NO_WINDOW,
        )
        img = Image.open(shot).convert("RGB")
        w, h = img.size
        return img.crop((w // 2 - 4, h // 2 - 4, w // 2 + 4, h // 2 + 4)).resize((1, 1)).getpixel((0, 0))


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'ok' if ok else 'FALLA'}] {label}{'  ' + detail if detail else ''}")
    return ok


def main() -> int:
    passed = True
    tmp = Path(tempfile.mkdtemp())
    durations = [3.0, 4.0, 3.0]
    paths = []
    for color, seconds in zip(COLORS, durations):
        p = tmp / f"{color}.mp4"
        make_clip(p, color, seconds)
        paths.append(p)
    clips = [probe_clip(p) for p in paths]

    print("\n1. Lectura de clips")
    passed &= check("3 clips leídos", len(clips) == 3)
    passed &= check("duraciones correctas",
                    all(abs(c.duration - d) < 0.2 for c, d in zip(clips, durations)),
                    ", ".join(f"{c.duration:.1f}s" for c in clips))
    passed &= check("lienzo elegido", choose_canvas(clips) == (960, 540), str(choose_canvas(clips)))

    print("\n2. Todo por corte (camino rápido, sin recodificar)")
    trans = [CUT, CUT]
    passed &= check("usa stream copy", can_stream_copy(clips, trans, False))
    out = assemble(clips, trans, tmp / "cortes.mp4")
    got = probe_clip(out).duration
    passed &= check("duración = suma", abs(got - 10.0) < 0.35, f"{got:.2f}s de 10.0s")

    print("\n3. Todo con fundido de 0,5 s")
    trans = [FADE, FADE]
    expected = total_duration(clips, trans, 0.5)
    passed &= check("no usa stream copy", not can_stream_copy(clips, trans, False))
    out = assemble(clips, trans, tmp / "fundidos.mp4", fade=0.5)
    got = probe_clip(out).duration
    passed &= check("los fundidos solapan", abs(got - expected) < 0.35,
                    f"{got:.2f}s de {expected:.1f}s")
    # A mitad del primer fundido (3 s − 0,25) hay que ver rojo y verde mezclados.
    r, g, b = frame_rgb(out, 2.75)
    passed &= check("el fundido mezcla de verdad", r > 40 and g > 40 and b < 90,
                    f"rgb({r},{g},{b})")

    print("\n4. Mezcla de corte y fundido")
    trans = [CUT, FADE]
    expected = total_duration(clips, trans, 0.5)
    out = assemble(clips, trans, tmp / "mixto.mp4", fade=0.5)
    got = probe_clip(out).duration
    passed &= check("duración correcta", abs(got - expected) < 0.35,
                    f"{got:.2f}s de {expected:.1f}s")
    r, g, b = frame_rgb(out, 1.5)
    passed &= check("el corte no mezcla", r > 150 and g < 80, f"rgb({r},{g},{b})")

    print("\n5. Fundido desde/hacia negro")
    out = assemble(clips, [CUT, CUT], tmp / "bookend.mp4", bookend=True)
    r, g, b = frame_rgb(out, 0.02)
    passed &= check("arranca en negro", max(r, g, b) < 70, f"rgb({r},{g},{b})")

    print("\n6. Clips de distinto tamaño")
    small = tmp / "small.mp4"
    make_clip(small, "yellow", 2.0, size="640x360")
    mixed = [clips[0], probe_clip(small)]
    canvas = choose_canvas(mixed)
    passed &= check("lienzo = el más grande", canvas == (960, 540), str(canvas))
    out = assemble(mixed, [FADE], tmp / "escalado.mp4", fade=0.4)
    info = probe_clip(out)
    passed &= check("salida al tamaño del lienzo",
                    (info.width, info.height) == (960, 540), f"{info.width}x{info.height}")

    print("\n7. Progreso")
    seen: list[float] = []
    assemble(clips, [FADE, FADE], tmp / "prog.mp4", fade=0.5, on_progress=seen.append)
    passed &= check("reporta avance creciente hasta 1.0",
                    len(seen) > 1 and seen[-1] == 1.0 and seen == sorted(seen),
                    f"{len(seen)} muestras")

    print("\n" + ("TODO OK" if passed else "HUBO FALLAS"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
