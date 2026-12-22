"""Ventana de «Buscar actualizaciones»: consulta, ofrece, descarga e instala.

La red corre en hilos aparte (updater.py); esta ventana solo mira el resultado
desde el hilo de Tk, con after(), como el resto de la app.
"""

from __future__ import annotations

import re
import threading
import tkinter as tk
import webbrowser
from pathlib import Path
from tkinter import ttk
from typing import Callable

from . import theme as t
from . import updater

POLL_MS = 100


def _mb(size: int) -> str:
    return f"{size / 1_048_576:.1f}".replace(".", ",") + " MB"


def _plain(notes: str) -> str:
    """Markdown mínimo a texto: títulos como //RÓTULO, viñetas con punto medio.

    Las líneas cortadas a mano en el CHANGELOG se vuelven a unir: el recuadro
    acomoda el texto a su ancho."""
    joined: list[str] = []
    for line in notes.splitlines():
        # Continuación de una viñeta o de un párrafo: se pega a la línea anterior.
        if joined and joined[-1].strip() and line.strip() and not re.match(r"^\s*([-*]|#)", line):
            joined[-1] = joined[-1].rstrip() + " " + line.strip()
        else:
            joined.append(line)

    lines = []
    for line in joined:
        line = re.sub(r"\*\*(.+?)\*\*|\*(.+?)\*|`(.+?)`",
                      lambda m: next(g for g in m.groups() if g), line)
        heading = re.match(r"^#{1,6}\s+(.*)", line)
        if heading:
            line = "//" + heading.group(1).upper()
        lines.append(re.sub(r"^(\s*)[-*]\s+", r"\1· ", line))
    return "\n".join(lines).strip()


class UpdateDialog:
    def __init__(self, root: tk.Tk, on_install: Callable[[Path], None]) -> None:
        self.on_install = on_install
        self.release: updater.Release | None = None
        self._cancel = False
        self._job: str | None = None

        self.win = tk.Toplevel(root)
        t.window(self.win, "Buscar actualizaciones")
        self.win.attributes("-topmost", True)
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.win.bind("<Escape>", lambda _e: self.close())

        t.banner(self.win, "Actualizaciones", tag="TRACKSHOT / ACTUALIZAR").pack(fill="x")
        px = t.px
        self.body = ttk.Frame(self.win, padding=(px(20), px(16), px(20), px(4)))
        self.body.pack(fill="both", expand=True)
        t.dotted_rule(self.win).pack(fill="x", padx=px(20), pady=(px(8), 0))
        self.footer = ttk.Frame(self.win, padding=(px(20), px(12), px(20), px(18)))
        self.footer.pack(fill="x")
        # Ancho fijo: la ventana no salta de tamaño al cambiar de estado.
        ttk.Frame(self.win, width=px(600), height=0).pack()

        self.check()
        t.center(self.win)
        self.win.focus_force()

    # --- armado ------------------------------------------------------------

    def _reset(self) -> None:
        if self._job is not None:
            try:
                self.win.after_cancel(self._job)
            except (tk.TclError, ValueError):
                pass
            self._job = None
        for frame in (self.body, self.footer):
            for child in frame.winfo_children():
                child.destroy()

    def _visor(self, text: str, color: str = t.SIGNAL, kind: str = "body") -> tk.Label:
        """Línea tipo terminal: verde sobre tinta, como el resto de los visores."""
        label = tk.Label(self.body, text=text, background=t.INK, foreground=color,
                         font=t.font(kind), anchor="w", justify="left",
                         padx=t.px(12), pady=t.px(8))
        label.pack(fill="x")
        return label

    def _button(self, text: str, command: Callable[[], None], primary: bool = False
                ) -> ttk.Button:
        button = ttk.Button(self.footer, text=text, command=command,
                            style="Primary.TButton" if primary else "TButton")
        button.pack(side="right", padx=(t.px(10), 0))
        return button

    def _run(self, work: Callable[[], object], done: Callable[[dict], None]) -> None:
        """Corre `work` en un hilo y, al terminar, llama a `done` en el hilo de Tk."""
        result: dict = {}

        def target() -> None:
            try:
                result["value"] = work()
            except updater.UpdateError as exc:
                result["error"] = str(exc)
            except Exception as exc:  # noqa: BLE001 - cualquier falla tiene que llegar a la ventana
                result["error"] = f"Error inesperado: {exc}"
            result["done"] = True

        def poll() -> None:
            if not self.win.winfo_exists():
                return
            if result.get("done"):
                self._job = None
                done(result)
            else:
                self._job = self.win.after(POLL_MS, poll)

        threading.Thread(target=target, daemon=True, name="trackshot-update").start()
        self._job = self.win.after(POLL_MS, poll)

    # --- estados -----------------------------------------------------------

    def check(self) -> None:
        self._reset()
        visor = self._visor("> buscando versiones nuevas")
        self._blink(visor, "> buscando versiones nuevas")
        t.hint(self.body, "Se consulta la última versión publicada en GitHub.").pack(
            anchor="w", pady=(t.px(8), 0))
        self._button("CERRAR", self.close)
        self._run(updater.fetch_latest, self._checked)

    def _blink(self, label: tk.Label, text: str, on: bool = True) -> None:
        """Cursor de terminal que titila mientras se espera."""
        try:
            label.configure(text=text + ("_" if on else " "))
            label.after(450, lambda: self._blink(label, text, not on))
        except tk.TclError:
            pass  # la etiqueta ya no existe: cambió el estado

    def _checked(self, result: dict) -> None:
        if "error" in result:
            self._error(result["error"], retry=self.check)
            return
        release: updater.Release = result["value"]
        self.release = release
        current = updater.current_version()
        if updater.is_newer(release.version, current):
            self._available(release)
        else:
            self._up_to_date(release)

    def _up_to_date(self, release: updater.Release) -> None:
        self._reset()
        current = "v" + ".".join(map(str, updater.current_version()))
        self._visor(f"{current}  ·  AL DÍA", kind="title")
        t.hint(self.body, f"Tenés la última versión publicada ({release.label}).").pack(
            anchor="w", pady=(t.px(8), 0))
        self._button("CERRAR", self.close, primary=True).focus_set()

    def _available(self, release: updater.Release) -> None:
        self._reset()
        px = t.px
        current = "v" + ".".join(map(str, updater.current_version()))
        self._visor(f"{current}  →  {release.label}", kind="title")
        ttk.Label(self.body, text=f"HAY UNA VERSIÓN NUEVA  ·  {_mb(release.size)}").pack(
            anchor="w", pady=(px(10), 0))

        notes = _plain(release.notes)
        if notes:
            group = t.Group(self.body, "Novedades", padding=(10, 8))
            group.pack(fill="x", pady=(px(10), 0))
            text = tk.Text(group.body, height=12, width=66, wrap="word",
                           background=t.PAPER, foreground=t.INK, font=t.font(),
                           relief="flat", borderwidth=0, highlightthickness=0,
                           padx=0, pady=0, cursor="arrow")
            scroll = ttk.Scrollbar(group.body, orient="vertical", command=text.yview)
            text.configure(yscrollcommand=scroll.set)
            text.insert("1.0", notes)
            text.configure(state="disabled")
            text.pack(side="left", fill="both", expand=True)
            scroll.pack(side="right", fill="y")

        if updater.can_self_update():
            t.hint(self.body,
                   "Trackshot se cierra, se instala la versión nueva y vuelve a abrirse\n"
                   "solo. Tu configuración y tus videos no se tocan.").pack(
                anchor="w", pady=(px(10), 0))
            self._button("AHORA NO", self.close)
            self._button("VER EN GITHUB", lambda: webbrowser.open(release.page_url))
            self._button("DESCARGAR E INSTALAR", self._download, primary=True).focus_set()
        else:
            ttk.Label(self.body, style="Warn.TLabel", justify="left",
                      text="Estás usando Trackshot desde el código fuente: actualizalo con\n"
                           "git pull. La instalación automática es para la app instalada."
                      ).pack(anchor="w", pady=(px(10), 0))
            self._button("CERRAR", self.close)
            self._button("VER EN GITHUB", lambda: webbrowser.open(release.page_url),
                         primary=True).focus_set()

    def _download(self) -> None:
        release = self.release
        if release is None:
            return
        self._reset()
        px = t.px
        self._cancel = False
        self._visor(f"> descargando {release.asset_name}")
        progress = tk.DoubleVar(value=0.0)
        t.BlockBar(self.body, progress).pack(fill="x", pady=(px(10), 0))
        amount = ttk.Label(self.body, text=f"0 de {_mb(release.size)}", style="Hint.TLabel")
        amount.pack(anchor="w", pady=(px(6), 0))
        self._button("CANCELAR", self._cancel_download)

        # El hilo de descarga escribe acá; la ventana lo lee con after().
        state = {"done": 0, "total": release.size}

        def report(done: int, total: int) -> None:
            state["done"], state["total"] = done, total

        def refresh() -> None:
            if not self.win.winfo_exists() or not amount.winfo_exists():
                return
            total = state["total"] or 1
            progress.set(state["done"] / total)
            amount.configure(text=f"{_mb(state['done'])} de {_mb(state['total'])}")
            amount.after(150, refresh)

        refresh()
        self._run(lambda: updater.download(release, report, lambda: self._cancel),
                  self._downloaded)

    def _cancel_download(self) -> None:
        self._cancel = True

    def _downloaded(self, result: dict) -> None:
        if "error" in result:
            if self._cancel:
                self.close()
                return
            self._error(result["error"], retry=self._download)
            return
        installer: Path = result["value"]
        self._reset()
        release = self.release
        visor = self._visor(f"> instalando {release.label if release else ''}")
        self._blink(visor, visor.cget("text"))
        t.hint(self.body, "Descarga verificada. Trackshot se va a cerrar en un momento\n"
                          "y vuelve a abrirse solo con la versión nueva.").pack(
            anchor="w", pady=(t.px(8), 0))
        # Un respiro para que se lea el cartel antes de que la app se cierre.
        self.win.after(1500, lambda: self._install(installer))

    def _install(self, installer: Path) -> None:
        try:
            self.on_install(installer)
        except updater.UpdateError as exc:
            self._error(str(exc), retry=self._download)

    def _error(self, message: str, retry: Callable[[], None] | None = None) -> None:
        self._reset()
        self._visor("> no se pudo completar", color=t.REC)
        ttk.Label(self.body, text=message, justify="left", wraplength=t.px(520)).pack(
            anchor="w", pady=(t.px(10), 0))
        self._button("CERRAR", self.close)
        # El navegador pasa proxies y firewalls que a la app se le pueden trabar.
        page = self.release.page_url if self.release else updater.RELEASES_PAGE
        self._button("VER EN GITHUB", lambda: webbrowser.open(page))
        if retry is not None:
            self._button("REINTENTAR", retry, primary=True).focus_set()

    def close(self) -> None:
        self._cancel = True
        self._reset()
        try:
            self.win.destroy()
        except tk.TclError:
            pass
