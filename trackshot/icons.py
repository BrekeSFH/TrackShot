"""Íconos de la bandeja, generados con Pillow para no depender de archivos sueltos.

Se dibujan sobre una grilla de 16×16, como pixel art: a 16 px cada celda es un
píxel y a tamaños grandes las celdas crecen sin perder el borde duro.
"""

from __future__ import annotations

from PIL import Image, ImageDraw

IDLE_COLOR = "#2fb35a"  # el verde fósforo, un poco más oscuro para leerse en barras claras
RECORDING_COLOR = "#e5484d"

GRID = 16

# Esquinas del visor: brazos de 5 celdas y 2 de grosor.
_CORNER = [(x, y) for x in range(5) for y in range(2)] + [(x, y) for x in range(2) for y in range(2, 5)]
# Centro en reposo: damero de 2×2 bloques de 2 celdas (los «data shapes»).
_CHECKER = [(x, y) for x in range(6, 10) for y in range(6, 10)
            if ((x - 6) // 2 + (y - 6) // 2) % 2 == 0]
# Centro grabando: bloque lleno.
_SOLID = [(x, y) for x in range(5, 11) for y in range(5, 11)]


def _cells(recording: bool) -> list[tuple[int, int]]:
    cells: list[tuple[int, int]] = []
    for x, y in _CORNER:
        cells += [(x, y), (GRID - 1 - x, y), (x, GRID - 1 - y), (GRID - 1 - x, GRID - 1 - y)]
    return cells + (_SOLID if recording else _CHECKER)


def make_icon(accent: str, size: int = 64, recording: bool | None = None) -> Image.Image:
    """Visor de cuatro esquinas con el centro en damero (o lleno si graba)."""
    if recording is None:
        recording = accent.lower() == RECORDING_COLOR
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cell = size / GRID
    for x, y in _cells(recording):
        x0, y0 = round(x * cell), round(y * cell)
        x1, y1 = round((x + 1) * cell) - 1, round((y + 1) * cell) - 1
        draw.rectangle([x0, y0, x1, y1], fill=accent)
    return img


ICON_IDLE = make_icon(IDLE_COLOR)
ICON_RECORDING = make_icon(RECORDING_COLOR)
