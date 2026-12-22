"""Diálogos auxiliares: elegir ventana, procedimientos y "Acerca de"."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from . import __version__
from . import theme as t
from . import win32c as w
from .config import CONFIG_PATH, LOG_PATH

ABOUT_INTRO = (
    "Grabador de pantalla que sigue al puntero, pensado para documentar\n"
    "procesos y procedimientos. Corre local, sin subir nada a ningún lado.\n\n"
    "El encuadre persigue al mouse con zona muerta y suavizado, así el\n"
    "video queda estable en vez de temblar con cada movimiento."
)


def _list_dialog(
    root: tk.Misc, title: str, heading: str, tag: str, prompt: str, items: list[str],
    action: str, size: tuple[int, int],
) -> tuple[tk.Toplevel, tk.Listbox, ttk.Button, ttk.Button]:
    """Esqueleto común de los diálogos que eligen algo de una lista."""
    px = t.px
    win = tk.Toplevel(root)
    t.window(win, title)
    win.attributes("-topmost", True)
    win.geometry(f"{px(size[0])}x{px(size[1])}")
    win.minsize(px(420), px(320))

    t.banner(win, heading, tag=tag).pack(fill="x")

    buttons = ttk.Frame(win, padding=(px(16), px(4), px(16), px(16)))
    buttons.pack(side="bottom", fill="x")
    cancel = ttk.Button(buttons, text="CANCELAR")
    cancel.pack(side="right")
    accept = ttk.Button(buttons, text=action, style="Primary.TButton")
    accept.pack(side="right", padx=(0, px(10)))

    t.hint(win, prompt, padding=(px(16), px(12), px(16), px(8))).pack(anchor="w")

    body = ttk.Frame(win, padding=(px(16), 0, px(16), px(8)))
    body.pack(fill="both", expand=True)
    listbox = t.listbox(body)
    scroll = ttk.Scrollbar(body, orient="vertical", command=listbox.yview)
    listbox.configure(yscrollcommand=scroll.set)
    listbox.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y", padx=(px(4), 0))

    for item in items:
        listbox.insert("end", f" {item}")
    if items:
        listbox.selection_set(0)
    return win, listbox, accept, cancel


def show_window_picker(
    root: tk.Tk, on_pick: Callable[[int | None], None]
) -> None:
    """Lista las ventanas abiertas y devuelve el hwnd elegido."""
    windows = w.list_windows()
    win, listbox, accept, cancel = _list_dialog(
        root, "Elegir ventana a grabar", "Elegir ventana", "TRACKSHOT / GRABAR VENTANA",
        "Doble clic o Enter para empezar a grabar esa ventana.",
        [title for _hwnd, title in windows], "GRABAR", (580, 460),
    )

    state = {"done": False}

    def finish(hwnd: int | None) -> None:
        if state["done"]:
            return
        state["done"] = True
        win.destroy()
        on_pick(hwnd)

    def choose(_event=None) -> None:
        selection = listbox.curselection()
        if not selection:
            return
        finish(windows[selection[0]][0])

    accept.configure(command=choose)
    cancel.configure(command=lambda: finish(None))
    listbox.bind("<Double-Button-1>", choose)
    win.bind("<Return>", choose)
    win.bind("<Escape>", lambda _e: finish(None))

    t.center(win)
    win.focus_force()
    listbox.focus_set()


def ask_session_name(
    root: tk.Tk, on_done: Callable[[str | None], None], existing: list[str] | None = None
) -> None:
    """Pide el nombre de un procedimiento y muestra en vivo cómo se van a llamar
    los archivos, para que no haya sorpresas."""
    from .naming import slugify

    px = t.px
    win = tk.Toplevel(root)
    t.window(win, "Nuevo procedimiento")
    win.attributes("-topmost", True)
    win.resizable(False, False)

    t.banner(win, "Nuevo procedimiento", tag="TRACKSHOT / PROCEDIMIENTO").pack(fill="x")

    body = ttk.Frame(win, padding=(px(20), px(16), px(20), px(4)))
    body.pack(fill="both", expand=True)

    ttk.Label(body, text="¿QUÉ PROCEDIMIENTO VAS A DOCUMENTAR?").pack(anchor="w")
    t.hint(body,
           "Las tomas se van a guardar juntas en una carpeta y numeradas\n"
           "en orden, para poder unirlas después sin adivinar cuál iba primero."
           ).pack(anchor="w", pady=(px(6), px(12)))

    name = tk.StringVar()
    outer, slot = t.cell(body, "Nombre", width=8)
    outer.pack(fill="x")
    entry = ttk.Entry(slot, textvariable=name, width=44, style="Cell.TEntry")
    entry.pack(fill="x", expand=True)

    # Cómo van a quedar los archivos, como un visor: verde sobre tinta.
    preview = tk.Label(body, text="", background=t.INK, foreground=t.SIGNAL, font=t.font(),
                       justify="left", anchor="w", padx=px(10), pady=px(8))
    preview.pack(fill="x", pady=(px(10), 0))

    warning = ttk.Label(body, style="Warn.TLabel", justify="left")
    warning.pack(anchor="w", pady=(px(6), 0))

    taken = {s.lower() for s in (existing or [])}

    def refresh(*_args) -> None:
        raw = name.get().strip()
        if not raw:
            preview.configure(text="> esperando un nombre_")
            warning.configure(text="")
            return
        slug = slugify(raw)
        preview.configure(text=f"> {slug}\\{slug}-01.mp4\n> {slug}\\{slug}-02.mp4  …")
        warning.configure(
            text="Ya existe un procedimiento con ese nombre: las tomas nuevas\n"
                 "se van a agregar a continuación de las que ya están."
            if slug.lower() in taken else ""
        )

    name.trace_add("write", refresh)
    refresh()

    state = {"done": False}

    def finish(value: str | None) -> None:
        if state["done"]:
            return
        state["done"] = True
        win.destroy()
        on_done(value)

    def accept(_event=None) -> None:
        raw = name.get().strip()
        finish(raw or None)

    t.dotted_rule(win).pack(fill="x", padx=px(20), pady=(px(8), 0))
    buttons = ttk.Frame(win, padding=(px(20), px(12), px(20), px(18)))
    buttons.pack(fill="x")
    ttk.Button(buttons, text="CANCELAR", command=lambda: finish(None)).pack(side="right")
    ttk.Button(buttons, text="EMPEZAR", style="Primary.TButton", command=accept
               ).pack(side="right", padx=(0, px(10)))

    win.bind("<Return>", accept)
    win.bind("<Escape>", lambda _e: finish(None))
    t.center(win)
    win.focus_force()
    entry.focus_set()


def pick_session(
    root: tk.Tk, sessions: list, on_pick: Callable[[object | None], None]
) -> None:
    """Elige un procedimiento guardado de entre los que hay en la carpeta."""
    # Fuente monoespaciada: rellenando el nombre, las tomas quedan en columna.
    longest = max((len(session.slug) for session in sessions), default=0)
    items = []
    for session in sessions:
        plural = "toma" if session.count == 1 else "tomas"
        items.append(f"{session.slug.ljust(longest)}   {session.count:>3} {plural}")
    win, listbox, accept, cancel = _list_dialog(
        root, "Elegir procedimiento", "Elegir procedimiento", "TRACKSHOT / PROCEDIMIENTOS",
        "Se van a cargar todas sus tomas, en orden.", items, "CARGAR", (540, 420),
    )

    state = {"done": False}

    def finish(value) -> None:
        if state["done"]:
            return
        state["done"] = True
        win.destroy()
        on_pick(value)

    def choose(_event=None) -> None:
        selection = listbox.curselection()
        if selection:
            finish(sessions[selection[0]])

    accept.configure(command=choose)
    cancel.configure(command=lambda: finish(None))
    listbox.bind("<Double-Button-1>", choose)
    win.bind("<Return>", choose)
    win.bind("<Escape>", lambda _e: finish(None))
    t.center(win)
    win.focus_force()
    listbox.focus_set()


def _checker(parent: tk.Misc, cols: int = 10, rows: int = 4) -> tk.Canvas:
    """Bloque de damero en cruces, como las marcas del póster."""
    size = t.px(7)
    canvas = tk.Canvas(parent, width=cols * size, height=rows * size, background=t.PAPER,
                       highlightthickness=0)
    for row in range(rows):
        for col in range(cols):
            # Cruces de 2×2 en damero: alterna el patrón en cada bloque.
            block = (col // 2 + row // 2) % 2
            if (col + row) % 2 == block:
                x, y = col * size, row * size
                canvas.create_rectangle(x, y, x + size - 1, y + size - 1, fill=t.INK, width=0)
    return canvas


def show_about(root: tk.Tk) -> None:
    px = t.px
    win = tk.Toplevel(root)
    t.window(win, "Acerca de Trackshot")
    win.attributes("-topmost", True)
    win.resizable(False, False)

    t.banner(win, "Trackshot", tag="ACERCA DE", meta=f"v{__version__}").pack(fill="x")

    body = ttk.Frame(win, padding=(px(20), px(16), px(20), px(4)))
    body.pack(fill="both", expand=True)

    top = ttk.Frame(body)
    top.pack(fill="x")
    ttk.Label(top, text=ABOUT_INTRO, justify="left").pack(side="left", anchor="n")
    _checker(top).pack(side="right", anchor="n", padx=(px(16), 0))

    t.dotted_rule(body).pack(fill="x", pady=px(14))

    facts = ttk.Frame(body)
    facts.pack(fill="x")
    for row, (label, value) in enumerate((
        ("//SALIDA", "MP4 (H.264) · WebM (VP9) · GIF"),
        ("//CODIFICA", "ffmpeg"),
        ("//CONFIG", str(CONFIG_PATH)),
        ("//REGISTRO", str(LOG_PATH)),
        ("//LICENCIA", "GNU GPL v3"),
    )):
        ttk.Label(facts, text=label).grid(row=row, column=0, sticky="w", pady=px(2))
        ttk.Label(facts, text=value, style="Hint.TLabel").grid(
            row=row, column=1, sticky="w", padx=(px(16), 0))

    strip = tk.Frame(body, background=t.INK)
    strip.pack(fill="x", pady=(px(16), 0))
    tk.Label(strip, text="CORRE 100% LOCAL  ///", background=t.INK, foreground=t.SIGNAL,
             font=t.font(), padx=px(10), pady=px(6)).pack(side="left")
    tk.Label(strip, text="SIN NUBE · SIN CUENTAS", background=t.INK, foreground=t.PAPER,
             font=t.font("small"), padx=px(10)).pack(side="right")

    buttons = ttk.Frame(win, padding=(px(20), px(14), px(20), px(18)))
    buttons.pack(fill="x")
    ttk.Button(buttons, text="CERRAR", command=win.destroy).pack(side="right")
    win.bind("<Escape>", lambda _e: win.destroy())
    t.center(win)
    win.focus_force()
