"""Ensamblado de varias capturas en un solo video, con cortes y fundidos.

Toda la lógica de ffmpeg vive acá, sin nada de interfaz, para poder probarla sola.
"""

from __future__ import annotations

import json
import re
import subprocess
import tempfile
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Sequence

from .encoder import CREATE_NO_WINDOW, find_ffmpeg, find_ffprobe

CUT = "corte"
FADE = "fundido"

DEFAULT_FADE = 0.5
MIN_FADE = 0.1
MAX_CANVAS_WIDTH = 1920
BOOKEND = 0.4  # fundido desde/hacia negro al principio y al final

_TIME_RE = re.compile(r"out_time=(\d+):(\d\d):(\d\d(?:\.\d+)?)")


@dataclass(frozen=True)
class Clip:
    path: Path
    duration: float
    width: int
    height: int
    fps: float

    @property
    def label(self) -> str:
        total = int(self.duration)
        return f"{total // 60}:{total % 60:02d}"


class AssemblyError(RuntimeError):
    pass


def probe_clip(path: Path, ffmpeg_override: str = "") -> Clip:
    """Lee duración, tamaño y fps de un video."""
    out = subprocess.run(
        [find_ffprobe(ffmpeg_override), "-v", "error",
         "-select_streams", "v:0",
         "-show_entries", "stream=width,height,r_frame_rate:format=duration",
         "-of", "json", str(path)],
        capture_output=True, text=True, creationflags=CREATE_NO_WINDOW,
    )
    try:
        data = json.loads(out.stdout)
        stream = data["streams"][0]
        num, _, den = stream["r_frame_rate"].partition("/")
        fps = float(num) / float(den or 1)
        return Clip(
            path=path,
            duration=float(data["format"]["duration"]),
            width=int(stream["width"]),
            height=int(stream["height"]),
            fps=fps or 15.0,
        )
    except (KeyError, IndexError, ValueError, json.JSONDecodeError) as exc:
        raise AssemblyError(f"No se pudo leer «{path.name}»: no parece un video válido.") from exc


def choose_canvas(clips: Sequence[Clip]) -> tuple[int, int]:
    """Tamaño de salida: el más repetido entre los clips, o el más grande si empatan.

    Con clips todos iguales —el caso normal— no hay que reescalar nada.
    """
    if not clips:
        return 1280, 720
    counts = Counter((c.width, c.height) for c in clips)
    top = max(counts.values())
    candidates = [size for size, n in counts.items() if n == top]
    width, height = max(candidates, key=lambda s: s[0] * s[1])
    if width > MAX_CANVAS_WIDTH:
        height = int(round(height * MAX_CANVAS_WIDTH / width / 2)) * 2
        width = MAX_CANVAS_WIDTH
    return width - width % 2, height - height % 2


def total_duration(clips: Sequence[Clip], transitions: Sequence[str], fade: float) -> float:
    """Duración final: los fundidos solapan, los cortes no."""
    total = sum(c.duration for c in clips)
    for kind in transitions:
        if kind == FADE:
            total -= fade
    return max(0.0, total)


def _clamp_fade(clips: Sequence[Clip], fade: float) -> float:
    """El fundido no puede durar más que el clip más corto que participa."""
    if len(clips) < 2:
        return fade
    shortest = min(c.duration for c in clips)
    return max(MIN_FADE, min(fade, shortest * 0.9))


def can_stream_copy(clips: Sequence[Clip], transitions: Sequence[str], bookend: bool) -> bool:
    """Todo por corte y clips idénticos: se pega sin recodificar, en un instante."""
    if bookend or any(kind == FADE for kind in transitions):
        return False
    if len(clips) < 2:
        return len(clips) == 1
    first = clips[0]
    return all(
        (c.width, c.height, round(c.fps, 3)) == (first.width, first.height, round(first.fps, 3))
        for c in clips
    )


def build_filter(
    clips: Sequence[Clip], transitions: Sequence[str], fade: float,
    canvas: tuple[int, int], fps: float, bookend: bool,
) -> tuple[str, str]:
    """Arma el filter_complex y devuelve (filtro, etiqueta de salida)."""
    width, height = canvas
    parts: list[str] = []

    # Todos los clips al mismo tamaño, fps y formato: xfade y concat lo exigen.
    # settb=AVTB además iguala la base de tiempo: concat emite 1/1000000 y sin
    # esto xfade rechaza mezclar su salida con un clip suelto.
    for index in range(len(clips)):
        parts.append(
            f"[{index}:v]fps={fps:g},"
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,"
            f"setsar=1,settb=AVTB,format=yuv420p[v{index}]"
        )

    current = "v0"
    elapsed = clips[0].duration
    for index, kind in enumerate(transitions, start=1):
        nxt, out = f"v{index}", f"m{index}"
        if kind == FADE:
            offset = max(0.0, elapsed - fade)
            parts.append(
                f"[{current}][{nxt}]xfade=transition=fade:"
                f"duration={fade:g}:offset={offset:g}[{out}]"
            )
            elapsed += clips[index].duration - fade
        else:
            parts.append(f"[{current}][{nxt}]concat=n=2:v=1:a=0[{out}]")
            elapsed += clips[index].duration
        current = out

    if bookend:
        fade_out_start = max(0.0, elapsed - BOOKEND)
        parts.append(
            f"[{current}]fade=t=in:st=0:d={BOOKEND:g},"
            f"fade=t=out:st={fade_out_start:g}:d={BOOKEND:g}[out]"
        )
        current = "out"

    return ";".join(parts), current


def _run(cmd: list[str], duration: float, on_progress: Callable[[float], None] | None,
         should_cancel: Callable[[], bool] | None) -> None:
    proc = subprocess.Popen(
        cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        creationflags=CREATE_NO_WINDOW,
    )
    try:
        for line in proc.stdout or []:
            if should_cancel and should_cancel():
                proc.kill()
                raise AssemblyError("Cancelado.")
            match = _TIME_RE.search(line)
            if match and on_progress and duration > 0:
                hours, minutes, seconds = match.groups()
                done = int(hours) * 3600 + int(minutes) * 60 + float(seconds)
                on_progress(min(1.0, done / duration))
    finally:
        stderr = (proc.stderr.read() if proc.stderr else "") or ""
        code = proc.wait()
    if code != 0:
        tail = "\n".join(stderr.strip().splitlines()[-4:])
        raise AssemblyError(f"ffmpeg falló (código {code}).\n{tail}")
    if on_progress:
        on_progress(1.0)


def assemble(
    clips: Sequence[Clip],
    transitions: Sequence[str],
    output: Path,
    fade: float = DEFAULT_FADE,
    bookend: bool = False,
    quality: int = 22,
    ffmpeg_override: str = "",
    on_progress: Callable[[float], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
) -> Path:
    """Pega los clips en un solo video y devuelve la ruta escrita."""
    if not clips:
        raise AssemblyError("No hay clips para ensamblar.")
    if len(transitions) != max(0, len(clips) - 1):
        raise AssemblyError("La cantidad de transiciones no coincide con la de clips.")

    ffmpeg = find_ffmpeg(ffmpeg_override)
    output.parent.mkdir(parents=True, exist_ok=True)
    fade = _clamp_fade(clips, fade)
    duration = total_duration(clips, transitions, fade)

    if can_stream_copy(clips, transitions, bookend):
        # Camino rápido: mismo códec y tamaño, todo por corte. Sin recodificar.
        with tempfile.TemporaryDirectory() as tmp:
            listing = Path(tmp) / "clips.txt"
            listing.write_text(
                "".join(f"file '{c.path.as_posix()}'\n" for c in clips), encoding="utf-8"
            )
            cmd = [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "concat", "-safe", "0", "-i", str(listing),
                "-c", "copy", "-movflags", "+faststart",
                "-progress", "pipe:1", "-nostats", str(output),
            ]
            _run(cmd, duration, on_progress, should_cancel)
        return output

    canvas = choose_canvas(clips)
    fps = max(c.fps for c in clips)
    filtergraph, last = build_filter(clips, transitions, fade, canvas, fps, bookend)

    cmd = [ffmpeg, "-hide_banner", "-loglevel", "error", "-y"]
    for clip in clips:
        cmd += ["-i", str(clip.path)]
    cmd += [
        "-filter_complex", filtergraph,
        "-map", f"[{last}]",
        "-c:v", "libx264", "-preset", "veryfast", "-crf", str(quality),
        "-pix_fmt", "yuv420p", "-movflags", "+faststart",
        "-progress", "pipe:1", "-nostats", str(output),
    ]
    _run(cmd, duration, on_progress, should_cancel)
    return output
