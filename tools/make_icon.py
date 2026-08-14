"""Genera assets/trackshot.ico a partir del ícono de la bandeja.

Cada tamaño se dibuja por separado en vez de reescalar uno grande: los trazos
finos del marco se ven nítidos a 16 px.

    .venv\\Scripts\\python.exe tools\\make_icon.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trackshot.icons import IDLE_COLOR, make_icon  # noqa: E402

SIZES = [16, 24, 32, 48, 64, 128, 256]
OUT = Path(__file__).resolve().parent.parent / "assets" / "trackshot.ico"


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    images = [make_icon(IDLE_COLOR, size) for size in SIZES]
    base, rest = images[-1], images[:-1]
    base.save(OUT, format="ICO", sizes=[(s, s) for s in SIZES], append_images=rest)
    print(f"{OUT}  ({OUT.stat().st_size / 1024:.1f} KB, {len(SIZES)} tamaños)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
