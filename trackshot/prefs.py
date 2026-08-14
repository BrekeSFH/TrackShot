"""Diálogo de preferencias (tkinter). Corre siempre en el hilo de Tk."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from .config import Config
from .hotkeys import HotkeyError, parse

PRESET_SIZES = ["640x360", "854x480", "960x540", "1280x720", "1600x900"]
ASPECTS = ["16:9", "16:10", "21:9", "4:3", "libre"]
FORMATS = [
    ("mp4", "MP4 / H.264 — reproduce en cualquier navegador (recomendado)"),
    ("webm", "WebM / VP9 — más chico, ideal para web"),
    ("gif", "GIF animado — pesado, solo para clips muy cortos"),
]


class PreferencesDialog:
    def __init__(self, root: tk.Tk, config: Config, on_saved: Callable[[], None]) -> None:
        self.config = config
        self.on_saved = on_saved

        self.win = tk.Toplevel(root)
        self.win.title("Preferencias de Trackshot")
        self.win.resizable(False, False)
        self.win.attributes("-topmost", True)

        self.vars: dict[str, tk.Variable] = {}
        notebook = ttk.Notebook(self.win)
        notebook.pack(fill="both", expand=True, padx=12, pady=(12, 6))
        notebook.add(self._tab_capture(notebook), text="Captura")
        notebook.add(self._tab_cursor(notebook), text="Puntero")
        notebook.add(self._tab_output(notebook), text="Salida")
        notebook.add(self._tab_hotkeys(notebook), text="Atajos")

        buttons = ttk.Frame(self.win)
        buttons.pack(fill="x", padx=12, pady=(0, 12))
        ttk.Button(buttons, text="Restaurar valores", command=self._restore).pack(side="left")
        ttk.Button(buttons, text="Cancelar", command=self.win.destroy).pack(side="right")
        ttk.Button(buttons, text="Guardar", command=self._save).pack(side="right", padx=(0, 8))

        self.win.bind("<Escape>", lambda _e: self.win.destroy())
        self.win.focus_force()

    # --- construcción ------------------------------------------------------

    def _var(self, path: str, kind: type[tk.Variable]) -> tk.Variable:
        var = kind(value=self.config.get(path))
        self.vars[path] = var
        return var

    @staticmethod
    def _row(parent: ttk.Frame, row: int, label: str) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=5, padx=(0, 12))

    def _tab_capture(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=16)

        self._row(frame, 0, "Tamaño del encuadre")
        size_box = ttk.Frame(frame)
        size_box.grid(row=0, column=1, sticky="w")
        width = self._var("region.width", tk.IntVar)
        height = self._var("region.height", tk.IntVar)
        ttk.Spinbox(size_box, from_=160, to=7680, increment=2, width=7, textvariable=width).pack(side="left")
        ttk.Label(size_box, text=" × ").pack(side="left")
        ttk.Spinbox(size_box, from_=120, to=4320, increment=2, width=7, textvariable=height).pack(side="left")

        preset = tk.StringVar(value="")
        combo = ttk.Combobox(size_box, values=PRESET_SIZES, width=10, state="readonly", textvariable=preset)
        combo.pack(side="left", padx=(10, 0))

        def apply_preset(_event=None) -> None:
            if "x" in preset.get():
                w_str, h_str = preset.get().split("x")
                width.set(int(w_str))
                height.set(int(h_str))

        combo.bind("<<ComboboxSelected>>", apply_preset)

        self._row(frame, 10, "Relación de aspecto")
        aspect = self._var("region.aspect", tk.StringVar)
        ttk.Combobox(frame, values=ASPECTS, width=12, state="readonly",
                     textvariable=aspect).grid(row=10, column=1, sticky="w")
        ttk.Label(frame, text="A esto se fuerza el rectángulo al definir el área. "
                              "16:9 es el estándar de video horizontal.",
                  foreground="#666").grid(row=11, column=0, columnspan=2, sticky="w")

        self._row(frame, 1, "Cuadros por segundo")
        ttk.Spinbox(frame, from_=5, to=60, width=7,
                    textvariable=self._var("video.fps", tk.IntVar)).grid(row=1, column=1, sticky="w")

        self._row(frame, 2, "Zona muerta")
        dead = self._var("follow.dead_zone", tk.DoubleVar)
        dead_row = ttk.Frame(frame)
        dead_row.grid(row=2, column=1, sticky="w")
        ttk.Scale(dead_row, from_=0.0, to=0.9, variable=dead, length=200).pack(side="left")
        ttk.Label(dead_row, textvariable=self._pct(dead)).pack(side="left", padx=(8, 0))
        ttk.Label(frame, text="Cuánto puede moverse el mouse sin arrastrar la cámara.",
                  foreground="#666").grid(row=3, column=1, sticky="w")

        self._row(frame, 4, "Suavizado")
        smooth = self._var("follow.smoothing", tk.DoubleVar)
        smooth_row = ttk.Frame(frame)
        smooth_row.grid(row=4, column=1, sticky="w")
        ttk.Scale(smooth_row, from_=0.03, to=1.0, variable=smooth, length=200).pack(side="left")
        ttk.Label(smooth_row, textvariable=self._pct(smooth)).pack(side="left", padx=(8, 0))
        ttk.Label(frame, text="Bajo = movimiento lento y cinematográfico. Alto = pegado al cursor.",
                  foreground="#666").grid(row=5, column=1, sticky="w")

        ttk.Checkbutton(frame, text="Capturar ventanas por capas (menús y tooltips translúcidos)",
                        variable=self._var("capture.layered_windows", tk.BooleanVar)
                        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=(14, 0))
        ttk.Label(frame, text="Puede hacer parpadear la pantalla en algunas placas de video.",
                  foreground="#666").grid(row=7, column=0, columnspan=2, sticky="w")
        return frame

    @staticmethod
    def _pct(var: tk.DoubleVar) -> tk.StringVar:
        text = tk.StringVar(value=f"{var.get() * 100:.0f}%")
        var.trace_add("write", lambda *_: text.set(f"{var.get() * 100:.0f}%"))
        return text

    def _tab_cursor(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=16)
        ttk.Checkbutton(frame, text="Dibujar el puntero en el video",
                        variable=self._var("cursor.draw", tk.BooleanVar)
                        ).grid(row=0, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Checkbutton(frame, text="Resaltar el puntero con un halo",
                        variable=self._var("cursor.highlight", tk.BooleanVar)
                        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=4)
        ttk.Checkbutton(frame, text="Marcar los clics",
                        variable=self._var("cursor.click_flash", tk.BooleanVar)
                        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=4)
        self._row(frame, 3, "Radio del halo (px)")
        ttk.Spinbox(frame, from_=8, to=80, width=7,
                    textvariable=self._var("cursor.highlight_radius", tk.IntVar)
                    ).grid(row=3, column=1, sticky="w")
        ttk.Label(frame, text="El halo y la marca de clic hacen mucho más legible un tutorial.",
                  foreground="#666").grid(row=4, column=0, columnspan=2, sticky="w", pady=(12, 0))

        ttk.Separator(frame, orient="horizontal").grid(
            row=5, column=0, columnspan=2, sticky="ew", pady=14)

        ttk.Checkbutton(frame, text="Mostrar en pantalla el marco del área que se graba",
                        variable=self._var("overlay.show_bounds", tk.BooleanVar)
                        ).grid(row=6, column=0, columnspan=2, sticky="w", pady=4)
        self._row(frame, 7, "Grosor del marco (px)")
        ttk.Spinbox(frame, from_=1, to=10, width=7,
                    textvariable=self._var("overlay.thickness", tk.IntVar)
                    ).grid(row=7, column=1, sticky="w")
        self._row(frame, 8, "Color del marco")
        color = self._var("overlay.color", tk.StringVar)
        color_row = ttk.Frame(frame)
        color_row.grid(row=8, column=1, sticky="w")
        ttk.Entry(color_row, textvariable=color, width=12).pack(side="left")
        swatch = tk.Label(color_row, width=3, relief="solid", borderwidth=1)
        swatch.pack(side="left", padx=(6, 0))

        def paint(*_args) -> None:
            try:
                swatch.configure(background=color.get())
            except tk.TclError:
                pass  # color a medio tipear

        paint()
        color.trace_add("write", paint)

        ttk.Label(frame, text="El marco no aparece en el video: se excluye de la captura.",
                  foreground="#666").grid(row=9, column=0, columnspan=2, sticky="w")
        return frame

    def _tab_output(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=16)

        self._row(frame, 0, "Formato")
        fmt = self._var("video.format", tk.StringVar)
        labels = [label for _key, label in FORMATS]
        fmt_display = tk.StringVar(value=dict(FORMATS).get(fmt.get(), labels[0]))
        combo = ttk.Combobox(frame, values=labels, state="readonly", width=52, textvariable=fmt_display)
        combo.grid(row=0, column=1, sticky="w")
        combo.bind("<<ComboboxSelected>>", lambda _e: fmt.set(
            next(k for k, label in FORMATS if label == fmt_display.get())))

        self._row(frame, 1, "Calidad (CRF)")
        ttk.Spinbox(frame, from_=0, to=51, width=7,
                    textvariable=self._var("video.quality", tk.IntVar)).grid(row=1, column=1, sticky="w")
        ttk.Label(frame, text="Menor = mejor calidad y archivo más grande. 24 es un buen equilibrio.",
                  foreground="#666").grid(row=2, column=1, sticky="w")

        self._row(frame, 3, "Ancho máximo (px)")
        ttk.Spinbox(frame, from_=0, to=7680, increment=20, width=7,
                    textvariable=self._var("video.max_width", tk.IntVar)).grid(row=3, column=1, sticky="w")
        ttk.Label(frame, text="0 = no reescalar.", foreground="#666").grid(row=4, column=1, sticky="w")

        self._row(frame, 5, "Carpeta de destino")
        dir_row = ttk.Frame(frame)
        dir_row.grid(row=5, column=1, sticky="w")
        directory = self._var("output.directory", tk.StringVar)
        ttk.Entry(dir_row, textvariable=directory, width=44).pack(side="left")
        ttk.Button(dir_row, text="…", width=3, command=lambda: self._pick_dir(directory)).pack(side="left", padx=(6, 0))

        self._row(frame, 6, "Patrón de nombre")
        ttk.Entry(frame, textvariable=self._var("output.filename_pattern", tk.StringVar), width=44
                  ).grid(row=6, column=1, sticky="w")

        self._row(frame, 7, "Duración máxima (s)")
        ttk.Spinbox(frame, from_=10, to=36000, increment=60, width=7,
                    textvariable=self._var("limits.max_seconds", tk.IntVar)).grid(row=7, column=1, sticky="w")

        ttk.Checkbutton(frame, text="Abrir la carpeta al terminar",
                        variable=self._var("output.open_folder_after", tk.BooleanVar)
                        ).grid(row=8, column=0, columnspan=2, sticky="w", pady=(10, 0))
        ttk.Checkbutton(frame, text="Mostrar aviso en la bandeja",
                        variable=self._var("behavior.notify", tk.BooleanVar)
                        ).grid(row=9, column=0, columnspan=2, sticky="w")

        self._row(frame, 11, "Ruta de ffmpeg")
        ttk.Entry(frame, textvariable=self._var("ffmpeg_path", tk.StringVar), width=44
                  ).grid(row=11, column=1, sticky="w", pady=(10, 0))
        ttk.Label(frame, text="Vacío = buscar en el PATH.", foreground="#666"
                  ).grid(row=12, column=1, sticky="w")
        return frame

    def _tab_hotkeys(self, parent: ttk.Notebook) -> ttk.Frame:
        frame = ttk.Frame(parent, padding=16)
        rows = [
            ("hotkeys.record_follow", "Definir área y grabar"),
            ("hotkeys.record_last_size", "Grabar con el último tamaño"),
            ("hotkeys.record_window", "Grabar una ventana"),
            ("hotkeys.record_fullscreen", "Grabar pantalla completa"),
            ("hotkeys.stop", "Detener y guardar"),
            ("hotkeys.stop_alt", "Detener (alternativo)"),
        ]
        for index, (path, label) in enumerate(rows):
            self._row(frame, index, label)
            ttk.Entry(frame, textvariable=self._var(path, tk.StringVar), width=30
                      ).grid(row=index, column=1, sticky="w")
        ttk.Label(
            frame,
            text="Formato: Ctrl / Alt / Mayús / Win + tecla.  Ej: Ctrl+Shift+PrintScreen\n"
                 "Las dos teclas de detener solo quedan tomadas mientras se graba,\n"
                 "por eso Escape puede usarse sin molestar al resto del sistema.\n"
                 "Los cambios se aplican al guardar.",
            foreground="#666", justify="left",
        ).grid(row=len(rows), column=0, columnspan=2, sticky="w", pady=(14, 0))
        return frame

    # --- acciones ----------------------------------------------------------

    def _pick_dir(self, var: tk.StringVar) -> None:
        chosen = filedialog.askdirectory(parent=self.win, initialdir=var.get() or None)
        if chosen:
            var.set(chosen)

    def _restore(self) -> None:
        if not messagebox.askyesno("Trackshot", "¿Restaurar todos los valores por defecto?", parent=self.win):
            return
        last_region = self.config.get("state.last_region")
        self.config.reset()
        self.config.set("state.last_region", last_region)
        self.config.save()
        self.win.destroy()
        self.on_saved()

    def _save(self) -> None:
        for path, var in self.vars.items():
            try:
                self.config.set(path, var.get())
            except tk.TclError:
                messagebox.showerror("Trackshot", f"Valor inválido en «{path}».", parent=self.win)
                return

        for path in list(self.vars):
            if path.startswith("hotkeys."):
                spec = str(self.config.get(path, "")).strip()
                if not spec:
                    continue
                try:
                    parse(spec)
                except HotkeyError as exc:
                    messagebox.showerror("Trackshot", f"Atajo inválido «{spec}»: {exc}", parent=self.win)
                    return

        try:
            self.config.save()
        except OSError as exc:
            messagebox.showerror("Trackshot", f"No se pudo guardar: {exc}", parent=self.win)
            return
        self.win.destroy()
        self.on_saved()
