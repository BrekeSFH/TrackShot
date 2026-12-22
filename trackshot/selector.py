"""Overlay para definir el tamaño del área a grabar, arrastrando.

El rectángulo se fuerza a una relación de aspecto de video horizontal, así lo que
se graba entra derecho en cualquier reproductor sin bandas negras.
"""

from __future__ import annotations

import tkinter as tk
from typing import Callable

from . import theme as t
from . import win32c as w

MIN_WIDTH = 160
ACCENT = t.SIGNAL
CORNER = 22  # largo de las esquinas de visor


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


class _Chip:
    """Cartel opaco que flota sobre el velo y deja pasar los clics.

    El velo entero es semitransparente, así que un texto dibujado en él se lee
    mal sobre pantallas cargadas. Estos carteles van en su propia ventana."""

    def __init__(self, root: tk.Misc) -> None:
        self.win = tk.Toplevel(root)
        self.win.overrideredirect(True)
        self.win.attributes("-topmost", True)
        self.win.geometry("1x1+-32000+-32000")
        self.win.configure(bg=t.PAPER)
        self.frame = tk.Frame(self.win, bg=t.PAPER, padx=t.px(2), pady=t.px(2))
        self.frame.pack()
        self.labels: list[tk.Label] = []

    def add(self, text: str, bg: str, fg: str, kind: str = "body") -> tk.Label:
        label = tk.Label(self.frame, text=text, bg=bg, fg=fg, font=t.font(kind),
                         padx=t.px(10), pady=t.px(5))
        label.pack(side="left", fill="y")
        self.labels.append(label)
        return label

    def ready(self) -> None:
        self.win.update_idletasks()
        w.make_click_through(w.root_hwnd(self.win.winfo_id()))

    def size(self) -> tuple[int, int]:
        self.win.update_idletasks()
        return self.frame.winfo_reqwidth(), self.frame.winfo_reqheight()

    def place(self, x: int, y: int) -> None:
        width, height = self.size()
        # move_window la deja arriba de todo sin activarla. Un lift() de Tk acá
        # podría quitarle al velo la captura del mouse en pleno arrastre.
        w.move_window(w.root_hwnd(self.win.winfo_id()), int(x), int(y), width, height)

    def destroy(self) -> None:
        try:
            self.win.destroy()
        except tk.TclError:
            pass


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
    t.apply(root)

    win = tk.Toplevel(root)
    win.overrideredirect(True)
    win.geometry(f"{vw}x{vh}+{vx}+{vy}")
    win.attributes("-topmost", True)
    # Velo de tinta en vez de negro: la pantalla se tiñe del azul de la marca.
    win.attributes("-alpha", 0.4)
    win.configure(bg=t.INK)

    canvas = tk.Canvas(win, bg=t.INK, highlightthickness=0, cursor="crosshair")
    canvas.pack(fill="both", expand=True)

    # Indicación arriba, centrada en el monitor donde está el mouse.
    guide = _Chip(root)
    guide.add("// TRACKSHOT", t.SIGNAL, t.INK)
    guide.add(hint.upper(), t.INK, t.PAPER)
    if aspect:
        guide.add(_ratio_label(aspect), t.INK, t.SIGNAL)
    guide.ready()
    mx, my, mw, _mh = w.monitor_rect_at(*w.cursor_state()[:2])
    guide_w, _guide_h = guide.size()
    guide_at = (mx + (mw - guide_w) // 2, my + t.px(24))

    # Medidas mientras se arrastra: rótulo verde lleno, como el visor del ensamblador.
    measure = _Chip(root)
    measure_label = measure.add("", t.SIGNAL, t.INK, "title")
    measure.ready()

    state: dict = {"x": 0, "y": 0, "rect": None, "corners": [], "done": False, "box": None}

    def finish(result: tuple[int, int, int, int] | None) -> None:
        if state["done"]:
            return
        state["done"] = True
        try:
            win.grab_release()
        except tk.TclError:
            pass
        guide.destroy()
        measure.destroy()
        win.destroy()
        on_done(result)

    def on_press(event: tk.Event) -> None:
        state["x"], state["y"] = event.x, event.y
        guide.destroy()
        state["rect"] = canvas.create_rectangle(
            event.x, event.y, event.x, event.y, outline=ACCENT, width=t.px(2)
        )
        state["corners"] = [
            canvas.create_line(0, 0, 0, 0, fill=ACCENT, width=t.px(5), capstyle="projecting")
            for _ in range(8)
        ]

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

        right, bottom = left + width, top + height
        canvas.coords(state["rect"], left, top, right, bottom)

        # Esquinas de visor por fuera del rectángulo, para no tapar lo que se encuadra.
        arm = min(t.px(CORNER), width / 3, height / 3)
        off = t.px(4)
        segments = []
        for cx, cy, sx, sy in ((left, top, 1, 1), (right, top, -1, 1),
                               (left, bottom, 1, -1), (right, bottom, -1, -1)):
            ox, oy = cx - sx * off, cy - sy * off
            segments.append((ox, oy, ox + sx * (arm + off), oy))
            segments.append((ox, oy, ox, oy + sy * (arm + off)))
        for item, coords in zip(state["corners"], segments):
            canvas.coords(item, *coords)

        measure_label.configure(text=f"{int(width)} × {int(height)}")
        _w, chip_h = measure.size()
        chip_y = vy + top - chip_h - t.px(12)
        if chip_y < vy:
            chip_y = vy + top + t.px(12)  # sin lugar arriba: adentro del área
        measure.place(vx + left - off, chip_y)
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
    # Recién ahora, después de que el foco subió el velo: así la guía queda encima.
    guide.place(*guide_at)


def _ratio_label(aspect: float) -> str:
    for label, value in (("16:9", 16 / 9), ("16:10", 16 / 10), ("21:9", 21 / 9), ("4:3", 4 / 3)):
        if abs(aspect - value) < 0.01:
            return label
    return f"{aspect:.2f}:1"
