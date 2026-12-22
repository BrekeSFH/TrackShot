"""Cámara que sigue al puntero.

El encuadre no se pega al cursor: hay una zona muerta central donde el mouse se
mueve sin arrastrar la cámara, y fuera de ella el encuadre persigue el objetivo
con suavizado exponencial. Sin esto el video queda inmirable por el temblor de
la mano.

Dos reglas más evitan que la cámara se quede atrás:

- El suavizado se mide en tiempo, no en cuadros. Así se siente igual a 15 que a
  60 fps, y la cámara puede actualizarse más seguido que el video.
- Una correa: por rápido que vaya el mouse, el puntero nunca queda a menos de
  `LEASH` del borde. Con movimientos bruscos la cámara va pegada; cuando el mouse
  se calma, el suavizado lo vuelve a llevar a la zona muerta.
"""

from __future__ import annotations

# El suavizado configurado es la fracción del camino que se recorre en un
# cuadro a esta cadencia: el comportamiento histórico, a los 15 fps por defecto.
REFERENCE_FPS = 15.0

# Margen mínimo entre el puntero y el borde del encuadre, como fracción del lado.
# Deja lugar para que se vea el dibujo del cursor entero, no solo la punta.
LEASH = 0.12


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

        # La correa nunca puede caer dentro de la zona muerta: si no, la cámara
        # arrastraría al puntero antes de que salga de ella.
        self.leash_x = min(view_w * LEASH, view_w * (1 - self.dead_zone) / 2)
        self.leash_y = min(view_h * LEASH, view_h * (1 - self.dead_zone) / 2)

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

    @staticmethod
    def _chase(center: float, cursor: float, half_dead: float) -> float:
        """Adónde tiene que ir el centro para que el cursor quede en la zona muerta."""
        if cursor > center + half_dead:
            return cursor - half_dead
        if cursor < center - half_dead:
            return cursor + half_dead
        return center

    @staticmethod
    def _leash(center: float, cursor: float, half_view: float, margin: float) -> float:
        """Corre el centro lo justo para que el cursor no quede pegado al borde."""
        reach = half_view - margin
        if cursor > center + reach:
            return cursor - reach
        if cursor < center - reach:
            return cursor + reach
        return center

    def snap_to(self, x: float, y: float) -> None:
        """Centra de golpe, sin suavizado (para el primer frame)."""
        self.cx = self._clamp(x, self.min_cx, self.max_cx)
        self.cy = self._clamp(y, self.min_cy, self.max_cy)

    def update(self, cursor_x: float, cursor_y: float, dt: float | None = None
               ) -> tuple[int, int]:
        """Avanza `dt` segundos y devuelve el vértice superior izquierdo del encuadre.

        Sin `dt` avanza un cuadro a la cadencia de referencia."""
        steps = (dt if dt is not None else 1 / REFERENCE_FPS) * REFERENCE_FPS
        gain = 1 - (1 - self.smoothing) ** max(0.0, steps)

        target_cx = self._chase(self.cx, cursor_x, self.view_w * self.dead_zone / 2)
        target_cy = self._chase(self.cy, cursor_y, self.view_h * self.dead_zone / 2)
        self.cx += (target_cx - self.cx) * gain
        self.cy += (target_cy - self.cy) * gain

        self.cx = self._leash(self.cx, cursor_x, self.view_w / 2, self.leash_x)
        self.cy = self._leash(self.cy, cursor_y, self.view_h / 2, self.leash_y)

        self.cx = self._clamp(self.cx, self.min_cx, self.max_cx)
        self.cy = self._clamp(self.cy, self.min_cy, self.max_cy)

        return int(round(self.cx - self.view_w / 2)), int(round(self.cy - self.view_h / 2))
