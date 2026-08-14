"""Captura de pantalla por GDI con el puntero dibujado dentro del frame.

Devuelve BGRA crudo listo para escribir en el stdin de ffmpeg, sin pasar por
Pillow ni conversiones intermedias.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes

from . import win32c as w


class Grabber:
    """Captura repetida de una región de tamaño fijo que puede moverse."""

    def __init__(
        self,
        width: int,
        height: int,
        draw_cursor: bool = True,
        highlight_cursor: bool = False,
        click_flash: bool = True,
        capture_layered: bool = False,
        highlight_radius: int = 17,
    ) -> None:
        self.width = width
        self.height = height
        self.draw_cursor = draw_cursor
        self.highlight_cursor = highlight_cursor
        self.click_flash = click_flash
        self.highlight_radius = highlight_radius
        self.rop = w.SRCCOPY | (w.CAPTUREBLT if capture_layered else 0)

        self._screen_dc = w.user32.GetDC(None)
        self._mem_dc = w.gdi32.CreateCompatibleDC(self._screen_dc)
        self._bitmap = w.gdi32.CreateCompatibleBitmap(self._screen_dc, width, height)
        self._old_bitmap = w.gdi32.SelectObject(self._mem_dc, self._bitmap)

        self._bmi = w.BITMAPINFO()
        hdr = self._bmi.bmiHeader
        hdr.biSize = ctypes.sizeof(w.BITMAPINFOHEADER)
        hdr.biWidth = width
        hdr.biHeight = -height  # negativo => filas top-down, como espera ffmpeg
        hdr.biPlanes = 1
        hdr.biBitCount = 32
        hdr.biCompression = w.BI_RGB

        self._buffer = ctypes.create_string_buffer(width * height * 4)
        self._hotspots: dict[int, tuple[int, int]] = {}
        self._pen_highlight = w.gdi32.CreatePen(w.PS_SOLID, 2, 0x00D7FF)  # BGR: ámbar
        self._pen_click = w.gdi32.CreatePen(w.PS_SOLID, 3, 0x3C14DC)  # BGR: rojo
        self._null_brush = w.gdi32.GetStockObject(w.NULL_BRUSH)
        self._closed = False

    def _hotspot(self, hcursor: int) -> tuple[int, int]:
        hs = self._hotspots.get(hcursor)
        if hs is None:
            hs = w.cursor_hotspot(hcursor)
            # El set de cursores del sistema es chico; el cache no crece sin control.
            if len(self._hotspots) > 64:
                self._hotspots.clear()
            self._hotspots[hcursor] = hs
        return hs

    def _paint_cursor(self, origin_x: int, origin_y: int) -> None:
        cx, cy, hcursor, visible = w.cursor_state()
        if not visible or not hcursor:
            return
        lx, ly = cx - origin_x, cy - origin_y
        if not (-64 < lx < self.width + 64 and -64 < ly < self.height + 64):
            return

        if self.highlight_cursor or self.click_flash:
            old_brush = w.gdi32.SelectObject(self._mem_dc, self._null_brush)
            clicking = self.click_flash and w.mouse_button_down()
            if self.highlight_cursor:
                r = self.highlight_radius
                old_pen = w.gdi32.SelectObject(self._mem_dc, self._pen_highlight)
                w.gdi32.Ellipse(self._mem_dc, lx - r, ly - r, lx + r, ly + r)
                w.gdi32.SelectObject(self._mem_dc, old_pen)
            if clicking:
                # Proporcional al halo, para que acompañe si se cambia el radio.
                r = int(self.highlight_radius * 1.5)
                old_pen = w.gdi32.SelectObject(self._mem_dc, self._pen_click)
                w.gdi32.Ellipse(self._mem_dc, lx - r, ly - r, lx + r, ly + r)
                w.gdi32.SelectObject(self._mem_dc, old_pen)
            w.gdi32.SelectObject(self._mem_dc, old_brush)

        hot_x, hot_y = self._hotspot(hcursor)
        w.user32.DrawIconEx(
            self._mem_dc, lx - hot_x, ly - hot_y, wintypes.HICON(hcursor),
            0, 0, 0, None, w.DI_NORMAL,
        )

    def grab(self, x: int, y: int) -> bytes:
        """Captura la región cuyo vértice superior izquierdo es (x, y)."""
        w.gdi32.BitBlt(
            self._mem_dc, 0, 0, self.width, self.height,
            self._screen_dc, x, y, self.rop,
        )
        if self.draw_cursor:
            self._paint_cursor(x, y)
        w.gdi32.GetDIBits(
            self._mem_dc, self._bitmap, 0, self.height,
            self._buffer, ctypes.byref(self._bmi), w.DIB_RGB_COLORS,
        )
        return self._buffer.raw

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        w.gdi32.SelectObject(self._mem_dc, self._old_bitmap)
        w.gdi32.DeleteObject(self._bitmap)
        w.gdi32.DeleteObject(self._pen_highlight)
        w.gdi32.DeleteObject(self._pen_click)
        w.gdi32.DeleteDC(self._mem_dc)
        w.user32.ReleaseDC(None, self._screen_dc)

    def __enter__(self) -> "Grabber":
        return self

    def __exit__(self, *_exc) -> None:
        self.close()
