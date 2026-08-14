"""Diálogos auxiliares: elegir ventana y "Acerca de"."""

from __future__ import annotations

import tkinter as tk
from tkinter import ttk
from typing import Callable

from . import win32c as w
from .config import CONFIG_PATH, LOG_PATH

ABOUT_TEXT = """Trackshot

Grabador de pantalla que sigue al puntero, pensado para documentar
procesos y procedimientos. Corre local, sin subir nada a ningún lado.

El encuadre persigue al mouse con zona muerta y suavizado, así el
video queda estable en vez de temblar con cada movimiento.

Salida: MP4 (H.264), WebM (VP9) o GIF.
Codificación por ffmpeg.

Configuración:
{config}

Registro de errores:
{log}"""


def show_window_picker(
    root: tk.Tk, on_pick: Callable[[int | None], None]
) -> None:
    """Lista las ventanas abiertas y devuelve el hwnd elegido."""
    windows = w.list_windows()

    win = tk.Toplevel(root)
    win.title("Elegir ventana a grabar")
    win.attributes("-topmost", True)
    win.geometry("560x420")
    win.minsize(420, 300)

    ttk.Label(win, text="Doble clic o Enter para empezar a grabar esa ventana.",
              padding=(12, 10)).pack(anchor="w")

    body = ttk.Frame(win, padding=(12, 0, 12, 12))
    body.pack(fill="both", expand=True)

    listbox = tk.Listbox(body, activestyle="none")
    scroll = ttk.Scrollbar(body, orient="vertical", command=listbox.yview)
    listbox.configure(yscrollcommand=scroll.set)
    listbox.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    for _hwnd, title in windows:
        listbox.insert("end", title)
    if windows:
        listbox.selection_set(0)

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

    buttons = ttk.Frame(win, padding=(12, 0, 12, 12))
    buttons.pack(fill="x")
    ttk.Button(buttons, text="Cancelar", command=lambda: finish(None)).pack(side="right")
    ttk.Button(buttons, text="Grabar", command=choose).pack(side="right", padx=(0, 8))

    listbox.bind("<Double-Button-1>", choose)
    win.bind("<Return>", choose)
    win.bind("<Escape>", lambda _e: finish(None))

    win.focus_force()
    listbox.focus_set()


def ask_session_name(
    root: tk.Tk, on_done: Callable[[str | None], None], existing: list[str] | None = None
) -> None:
    """Pide el nombre de un procedimiento y muestra en vivo cómo se van a llamar
    los archivos, para que no haya sorpresas."""
    from .naming import slugify

    win = tk.Toplevel(root)
    win.title("Nuevo procedimiento")
    win.attributes("-topmost", True)
    win.resizable(False, False)

    body = ttk.Frame(win, padding=20)
    body.pack(fill="both", expand=True)

    ttk.Label(body, text="¿Qué procedimiento vas a documentar?",
              font=("Segoe UI", 11, "bold")).pack(anchor="w")
    ttk.Label(body, foreground="#555", justify="left",
              text="Las tomas se van a guardar juntas en una carpeta y numeradas\n"
                   "en orden, para poder unirlas después sin adivinar cuál iba primero."
              ).pack(anchor="w", pady=(4, 12))

    name = tk.StringVar()
    entry = ttk.Entry(body, textvariable=name, width=46, font=("Segoe UI", 11))
    entry.pack(fill="x")

    preview = ttk.Label(body, foreground="#0a7", font=("Consolas", 9), justify="left")
    preview.pack(anchor="w", pady=(10, 0))

    warning = ttk.Label(body, foreground="#b45309", justify="left")
    warning.pack(anchor="w")

    taken = {s.lower() for s in (existing or [])}

    def refresh(*_args) -> None:
        raw = name.get().strip()
        if not raw:
            preview.configure(text="")
            warning.configure(text="")
            return
        slug = slugify(raw)
        preview.configure(text=f"{slug}\\{slug}-01.mp4\n{slug}\\{slug}-02.mp4  …")
        warning.configure(
            text="Ya existe un procedimiento con ese nombre: las tomas nuevas\n"
                 "se van a agregar a continuación de las que ya están."
            if slug.lower() in taken else ""
        )

    name.trace_add("write", refresh)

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

    buttons = ttk.Frame(body)
    buttons.pack(fill="x", pady=(16, 0))
    ttk.Button(buttons, text="Cancelar", command=lambda: finish(None)).pack(side="right")
    ttk.Button(buttons, text="Empezar", command=accept).pack(side="right", padx=(0, 8))

    win.bind("<Return>", accept)
    win.bind("<Escape>", lambda _e: finish(None))
    win.focus_force()
    entry.focus_set()


def pick_session(
    root: tk.Tk, sessions: list, on_pick: Callable[[object | None], None]
) -> None:
    """Elige un procedimiento guardado de entre los que hay en la carpeta."""
    win = tk.Toplevel(root)
    win.title("Elegir procedimiento")
    win.attributes("-topmost", True)
    win.geometry("520x380")
    win.minsize(400, 260)

    ttk.Label(win, text="Se van a cargar todas sus tomas, en orden.",
              padding=(12, 10)).pack(anchor="w")

    body = ttk.Frame(win, padding=(12, 0, 12, 12))
    body.pack(fill="both", expand=True)
    listbox = tk.Listbox(body, activestyle="none", font=("Segoe UI", 10))
    scroll = ttk.Scrollbar(body, orient="vertical", command=listbox.yview)
    listbox.configure(yscrollcommand=scroll.set)
    listbox.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    for session in sessions:
        plural = "toma" if session.count == 1 else "tomas"
        listbox.insert("end", f"  {session.slug}   ·   {session.count} {plural}")
    if sessions:
        listbox.selection_set(0)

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

    buttons = ttk.Frame(win, padding=(12, 0, 12, 12))
    buttons.pack(fill="x")
    ttk.Button(buttons, text="Cancelar", command=lambda: finish(None)).pack(side="right")
    ttk.Button(buttons, text="Cargar", command=choose).pack(side="right", padx=(0, 8))

    listbox.bind("<Double-Button-1>", choose)
    win.bind("<Return>", choose)
    win.bind("<Escape>", lambda _e: finish(None))
    win.focus_force()
    listbox.focus_set()


def show_about(root: tk.Tk) -> None:
    win = tk.Toplevel(root)
    win.title("Acerca de Trackshot")
    win.attributes("-topmost", True)
    win.resizable(False, False)

    text = ABOUT_TEXT.format(config=CONFIG_PATH, log=LOG_PATH)
    ttk.Label(win, text=text, justify="left", padding=20).pack()
    ttk.Button(win, text="Cerrar", command=win.destroy).pack(pady=(0, 16))
    win.bind("<Escape>", lambda _e: win.destroy())
    win.focus_force()
