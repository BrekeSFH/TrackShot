"""Nombres de archivo consistentes para las tomas de un mismo procedimiento.

Un «procedimiento» es un grupo de tomas: van a su propia carpeta y se numeran
solas, así el orden es obvio y armar el video final no requiere adivinar cuál
clip iba primero.

    Videos/Trackshot/alta-de-usuario/alta-de-usuario-01.mp4
                                     alta-de-usuario-02.mp4
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from pathlib import Path

VIDEO_SUFFIXES = {".mp4", ".webm", ".gif", ".mkv", ".mov", ".avi"}
MAX_SLUG = 60

# Nombres que Windows no acepta como archivo ni carpeta, con o sin extensión.
RESERVED = {
    "con", "prn", "aux", "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}


def slugify(text: str, fallback: str = "procedimiento") -> str:
    """«Alta de usuario en SARP» -> «alta-de-usuario-en-sarp»."""
    normalized = unicodedata.normalize("NFKD", str(text))
    ascii_only = normalized.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_only).strip("-").lower()
    slug = slug[:MAX_SLUG].strip("-")
    if not slug or slug in RESERVED:
        return fallback
    return slug


def next_clip_index(folder: Path, slug: str) -> int:
    """Siguiente número libre, mirando los archivos que ya están.

    Se calcula del disco y no de un contador guardado: si se borra una toma o se
    copia otra a mano, la numeración sigue siendo coherente con lo que hay.
    """
    if not folder.is_dir():
        return 1
    pattern = re.compile(rf"^{re.escape(slug)}-(\d+)$", re.IGNORECASE)
    highest = 0
    for item in folder.iterdir():
        if item.suffix.lower() not in VIDEO_SUFFIXES:
            continue
        match = pattern.match(item.stem)
        if match:
            highest = max(highest, int(match.group(1)))
    return highest + 1


def clip_name(slug: str, index: int, suffix: str, pattern: str = "{slug}-{n:02d}") -> str:
    """Nombre de una toma dentro de un procedimiento."""
    try:
        stem = pattern.format(slug=slug, n=index)
    except (KeyError, IndexError, ValueError):
        stem = f"{slug}-{index:02d}"
    return f"{stem}{suffix}"


@dataclass(frozen=True)
class Session:
    slug: str
    folder: Path
    clips: list[Path]

    @property
    def count(self) -> int:
        return len(self.clips)


def list_sessions(root: Path) -> list[Session]:
    """Procedimientos guardados, del más reciente al más viejo."""
    if not root.is_dir():
        return []
    sessions = []
    for folder in root.iterdir():
        if not folder.is_dir():
            continue
        clips = sorted(
            (f for f in folder.iterdir() if f.suffix.lower() in VIDEO_SUFFIXES),
            key=natural_key,
        )
        if clips:
            sessions.append(Session(folder.name, folder, clips))
    sessions.sort(key=lambda s: max(c.stat().st_mtime for c in s.clips), reverse=True)
    return sessions


def natural_key(path: Path) -> tuple:
    """Ordena de forma que «toma-2» venga antes que «toma-10»."""
    return tuple(
        int(part) if part.isdigit() else part.lower()
        for part in re.split(r"(\d+)", path.stem)
    )
