"""Marco en pantalla del área a capturar, y el cartel de estado que lo acompaña.

Ambas ventanas son click-through, no roban el foco y se excluyen de la captura
con SetWindowDisplayAffinity: se ven en la pantalla pero no en el video.
"""

from __future__ import annotations

import tkinter as tk

from . import theme as t
from . import win32c as w

# Color que Windows vuelve transparente: el centro del marco queda hueco y los
# clics lo atraviesan. Tiene que ser un color que no usemos para dibujar.
TRANSPARENT = "#ff00fe"
EDGE_COLOR = t.INK
EDGE_WIDTH = 2
REFRESH_MS = 16  # a 60 Hz, igual que la cámara: el marco no va a los saltos

COLOR_ARMED = t.SIGNAL  # verde: encuadrando, todavía no graba
COLOR_RECORDING = t.REC  # rojo: grabando

HUD_GAP = 10
CORNER = 18  # largo de las esquinas de visor
CORNER_EXTRA = 3  # cuánto sobresalen por fuera del marco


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
        self._region: tuple | None = None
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
        self._region = None

    def hide(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = self.canvas = None
        self._last = None
        self._region = None

    def set_region(self, region: tuple[int, int, int, int]) -> None:
        """Reposiciona el marco y lo redibuja solo si cambió su forma.

        Durante el seguimiento se llama hasta 60 veces por segundo y casi siempre
        cambia solo la posición: mover la ventana alcanza."""
        if self.win is None or self.canvas is None or region == self._region:
            return
        self._region = region
        x, y, width, height = region

        thickness = self.thickness
        pad = thickness + EDGE_WIDTH + t.px(CORNER_EXTRA)
        outer_w, outer_h = width + 2 * pad, height + 2 * pad

        w.move_window(w.root_hwnd(self.win.winfo_id()), x - pad, y - pad, outer_w, outer_h)

        key = (width, height, self.color, self.thickness)
        if key == self._last:
            return
        self._last = key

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

        # Esquinas de visor, como en el ícono: ocupan toda la banda que rodea el
        # área, así nunca invaden lo que se graba.
        arm = min(t.px(CORNER), width // 3, height // 3) + pad
        for x0, y0, dx, dy in ((0, 0, 1, 1), (outer_w, 0, -1, 1),
                               (0, outer_h, 1, -1), (outer_w, outer_h, -1, -1)):
            canvas.create_rectangle(x0, y0, x0 + dx * arm, y0 + dy * pad,
                                    fill=self.color, outline=EDGE_COLOR, width=1)
            canvas.create_rectangle(x0, y0, x0 + dx * pad, y0 + dy * arm,
                                    fill=self.color, outline=EDGE_COLOR, width=1)


class HudWindow:
    """Cartel flotante pegado al marco: [● REC │ 00:12 │ qué hacer para detener]."""

    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.win: tk.Toplevel | None = None
        self.frame: tk.Frame | None = None
        self.tag: tk.Label | None = None
        self.clock: tk.Label | None = None
        self.label: tk.Label | None = None
        self._last: tuple | None = None

    def show(self) -> None:
        if self.win is not None:
            return
        t.apply(self.root)
        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.geometry("1x1+-32000+-32000")
        win.configure(bg=t.INK)

        # Borde de papel finito: el cartel se lee sobre cualquier fondo.
        frame = tk.Frame(win, bg=t.PAPER, padx=t.px(2), pady=t.px(2))
        frame.pack()
        tag = tk.Label(frame, text="● REC", bg=COLOR_RECORDING, fg=t.INK,
                       font=t.font(), padx=t.px(8), pady=t.px(5))
        tag.pack(side="left", fill="y")
        clock = tk.Label(frame, text="", bg=t.INK, fg=t.PAPER, font=t.font("title"),
                         padx=t.px(10))
        clock.pack(side="left", fill="y")
        label = tk.Label(frame, text="", bg=t.INK, fg=t.INK_FAINT, font=t.font(),
                         padx=t.px(10), justify="left")
        label.pack(side="left", fill="y")

        win.update_idletasks()
        _prepare(win)
        self.win, self.frame, self.tag, self.clock, self.label = win, frame, tag, clock, label
        self._last = None

    def hide(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except tk.TclError:
                pass
        self.win = self.frame = self.tag = self.clock = self.label = None
        self._last = None

    def update(self, elapsed: str, detail: str, region: tuple[int, int, int, int],
               accent: str) -> None:
        if self.win is None or self.frame is None:
            return
        if (elapsed, detail, region, accent) == self._last:
            return
        self._last = (elapsed, detail, region, accent)

        self.tag.configure(bg=accent)
        self.clock.configure(text=elapsed)
        self.label.configure(text=detail.upper())
        self.win.update_idletasks()
        width = self.frame.winfo_reqwidth()
        height = self.frame.winfo_reqheight()

        x, y, _rw, region_h = region
        top = y - height - HUD_GAP
        vx, vy, _vw, vh = w.virtual_screen()
        if top < vy:
            # Sin lugar arriba: lo colgamos debajo del marco.
            top = y + region_h + HUD_GAP
        top = min(top, vy + vh - height)

        w.move_window(w.root_hwnd(self.win.winfo_id()), max(vx, x), top, width, height)
