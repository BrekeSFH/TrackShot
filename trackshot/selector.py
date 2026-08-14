"""Overlay para definir el tamaño del área a grabar, arrastrando.

El rectángulo se fuerza a una relación de aspecto de video horizontal, así lo que
se graba entra derecho en cualquier reproductor sin bandas negras.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from . import win32c as w

MIN_WIDTH = 160
ACCENT = "#4ade80"


def parse_aspect(spec: str | None) -> float | None:
    """'16:9' -> 1.777…  ·  None o 'libre' -> sin restricción."""
    if not spec or str(spec).strip().lower() in {"libre", "free", "none"}:
        return None
    text = str(spec).replace("/", ":")
    try:
        width, height = (float(part) for part in text.split(":", 1))
        return width / height if height else None
    except (ValueError, ZeroDivisionError):
        return None


def _fit_aspect(dx: float, dy: float, aspect: float) -> tuple[float, float]:
    """Ajusta el arrastre al aspecto pedido, tomando el lado más grande."""
    width, height = abs(dx), abs(dy)
    if width / aspect >= height:
        height = width / aspect
    else:
        width = height * aspect
    return width, height


def select_region(
    root: tk.Tk,
    on_done: Callable[[tuple[int, int, int, int] | None], None],
    aspect: float | None = 16 / 9,
    hint: str = "Arrastrá para definir el área  ·  al soltar empieza a grabar  ·  Esc cancela",
) -> None:
    """Abre el overlay. Llama a on_done con (x, y, ancho, alto) o None.

    Debe ejecutarse en el hilo de Tk.
    """
    vx, vy, vw, vh = w.virtual_screen()

    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.geometry(f"{vw}x{vh}+{vx}+{vy}")
    win.attributes("-topmost", True)
    win.attributes("-alpha", 0.35)
    win.configure(bg="#000000")

    canvas = tk.Canvas(win, bg="#000000", highlightthickness=0, cursor="crosshair")
    canvas.pack(fill="both", expand=True)

    ratio_text = ""
    if aspect:
        ratio_text = f"   ·   {_ratio_label(aspect)}"
    hint_id = canvas.create_text(
        vw // 2, 44, text=hint + ratio_text, fill="#ffffff", font=("Segoe UI", 16)
    )

    state: dict = {"x": 0, "y": 0, "rect": None, "label": None, "done": False, "box": None}

    def finish(result: tuple[int, int, int, int] | None) -> None:
        if state["done"]:
            return
        state["done"] = True
        try:
            win.grab_release()
        except tk.TclError:
            pass
        win.destroy()
        on_done(result)

    def on_press(event: tk.Event) -> None:
        state["x"], state["y"] = event.x, event.y
        canvas.delete(hint_id)
        state["rect"] = canvas.create_rectangle(
            event.x, event.y, event.x, event.y, outline=ACCENT, width=2
        )
        state["label"] = canvas.create_text(
            event.x, event.y, text="", fill="#ffffff", font=("Segoe UI", 13, "bold"),
            anchor="sw",
        )

    def on_drag(event: tk.Event) -> None:
        if state["rect"] is None:
            return
        x0, y0 = state["x"], state["y"]
        dx, dy = event.x - x0, event.y - y0
        if aspect:
            width, height = _fit_aspect(dx, dy, aspect)
        else:
            width, height = abs(dx), abs(dy)

        x1 = x0 + (width if dx >= 0 else -width)
        y1 = y0 + (height if dy >= 0 else -height)
        left, top = min(x0, x1), min(y0, y1)

        canvas.coords(state["rect"], left, top, left + width, top + height)
        canvas.coords(state["label"], left, top - 8)
        canvas.itemconfigure(state["label"], text=f"{int(width)} × {int(height)}")
        state["box"] = (left, top, width, height)

    def on_release(_event: tk.Event) -> None:
        box = state["box"]
        if box is None or box[2] < MIN_WIDTH:
            finish(None)
            return
        left, top, width, height = box
        # H.264 exige lados pares. Con aspecto fijo derivamos el alto del ancho
        # ya redondeado, para no acumular el error de redondear los dos lados.
        width = int(width) & ~1
        if aspect:
            height = int(round(width / aspect / 2)) * 2
        else:
            height = int(height) & ~1
        finish((int(left) + vx, int(top) + vy, width, height))

    canvas.bind("<ButtonPress-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    win.bind("<Escape>", lambda _e: finish(None))
    win.bind("<Button-3>", lambda _e: finish(None))

    win.focus_force()
    try:
        win.grab_set()
    except tk.TclError:
        pass


def _ratio_label(aspect: float) -> str:
    for label, value in (("16:9", 16 / 9), ("16:10", 16 / 10), ("21:9", 21 / 9), ("4:3", 4 / 3)):
        if abs(aspect - value) < 0.01:
            return label
    return f"{aspect:.2f}:1"
