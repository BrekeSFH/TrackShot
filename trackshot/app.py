"""Aplicación de bandeja: menú, atajos y el ciclo definir → grabar → guardar."""

from __future__ import annotations

import ctypes
import os
import queue
import subprocess
import sys
import threading
import tkinter as tk
import traceback
from datetime import datetime
from pathlib import Path
from tkinter import messagebox
from typing import Callable

import pystray
from pystray import Menu, MenuItem

from . import theme
from . import win32c as w
from .config import LOG_PATH, Config
from .dialogs import ask_session_name, show_about, show_window_picker
from .editor import AssemblerWindow
from .encoder import FFmpegNotFound, find_ffmpeg
from .hotkeys import HotkeyManager, describe
from .icons import ICON_IDLE, ICON_RECORDING, tray_icon_class
from .naming import list_sessions, slugify
from .overlay import COLOR_RECORDING, REFRESH_MS, BoundsOverlay, HudWindow
from .prefs import PreferencesDialog
from .recorder import Recorder
from .selector import select_region
from .update_dialog import UpdateDialog
from .updater import UpdateError, launch_installer

APP_TITLE = "Trackshot"
MUTEX_NAME = "Local\\TrackshotSingleInstance"
ERROR_ALREADY_EXISTS = 183

QUICK_WIDTHS = [640, 854, 960, 1280, 1600]
QUICK_FORMATS = [("mp4", "MP4 (H.264)"), ("webm", "WebM (VP9)"), ("gif", "GIF animado")]


class TrackshotApp:
    def __init__(self) -> None:
        self.config = Config.load()
        self.tasks: queue.Queue[Callable[[], None]] = queue.Queue()

        self.root = tk.Tk()
        self.root.title(APP_TITLE)
        self.root.withdraw()
        theme.apply(self.root)

        self.recorder = Recorder(
            self.config, on_change=self._on_state_change, on_finish=self._on_finish
        )
        self.icon = tray_icon_class(pystray.Icon)(
            "trackshot", ICON_IDLE, APP_TITLE, menu=Menu(self._menu_items)
        )
        self.hotkeys: HotkeyManager | None = None
        self._last_title = ""

        self.overlay = BoundsOverlay(
            self.root,
            color=COLOR_RECORDING,
            thickness=int(self.config.get("overlay.thickness", 2)),
        )
        self.hud = HudWindow(self.root)
        self._warned_overlay = False
        self._visual_job: str | None = None
        self._selecting = False
        self._assembler: AssemblerWindow | None = None
        self._updates: UpdateDialog | None = None

    # --- utilidades --------------------------------------------------------

    def _post(self, fn: Callable[[], None]) -> None:
        """Encola trabajo para el hilo de Tk (Tk no es thread-safe)."""
        self.tasks.put(fn)

    def _notify(self, message: str, title: str = APP_TITLE) -> None:
        if not self.config.get("behavior.notify", True):
            return
        try:
            self.icon.notify(message, title)
        except Exception:  # noqa: BLE001 - la notificación nunca debe tumbar la app
            pass

    def _refresh_menu(self) -> None:
        try:
            self.icon.update_menu()
        except Exception:  # noqa: BLE001
            pass

    @staticmethod
    def _log(message: str) -> None:
        try:
            LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
            with open(LOG_PATH, "a", encoding="utf-8") as fh:
                fh.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {message}")
        except OSError:
            pass

    def _guard_ffmpeg(self) -> bool:
        try:
            find_ffmpeg(str(self.config.get("ffmpeg_path", "")))
            return True
        except FFmpegNotFound as exc:
            self._post(lambda: messagebox.showerror(APP_TITLE, str(exc)))
            return False

    def _remember_size(self, width: int, height: int) -> None:
        self.config.set("region.width", int(width))
        self.config.set("region.height", int(height))
        try:
            self.config.save()
        except OSError:
            pass
        self._refresh_menu()

    # --- flujo principal ---------------------------------------------------

    def act_follow(self) -> None:
        """Impr Pant: definir el área arrastrando y grabar al soltar."""
        if self._stop_if_busy():
            return
        if not self._guard_ffmpeg():
            return
        self._post(self._open_size_selector)

    def _open_size_selector(self) -> None:
        """Corre en el hilo de Tk."""
        if self._selecting or self.recorder.active:
            return
        self._selecting = True

        def done(box: tuple[int, int, int, int] | None) -> None:
            self._selecting = False
            if box is None:
                return
            x, y, width, height = box
            self._remember_size(width, height)
            # El encuadre arranca centrado en lo que se acaba de dibujar y de ahí
            # en más persigue al puntero.
            self.recorder.start(
                "follow", anchor=(x + width // 2, y + height // 2)
            )

        select_region(self.root, done, aspect=self.config.aspect())

    def act_last_size(self) -> None:
        """Graba ya mismo con el último tamaño, sin volver a definirlo."""
        if self._stop_if_busy():
            return
        if not self._guard_ffmpeg():
            return
        self.recorder.start("follow")

    def act_fixed_region(self) -> None:
        """Área fija que no sigue al puntero."""
        if self._stop_if_busy():
            return
        if not self._guard_ffmpeg():
            return

        def done(box: tuple[int, int, int, int] | None) -> None:
            self._selecting = False
            if box is None:
                return
            self.config.set("state.last_region", list(box))
            try:
                self.config.save()
            except OSError:
                pass
            self.recorder.start("region", region=box)

        def open_it() -> None:
            if self._selecting or self.recorder.active:
                return
            self._selecting = True
            select_region(
                self.root, done, aspect=self.config.aspect(),
                hint="Arrastrá el área fija  ·  al soltar empieza a grabar  ·  Esc cancela",
            )

        self._post(open_it)

    def act_fullscreen(self) -> None:
        if self._stop_if_busy():
            return
        if self._guard_ffmpeg():
            self.recorder.start("fullscreen")

    def act_foreground_window(self) -> None:
        """Ventana activa. Solo desde un atajo: desde el menú la activa sería el menú."""
        if self._stop_if_busy():
            return
        hwnd = int(w.user32.GetForegroundWindow() or 0)
        if not (hwnd and w.window_rect(hwnd)):
            self.act_pick_window()
            return
        if self._guard_ffmpeg():
            self.recorder.start("window", hwnd=hwnd)

    def act_pick_window(self) -> None:
        if self._stop_if_busy():
            return
        if not self._guard_ffmpeg():
            return
        self._post(lambda: show_window_picker(
            self.root,
            lambda hwnd: hwnd and self.recorder.start("window", hwnd=hwnd),
        ))

    def act_stop(self) -> None:
        self.recorder.stop()

    # --- procedimientos ----------------------------------------------------

    @property
    def session(self) -> dict | None:
        value = self.config.get("state.session")
        return value if isinstance(value, dict) and value.get("slug") else None

    def act_new_session(self) -> None:
        if self.recorder.active:
            return

        def done(name: str | None) -> None:
            if not name:
                return
            slug = slugify(name)
            self.config.set("state.session", {"name": name.strip(), "slug": slug})
            try:
                (self.config.output_dir / slug).mkdir(parents=True, exist_ok=True)
                self.config.save()
            except OSError:
                pass
            self._refresh_menu()
            self._notify(
                f"Procedimiento «{name.strip()}».\n"
                f"Las tomas van a guardarse como {slug}-01, {slug}-02, …"
            )

        existing = [s.slug for s in list_sessions(self.config.output_dir)]
        self._post(lambda: ask_session_name(self.root, done, existing))

    def act_end_session(self) -> None:
        session = self.session
        self.config.set("state.session", None)
        try:
            self.config.save()
        except OSError:
            pass
        self._refresh_menu()
        if session:
            folder = self.config.output_dir / session["slug"]
            clips = len([f for f in folder.glob("*") if f.is_file()]) if folder.is_dir() else 0
            self._notify(f"Procedimiento «{session['name']}» cerrado, {clips} tomas.")

    def act_open_session_folder(self) -> None:
        session = self.session
        if session:
            self._reveal(self.config.output_dir / session["slug"])
        else:
            self.act_open_folder()

    def _stop_if_busy(self) -> bool:
        """Si ya está grabando, el mismo atajo detiene. True si no hay que seguir."""
        if self.recorder.active:
            self.recorder.stop()
            return True
        return self._selecting

    # --- marco y cartel ----------------------------------------------------

    def _overlay_is_safe(self) -> bool:
        """Sin exclusión de captura, CAPTUREBLT grabaría el marco dentro del video."""
        if self.overlay.excluded_from_capture:
            return True
        if not self.config.get("capture.layered_windows", False):
            return True
        if not self._warned_overlay:
            self._warned_overlay = True
            self._notify(
                "El marco de límites se desactivó: con «capturar ventanas por capas» "
                "activo, esta versión de Windows lo grabaría dentro del video."
            )
        return False

    def _show_bounds(self) -> None:
        if not self.config.get("overlay.show_bounds", True):
            return
        self.overlay.color = COLOR_RECORDING
        self.overlay.thickness = max(1, int(self.config.get("overlay.thickness", 2)))
        self.overlay.show()
        self.hud.show()
        if not self._overlay_is_safe():
            self.overlay.hide()
            self.hud.hide()
            return
        if self._visual_job is None:
            self._visual_tick()

    def _hide_bounds(self) -> None:
        if self._visual_job is not None:
            try:
                self.root.after_cancel(self._visual_job)
            except (tk.TclError, ValueError):
                pass
            self._visual_job = None
        self.overlay.hide()
        self.hud.hide()

    def _visual_tick(self) -> None:
        """Mueve marco y cartel. Corre en el hilo de Tk a ~30 fps."""
        if not self.recorder.active:
            self._visual_job = None
            self._hide_bounds()
            return
        bounds = self.recorder.current_region
        if bounds is not None and self.overlay.win is not None:
            self.overlay.set_region(bounds)
            stop_key = describe(str(self.config.get("hotkeys.stop", "Escape")))
            output = self.recorder.current_output
            # Con un procedimiento activo conviene ver qué toma se está grabando.
            clip = f"{output.stem}  ·  " if output and self.session else ""
            self.hud.update(
                self.recorder.elapsed_text(),
                f"{clip}{stop_key} para detener y guardar",
                bounds, COLOR_RECORDING,
            )
        self._visual_job = self.root.after(REFRESH_MS, self._visual_tick)

    # --- otras acciones ----------------------------------------------------

    @staticmethod
    def _reveal(path: Path) -> None:
        try:
            if path.is_file():
                subprocess.Popen(["explorer", "/select,", str(path)])
            else:
                path.mkdir(parents=True, exist_ok=True)
                os.startfile(path)  # noqa: S606 - ruta propia de la app
        except OSError:
            pass

    def act_open_last(self) -> None:
        last = self.config.get("state.last_output")
        if last and Path(last).is_file():
            try:
                os.startfile(last)  # noqa: S606
            except OSError:
                pass
        else:
            self.act_open_folder()

    def act_open_folder(self) -> None:
        self._reveal(self.config.output_dir)

    def act_assemble(self, session_slug: str | None = None) -> None:
        if not self._guard_ffmpeg():
            return
        if self._assembler is not None and self._assembler.win.winfo_exists():
            self._post(self._assembler.win.focus_force)
            return
        self._post(lambda: self._open_assembler(session_slug))

    def _open_assembler(self, session_slug: str | None = None) -> None:
        self._assembler = AssemblerWindow(self.root, self.config)
        if session_slug:
            self._assembler.load_session_by_slug(session_slug)

    def act_preferences(self) -> None:
        self._post(
            lambda: PreferencesDialog(self.root, self.config, self._on_config_saved)
        )

    @staticmethod
    def _resource(name: str) -> Path | None:
        """Busca un archivo que viaja con la app, esté empaquetada o no."""
        roots = [Path(__file__).resolve().parent.parent]
        meipass = getattr(sys, "_MEIPASS", None)
        if meipass:
            roots.insert(0, Path(meipass))
        if getattr(sys, "frozen", False):
            roots.append(Path(sys.executable).parent)
        for root in roots:
            candidate = root / name
            if candidate.is_file():
                return candidate
        return None

    def act_help(self) -> None:
        readme = self._resource("README.md")
        if readme:
            try:
                os.startfile(readme)  # noqa: S606
                return
            except OSError:
                pass
        self.act_about()

    def act_about(self) -> None:
        self._post(lambda: show_about(self.root))

    def act_check_updates(self) -> None:
        def open_it() -> None:
            if self._updates is not None and self._updates.win.winfo_exists():
                self._updates.win.focus_force()
                return
            self._updates = UpdateDialog(self.root, self._install_update)

        self._post(open_it)

    def _install_update(self, installer: Path) -> None:
        """Lanza el instalador y cierra la app: Inno Setup la vuelve a abrir al terminar."""
        if self.recorder.active:
            raise UpdateError("Hay una grabación en curso. Detenela y volvé a intentar.")
        launch_installer(installer)
        self.act_quit()

    def act_quit(self) -> None:
        self.recorder.stop()
        if self.hotkeys:
            self.hotkeys.stop()
        self.icon.stop()
        self._post(self.root.quit)

    def _set_size(self, width: int, height: int) -> None:
        self._remember_size(width, height)

    def _set_format(self, fmt: str) -> None:
        self.config.set("video.format", fmt)
        try:
            self.config.save()
        except OSError:
            pass
        self._refresh_menu()

    # --- menú --------------------------------------------------------------

    def _accel(self, key: str) -> str:
        spec = str(self.config.get(f"hotkeys.{key}", "")).strip()
        return f"\t{describe(spec)}" if spec else ""

    def _quick_sizes(self) -> list[tuple[int, int]]:
        """Tamaños sugeridos, derivados de la relación de aspecto elegida."""
        aspect = self.config.aspect() or 16 / 9
        sizes = []
        for width in QUICK_WIDTHS:
            height = int(round(width / aspect)) & ~1
            sizes.append((width, height))
        return sizes

    def _menu_items(self):
        recording = self.recorder.active
        width, height = self.config.region_size()
        fmt = str(self.config.get("video.format", "mp4")).lower()

        yield MenuItem(
            f"Detener y guardar{self._accel('stop')}",
            lambda _i: self.act_stop(), visible=recording, default=recording,
        )
        yield MenuItem(
            f"Definir área y grabar{self._accel('record_follow')}",
            lambda _i: self.act_follow(), visible=not recording, default=not recording,
        )
        yield MenuItem(
            f"Grabar con el último tamaño ({width}×{height}){self._accel('record_last_size')}",
            lambda _i: self.act_last_size(), visible=not recording,
        )
        yield MenuItem(
            f"Grabar una ventana…{self._accel('record_window')}",
            lambda _i: self.act_pick_window(), visible=not recording,
        )
        yield MenuItem(
            f"Grabar pantalla completa{self._accel('record_fullscreen')}",
            lambda _i: self.act_fullscreen(), visible=not recording,
        )
        yield Menu.SEPARATOR
        yield MenuItem(
            "Grabar un área fija (sin seguir el puntero)…",
            lambda _i: self.act_fixed_region(), visible=not recording,
        )
        yield Menu.SEPARATOR
        session = self.session
        if session:
            folder = self.config.output_dir / session["slug"]
            done = len(list(folder.glob("*.*"))) if folder.is_dir() else 0
            yield MenuItem(
                f"📁  Procedimiento: {session['name']}  ({done} tomas)",
                Menu(
                    MenuItem("Abrir su carpeta", lambda _i: self.act_open_session_folder()),
                    MenuItem("Armar el video de este procedimiento…",
                             lambda _i: self.act_assemble(session["slug"])),
                    Menu.SEPARATOR,
                    MenuItem("Terminar procedimiento", lambda _i: self.act_end_session()),
                ),
            )
        else:
            yield MenuItem(
                "📁  Empezar un procedimiento…",
                lambda _i: self.act_new_session(), visible=not recording,
            )
        yield MenuItem(
            "🎬  Armar un video con varias capturas…",
            lambda _i: self.act_assemble(), visible=not recording,
        )
        yield Menu.SEPARATOR
        yield MenuItem("Abrir última grabación", lambda _i: self.act_open_last())
        yield MenuItem("Abrir carpeta de grabaciones", lambda _i: self.act_open_folder())
        yield Menu.SEPARATOR
        yield MenuItem(
            f"Tamaño  ({width}×{height})",
            Menu(*[
                MenuItem(
                    f"{sw} × {sh}",
                    (lambda sw=sw, sh=sh: lambda _i: self._set_size(sw, sh))(),
                    checked=(lambda sw=sw, sh=sh: lambda _i: (width, height) == (sw, sh))(),
                    radio=True,
                )
                for sw, sh in self._quick_sizes()
            ]),
        )
        yield MenuItem(
            "Formato",
            Menu(*[
                MenuItem(
                    label,
                    (lambda key=key: lambda _i: self._set_format(key))(),
                    checked=(lambda key=key: lambda _i: fmt == key)(),
                    radio=True,
                )
                for key, label in QUICK_FORMATS
            ]),
        )
        yield MenuItem("Preferencias…", lambda _i: self.act_preferences())
        yield Menu.SEPARATOR
        yield MenuItem("Ayuda", lambda _i: self.act_help())
        yield MenuItem("Acerca de Trackshot", lambda _i: self.act_about())
        yield MenuItem(
            "Buscar actualizaciones…", lambda _i: self.act_check_updates(),
            visible=not recording,
        )
        yield Menu.SEPARATOR
        yield MenuItem("Salir", lambda _i: self.act_quit())

    # --- ciclo de vida -----------------------------------------------------

    def _on_state_change(self) -> None:
        recording = self.recorder.active
        self.icon.icon = ICON_RECORDING if recording else ICON_IDLE
        self._refresh_menu()
        self._set_stop_hotkeys(recording)
        self._post(self._show_bounds if recording else self._hide_bounds)

    def _set_stop_hotkeys(self, recording: bool) -> None:
        """Esc solo queda tomado mientras se graba, no el resto del tiempo."""
        if self.hotkeys is None:
            return
        if not recording:
            self.hotkeys.set_temporary([])
            return
        specs = [
            str(self.config.get("hotkeys.stop", "Escape")).strip(),
            str(self.config.get("hotkeys.stop_alt", "")).strip(),
        ]
        self.hotkeys.set_temporary(
            [(spec, self.act_stop) for spec in specs if spec]
        )

    def _on_finish(self, path: Path | None, error: str | None) -> None:
        if error:
            self._notify(f"Falló la grabación: {error}")
            self._log(f"grabación fallida: {error}")
            return
        if path is None:
            return
        size_mb = path.stat().st_size / 1_048_576 if path.exists() else 0
        self._notify(f"{path.name}  ·  {size_mb:.1f} MB\nGuardado en {path.parent}")
        if self.config.get("output.open_folder_after", False):
            self._reveal(path)

    def _on_config_saved(self) -> None:
        self._restart_hotkeys()
        self.overlay.thickness = max(1, int(self.config.get("overlay.thickness", 2)))
        self._refresh_menu()

    def _restart_hotkeys(self) -> None:
        if self.hotkeys:
            self.hotkeys.stop()
        manager = HotkeyManager()
        manager.bind("Definir área y grabar",
                     self.config.get("hotkeys.record_follow", ""), self.act_follow)
        manager.bind("Grabar con el último tamaño",
                     self.config.get("hotkeys.record_last_size", ""), self.act_last_size)
        manager.bind("Grabar una ventana",
                     self.config.get("hotkeys.record_window", ""), self.act_foreground_window)
        manager.bind("Grabar pantalla completa",
                     self.config.get("hotkeys.record_fullscreen", ""), self.act_fullscreen)
        manager.start()
        manager.ready.wait(timeout=3)
        self.hotkeys = manager
        if manager.failed:
            self._notify("Atajos no registrados:\n" + "\n".join(manager.failed[:3]))

    def _pump(self) -> None:
        """Ejecuta el trabajo encolado y refresca el tooltip. Hilo de Tk."""
        while True:
            try:
                task = self.tasks.get_nowait()
            except queue.Empty:
                break
            try:
                task()
            except Exception:  # noqa: BLE001 - un diálogo roto no debe matar la app
                self._log(traceback.format_exc())

        if self.recorder.active:
            title = f"{APP_TITLE} — grabando {self.recorder.elapsed_text()}"
        else:
            width, height = self.config.region_size()
            title = f"{APP_TITLE} — listo ({width}×{height})"
        if title != self._last_title:
            self._last_title = title
            try:
                self.icon.title = title
            except Exception:  # noqa: BLE001
                pass

        self.root.after(200, self._pump)

    def run(self) -> None:
        threading.Thread(target=self.icon.run, daemon=True, name="trackshot-tray").start()
        self._restart_hotkeys()
        self.root.after(200, self._pump)
        try:
            self.root.mainloop()
        finally:
            if self.hotkeys:
                self.hotkeys.stop()
            try:
                self.icon.stop()
            except Exception:  # noqa: BLE001
                pass


_MUTEX: list[int] = []  # el mutex debe seguir vivo mientras corra el proceso


def _single_instance() -> bool:
    """False si ya hay otra instancia corriendo en esta sesión."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    handle = kernel32.CreateMutexW(None, False, MUTEX_NAME)
    error = ctypes.get_last_error()
    if not handle:
        return True  # sin poder verificar, preferimos arrancar
    _MUTEX.append(handle)
    return error != ERROR_ALREADY_EXISTS


def main() -> int:
    if sys.platform != "win32":
        print("Trackshot solo funciona en Windows.", file=sys.stderr)
        return 1

    # Antes de crear cualquier ventana: si no, Tk y las capturas usan
    # coordenadas escaladas y el encuadre no coincide con la pantalla.
    w.enable_dpi_awareness()

    if not _single_instance():
        root = tk.Tk()
        root.withdraw()
        messagebox.showinfo(APP_TITLE, "Trackshot ya está corriendo en la bandeja.")
        root.destroy()
        return 0

    TrackshotApp().run()
    return 0
