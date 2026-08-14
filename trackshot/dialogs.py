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
