"""Marco en pantalla del área a capturar, y el cartel de estado que lo acompaña.

Ambas ventanas son click-through, no roban el foco y se excluyen de la captura
con SetWindowDisplayAffinity: se ven en la pantalla pero no en el video.
"""

from __future__ import annotations

import tkinter as tk

from . import win32c as w

# Color que Windows vuelve transparente: el centro del marco queda hueco y los
# clics lo atraviesan. Tiene que ser un color que no usemos para dibujar.
TRANSPARENT = "#ff00fe"
EDGE_COLOR = "#101010"
EDGE_WIDTH = 2
REFRESH_MS = 33

COLOR_ARMED = "#4ade80"  # verde: encuadrando, todavía no graba
COLOR_RECORDING = "#f43f5e"  # rojo: grabando

HUD_GAP = 10


def _prepare(win: tk.Toplevel) -> bool:
    """Deja la ventana invisible a la captura y sorda al mouse."""
    hwnd = w.root_hwnd(win.winfo_id())
    w.make_click_through(hwnd)
    return w.exclude_from_capture(hwnd)


class BoundsOverlay:
    """Rectángulo que sigue al encuadre mientras se encuadra o se graba."""

    def __init__(
        self,
        root: tk.Tk,
        color: str = COLOR_ARMED,
        thickness: int = 2,
    ) -> None:
        self.root = root
        self.color = color
        self.thickness = max(1, int(thickness))
        self.win: tk.Toplevel | None = None
        self.canvas: tk.Canvas | None = None
        self._last: tuple | None = None
        self.excluded_from_capture = False

    def show(self) -> None:
        """Crea el marco. Debe llamarse desde el hilo de Tk."""
        if self.win is not None:
            return

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=TRANSPARENT)
        # Arranca minúscula y fuera de vista: el encuadre puede no estar resuelto
        # todavía, y _apply la reposiciona en cuanto llega.
        win.geometry("1x1+-32000+-32000")

        canvas = tk.Canvas(win, bg=TRANSPARENT, highlightthickness=0, borderwidth=0)
        canvas.pack(fill="both", expand=True)

        win.update_idletasks()
        try:
            win.attributes("-transparentcolor", TRANSPARENT)
        except tk.TclError:
            pass
        self.excluded_from_capture = _prepare(win)

        self.win, self.canvas = win, canvas
        self._last = None

    def hide(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = self.canvas = None
        self._last = None

    def set_region(self, region: tuple[int, int, int, int]) -> None:
        """Reposiciona y redibuja el marco. Barato si nada cambió."""
        key = (region, self.color, self.thickness)
        if key == self._last or self.win is None or self.canvas is None:
            return
        self._last = key
        x, y, width, height = region

        thickness = self.thickness
        pad = thickness + EDGE_WIDTH
        outer_w, outer_h = width + 2 * pad, height + 2 * pad

        w.move_window(w.root_hwnd(self.win.winfo_id()), x - pad, y - pad, outer_w, outer_h)

        canvas = self.canvas
        canvas.delete("all")
        canvas.configure(width=outer_w, height=outer_h)

        # El trazo de acento cae justo por fuera del área capturada, y la línea
        # oscura por fuera de él: así se lee tanto sobre fondo claro como oscuro.
        half = thickness / 2
        canvas.create_rectangle(
            pad - half, pad - half,
            pad + width + half, pad + height + half,
            outline=self.color, width=thickness,
        )
        edge = thickness + EDGE_WIDTH / 2
        canvas.create_rectangle(
            pad - edge, pad - edge,
            pad + width + edge, pad + height + edge,
            outline=EDGE_COLOR, width=EDGE_WIDTH,
        )


class HudWindow:
    """Cartel flotante pegado al marco, con el estado y las teclas disponibles."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.win: tk.Toplevel | None = None
        self.label: tk.Label | None = None
        self._last: tuple | None = None

    def show(self) -> None:
        if self.win is not None:
            return
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.geometry("1x1+-32000+-32000")
        win.configure(bg="#101010")

        label = tk.Label(
            win, text="", bg="#101010", fg="#f5f5f5",
            font=("Segoe UI", 10), padx=12, pady=6, justify="left",
        )
        label.pack()

        win.update_idletasks()
        _prepare(win)
        self.win, self.label = win, label
        self._last = None

    def hide(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = self.label = None
        self._last = None

    def update(self, text: str, region: tuple[int, int, int, int], accent: str) -> None:
        if self.win is None or self.label is None:
            return
        if (text, region, accent) == self._last:
            return
        self._last = (text, region, accent)

        self.label.configure(text=text, fg=accent)
        self.win.update_idletasks()
        width = self.label.winfo_reqwidth()
        height = self.label.winfo_reqheight()

        x, y, _rw, region_h = region
        top = y - height - HUD_GAP
        vx, vy, _vw, vh = w.virtual_screen()
        if top < vy:
            # Sin lugar arriba: lo colgamos debajo del marco.
            top = y + region_h + HUD_GAP
        top = min(top, vy + vh - height)

        w.move_window(w.root_hwnd(self.win.winfo_id()), max(vx, x), top, width, height)
