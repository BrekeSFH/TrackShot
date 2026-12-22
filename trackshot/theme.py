"""Tema visual: papel y tinta, con el verde fósforo como única señal.

Todo lo que se ve sale de acá: colores, tipografía, estilos ttk y los pocos
widgets propios que ttk no trae (selector segmentado, deslizador de ticks,
barra de bloques, grupos con borde punteado y celdas rotuladas).

La tipografía es Departure Mono (OFL), una monoespaciada pixel. Se carga en
privado para el proceso: no se instala en el sistema. Si no está, cae a Consolas.
"""

from __future__ import annotations

import ctypes
import sys
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import ttk
from typing import Callable

from PIL import Image, ImageDraw, ImageTk

# --- tokens -----------------------------------------------------------------

PAPER = "#ecebe4"  # fondo hueso
PAPER_DEEP = "#dfddd2"  # hover, pistas, filas
FIELD = "#f7f6f1"  # dentro de campos y celdas
INK = "#1d2145"  # tinta azul noche: texto, bordes, bloques invertidos
INK_SOFT = "#5c6080"  # textos secundarios
INK_FAINT = "#a9aabb"  # deshabilitado, ticks vacíos
INK_DIM = "#2f3563"  # bloques apagados sobre tinta
SIGNAL = "#4fd07a"  # verde fósforo: lo activo, sobre tinta o como relleno
SIGNAL_DEEP = "#1e7d44"  # el mismo verde, legible sobre papel
REC = "#e5484d"  # grabando
WARN = "#a14a06"

FONT_FILE = Path(__file__).resolve().parent / "fonts" / "DepartureMono-Regular.otf"
FAMILY = "Departure Mono"
FALLBACK = "Consolas"

# Tamaños en píxeles a 96 ppp. Departure Mono está dibujada sobre una grilla de
# 11 px: solo sus múltiplos salen nítidos. A 13 px, por ejemplo, Windows la
# suaviza y el texto queda gris. Por eso el cuerpo también va a 11.
SIZES = {"small": 11, "body": 11, "title": 22}

BORDER = 2  # grosor de todos los trazos de tinta
SHADOW = 3  # desplazamiento de la sombra dura de los botones

_family = FALLBACK
_scale = 1.0
_fonts_loaded = False


# --- escala y tipografía ----------------------------------------------------


def px(value: float) -> int:
    """Píxeles a 96 ppp → píxeles reales, según la escala del monitor."""
    return max(1, int(round(value * _scale)))


def font(kind: str = "body") -> tuple[str, int]:
    # Tamaño negativo = píxeles, así la grilla de la fuente no depende de los puntos.
    return (_family, -px(SIZES[kind]))


def load_fonts() -> bool:
    """Registra la tipografía solo para este proceso. Idempotente."""
    global _fonts_loaded, _family
    if _fonts_loaded:
        return _family == FAMILY
    _fonts_loaded = True
    if sys.platform != "win32" or not FONT_FILE.is_file():
        return False
    fr_private = 0x10
    try:
        added = ctypes.windll.gdi32.AddFontResourceExW(str(FONT_FILE), fr_private, 0)
    except OSError:
        return False
    if added:
        _family = FAMILY
    return bool(added)


# --- aplicar el tema --------------------------------------------------------


def apply(widget: tk.Misc) -> None:
    """Deja listo el tema en la raíz de Tk de este widget. Idempotente."""
    global _scale
    root = widget._root()  # noqa: SLF001 - la raíz real, aunque nos pasen un Toplevel
    if getattr(root, "_trackshot_theme", False):
        return
    root._trackshot_theme = True  # type: ignore[attr-defined]
    root._trackshot_images = []  # type: ignore[attr-defined]

    load_fonts()
    _scale = max(1.0, root.winfo_fpixels("1i") / 96)

    for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont",
                 "TkCaptionFont", "TkFixedFont", "TkTooltipFont"):
        try:
            tkfont.nametofont(name, root=root).configure(
                family=_family, size=-px(SIZES["body"]), weight="normal")
        except tk.TclError:
            pass

    root.option_add("*Background", PAPER)
    root.option_add("*Foreground", INK)
    root.option_add("*TCombobox*Listbox.background", FIELD)
    root.option_add("*TCombobox*Listbox.foreground", INK)
    root.option_add("*TCombobox*Listbox.selectBackground", INK)
    root.option_add("*TCombobox*Listbox.selectForeground", SIGNAL)
    root.option_add("*TCombobox*Listbox.font", font())
    root.option_add("*TCombobox*Listbox.relief", "flat")

    _style(root)

    try:
        from .icons import make_icon

        # Varios tamaños: Windows elige el de la barra de título y el de Alt+Tab.
        root.iconphoto(True, *(_photo(root, make_icon(size)) for size in (64, 32, 16)))
    except tk.TclError:
        pass


def _photo(root: tk.Misc, image: Image.Image) -> ImageTk.PhotoImage:
    photo = ImageTk.PhotoImage(image, master=root)
    root._trackshot_images.append(photo)  # type: ignore[attr-defined]  # que no lo recoja el GC
    return photo


def _button_image(face: str, edge: str, shadow: bool, pressed: bool = False) -> Image.Image:
    """Cara con borde de tinta y sombra dura abajo a la derecha, como un plugin de audio."""
    b, sh, inner = px(BORDER), px(SHADOW), px(12)
    size = 2 * b + inner + sh
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    off = sh if pressed else 0
    if shadow and not pressed:
        draw.rectangle([sh, sh, size - 1, size - 1], fill=INK)
    draw.rectangle([off, off, off + size - sh - 1, off + size - sh - 1],
                   fill=face, outline=edge, width=b)
    return img


def _check_image(on: bool, edge: str, mark: str) -> Image.Image:
    """Casilla cuadrada con una cruz, y margen a la derecha para separar el texto."""
    b, box, gap = px(BORDER), px(16), px(8)
    img = Image.new("RGBA", (box + gap, box), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    draw.rectangle([0, 0, box - 1, box - 1], fill=FIELD, outline=edge, width=b)
    if on:
        inset = b + px(2)
        far = box - 1 - inset
        draw.line([(inset, inset), (far, far)], fill=mark, width=b)
        draw.line([(inset, far), (far, inset)], fill=mark, width=b)
    return img


def _style(root: tk.Misc) -> None:
    style = ttk.Style(root)
    style.theme_use("clam")
    b, sh = px(BORDER), px(SHADOW)

    style.configure(
        ".", background=PAPER, foreground=INK, font=font(), bordercolor=INK,
        lightcolor=PAPER, darkcolor=PAPER, troughcolor=PAPER_DEEP, focuscolor=INK,
        selectbackground=INK, selectforeground=SIGNAL, fieldbackground=FIELD,
        insertcolor=INK, arrowcolor=INK, insertwidth=px(2),
    )
    style.map(".", foreground=[("disabled", INK_FAINT)])

    # Textos.
    style.configure("TFrame", background=PAPER)
    style.configure("Field.TFrame", background=FIELD)
    style.configure("TLabel", background=PAPER, foreground=INK)
    style.configure("Hint.TLabel", foreground=INK_SOFT, font=font("small"))
    style.configure("Ok.TLabel", foreground=SIGNAL_DEEP)
    style.configure("Warn.TLabel", foreground=WARN, font=font("small"))
    style.configure("Title.TLabel", font=font("title"))
    style.configure("Field.TLabel", background=FIELD)

    # Botones: imagen de nueve partes con la sombra horneada.
    pad = b + px(2)
    border = (pad, pad, pad + sh, pad + sh)
    for name, face, hover in (("ts.button", PAPER, PAPER_DEEP),
                              ("ts.primary", SIGNAL, "#6ddc92")):
        images = {
            "normal": _button_image(face, INK, True),
            "active": _button_image(hover, INK, True),
            "pressed": _button_image(hover, INK, False, pressed=True),
            "disabled": _button_image(PAPER, INK_FAINT, False),
        }
        photos = {key: _photo(root, img) for key, img in images.items()}
        style.element_create(
            name, "image", photos["normal"],
            ("disabled", photos["disabled"]),
            ("pressed", photos["pressed"]),
            ("active", photos["active"]),
            border=border, sticky="nsew",
        )
    for style_name, element in (("TButton", "ts.button"), ("Primary.TButton", "ts.primary")):
        style.layout(style_name, [
            (element, {"sticky": "nsew", "children": [
                ("Button.padding", {"sticky": "nsew", "children": [
                    ("Button.label", {"sticky": "nsew"}),
                ]}),
            ]}),
        ])
        style.configure(style_name, padding=(px(10), px(4)), foreground=INK,
                        anchor="center", font=font())
        # Al apretar, la cara baja sobre su sombra y el texto la acompaña.
        style.map(style_name,
                  foreground=[("disabled", INK_FAINT)],
                  padding=[("pressed", (px(10) + sh, px(4) + sh, px(10) - sh, px(4) - sh))])

    # Casillas.
    on, off = _photo(root, _check_image(True, INK, INK)), _photo(root, _check_image(False, INK, INK))
    dis_on = _photo(root, _check_image(True, INK_FAINT, INK_FAINT))
    dis_off = _photo(root, _check_image(False, INK_FAINT, INK_FAINT))
    style.element_create(
        "ts.check", "image", off,
        ("disabled", "selected", dis_on), ("disabled", dis_off), ("selected", on),
        sticky="w",
    )
    style.layout("TCheckbutton", [
        ("Checkbutton.padding", {"sticky": "nsew", "children": [
            ("ts.check", {"side": "left", "sticky": ""}),
            ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                ("Checkbutton.label", {"sticky": "nsew"}),
            ]}),
        ]}),
    ])
    style.configure("TCheckbutton", background=PAPER, padding=(0, px(3)))
    style.map("TCheckbutton", background=[("active", PAPER)])

    # Campos: borde de tinta de dos píxeles (borde + bisel del mismo color).
    for widget in ("TEntry", "TSpinbox", "TCombobox"):
        style.configure(widget, fieldbackground=FIELD, bordercolor=INK, lightcolor=INK,
                        darkcolor=INK, padding=(px(6), px(3)), arrowsize=px(12),
                        background=PAPER)
        style.map(widget,
                  lightcolor=[("focus", SIGNAL_DEEP)], darkcolor=[("focus", SIGNAL_DEEP)],
                  fieldbackground=[("readonly", FIELD), ("disabled", PAPER)],
                  bordercolor=[("disabled", INK_FAINT)])
        # Variante sin borde, para ir dentro de una celda que ya lo tiene.
        style.configure(f"Cell.{widget}", fieldbackground=FIELD, bordercolor=FIELD,
                        lightcolor=FIELD, darkcolor=FIELD, background=FIELD,
                        padding=(px(2), px(2)))
        style.map(f"Cell.{widget}",
                  lightcolor=[("focus", SIGNAL)], darkcolor=[("focus", FIELD)],
                  bordercolor=[("focus", FIELD)], fieldbackground=[("readonly", FIELD)])
    style.map("TCombobox", selectbackground=[("readonly", FIELD)],
              selectforeground=[("readonly", INK)])
    style.map("Cell.TCombobox", selectbackground=[("readonly", FIELD)],
              selectforeground=[("readonly", INK)])

    # Barras de desplazamiento chatas: guía de papel, cursor de tinta.
    for orient in ("Vertical", "Horizontal"):
        style.configure(f"{orient}.TScrollbar", background=PAPER, troughcolor=PAPER_DEEP,
                        bordercolor=INK, lightcolor=PAPER, darkcolor=PAPER,
                        arrowcolor=INK, gripcount=0, arrowsize=px(14))
        style.map(f"{orient}.TScrollbar", background=[("active", SIGNAL)],
                  lightcolor=[("active", SIGNAL)], darkcolor=[("active", SIGNAL)])

    style.configure("TSeparator", background=INK)


def window(win: tk.Toplevel | tk.Tk, title: str) -> None:
    """Prepara una ventana del tema."""
    apply(win)
    win.title(title)
    win.configure(background=PAPER)


def center(win: tk.Toplevel) -> None:
    """Centra la ventana en el área útil del monitor donde está el mouse.

    Sin esto Tk la abre donde quiere y, en pantallas bajas, el pie con los
    botones puede quedar debajo de la barra de tareas."""
    from . import win32c as w

    win.update_idletasks()
    width = max(win.winfo_width(), win.winfo_reqwidth())
    height = max(win.winfo_height(), win.winfo_reqheight())
    try:
        x, y = w.cursor_state()[:2]
        ax, ay, aw, ah = w.work_area_at(x, y)
    except (OSError, AttributeError):
        return
    chrome = px(32)  # barra de título, que no cuenta en el alto pedido
    left = ax + max(0, (aw - width) // 2)
    top = ay + max(0, (ah - height - chrome) // 2)
    win.geometry(f"+{left}+{top}")


# --- piezas -----------------------------------------------------------------


_BAYER = [[0, 8, 2, 10], [12, 4, 14, 6], [3, 11, 1, 9], [15, 7, 13, 5]]


def _dither_strip(width: int, rows: int, cell: int) -> Image.Image:
    """Degradé de tinta a papel por tramado ordenado, en cuadros gruesos."""
    cols = width // cell + 1
    img = Image.new("RGB", (cols * cell, rows * cell), PAPER)
    draw = ImageDraw.Draw(img)
    for row in range(rows):
        density = 1 - (row + 0.5) / rows
        for col in range(cols):
            if _BAYER[row % 4][col % 4] / 16 < density:
                x, y = col * cell, row * cell
                draw.rectangle([x, y, x + cell - 1, y + cell - 1], fill=INK)
    return img


def banner(parent: tk.Misc, title: str, tag: str = "TRACKSHOT", meta: str | None = None
           ) -> tk.Frame:
    """Cabecera de tinta: rótulo chico, título en verde y una tira de datos,
    rematada por un tramado que la funde con el papel."""
    from . import __version__

    root = parent._root()  # noqa: SLF001
    outer = tk.Frame(parent, background=PAPER)

    block = tk.Frame(outer, background=INK, padx=px(16), pady=px(12))
    block.pack(fill="x")

    left = tk.Frame(block, background=INK)
    left.pack(side="left", fill="y")
    tk.Label(left, text=f"// {tag}", background=INK, foreground=PAPER,
             font=font("small")).pack(anchor="w")
    tk.Label(left, text=title.upper(), background=INK, foreground=SIGNAL,
             font=font("title")).pack(anchor="w", pady=(px(2), 0))

    right = tk.Frame(block, background=INK)
    right.pack(side="right", fill="y")
    badge = tk.Frame(right, background=PAPER, padx=px(BORDER), pady=px(BORDER))
    badge.pack(anchor="e")
    tk.Label(badge, text=meta or f"v{__version__}", background=INK, foreground=PAPER,
             font=font("small"), padx=px(6), pady=px(1)).pack()
    glyphs = tk.Canvas(right, background=INK, highlightthickness=0,
                       width=px(108), height=px(16))
    glyphs.pack(anchor="e", pady=(px(8), 0))
    _data_glyphs(glyphs)

    strip = tk.Canvas(outer, background=PAPER, highlightthickness=0, height=px(12), width=1)
    strip.pack(fill="x")
    cell = px(3)
    image = _photo(root, _dither_strip(px(2400), 4, cell))
    strip.create_image(0, 0, image=image, anchor="nw")
    return outer


def _data_glyphs(canvas: tk.Canvas) -> None:
    """Barras y puntos tipo «data shapes»: decoración pura, siempre igual."""
    heights = [4, 9, 6, 12, 12, 3, 8, 14, 5, 10]
    bar, gap, full = px(3), px(3), px(14)
    x = 0
    for h in heights:
        canvas.create_rectangle(x, full - px(h), x + bar - 1, full, fill=SIGNAL, width=0)
        x += bar + gap
    x += px(6)
    dot = px(4)
    for index in range(4):
        fill = SIGNAL if index != 2 else ""
        canvas.create_oval(x, full - dot - px(4), x + dot, full - px(4),
                           fill=fill, outline=SIGNAL, width=px(1))
        x += dot + px(3)


class Group(tk.Frame):
    """Caja de borde punteado con su rótulo encastrado en el borde de arriba.

    El contenido va en `.body`."""

    def __init__(self, parent: tk.Misc, title: str, *, padding: tuple[int, int] = (14, 8)
                 ) -> None:
        super().__init__(parent, background=PAPER)
        self.title = f"//{title.upper()}"
        b = px(BORDER)
        tab_h = tkfont.Font(font=font("small")).metrics("linespace") + px(6) + 2 * b
        self._tab_h = tab_h

        self.columnconfigure(1, weight=1)
        self.rowconfigure(1, weight=1)
        self._top = tk.Canvas(self, height=tab_h, background=PAPER, highlightthickness=0, width=1)
        self._left = tk.Canvas(self, width=b, background=PAPER, highlightthickness=0, height=1)
        self._right = tk.Canvas(self, width=b, background=PAPER, highlightthickness=0, height=1)
        self._bottom = tk.Canvas(self, height=b, background=PAPER, highlightthickness=0, width=1)
        self._top.grid(row=0, column=0, columnspan=3, sticky="ew")
        self._left.grid(row=1, column=0, sticky="ns")
        self._right.grid(row=1, column=2, sticky="ns")
        self._bottom.grid(row=2, column=0, columnspan=3, sticky="ew")

        self.body = tk.Frame(self, background=PAPER, padx=px(padding[0]), pady=px(padding[1]))
        self.body.grid(row=1, column=1, sticky="nsew")

        self._top.bind("<Configure>", lambda e: self._draw_top(e.width))
        self._bottom.bind("<Configure>", lambda e: self._dashes(self._bottom, e.width, True))
        self._left.bind("<Configure>", lambda e: self._dashes(self._left, e.height, False))
        self._right.bind("<Configure>", lambda e: self._dashes(self._right, e.height, False))

    @staticmethod
    def _dashes(canvas: tk.Canvas, length: int, horizontal: bool, start: int = 0,
                offset: int = 0) -> None:
        if not start:
            canvas.delete("dash")
        b, step, dash = px(BORDER), px(10), px(6)
        for pos in range(start, length, step):
            end = min(pos + dash, length)
            if horizontal:
                canvas.create_rectangle(pos, offset, end - 1, offset + b - 1,
                                        fill=INK, width=0, tags="dash")
            else:
                canvas.create_rectangle(offset, pos, offset + b - 1, end - 1,
                                        fill=INK, width=0, tags="dash")

    def _draw_top(self, width: int) -> None:
        canvas = self._top
        canvas.delete("all")
        b, mid = px(BORDER), self._tab_h // 2
        self._dashes(canvas, width, True, offset=mid - b // 2)
        # Bajada de las esquinas hasta el borde lateral.
        for x in (0, width - b):
            canvas.create_rectangle(x, mid, x + b - 1, self._tab_h, fill=INK, width=0)
        text_w = tkfont.Font(font=font("small")).measure(self.title)
        x0 = px(12)
        canvas.create_rectangle(x0, b // 2, x0 + text_w + px(14), self._tab_h - b // 2 - 1,
                                fill=PAPER, outline=INK, width=b)
        canvas.create_text(x0 + px(7) + b // 2, mid, text=self.title, anchor="w",
                           fill=INK, font=font("small"))


def cell(parent: tk.Misc, label: str, width: int = 14) -> tuple[tk.Frame, tk.Frame]:
    """Celda rotulada: [ RÓTULO │ control ]. Devuelve (celda, hueco para el control).

    `width` va en caracteres: con una fuente monoespaciada, todas las celdas de
    un grupo quedan alineadas."""
    b = px(BORDER)
    outer = tk.Frame(parent, background=INK, padx=b, pady=b)
    tk.Label(outer, text=label.upper(), background=PAPER, foreground=INK, width=width,
             anchor="w", padx=px(8), pady=px(4), font=font()).pack(side="left", fill="y")
    slot = tk.Frame(outer, background=FIELD, padx=px(6), pady=px(2))
    slot.pack(side="left", fill="both", expand=True, padx=(b, 0))
    return outer, slot


def hint(parent: tk.Misc, text: str, **kwargs) -> ttk.Label:
    return ttk.Label(parent, text=text, style="Hint.TLabel", justify="left", **kwargs)


def dotted_rule(parent: tk.Misc) -> tk.Canvas:
    """Línea de puntos cuadrados, como el separador del póster."""
    size, step = px(2), px(5)
    canvas = tk.Canvas(parent, height=size, background=PAPER, highlightthickness=0, width=1)

    def draw(event: tk.Event) -> None:
        canvas.delete("all")
        for x in range(0, event.width, step):
            canvas.create_rectangle(x, 0, x + size - 1, size - 1, fill=INK, width=0)

    canvas.bind("<Configure>", draw)
    return canvas


class Segmented(tk.Frame):
    """Opciones a la vista, una sola activa: la elegida se invierte a tinta."""

    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.Variable,
        options: list[tuple[object, str]],
        command: Callable[[], None] | None = None,
        *,
        outer: bool = True,
        background: str = FIELD,
        padx: int = 10,
    ) -> None:
        b = px(BORDER)
        super().__init__(parent, background=INK, padx=b if outer else 0, pady=b if outer else 0)
        self.variable = variable
        self.command = command
        self.face = background
        self.labels: list[tuple[object, tk.Label]] = []
        for index, (value, text) in enumerate(options):
            label = tk.Label(self, text=text.upper(), font=font(), padx=px(padx), pady=px(3),
                             cursor="hand2")
            label.pack(side="left", fill="y", padx=(b if index else 0, 0))
            label.bind("<Button-1>", lambda _e, v=value: self.pick(v))
            label.bind("<Enter>", lambda _e, lab=label, v=value: self._hover(lab, v, True))
            label.bind("<Leave>", lambda _e, lab=label, v=value: self._hover(lab, v, False))
            self.labels.append((value, label))
        self._trace = variable.trace_add("write", lambda *_: self._paint())
        self.bind("<Destroy>", self._untrace, add="+")
        self._paint()

    def pick(self, value: object) -> None:
        if self.variable.get() != value:
            self.variable.set(value)
        if self.command:
            self.command()

    def _hover(self, label: tk.Label, value: object, inside: bool) -> None:
        if self.variable.get() != value:
            label.configure(background=PAPER_DEEP if inside else self.face)

    def _paint(self) -> None:
        current = self.variable.get()
        for value, label in self.labels:
            try:
                if value == current:
                    label.configure(background=INK, foreground=SIGNAL)
                else:
                    label.configure(background=self.face, foreground=INK)
            except tk.TclError:
                return

    def _untrace(self, event: tk.Event) -> None:
        if event.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except (tk.TclError, ValueError):
                pass


class TickSlider(tk.Canvas):
    """Deslizador hecho de barras: se llenan de tinta hasta el valor, y la última
    se pinta de verde. Clic o arrastre para fijarlo; flechas y rueda para afinar."""

    def __init__(
        self,
        parent: tk.Misc,
        variable: tk.DoubleVar,
        from_: float,
        to: float,
        *,
        ticks: int = 30,
        background: str = FIELD,
        command: Callable[[], None] | None = None,
    ) -> None:
        self.bar, self.gap = px(3), px(3)
        self.ticks = ticks
        self.full = px(18)
        width = ticks * (self.bar + self.gap) - self.gap
        super().__init__(parent, width=width, height=self.full, background=background,
                         highlightthickness=0, takefocus=1, cursor="hand2")
        self.variable = variable
        self.from_, self.to = from_, to
        self.command = command

        self.bind("<Button-1>", self._click)
        self.bind("<B1-Motion>", self._click)
        self.bind("<Left>", lambda _e: self._step(-1))
        self.bind("<Right>", lambda _e: self._step(1))
        self.bind("<MouseWheel>", lambda e: self._step(1 if e.delta > 0 else -1))
        self._trace = variable.trace_add("write", lambda *_: self._draw())
        self.bind("<Destroy>", self._untrace, add="+")
        self._draw()

    def _set(self, value: float) -> None:
        value = min(self.to, max(self.from_, value))
        self.variable.set(round(value, 3))
        if self.command:
            self.command()

    def _click(self, event: tk.Event) -> None:
        self.focus_set()
        width = int(self["width"])
        self._set(self.from_ + (self.to - self.from_) * event.x / max(1, width))

    def _step(self, direction: int) -> None:
        self._set(float(self.variable.get()) + direction * (self.to - self.from_) / self.ticks)

    def _draw(self) -> None:
        try:
            self.delete("all")
            value = float(self.variable.get())
        except (tk.TclError, ValueError):
            return
        fraction = (value - self.from_) / ((self.to - self.from_) or 1)
        filled = round(max(0.0, min(1.0, fraction)) * self.ticks)
        short = px(6)
        for index in range(self.ticks):
            x = index * (self.bar + self.gap)
            if index < filled:
                color = SIGNAL_DEEP if index == filled - 1 else INK
                self.create_rectangle(x, 0, x + self.bar - 1, self.full, fill=color, width=0)
            else:
                self.create_rectangle(x, self.full - short, x + self.bar - 1, self.full,
                                      fill=INK_FAINT, width=0)

    def _untrace(self, event: tk.Event) -> None:
        if event.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except (tk.TclError, ValueError):
                pass


class BlockBar(tk.Canvas):
    """Progreso como medidor de bloques verdes que se encienden sobre tinta."""

    def __init__(self, parent: tk.Misc, variable: tk.DoubleVar, *, maximum: float = 1.0) -> None:
        self.block, self.gap, self.pad = px(6), px(2), px(3)
        height = px(10) + 2 * self.pad
        super().__init__(parent, height=height, background=INK, highlightthickness=0, width=1)
        self.variable = variable
        self.maximum = maximum
        self._width = 1
        self.bind("<Configure>", self._resize)
        self._trace = variable.trace_add("write", lambda *_: self._draw())
        self.bind("<Destroy>", self._untrace, add="+")

    def _resize(self, event: tk.Event) -> None:
        self._width = event.width
        self._draw()

    def _draw(self) -> None:
        try:
            self.delete("all")
            value = float(self.variable.get())
        except (tk.TclError, ValueError):
            return
        step = self.block + self.gap
        count = max(1, (self._width - 2 * self.pad + self.gap) // step)
        lit = round(count * max(0.0, min(1.0, value / self.maximum)))
        bottom = int(self["height"]) - self.pad
        for index in range(count):
            x = self.pad + index * step
            self.create_rectangle(x, self.pad, x + self.block - 1, bottom - 1,
                                  fill=SIGNAL if index < lit else INK_DIM, width=0)

    def _untrace(self, event: tk.Event) -> None:
        if event.widget is self:
            try:
                self.variable.trace_remove("write", self._trace)
            except (tk.TclError, ValueError):
                pass


def listbox(parent: tk.Misc, **kwargs) -> tk.Listbox:
    b = px(BORDER)
    return tk.Listbox(
        parent, activestyle="none", background=FIELD, foreground=INK,
        selectbackground=INK, selectforeground=SIGNAL, font=font(), relief="flat",
        borderwidth=0, highlightthickness=b, highlightbackground=INK, highlightcolor=INK,
        **kwargs,
    )
