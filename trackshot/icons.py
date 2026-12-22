"""Íconos de Trackshot, dibujados con Pillow para no depender de archivos sueltos.

El dibujo es el del boceto: un ojo que mira de costado, con tres rayos arriba,
dentro de un recuadro de tiza sobre un tile negro, y TRACK / SHOT abajo.

Cada tamaño se dibuja por separado, porque achicar el grande no sirve:
- 96 px o más: el dibujo completo, con textura de tiza y las letras.
- Menos de 96: sin letras ni recuadro (serían ilegibles); el ojo y los rayos
  crecen y engordan para leerse a 16 px en la bandeja.

Grabando, el iris se llena de rojo.
"""

from __future__ import annotations

import math
import random

from PIL import Image, ImageChops, ImageDraw, ImageFilter

TILE = (13, 13, 15)
CHALK = (243, 241, 234)
RED = (232, 35, 31)

IDLE_COLOR = "#f3f1ea"  # compatibilidad: el color dominante del ícono en reposo
RECORDING_COLOR = "#e8231f"

SUPERSAMPLE = 4
TEXT_FROM = 96  # desde este tamaño el ícono lleva TRACK / SHOT

Point = tuple[float, float]


# --- trazos -------------------------------------------------------------------


def _bezier(p0: Point, p1: Point, p2: Point, p3: Point, steps: int = 24) -> list[Point]:
    out = []
    for i in range(steps + 1):
        t = i / steps
        a, b, c, d = (1 - t) ** 3, 3 * (1 - t) ** 2 * t, 3 * (1 - t) * t ** 2, t ** 3
        out.append((a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0],
                    a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1]))
    return out


def _arc(cx: float, cy: float, rx: float, ry: float, start: float, end: float,
         steps: int = 32) -> list[Point]:
    """Arco en grados, con y hacia abajo (0° a la derecha, 90° abajo)."""
    return [(cx + rx * math.cos(math.radians(start + (end - start) * i / steps)),
             cy + ry * math.sin(math.radians(start + (end - start) * i / steps)))
            for i in range(steps + 1)]


# Letras a mano alzada, en una caja de 1 × 1 (y hacia abajo). Solo las que usa
# el nombre: cada una es una lista de trazos.
_LETTERS: dict[str, list[list[Point]]] = {
    "T": [[(0, 0), (1, 0)], [(0.5, 0), (0.5, 1)]],
    "R": [[(0, 1), (0, 0), (0.5, 0)] + _arc(0.5, 0.26, 0.36, 0.26, -90, 90)[1:] + [(0, 0.52)],
          [(0.42, 0.52), (0.95, 1)]],
    "A": [[(0, 1), (0.5, 0), (1, 1)], [(0.2, 0.64), (0.8, 0.64)]],
    "C": [_arc(0.52, 0.5, 0.5, 0.5, -38, -322)],
    "K": [[(0.02, 0), (0.02, 1)], [(0.95, 0), (0.05, 0.6)], [(0.34, 0.42), (0.98, 1)]],
    "S": [_bezier((0.92, 0.14), (0.66, -0.07), (0.02, 0.03), (0.12, 0.32))
          + _bezier((0.12, 0.32), (0.2, 0.54), (0.86, 0.44), (0.93, 0.7))[1:]
          + _bezier((0.93, 0.7), (0.99, 0.96), (0.3, 1.08), (0.04, 0.84))[1:]],
    "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, 0.5), (1, 0.5)]],
    "O": [_arc(0.5, 0.5, 0.5, 0.5, 0, 360, 48)],
}


class _Pen:
    """Dibuja trazos redondeados en coordenadas 0..1 sobre una máscara."""

    def __init__(self, size: int) -> None:
        self.size = size
        self.mask = Image.new("L", (size, size), 0)
        self.draw = ImageDraw.Draw(self.mask)

    def _px(self, p: Point) -> Point:
        return p[0] * self.size, p[1] * self.size

    def line(self, points: list[Point], width: float) -> None:
        pts = [self._px(p) for p in points]
        w = max(1, round(width * self.size))
        self.draw.line(pts, fill=255, width=w, joint="curve")
        r = w / 2
        for x, y in (pts[0], pts[-1]):  # puntas redondas
            self.draw.ellipse([x - r, y - r, x + r, y + r], fill=255)

    def rounded_rect(self, box: tuple[float, float, float, float], radius: float,
                     width: float | None = None) -> None:
        x0, y0 = self._px(box[:2])
        x1, y1 = self._px(box[2:])
        r = radius * self.size
        if width is None:
            self.draw.rounded_rectangle([x0, y0, x1, y1], r, fill=255)
        else:
            self.draw.rounded_rectangle([x0, y0, x1, y1], r, outline=255,
                                        width=max(1, round(width * self.size)))

    def disc(self, center: Point, radius: float) -> None:
        x, y = self._px(center)
        r = radius * self.size
        self.draw.ellipse([x - r, y - r, x + r, y + r], fill=255)

    def word(self, text: str, box: tuple[float, float, float, float], width: float,
             slant: float = 0.0, gap: float = 0.28) -> None:
        """Escribe `text` llenando la caja; `slant` inclina como cursiva."""
        x0, y0, x1, y1 = box
        height = y1 - y0
        letter = (x1 - x0) / (len(text) + gap * (len(text) - 1))
        for index, char in enumerate(text):
            left = x0 + index * letter * (1 + gap)
            for stroke in _LETTERS[char]:
                self.line([(left + x * letter * 0.92 + (1 - y) * slant * height,
                            y0 + y * height) for x, y in stroke], width)


# --- el dibujo ----------------------------------------------------------------


def _eye(pen: _Pen, box: tuple[float, float, float, float], width: float) -> None:
    """Contorno del ojo: cúpula arriba y base apenas curva, cerrado."""
    x0, y0, x1, y1 = box
    cx, rx = (x0 + x1) / 2, (x1 - x0) / 2
    dome = _arc(cx, y1, rx, y1 - y0, 180, 360, 40)
    base = _bezier((x1, y1), (x1 - rx * 0.5, y1 + (y1 - y0) * 0.16),
                   (x0 + rx * 0.5, y1 + (y1 - y0) * 0.16), (x0, y1), 16)
    pen.line(dome + base[1:], width)


def _iris(box: tuple[float, float, float, float]) -> tuple[Point, float]:
    """El iris apoyado sobre la base, corrido hacia el lado al que mira."""
    x0, y0, x1, y1 = box
    r = (y1 - y0) * 0.5
    return (x1 - (x1 - x0) * 0.26, y1 - r * 0.92), r


def _rays(pen: _Pen, eye: tuple[float, float, float, float], width: float,
          reach: float, gap: float, spread: float = 36) -> None:
    """Tres rayos que salen de la cúpula en abanico, separados de ella por `gap`."""
    x0, y0, x1, y1 = eye
    cx, rx, ry = (x0 + x1) / 2, (x1 - x0) / 2, y1 - y0
    for angle in (-90 - spread, -90, -90 + spread):
        a = math.radians(angle)
        dx, dy = math.cos(a), math.sin(a)
        # Arrancan sobre una cúpula apenas más grande que la del ojo y salen
        # hacia afuera, como si el ojo brillara.
        start = (cx + (rx * 0.62 + gap) * dx, y1 + (ry + gap) * dy)
        pen.line([start, (start[0] + reach * dx, start[1] + reach * dy)], width)


def _chalk(mask: Image.Image, seed: int) -> Image.Image:
    """Bordes granulados y algún poro adentro, como tiza sobre pizarrón."""
    random.seed(seed)
    soft = mask.filter(ImageFilter.GaussianBlur(mask.width / 400))
    noise = Image.effect_noise(mask.size, 90).filter(ImageFilter.GaussianBlur(0.6))
    mixed = Image.blend(soft, noise, 0.38)
    grain = mixed.point(lambda v: 255 if v > 112 else 0)
    return ImageChops.multiply(grain, soft.point(lambda v: 255 if v > 40 else 0))


def _render(size: int, recording: bool) -> Image.Image:
    big = size >= TEXT_FROM
    ss = size * SUPERSAMPLE
    tile, white, red = _Pen(ss), _Pen(ss), _Pen(ss)

    margin = 0.03 if big else 0.02
    tile.rounded_rect((margin, margin, 1 - margin, 1 - margin), 0.2 if big else 0.22)

    if big:
        white.rounded_rect((0.185, 0.15, 0.815, 0.85), 0.1, width=0.032)
        eye = (0.31, 0.37, 0.69, 0.5)
        stroke = 0.032
        _rays(white, eye, stroke, reach=0.075, gap=0.05)
        white.word("TRACK", (0.27, 0.565, 0.73, 0.665), 0.03)
        red.word("SHOT", (0.31, 0.69, 0.68, 0.79), 0.034, slant=0.22)
    else:
        # A tamaño bandeja: sin recuadro ni letras, todo más grande y grueso.
        stroke = {20: 0.09, 24: 0.08, 32: 0.07}.get(size, 0.06)
        eye = (0.15, 0.45, 0.85, 0.76)
        _rays(white, eye, stroke, reach=0.13, gap=0.09, spread=40)

    _eye(white, eye, stroke)
    center, radius = _iris(eye)
    if recording:
        red.disc(center, radius + stroke / 2)
    else:
        ring = _Pen(ss)
        ring.disc(center, radius + stroke / 2)
        hole = _Pen(ss)
        hole.disc(center, radius - stroke / 2)
        white.mask = ImageChops.lighter(white.mask, ImageChops.subtract(ring.mask, hole.mask))

    white_mask, red_mask = white.mask, red.mask
    if big:
        white_mask, red_mask = _chalk(white_mask, size), _chalk(red_mask, size + 1)
    # El rojo tapa al blanco donde se cruzan (el iris lleno al grabar).
    white_mask = ImageChops.subtract(white_mask, red.mask)

    img = Image.new("RGBA", (ss, ss), (0, 0, 0, 0))
    img.paste(TILE, (0, 0), tile.mask)
    img.paste(CHALK, (0, 0), white_mask)
    img.paste(RED, (0, 0), red_mask)
    return img.resize((size, size), Image.LANCZOS)


# A 16 px, el tamaño de la bandeja con la pantalla al 100%, ningún achique se
# lee bien: va dibujado píxel por píxel. W = tiza, R = iris al grabar.
_PIXELS_16 = [
    ".##############.",
    "################",
    "################",
    "###W###WW###W###",
    "####W##WW##W####",
    "#####W#WW#W#####",
    "################",
    "#####WWWWWW#####",
    "###WW###RR#WW###",
    "##W####R##R##W##",
    "##W####R##R##W##",
    "##W#####RR###W##",
    "###WWWWWWWWWW###",
    "################",
    "################",
    ".##############.",
]
# Grabando, el iris se llena: estas celdas se pintan de rojo además del anillo.
_IRIS_FILL_16 = [(8, 9), (9, 9), (8, 10), (9, 10)]


def _pixel_16(recording: bool) -> Image.Image:
    img = Image.new("RGBA", (16, 16), (0, 0, 0, 0))
    for y, row in enumerate(_PIXELS_16):
        for x, cell in enumerate(row):
            if cell == "#":
                img.putpixel((x, y), TILE + (255,))
            elif cell == "W":
                img.putpixel((x, y), CHALK + (255,))
            elif cell == "R":
                img.putpixel((x, y), (RED if recording else CHALK) + (255,))
    if recording:
        for x, y in _IRIS_FILL_16:
            img.putpixel((x, y), RED + (255,))
    return img


def make_icon(size: int = 64, recording: bool = False) -> Image.Image:
    """El ícono a ese tamaño exacto, dibujado para ese tamaño."""
    if size == 16:
        return _pixel_16(recording)
    return _render(size, recording)


ICO_SIZES = [16, 20, 24, 32, 40, 48, 64, 128, 256]


def save_ico(path, recording: bool = False, sizes: list[int] = ICO_SIZES) -> None:
    """Un .ico con cada tamaño dibujado por separado, no achicado del grande."""
    images = [make_icon(size, recording) for size in sizes]
    images[-1].save(path, format="ICO", sizes=[(s, s) for s in sizes],
                    append_images=images[:-1])


ICON_IDLE = make_icon(64)
ICON_RECORDING = make_icon(64, recording=True)

_ICO_CACHE: dict[bool, str] = {}


def ico_file(recording: bool) -> str:
    """Ruta de un .ico con todos los tamaños, generado una vez por sesión."""
    import tempfile
    from pathlib import Path

    if recording not in _ICO_CACHE:
        folder = Path(tempfile.gettempdir()) / "Trackshot-iconos"
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / ("grabando.ico" if recording else "reposo.ico")
        save_ico(path, recording, sizes=[16, 20, 24, 32, 40, 48, 64])
        _ICO_CACHE[recording] = str(path)
    return _ICO_CACHE[recording]


def tray_icon_class(base: type) -> type:
    """Ícono de bandeja que carga el .ico en el tamaño exacto que pide Windows.

    pystray guarda la imagen como .ico achicándola sola y Windows termina
    mostrando una versión de 32 px reducida: a 16 px se ve borrosa. Esto le da
    a Windows los tamaños dibujados a mano. Si algo falla, vuelve a lo de pystray."""
    import ctypes

    user32 = ctypes.windll.user32
    user32.LoadImageW.restype = ctypes.c_void_p
    user32.LoadImageW.argtypes = [ctypes.c_void_p, ctypes.c_wchar_p, ctypes.c_uint,
                                  ctypes.c_int, ctypes.c_int, ctypes.c_uint]
    image_icon, load_from_file, sm_cxsmicon = 1, 0x10, 49

    class TrayIcon(base):
        def _assert_icon_handle(self):  # noqa: ANN202 - sobrescribe el de pystray
            if getattr(self, "_icon_handle", None):
                return
            try:
                side = user32.GetSystemMetrics(sm_cxsmicon) or 16
                path = ico_file(self.icon is ICON_RECORDING)
                self._icon_handle = user32.LoadImageW(None, path, image_icon, side, side,
                                                      load_from_file)
            except Exception:  # noqa: BLE001 - cualquier falla: el camino de pystray
                self._icon_handle = None
            if not self._icon_handle:
                super()._assert_icon_handle()

    return TrayIcon
