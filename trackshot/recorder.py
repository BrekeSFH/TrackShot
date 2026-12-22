"""Hilo de grabación: encuadra, captura y alimenta a ffmpeg a ritmo constante."""

from __future__ import annotations

import threading
import time
import traceback
from datetime import datetime
from pathlib import Path
from typing import Callable

from . import win32c as w
from .capture import Grabber
from .config import LOG_PATH, Config
from .encoder import Encoder
from .naming import clip_name, next_clip_index
from .tracker import CameraTracker

Mode = str  # "follow" | "region" | "window" | "fullscreen"

EXTENSIONS = {"mp4": ".mp4", "webm": ".webm", "gif": ".gif"}

# Cada cuánto se mueve la cámara entre cuadro y cuadro del video. Más seguido
# que los fps: el marco en pantalla acompaña al mouse sin escalones y cada
# cuadro sale con la posición más fresca.
CAMERA_STEP = 1 / 60


class Recorder:
    def __init__(
        self,
        config: Config,
        on_change: Callable[[], None] | None = None,
        on_finish: Callable[[Path | None, str | None], None] | None = None,
    ) -> None:
        self.config = config
        self.on_change = on_change or (lambda: None)
        self.on_finish = on_finish or (lambda path, err: None)

        self._thread: threading.Thread | None = None
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._started_at = 0.0
        self.mode: Mode = "follow"
        self.active = False
        # Encuadre que se está capturando ahora mismo, para que el marco en
        # pantalla lo siga. Asignación atómica: se lee desde el hilo de Tk.
        self.current_region: tuple[int, int, int, int] | None = None
        # Archivo que se está escribiendo, para mostrarlo mientras se graba.
        self.current_output: Path | None = None

    # --- estado ------------------------------------------------------------

    @property
    def elapsed(self) -> float:
        return time.monotonic() - self._started_at if self.active else 0.0

    def elapsed_text(self) -> str:
        total = int(self.elapsed)
        return f"{total // 60:02d}:{total % 60:02d}"

    # --- control -----------------------------------------------------------

    def start(
        self,
        mode: Mode,
        region: tuple[int, int, int, int] | None = None,
        hwnd: int | None = None,
        anchor: tuple[int, int] | None = None,
    ) -> bool:
        """anchor: centro inicial de la cámara en modo seguir, para continuar
        exactamente donde quedó el encuadre previo en vez de saltar al cursor."""
        with self._lock:
            if self.active:
                return False
            self.active = True
            self.mode = mode
            self._stop.clear()
            self._started_at = time.monotonic()
            self._thread = threading.Thread(
                target=self._run, args=(mode, region, hwnd, anchor), daemon=True,
                name="trackshot-rec",
            )
            self._thread.start()
        self.on_change()
        return True

    def stop(self) -> None:
        self._stop.set()

    def toggle_stop(self) -> bool:
        """Detiene si está grabando. True si había algo que detener."""
        if self.active:
            self.stop()
            return True
        return False

    # --- bucle -------------------------------------------------------------

    def _target_path(self) -> Path:
        fmt = str(self.config.get("video.format", "mp4")).lower()
        suffix = EXTENSIONS.get(fmt, ".mp4")

        session = self.config.get("state.session")
        if isinstance(session, dict) and session.get("slug"):
            slug = str(session["slug"])
            folder = self.config.output_dir / slug
            index = next_clip_index(folder, slug)
            pattern = self.config.get("output.session_pattern", "{slug}-{n:02d}")
            return folder / clip_name(slug, index, suffix, pattern)

        pattern = self.config.get("output.filename_pattern", "trackshot-%Y%m%d-%H%M%S")
        return self.config.output_dir / f"{datetime.now().strftime(pattern)}{suffix}"

    def _resolve_geometry(
        self, mode: Mode, region: tuple[int, int, int, int] | None, hwnd: int | None,
        anchor: tuple[int, int] | None = None,
    ) -> tuple[int, int, int, int]:
        """Tamaño fijo del encuadre + posición inicial, según el modo."""
        vx, vy, vw, vh = w.virtual_screen()
        if mode == "follow":
            rw, rh = self.config.region_size()
            cx, cy = anchor if anchor else w.cursor_state()[:2]
            return min(rw, vw), min(rh, vh), cx, cy
        if mode == "region" and region:
            x, y, rw, rh = region
            return max(2, rw - rw % 2), max(2, rh - rh % 2), x, y
        if mode == "window" and hwnd:
            rect = w.window_rect(hwnd)
            if rect:
                x, y, rw, rh = rect
                return max(2, rw - rw % 2), max(2, rh - rh % 2), x, y
        cx, cy, *_ = w.cursor_state()
        mx, my, mw, mh = w.monitor_rect_at(cx, cy)
        return mw - mw % 2, mh - mh % 2, mx, my

    def _run(self, mode: Mode, region, hwnd, anchor=None) -> None:
        path: Path | None = None
        error: str | None = None
        grabber: Grabber | None = None
        encoder: Encoder | None = None
        try:
            view_w, view_h, anchor_x, anchor_y = self._resolve_geometry(
                mode, region, hwnd, anchor
            )
            fps = max(1, min(60, int(self.config.get("video.fps", 15))))
            path = self._target_path()
            self.current_output = path

            tracker: CameraTracker | None = None
            if mode == "follow":
                tracker = CameraTracker(
                    view_w, view_h, w.virtual_screen(),
                    dead_zone=float(self.config.get("follow.dead_zone", 0.35)),
                    smoothing=float(self.config.get("follow.smoothing", 0.18)),
                    start=(anchor_x, anchor_y),
                )
                tracker.snap_to(anchor_x, anchor_y)
                start_x, start_y = tracker.update(anchor_x, anchor_y)
            else:
                start_x, start_y = anchor_x, anchor_y
            # Publicado antes de la pausa para que el marco en pantalla aparezca
            # de entrada y no recién con el primer frame.
            self.current_region = (start_x, start_y, view_w, view_h)

            # Deja que el menú de la bandeja termine de desaparecer antes del
            # primer frame.
            time.sleep(0.3)

            grabber = Grabber(
                view_w, view_h,
                draw_cursor=bool(self.config.get("cursor.draw", True)),
                highlight_cursor=bool(self.config.get("cursor.highlight", True)),
                click_flash=bool(self.config.get("cursor.click_flash", True)),
                capture_layered=bool(self.config.get("capture.layered_windows", False)),
                highlight_radius=int(self.config.get("cursor.highlight_radius", 24)),
            )
            encoder = Encoder(
                path, view_w, view_h, fps,
                fmt=str(self.config.get("video.format", "mp4")).lower(),
                quality=int(self.config.get("video.quality", 24)),
                max_width=int(self.config.get("video.max_width", 0)),
                ffmpeg=str(self.config.get("ffmpeg_path", "")),
                log_path=LOG_PATH,
            )

            max_seconds = float(self.config.get("limits.max_seconds", 1800) or 0)
            frame_time = 1.0 / fps
            begin = time.perf_counter()
            index = 0
            moved_at = begin

            def follow() -> tuple[int, int]:
                """Avanza la cámara el tiempo real transcurrido y publica el encuadre."""
                nonlocal moved_at
                now = time.perf_counter()
                cx, cy, *_ = w.cursor_state()
                position = tracker.update(cx, cy, now - moved_at)
                moved_at = now
                self.current_region = (*position, view_w, view_h)
                return position

            while not self._stop.is_set():
                due = begin + index * frame_time
                while (delay := due - time.perf_counter()) > 0 and not self._stop.is_set():
                    if tracker is None:
                        time.sleep(delay)
                        break
                    follow()
                    time.sleep(min(delay, CAMERA_STEP))
                if max_seconds and (time.perf_counter() - begin) >= max_seconds:
                    break

                if tracker is not None:
                    x, y = follow()
                elif mode == "window" and hwnd and w.user32.IsWindow(hwnd):
                    # La ventana puede moverse: seguimos su posición, no su tamaño.
                    rect = w.window_rect(hwnd)
                    x, y = (rect[0], rect[1]) if rect else (anchor_x, anchor_y)
                else:
                    x, y = anchor_x, anchor_y
                self.current_region = (x, y, view_w, view_h)

                frame = grabber.grab(x, y)
                if not encoder.write(frame):
                    error = "ffmpeg cerró el pipe. Revisá el log."
                    break
                index += 1

                # Si la captura se atrasó, rellenamos los slots perdidos para que
                # la duración del video coincida con la real.
                behind = int((time.perf_counter() - begin) / frame_time) - index
                for _ in range(min(max(behind, 0), fps)):
                    if not encoder.write(frame):
                        break
                    index += 1
        except Exception as exc:  # noqa: BLE001 - se reporta al usuario en la bandeja
            error = str(exc)
            try:
                LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
                with open(LOG_PATH, "a", encoding="utf-8") as fh:
                    fh.write(f"\n[{datetime.now():%Y-%m-%d %H:%M:%S}] {traceback.format_exc()}")
            except OSError:
                pass
        finally:
            if grabber is not None:
                grabber.close()
            if encoder is not None:
                code = encoder.close()
                if code != 0 and error is None:
                    error = f"ffmpeg terminó con código {code}. Revisá {LOG_PATH}."
                if encoder.frames_written == 0 and error is None:
                    error = "No se capturó ningún frame."
            self.current_region = None
            self.current_output = None
            self.active = False
            self._stop.clear()

        if error is None and path is not None:
            self.config.set("state.last_output", str(path))
            if mode == "region" and region:
                self.config.set("state.last_region", list(region))
            try:
                self.config.save()
            except OSError:
                pass
        elif path is not None and path.exists() and error is not None:
            # Un archivo roto en la carpeta confunde más de lo que ayuda.
            try:
                path.unlink()
            except OSError:
                pass
            path = None

        self.on_change()
        self.on_finish(path, error)
