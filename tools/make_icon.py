"""Genera assets/trackshot.ico, el ícono del ejecutable y del instalador.

Cada tamaño se dibuja por separado en vez de reescalar uno grande: desde 96 px
lleva el dibujo completo con TRACK / SHOT, y los chicos solo el ojo, a 16 px
dibujado píxel por píxel.

    .venv\\Scripts\\python.exe tools\\make_icon.py
"""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trackshot.icons import ICO_SIZES, save_ico  # noqa: E402

OUT = Path(__file__).resolve().parent.parent / "assets" / "trackshot.ico"


def main() -> int:
    OUT.parent.mkdir(parents=True, exist_ok=True)
    save_ico(OUT)
    print(f"{OUT}  ({OUT.stat().st_size / 1024:.1f} KB, {len(ICO_SIZES)} tamaños)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
