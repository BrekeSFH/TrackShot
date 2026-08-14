"""Cámara que sigue al puntero.

El encuadre no se pega al cursor: hay una zona muerta central donde el mouse se
mueve sin arrastrar la cámara, y fuera de ella el encuadre persigue el objetivo
con suavizado exponencial. Sin esto el video queda inmirable por el temblor de
la mano.
"""

from __future__ import annotations


class CameraTracker:
    def __init__(
        self,
        view_w: int,
        view_h: int,
        bounds: tuple[int, int, int, int],
        dead_zone: float = 0.35,
        smoothing: float = 0.18,
        start: tuple[int, int] | None = None,
    ) -> None:
        self.view_w = view_w
        self.view_h = view_h
        self.bounds = bounds
        self.dead_zone = max(0.0, min(0.95, dead_zone))
        self.smoothing = max(0.02, min(1.0, smoothing))

        bx, by, bw, bh = bounds
        # Rango válido del centro para que el encuadre no salga de la pantalla.
        # Si el encuadre es más grande que el escritorio, el centro queda fijo.
        self.min_cx = bx + view_w / 2
        self.max_cx = max(self.min_cx, bx + bw - view_w / 2)
        self.min_cy = by + view_h / 2
        self.max_cy = max(self.min_cy, by + bh - view_h / 2)

        cx, cy = start if start else (bx + bw / 2, by + bh / 2)
        self.cx = self._clamp(cx, self.min_cx, self.max_cx)
        self.cy = self._clamp(cy, self.min_cy, self.max_cy)

    @staticmethod
    def _clamp(v: float, lo: float, hi: float) -> float:
        return lo if v < lo else hi if v > hi else v

    def snap_to(self, x: float, y: float) -> None:
        """Centra de golpe, sin suavizado (para el primer frame)."""
        self.cx = self._clamp(x, self.min_cx, self.max_cx)
        self.cy = self._clamp(y, self.min_cy, self.max_cy)

    def update(self, cursor_x: float, cursor_y: float) -> tuple[int, int]:
        """Avanza un frame y devuelve el vértice superior izquierdo del encuadre."""
        half_dx = self.view_w * self.dead_zone / 2
        half_dy = self.view_h * self.dead_zone / 2

        target_cx = self.cx
        if cursor_x > self.cx + half_dx:
            target_cx = cursor_x - half_dx
        elif cursor_x < self.cx - half_dx:
            target_cx = cursor_x + half_dx

        target_cy = self.cy
        if cursor_y > self.cy + half_dy:
            target_cy = cursor_y - half_dy
        elif cursor_y < self.cy - half_dy:
            target_cy = cursor_y + half_dy

        self.cx += (target_cx - self.cx) * self.smoothing
        self.cy += (target_cy - self.cy) * self.smoothing
        self.cx = self._clamp(self.cx, self.min_cx, self.max_cx)
        self.cy = self._clamp(self.cy, self.min_cy, self.max_cy)

        return int(round(self.cx - self.view_w / 2)), int(round(self.cy - self.view_h / 2))
