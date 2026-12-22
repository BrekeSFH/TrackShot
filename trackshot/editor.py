"""Ventana para pegar varias capturas en un solo video.

Pensada para gente que no edita video: la lista se lee de arriba hacia abajo, cada
transición se elige entre dos opciones visibles a la vez (nada de menús escondidos)
y hay un solo botón para guardar.
"""

from __future__ import annotations

import queue
import subprocess
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from PIL import Image, ImageTk

from . import theme as t
from .assembler import (
    CUT, DEFAULT_FADE, FADE, AssemblyError, Clip, assemble, can_stream_copy,
    choose_canvas, probe_clip, total_duration,
)
from .config import Config
from .dialogs import pick_session
from .encoder import CREATE_NO_WINDOW, find_ffmpeg
from .naming import list_sessions

THUMB_W, THUMB_H = 160, 90
VIDEO_TYPES = [("Videos", "*.mp4 *.webm *.mkv *.mov *.avi"), ("Todos los archivos", "*.*")]

BG_ROW = t.FIELD
BG_ROW_SELECTED = "#e1f4e7"  # papel apenas teñido del verde de la selección


def _fmt(seconds: float) -> str:
    total = int(round(seconds))
    return f"{total // 60}:{total % 60:02d}"


class AssemblerWindow:
    def __init__(self, root: tk.Tk, config: Config) -> None:
        self.config = config
        self.clips: list[Clip] = []
        self.transitions: list[str] = []
        self.selected: int | None = None
        self.thumbs: dict[Path, ImageTk.PhotoImage] = {}
        self.row_widgets: list[tk.Widget] = []
        # Procedimiento cargado, si lo hay: da el nombre por defecto del video final.
        self.session_name: str | None = None

        self._thumb_queue: queue.Queue[tuple[Path, Image.Image | None]] = queue.Queue()
        self._exporting = False
        self._cancel = False
        # El hilo de trabajo escribe acá, nunca en la variable de Tk: tocar Tk
        # desde otro hilo revienta con «main thread is not in main loop».
        self._progress_value = 0.0
        self._progress = tk.DoubleVar(value=0.0)
        self._status = tk.StringVar(value="Agregá las capturas que querés unir.")

        self.win = tk.Toplevel(root)
        t.window(self.win, "Armar un video con varias capturas")
        self.win.geometry(f"{t.px(780)}x{t.px(760)}")
        self.win.minsize(t.px(640), t.px(560))
        self._build_ui()
        self.win.protocol("WM_DELETE_WINDOW", self._close)
        self.win.after(120, self._drain_thumbs)
        t.center(self.win)
        self.win.focus_force()

    # --- construcción ------------------------------------------------------

    def _build_ui(self) -> None:
        px = t.px
        t.banner(self.win, "Armar video", tag="TRACKSHOT / ENSAMBLADOR").pack(fill="x")

        toolbar = ttk.Frame(self.win, padding=(px(16), px(12), px(16), px(4)))
        toolbar.pack(fill="x")
        self.btn_session = ttk.Button(
            toolbar, text="CARGAR PROCEDIMIENTO…", command=self._load_session
        )
        self.btn_session.pack(side="left")
        self.btn_add = ttk.Button(toolbar, text="AGREGAR SUELTAS…", command=self._add_clips)
        self.btn_add.pack(side="left", padx=(px(8), 0))
        self.btn_up = ttk.Button(toolbar, text="↑", width=3, command=lambda: self._move(-1))
        self.btn_up.pack(side="left", padx=(px(16), 0))
        self.btn_down = ttk.Button(toolbar, text="↓", width=3, command=lambda: self._move(1))
        self.btn_down.pack(side="left", padx=(px(6), 0))
        self.btn_remove = ttk.Button(toolbar, text="QUITAR", command=self._remove)
        self.btn_remove.pack(side="left", padx=(px(16), 0))
        t.hint(toolbar, "doble clic = ver").pack(side="right")

        # El pie va antes que la lista: así, al achicar la ventana, lo que se
        # comprime es la lista y no los botones.
        footer = ttk.Frame(self.win, padding=(px(16), 0, px(16), px(16)))
        footer.pack(side="bottom", fill="x")
        options = ttk.Frame(self.win, padding=(px(16), px(4), px(16), px(6)))
        options.pack(side="bottom", fill="x")

        # Lista con scroll, dentro de un grupo punteado.
        group = t.Group(self.win, "Capturas", padding=(6, 6))
        group.pack(fill="both", expand=True, padx=px(16), pady=(px(8), 0))
        self.canvas = tk.Canvas(group.body, highlightthickness=0, background=t.PAPER)
        scroll = ttk.Scrollbar(group.body, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scroll.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")

        self.list_frame = tk.Frame(self.canvas, background=t.PAPER)
        self.list_window = self.canvas.create_window(
            (0, 0), window=self.list_frame, anchor="nw"
        )
        self.list_frame.bind(
            "<Configure>",
            lambda _e: self.canvas.configure(scrollregion=self.canvas.bbox("all")),
        )
        self.canvas.bind(
            "<Configure>",
            lambda e: self.canvas.itemconfigure(self.list_window, width=e.width),
        )
        self.canvas.bind("<Enter>", lambda _e: self.canvas.bind_all("<MouseWheel>", self._wheel))
        self.canvas.bind("<Leave>", lambda _e: self.canvas.unbind_all("<MouseWheel>"))

        # Opciones: el fundido y los extremos, en celdas como las preferencias.
        row = ttk.Frame(options)
        row.pack(fill="x")
        outer, slot = t.cell(row, "Fundido", width=9)
        outer.pack(side="left")
        self.fade = tk.DoubleVar(value=DEFAULT_FADE)
        t.TickSlider(slot, self.fade, 0.2, 2.0, ticks=24,
                     command=self._refresh_summary).pack(side="left")
        self.fade_label = ttk.Label(slot, text="0,5 s", width=6, anchor="e",
                                    style="Field.TLabel")
        self.fade_label.pack(side="left", padx=(px(8), 0))

        self.bookend = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="Aparecer desde negro y terminar en negro",
                        variable=self.bookend, command=self._refresh_summary
                        ).pack(side="left", padx=(px(16), 0))

        # Resumen como visor: verde sobre tinta.
        self.summary = tk.Label(options, text="", background=t.INK, foreground=t.SIGNAL,
                                font=t.font(), anchor="w", padx=px(10), pady=px(6))
        self.summary.pack(fill="x", pady=(px(10), 0))

        # Pie.
        t.dotted_rule(footer).pack(fill="x", pady=(px(4), px(10)))
        self.bar = t.BlockBar(footer, self._progress, maximum=1.0)
        self.bar.pack(fill="x", pady=(0, px(10)))
        ttk.Label(footer, textvariable=self._status).pack(side="left")
        self.btn_close = ttk.Button(footer, text="CERRAR", command=self._close)
        self.btn_close.pack(side="right")
        self.btn_save = ttk.Button(footer, text="GUARDAR VIDEO FINAL…", style="Primary.TButton",
                                   command=self._export)
        self.btn_save.pack(side="right", padx=(0, px(10)))

        self._rebuild_list()

    def _wheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(-int(event.delta / 120), "units")

    # --- lista -------------------------------------------------------------

    def _rebuild_list(self) -> None:
        for widget in self.list_frame.winfo_children():
            widget.destroy()
        self.row_widgets = []

        if not self.clips:
            empty = tk.Frame(self.list_frame, background=t.PAPER)
            empty.pack(pady=t.px(48))
            tk.Label(empty, text="// TODAVÍA NO AGREGASTE CAPTURAS", background=t.INK,
                     foreground=t.SIGNAL, font=t.font(), padx=t.px(10), pady=t.px(4)
                     ).pack()
            tk.Label(
                empty,
                text="«Cargar procedimiento» trae todas sus tomas de una, ya en orden.\n"
                     "«Agregar sueltas» te deja elegir videos a mano.\n\n"
                     "Después podés reordenarlos con ↑ y ↓.",
                background=t.PAPER, foreground=t.INK_SOFT, font=t.font(), justify="center",
            ).pack(pady=(t.px(14), 0))
            self._refresh_summary()
            return

        for index, clip in enumerate(self.clips):
            self._build_row(index, clip)
            if index < len(self.transitions):
                self._build_transition(index)
        self._refresh_summary()

    def _build_row(self, index: int, clip: Clip) -> None:
        """[ 01 │ miniatura │ nombre y datos ]: el número se pone verde al elegirla."""
        px = t.px
        selected = index == self.selected
        face = BG_ROW_SELECTED if selected else BG_ROW
        row = tk.Frame(self.list_frame, background=t.INK, padx=px(2), pady=px(2))
        row.pack(fill="x", padx=(px(4), px(8)), pady=(px(6) if index == 0 else 0, 0))

        number = tk.Label(row, text=f"{index + 1:02d}", font=t.font("title"), width=3,
                          background=t.SIGNAL if selected else t.INK,
                          foreground=t.INK if selected else t.PAPER)
        number.pack(side="left", fill="y")

        # Hueco de tamaño fijo: la fila no salta cuando llega la miniatura.
        frame = tk.Frame(row, background=t.INK, width=THUMB_W, height=THUMB_H)
        frame.pack(side="left", padx=(px(2), 0))
        frame.pack_propagate(False)
        thumb = self.thumbs.get(clip.path)
        holder = tk.Label(frame, background=t.INK, foreground=t.INK_FAINT, font=t.font())
        if thumb:
            holder.configure(image=thumb)
        else:
            holder.configure(text="▮▯▮▯")
        holder.pack(fill="both", expand=True)

        info = tk.Frame(row, background=face, padx=px(12), pady=px(10))
        info.pack(side="left", fill="both", expand=True, padx=(px(2), 0))
        tk.Label(info, text=clip.path.name, background=face, foreground=t.INK,
                 font=t.font(), anchor="w").pack(fill="x")
        tk.Label(info, text=f"{clip.label}  ·  {clip.width}×{clip.height}  ·  "
                            f"{clip.fps:g} FPS",
                 background=face, foreground=t.INK_SOFT, font=t.font("small"),
                 anchor="w").pack(fill="x", pady=(px(4), 0))
        if selected:
            tk.Label(info, text="▶ SELECCIONADA", background=face, foreground=t.SIGNAL_DEEP,
                     font=t.font("small"), anchor="w").pack(fill="x", pady=(px(8), 0))

        for widget in (row, number, frame, holder, info, *info.winfo_children()):
            widget.bind("<Button-1>", lambda _e, i=index: self._select(i))
            widget.bind("<Double-Button-1>", lambda _e, c=clip: self._preview(c))
        self.row_widgets.append(row)

    def _build_transition(self, index: int) -> None:
        """Selector entre dos clips: las dos opciones siempre a la vista."""
        px = t.px
        holder = tk.Frame(self.list_frame, background=t.PAPER)
        holder.pack(fill="x", padx=(px(4), px(8)), pady=px(6))

        var = tk.StringVar(value=self.transitions[index])

        def changed() -> None:
            self.transitions[index] = var.get()
            self._refresh_summary()

        t.dotted_rule(holder).pack(side="left", fill="x", expand=True, padx=(px(30), px(10)))
        t.Segmented(holder, var, [(CUT, "Corte"), (FADE, "Fundido")], command=changed,
                    background=t.PAPER).pack(side="left")
        t.dotted_rule(holder).pack(side="left", fill="x", expand=True, padx=(px(10), px(30)))

    def _select(self, index: int) -> None:
        self.selected = index
        self._rebuild_list()

    def _refresh_summary(self) -> None:
        self.fade_label.configure(text=f"{self.fade.get():.1f} s".replace(".", ","))
        if not self.clips:
            self.summary.configure(text="0 CAPTURAS  ·  DURACIÓN 0:00")
            self.btn_save.state(["disabled"])
            if not self._exporting:
                self._status.set("Agregá las capturas que querés unir.")
            return
        self.btn_save.state(["!disabled"] if not self._exporting else ["disabled"])
        if not self._exporting:
            # Cualquier cambio invalida el resultado anterior, así que el pie
            # vuelve a la indicación en vez de dejar un «Listo» viejo.
            self._status.set("Cuando esté listo, tocá «Guardar video final…».")
        duration = total_duration(self.clips, self.transitions, self.fade.get())
        width, height = choose_canvas(self.clips)
        fast = can_stream_copy(self.clips, self.transitions, self.bookend.get())
        speed = "  ·  AL INSTANTE, SIN RECODIFICAR" if fast else ""
        self.summary.configure(
            text=f"{len(self.clips)} CAPTURAS  ·  DURACIÓN {_fmt(duration)}"
                 f"  ·  {width}×{height}{speed}"
        )

    # --- acciones ----------------------------------------------------------

    def _load_session(self) -> None:
        sessions = list_sessions(self.config.output_dir)
        if not sessions:
            messagebox.showinfo(
                "Trackshot",
                "Todavía no hay procedimientos.\n\n"
                "Empezá uno desde el menú de la bandeja: las tomas se agrupan solas\n"
                "en una carpeta y quedan numeradas en orden.",
                parent=self.win,
            )
            return
        pick_session(self.win, sessions, self._adopt_session)

    def load_session_by_slug(self, slug: str) -> None:
        """Carga un procedimiento por su nombre de carpeta, sin preguntar."""
        match = next(
            (s for s in list_sessions(self.config.output_dir) if s.slug == slug), None
        )
        if match:
            self._adopt_session(match)

    def _adopt_session(self, session) -> None:
        """Reemplaza la lista por las tomas del procedimiento, ya en orden."""
        if session is None:
            return
        clips, rejected = [], []
        for path in session.clips:
            try:
                clips.append(probe_clip(path, str(self.config.get("ffmpeg_path", ""))))
            except AssemblyError:
                rejected.append(path.name)
        if not clips:
            messagebox.showwarning(
                "Trackshot", "No se pudo leer ninguna toma de ese procedimiento.",
                parent=self.win,
            )
            return

        self.clips = clips
        self.transitions = [CUT] * (len(clips) - 1)
        self.selected = 0
        self.session_name = session.slug
        for clip in clips:
            threading.Thread(target=self._make_thumb, args=(clip.path,), daemon=True).start()
        self._rebuild_list()
        if rejected:
            messagebox.showwarning(
                "Trackshot", "No se pudieron leer:\n\n" + "\n".join(rejected),
                parent=self.win,
            )

    def _add_clips(self) -> None:
        paths = filedialog.askopenfilenames(
            parent=self.win, title="Elegí las capturas a unir",
            initialdir=str(self.config.output_dir), filetypes=VIDEO_TYPES,
        )
        if not paths:
            return
        rejected = []
        for raw in paths:
            path = Path(raw)
            try:
                clip = probe_clip(path, str(self.config.get("ffmpeg_path", "")))
            except AssemblyError:
                rejected.append(path.name)
                continue
            if self.clips:
                self.transitions.append(CUT)
            self.clips.append(clip)
            threading.Thread(target=self._make_thumb, args=(path,), daemon=True).start()
        self.selected = len(self.clips) - 1 if self.clips else None
        self._rebuild_list()
        if rejected:
            messagebox.showwarning(
                "Trackshot",
                "No se pudieron leer estos archivos:\n\n" + "\n".join(rejected),
                parent=self.win,
            )

    def _make_thumb(self, path: Path) -> None:
        """Extrae el primer cuadro. Corre en un hilo aparte para no congelar la ventana."""
        try:
            with tempfile.TemporaryDirectory() as tmp:
                shot = Path(tmp) / "t.png"
                subprocess.run(
                    [find_ffmpeg(str(self.config.get("ffmpeg_path", ""))),
                     "-hide_banner", "-loglevel", "error", "-y", "-ss", "0.1",
                     "-i", str(path), "-frames:v", "1",
                     "-vf", f"scale={THUMB_W}:{THUMB_H}:force_original_aspect_ratio=decrease,"
                            f"pad={THUMB_W}:{THUMB_H}:(ow-iw)/2:(oh-ih)/2:color=black",
                     str(shot)],
                    check=True, creationflags=CREATE_NO_WINDOW,
                    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
                self._thumb_queue.put((path, Image.open(shot).copy()))
        except (subprocess.CalledProcessError, OSError):
            self._thumb_queue.put((path, None))

    def _drain_thumbs(self) -> None:
        """Pasa las miniaturas listas a la interfaz. Corre en el hilo de Tk."""
        changed = False
        while True:
            try:
                path, image = self._thumb_queue.get_nowait()
            except queue.Empty:
                break
            if image is not None:
                self.thumbs[path] = ImageTk.PhotoImage(image)
                changed = True
        if changed:
            self._rebuild_list()
        if self.win.winfo_exists():
            self.win.after(150, self._drain_thumbs)

    def _move(self, delta: int) -> None:
        if self.selected is None:
            return
        target = self.selected + delta
        if not 0 <= target < len(self.clips):
            return
        self.clips[self.selected], self.clips[target] = (
            self.clips[target], self.clips[self.selected]
        )
        self.selected = target
        self._rebuild_list()

    def _remove(self) -> None:
        if self.selected is None or not self.clips:
            return
        self.clips.pop(self.selected)
        if self.transitions:
            # Se cae la transición que quedó colgando de ese clip.
            self.transitions.pop(min(self.selected, len(self.transitions) - 1))
        self.selected = min(self.selected, len(self.clips) - 1) if self.clips else None
        self._rebuild_list()

    def _preview(self, clip: Clip) -> None:
        try:
            import os

            os.startfile(clip.path)  # noqa: S606 - archivo elegido por el usuario
        except OSError:
            pass

    # --- exportar ----------------------------------------------------------

    def _export(self) -> None:
        if self._exporting or not self.clips:
            return
        if len(self.clips) < 2 and not messagebox.askyesno(
            "Trackshot", "Hay una sola captura. ¿Guardarla igual como video final?",
            parent=self.win,
        ):
            return

        # El nombre por defecto sale del procedimiento cargado, o de la carpeta
        # que comparten las tomas si vinieron todas del mismo lado.
        folders = {clip.path.parent for clip in self.clips}
        default = self.session_name or (
            folders.pop().name if len(folders) == 1 else "procedimiento"
        )
        target = filedialog.asksaveasfilename(
            parent=self.win, title="Guardar video final",
            initialdir=str(self.config.output_dir),
            initialfile=f"{default}-final.mp4",
            defaultextension=".mp4", filetypes=[("Video MP4", "*.mp4")],
        )
        if not target:
            return

        self._exporting = True
        self._cancel = False
        self._progress_value = 0.0
        self._progress.set(0.0)
        self._status.set("Armando el video…")
        for button in (self.btn_save, self.btn_add, self.btn_remove, self.btn_up, self.btn_down):
            button.state(["disabled"])
        self.btn_close.configure(text="CANCELAR")

        clips = list(self.clips)
        transitions = list(self.transitions)
        fade = self.fade.get()
        bookend = self.bookend.get()
        result: dict = {}

        def report(fraction: float) -> None:
            self._progress_value = fraction

        def work() -> None:
            try:
                result["path"] = assemble(
                    clips, transitions, Path(target), fade=fade, bookend=bookend,
                    ffmpeg_override=str(self.config.get("ffmpeg_path", "")),
                    on_progress=report,
                    should_cancel=lambda: self._cancel,
                )
            except Exception as exc:  # noqa: BLE001 - todo fallo debe llegar a la interfaz
                result["error"] = str(exc) or exc.__class__.__name__
            finally:
                result["done"] = True

        threading.Thread(target=work, daemon=True).start()
        self._poll_export(result)

    def _poll_export(self, result: dict) -> None:
        if not result.get("done"):
            self._progress.set(self._progress_value)
            self.win.after(150, lambda: self._poll_export(result))
            return

        self._exporting = False
        for button in (self.btn_save, self.btn_add, self.btn_remove, self.btn_up, self.btn_down):
            button.state(["!disabled"])
        self.btn_close.configure(text="CERRAR")
        self._progress.set(0.0)

        error = result.get("error") or (
            None if result.get("path") else "El proceso terminó sin escribir el archivo."
        )
        if error:
            self._status.set("No se pudo guardar.")
            if "Cancelado" not in error:
                messagebox.showerror("Trackshot", error, parent=self.win)
            return

        path = Path(result["path"])
        size_mb = path.stat().st_size / 1_048_576 if path.exists() else 0
        self._status.set(f"Listo: {path.name}  ·  {size_mb:.1f} MB")
        if messagebox.askyesno(
            "Trackshot", f"Video guardado:\n\n{path}\n\n¿Lo abrimos?", parent=self.win
        ):
            self._preview(Clip(path, 0, 0, 0, 0))

    def _close(self) -> None:
        if self._exporting:
            self._cancel = True
            self._status.set("Cancelando…")
            return
        self.canvas.unbind_all("<MouseWheel>")
        self.win.destroy()
