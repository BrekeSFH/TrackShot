"""Íconos de la bandeja, generados con Pillow para no depender de archivos sueltos."""

from __future__ import annotations

from PIL import Image, ImageDraw

IDLE_COLOR = "#2f9e44"
RECORDING_COLOR = "#e03131"


def make_icon(accent: str, size: int = 64) -> Image.Image:
    """Marco de encuadre con un punto de grabación al centro."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    margin = size * 0.13
    arm = size * 0.27
    stroke = max(2, int(size * 0.09))
    far = size - margin

    for x, y, dx, dy in (
        (margin, margin, 1, 1),
        (far, margin, -1, 1),
        (margin, far, 1, -1),
        (far, far, -1, -1),
    ):
        draw.line([(x, y), (x + dx * arm, y)], fill=accent, width=stroke)
        draw.line([(x, y), (x, y + dy * arm)], fill=accent, width=stroke)

    radius = size * 0.17
    center = size / 2
    draw.ellipse(
        [center - radius, center - radius, center + radius, center + radius], fill=accent
    )
    return img


ICON_IDLE = make_icon(IDLE_COLOR)
ICON_RECORDING = make_icon(RECORDING_COLOR)
