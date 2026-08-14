"""Codificación por pipe a ffmpeg. Recibe BGRA crudo y escribe el archivo final."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

CREATE_NO_WINDOW = 0x08000000


class FFmpegNotFound(RuntimeError):
    pass


def bundled_dir() -> Path | None:
    """Carpeta con el ffmpeg que viaja dentro de la app instalada."""
    if not getattr(sys, "frozen", False):
        return None
    roots = []
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        roots.append(Path(meipass))
    roots.append(Path(sys.executable).parent)
    for root in roots:
        candidate = root / "ffmpeg"
        if (candidate / "ffmpeg.exe").is_file():
            return candidate
    return None


def find_ffmpeg(override: str = "") -> str:
    """Busca ffmpeg: config del usuario, copia propia, PATH y ruta de winget."""
    if override:
        candidate = Path(override).expanduser()
        if candidate.is_file():
            return str(candidate)
    # La copia propia va antes que el PATH: es la versión con la que se probó.
    own = bundled_dir()
    if own:
        return str(own / "ffmpeg.exe")
    found = shutil.which("ffmpeg")
    if found:
        return found
    winget = (
        Path(os.environ.get("LOCALAPPDATA", ""))
        / "Microsoft" / "WinGet" / "Packages"
    )
    if winget.is_dir():
        for exe in winget.glob("Gyan.FFmpeg*/**/bin/ffmpeg.exe"):
            return str(exe)
    raise FFmpegNotFound(
        "No se encontró ffmpeg. Instalalo con:  winget install Gyan.FFmpeg\n"
        "O indicá la ruta al .exe en Preferencias."
    )


def find_ffprobe(override: str = "") -> str:
    """ffprobe vive junto a ffmpeg; el nombre de la carpeta también contiene
    'ffmpeg', así que se arma desde el directorio y no por reemplazo de texto."""
    return str(Path(find_ffmpeg(override)).with_name("ffprobe.exe"))


def _video_args(fmt: str, quality: int, max_width: int) -> list[str]:
    if max_width and max_width > 0:
        # -2 mantiene el aspecto y fuerza dimensión par (obligatorio en H.264).
        scale = f"scale='min({max_width},iw)':-2:flags=lanczos"
    else:
        scale = "scale=trunc(iw/2)*2:trunc(ih/2)*2"

    if fmt == "gif":
        chain = (
            f"{scale},split[s0][s1];[s0]palettegen=stats_mode=diff[p];"
            "[s1][p]paletteuse=dither=bayer:bayer_scale=3:diff_mode=rectangle"
        )
        return ["-filter_complex", chain, "-loop", "0"]

    if fmt == "webm":
        return [
            "-vf", scale,
            "-c:v", "libvpx-vp9",
            "-crf", str(quality), "-b:v", "0",
            "-row-mt", "1", "-deadline", "good", "-cpu-used", "4",
            "-pix_fmt", "yuv420p",
        ]

    return [
        "-vf", scale,
        "-c:v", "libx264",
        "-preset", "veryfast",
        "-crf", str(quality),
        "-pix_fmt", "yuv420p",
        # Sin esto el MP4 no empieza a reproducir hasta descargarse entero.
        "-movflags", "+faststart",
    ]


class Encoder:
    """Proceso ffmpeg alimentado por stdin con frames BGRA de tamaño fijo."""

    def __init__(
        self,
        path: Path,
        width: int,
        height: int,
        fps: int,
        fmt: str = "mp4",
        quality: int = 24,
        max_width: int = 0,
        ffmpeg: str = "",
        log_path: Path | None = None,
    ) -> None:
        self.path = path
        self.frame_bytes = width * height * 4
        self.frames_written = 0
        path.parent.mkdir(parents=True, exist_ok=True)

        self._log = subprocess.DEVNULL
        if log_path:
            try:
                log_path.parent.mkdir(parents=True, exist_ok=True)
                self._log = open(log_path, "ab")
            except OSError:
                pass

        cmd = [
            find_ffmpeg(ffmpeg),
            "-hide_banner", "-loglevel", "error", "-y",
            "-f", "rawvideo",
            "-pix_fmt", "bgra",
            "-s", f"{width}x{height}",
            "-r", str(fps),
            "-i", "-",
            *_video_args(fmt, quality, max_width),
            str(path),
        ]
        self.proc = subprocess.Popen(
            cmd,
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=self._log,
            creationflags=CREATE_NO_WINDOW if sys.platform == "win32" else 0,
        )

    def write(self, frame: bytes) -> bool:
        """Escribe un frame. False si ffmpeg cerró el pipe (murió)."""
        try:
            self.proc.stdin.write(frame)
            self.frames_written += 1
            return True
        except (BrokenPipeError, OSError, ValueError):
            return False

    def close(self, timeout: float = 30.0) -> int:
        """Cierra el pipe y espera a que ffmpeg termine de escribir el archivo."""
        try:
            if self.proc.stdin and not self.proc.stdin.closed:
                self.proc.stdin.close()
        except OSError:
            pass
        try:
            code = self.proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            self.proc.kill()
            code = self.proc.wait()
        if self._log is not subprocess.DEVNULL:
            self._log.close()
        return code
