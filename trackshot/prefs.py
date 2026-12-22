"""Diálogo de preferencias (tkinter). Corre siempre en el hilo de Tk."""

from __future__ import annotations

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable

from . import theme as t
from .config import Config
from .hotkeys import HotkeyError, parse

PRESET_SIZES = ["640x360", "854x480", "960x540", "1280x720", "1600x900"]
ASPECTS = ["16:9", "16:10", "21:9", "4:3", "libre"]
FORMATS = [
    ("mp4", "MP4", "H.264: reproduce en cualquier navegador, WhatsApp o Drive. Recomendado."),
    ("webm", "WebM", "VP9: bastante más chico a igual calidad. Ideal para una web."),
    ("gif", "GIF", "Animado: pesa ~7 veces más que el WebM. Solo para clips muy cortos."),
]
TABS = [("capture", "Captura"), ("cursor", "Puntero"), ("output", "Salida"), ("hotkeys", "Atajos")]


class PreferencesDialog:
    def __init__(self, root: tk.Tk, config: Config, on_saved: Callable[[], None]) -> None:
        self.config = config
        self.on_saved = on_saved

        self.win = tk.Toplevel(root)
        t.window(self.win, "Preferencias de Trackshot")
        self.win.resizable(False, False)
        self.win.attributes("-topmost", True)

        self.vars: dict[str, tk.Variable] = {}
        t.banner(self.win, "Preferencias", tag="TRACKSHOT / CONFIGURACIÓN").pack(fill="x")

        self.tab = tk.StringVar(value=TABS[0][0])
        bar = ttk.Frame(self.win, padding=(t.px(16), t.px(12), t.px(16), 0))
        bar.pack(fill="x")
        t.Segmented(bar, self.tab, TABS, command=self._show_tab, padx=14).pack(side="left")

        stack = ttk.Frame(self.win, padding=(t.px(16), t.px(10), t.px(16), t.px(4)))
        stack.pack(fill="both", expand=True)
        self.pages: dict[str, ttk.Frame] = {}
        for key, build in (("capture", self._tab_capture), ("cursor", self._tab_cursor),
                           ("output", self._tab_output), ("hotkeys", self._tab_hotkeys)):
            page = build(stack)
            # Todas en la misma celda: la ventana toma el tamaño de la más grande.
            page.grid(row=0, column=0, sticky="nsew")
            self.pages[key] = page
        self._show_tab()

        t.dotted_rule(self.win).pack(fill="x", padx=t.px(16), pady=(t.px(8), 0))
        buttons = ttk.Frame(self.win, padding=(t.px(16), t.px(10), t.px(16), t.px(16)))
        buttons.pack(fill="x")
        ttk.Button(buttons, text="RESTAURAR VALORES", command=self._restore).pack(side="left")
        ttk.Button(buttons, text="CANCELAR", command=self.win.destroy).pack(side="right")
        ttk.Button(buttons, text="GUARDAR", style="Primary.TButton",
                   command=self._save).pack(side="right", padx=(0, t.px(10)))

        self.win.bind("<Escape>", lambda _e: self.win.destroy())
        self.win.bind("<Control-Tab>", lambda _e: self._cycle(1))
        self.win.bind("<Control-Shift-Tab>", lambda _e: self._cycle(-1))
        t.center(self.win)
        self.win.focus_force()

    # --- construcción ------------------------------------------------------

    def _var(self, path: str, kind: type[tk.Variable]) -> tk.Variable:
        var = kind(value=self.config.get(path))
        self.vars[path] = var
        return var

    def _show_tab(self) -> None:
        self.pages[self.tab.get()].tkraise()

    def _cycle(self, step: int) -> str:
        keys = [key for key, _label in TABS]
        self.tab.set(keys[(keys.index(self.tab.get()) + step) % len(keys)])
        self._show_tab()
        return "break"

    @staticmethod
    def _group(parent: ttk.Frame, title: str) -> tk.Frame:
        group = t.Group(parent, title)
        group.pack(fill="x", pady=(0, t.px(10)))
        return group.body

    @staticmethod
    def _cell(parent: tk.Misc, label: str, width: int = 14, flush: bool = False) -> tk.Frame:
        """Una fila: celda rotulada a todo el ancho. `flush` deja el hueco sin margen
        para que un selector segmentado apoye sus divisiones en el borde."""
        outer, slot = t.cell(parent, label, width)
        outer.pack(fill="x", pady=(t.px(5), 0))
        if flush:
            slot.configure(padx=0, pady=0)
        return slot

    @staticmethod
    def _hint(parent: tk.Misc, text: str) -> None:
        t.hint(parent, text).pack(anchor="w", pady=(t.px(3), 0))

    @staticmethod
    def _spin(slot: tk.Frame, var: tk.Variable, low: int, high: int, step: int = 1,
              width: int = 7) -> ttk.Spinbox:
        spin = ttk.Spinbox(slot, from_=low, to=high, increment=step, width=width,
                           textvariable=var, style="Cell.TSpinbox")
        spin.pack(side="left")
        return spin

    @staticmethod
    def _entry(slot: tk.Frame, var: tk.Variable, width: int = 40) -> ttk.Entry:
        entry = ttk.Entry(slot, textvariable=var, width=width, style="Cell.TEntry")
        entry.pack(side="left", fill="x", expand=True)
        return entry

    @staticmethod
    def _value(slot: tk.Frame, var: tk.StringVar) -> None:
        ttk.Label(slot, textvariable=var, style="Field.TLabel", width=5, anchor="e"
                  ).pack(side="left", padx=(t.px(10), 0))

    def _tab_capture(self, parent: ttk.Frame) -> ttk.Frame:
        frame = ttk.Frame(parent)

        body = self._group(frame, "Encuadre")
        slot = self._cell(body, "Tamaño")
        width = self._var("region.width", tk.IntVar)
        height = self._var("region.height", tk.IntVar)
        self._spin(slot, width, 160, 7680, 2)
        ttk.Label(slot, text=" × ", style="Field.TLabel").pack(side="left")
        self._spin(slot, height, 120, 4320, 2)

        # Presets como opciones a la vista: se marca el que coincide con el tamaño.
        preset = tk.StringVar()

        def match_preset(*_args) -> None:
            try:
                current = f"{width.get()}x{height.get()}"
            except tk.TclError:
                current = ""
            if preset.get() != current:
                preset.set(current)

        def apply_preset() -> None:
            w_str, h_str = preset.get().split("x")
            width.set(int(w_str))
            height.set(int(h_str))

        slot = self._cell(body, "Rápido", flush=True)
        t.Segmented(slot, preset, [(size, size.split("x")[0]) for size in PRESET_SIZES],
                    command=apply_preset, outer=False).pack(side="left", fill="y")
        width.trace_add("write", match_preset)
        height.trace_add("write", match_preset)
        match_preset()

        slot = self._cell(body, "Aspecto", flush=True)
        t.Segmented(slot, self._var("region.aspect", tk.StringVar),
                    [(aspect, aspect) for aspect in ASPECTS], outer=False
                    ).pack(side="left", fill="y")
        self._hint(body, "A esto se fuerza el rectángulo al definir el área.\n"
                         "16:9 es el estándar de video horizontal.")

        slot = self._cell(body, "Cuadros/seg")
        self._spin(slot, self._var("video.fps", tk.IntVar), 5, 60)

        body = self._group(frame, "Seguimiento")
        dead = self._var("follow.dead_zone", tk.DoubleVar)
        slot = self._cell(body, "Zona muerta")
        t.TickSlider(slot, dead, 0.0, 0.9).pack(side="left")
        self._value(slot, self._pct(dead))
        self._hint(body, "Cuánto puede moverse el mouse sin arrastrar la cámara.")

        smooth = self._var("follow.smoothing", tk.DoubleVar)
        slot = self._cell(body, "Suavizado")
        t.TickSlider(slot, smooth, 0.03, 1.0).pack(side="left")
        self._value(slot, self._pct(smooth))
        self._hint(body, "Bajo = lento y cinematográfico. Alto = pegado al cursor.")

        body = self._group(frame, "Avanzado")
        ttk.Checkbutton(body, text="Capturar ventanas por capas (menús y tooltips translúcidos)",
                        variable=self._var("capture.layered_windows", tk.BooleanVar)
                        ).pack(anchor="w")
        self._hint(body, "Puede hacer parpadear la pantalla en algunas placas de video.")
        return frame

    @staticmethod
    def _pct(var: tk.DoubleVar) -> tk.StringVar:
        text = tk.StringVar(value=f"{var.get() * 100:.0f}%")

        def update(*_args) -> None:
            try:
                text.set(f"{var.get() * 100:.0f}%")
            except tk.TclError:
                pass

        var.trace_add("write", update)
        return text

    def _tab_cursor(self, parent: ttk.Frame) -> ttk.Frame:
        frame = ttk.Frame(parent)

        body = self._group(frame, "Puntero en el video")
        for path, text in (("cursor.draw", "Dibujar el puntero en el video"),
                           ("cursor.highlight", "Resaltar el puntero con un halo"),
                           ("cursor.click_flash", "Marcar los clics")):
            ttk.Checkbutton(body, text=text, variable=self._var(path, tk.BooleanVar)
                            ).pack(anchor="w")
        slot = self._cell(body, "Radio halo px")
        self._spin(slot, self._var("cursor.highlight_radius", tk.IntVar), 8, 80)
        self._hint(body, "El halo y la marca de clic hacen mucho más legible un tutorial.")

        body = self._group(frame, "Marco en pantalla")
        ttk.Checkbutton(body, text="Mostrar el marco del área que se graba",
                        variable=self._var("overlay.show_bounds", tk.BooleanVar)
                        ).pack(anchor="w")
        slot = self._cell(body, "Grosor px")
        self._spin(slot, self._var("overlay.thickness", tk.IntVar), 1, 10)

        self._hint(body, "Verde mientras encuadrás, rojo mientras grabás.\n"
                         "El marco no aparece en el video: se excluye de la captura.")
        return frame

    def _tab_output(self, parent: ttk.Frame) -> ttk.Frame:
        frame = ttk.Frame(parent)

        body = self._group(frame, "Video")
        fmt = self._var("video.format", tk.StringVar)
        slot = self._cell(body, "Formato", flush=True)
        t.Segmented(slot, fmt, [(key, label) for key, label, _desc in FORMATS], outer=False
                    ).pack(side="left", fill="y")
        description = tk.StringVar()

        def describe(*_args) -> None:
            description.set(next((d for k, _l, d in FORMATS if k == fmt.get()), ""))

        fmt.trace_add("write", describe)
        describe()
        t.hint(body, "", textvariable=description).pack(anchor="w", pady=(t.px(3), 0))

        slot = self._cell(body, "Calidad CRF")
        self._spin(slot, self._var("video.quality", tk.IntVar), 0, 51)
        self._hint(body, "Menor = mejor calidad y archivo más grande. 24 es un buen equilibrio.")

        slot = self._cell(body, "Ancho máx px")
        self._spin(slot, self._var("video.max_width", tk.IntVar), 0, 7680, 20)
        self._hint(body, "0 = no reescalar.")

        body = self._group(frame, "Archivos")
        slot = self._cell(body, "Carpeta")
        directory = self._var("output.directory", tk.StringVar)
        self._entry(slot, directory)
        ttk.Button(slot, text="…", width=3, command=lambda: self._pick_dir(directory)
                   ).pack(side="left", padx=(t.px(6), 0))

        slot = self._cell(body, "Patrón")
        self._entry(slot, self._var("output.filename_pattern", tk.StringVar))

        slot = self._cell(body, "Duración máx s")
        self._spin(slot, self._var("limits.max_seconds", tk.IntVar), 10, 36000, 60)

        ttk.Checkbutton(body, text="Abrir la carpeta al terminar",
                        variable=self._var("output.open_folder_after", tk.BooleanVar)
                        ).pack(anchor="w", pady=(t.px(8), 0))
        ttk.Checkbutton(body, text="Mostrar aviso en la bandeja",
                        variable=self._var("behavior.notify", tk.BooleanVar)).pack(anchor="w")

        body = self._group(frame, "ffmpeg")
        slot = self._cell(body, "Ruta")
        self._entry(slot, self._var("ffmpeg_path", tk.StringVar))
        self._hint(body, "Vacío = usar el que viene incluido o el del PATH.")
        return frame

    def _tab_hotkeys(self, parent: ttk.Frame) -> ttk.Frame:
        frame = ttk.Frame(parent)
        body = self._group(frame, "Atajos globales")
        rows = [
            ("hotkeys.record_follow", "Definir área y grabar"),
            ("hotkeys.record_last_size", "Con el último tamaño"),
            ("hotkeys.record_window", "Grabar una ventana"),
            ("hotkeys.record_fullscreen", "Pantalla completa"),
            ("hotkeys.stop", "Detener y guardar"),
            ("hotkeys.stop_alt", "Detener (alternativo)"),
        ]
        for path, label in rows:
            slot = self._cell(body, label, width=22)
            self._entry(slot, self._var(path, tk.StringVar), width=26)
        self._hint(
            body,
            "Formato: Ctrl / Alt / Mayús / Win + tecla.  Ej: Ctrl+Shift+PrintScreen\n"
            "Las dos teclas de detener solo quedan tomadas mientras se graba,\n"
            "por eso Escape puede usarse sin molestar al resto del sistema.\n"
            "Los cambios se aplican al guardar.",
        )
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
