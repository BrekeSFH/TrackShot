"""Configuración persistente en %APPDATA%\\Trackshot\\config.json."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path
from typing import Any

APP_NAME = "Trackshot"

CONFIG_DIR = Path(os.environ.get("APPDATA", Path.home())) / APP_NAME
CONFIG_PATH = CONFIG_DIR / "config.json"
LOG_PATH = CONFIG_DIR / "trackshot.log"

DEFAULT_OUTPUT_DIR = Path.home() / "Videos" / APP_NAME

DEFAULTS: dict[str, Any] = {
    "region": {
        # Encuadre que sigue al puntero. Par obligatorio: H.264 necesita
        # dimensiones divisibles por 2.
        "width": 960,
        "height": 540,
        # Relación de aspecto a la que se fuerza la selección. 16:9 es el
        # estándar de video horizontal. "libre" la desactiva.
        "aspect": "16:9",
    },
    "follow": {
        # Fracción del encuadre donde el cursor se mueve sin arrastrar la cámara.
        "dead_zone": 0.35,
        # 0 = cámara inmóvil, 1 = pegada al cursor sin suavizar.
        "smoothing": 0.18,
    },
    "video": {
        "fps": 15,
        # mp4 (H.264) reproduce en cualquier navegador y en cualquier reproductor.
        "format": "mp4",  # mp4 | webm | gif
        "quality": 24,  # CRF: menor = mejor calidad y archivo más grande
        # Reescala si el ancho supera este valor (0 = sin reescalar).
        "max_width": 0,
    },
    "cursor": {
        "draw": True,
        "highlight": True,
        "highlight_radius": 17,
        "click_flash": True,
    },
    "overlay": {
        # Marco en pantalla con los límites de lo que se está grabando.
        # Se excluye de la captura, así que no sale en el video.
        "show_bounds": True,
        "color": "#4ade80",
        "thickness": 2,
    },
    "capture": {
        # CAPTUREBLT incluye ventanas por capas (tooltips, menús translúcidos)
        # pero en algunas máquinas hace parpadear la pantalla.
        "layered_windows": False,
    },
    "output": {
        "directory": str(DEFAULT_OUTPUT_DIR),
        # Nombre de una toma suelta, sin procedimiento activo.
        "filename_pattern": "trackshot-%Y%m%d-%H%M%S",
        # Nombre de una toma dentro de un procedimiento: {slug} y {n}.
        "session_pattern": "{slug}-{n:02d}",
        "open_folder_after": False,
    },
    "limits": {
        # Corte de seguridad para que una grabación olvidada no llene el disco.
        "max_seconds": 1800,
    },
    "hotkeys": {
        "record_follow": "PrintScreen",
        "record_last_size": "Shift+PrintScreen",
        "record_window": "Alt+PrintScreen",
        "record_fullscreen": "Ctrl+PrintScreen",
        # Se registra solo mientras se graba, para no robarle Esc al resto del
        # sistema el resto del tiempo.
        "stop": "Escape",
        "stop_alt": "Ctrl+Shift+PrintScreen",
    },
    "behavior": {
        "notify": True,
    },
    "state": {
        # Última región fija usada, para "Grabar última región".
        "last_region": None,
        "last_output": None,
        # Procedimiento en curso: {"name": ..., "slug": ...} o None.
        # Mientras haya uno activo, cada toma va a su carpeta y se numera sola.
        "session": None,
    },
    "ffmpeg_path": "",
}


def _deep_merge(base: dict, override: dict) -> dict:
    out = copy.deepcopy(base)
    for key, value in override.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            out[key] = _deep_merge(out[key], value)
        else:
            out[key] = value
    return out


class Config:
    """Diccionario de configuración con acceso por ruta ('video.fps')."""

    def __init__(self, data: dict | None = None) -> None:
        self.data = _deep_merge(DEFAULTS, data or {})

    @classmethod
    def load(cls) -> "Config":
        try:
            raw = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if not isinstance(raw, dict):
                raw = {}
        except (OSError, json.JSONDecodeError):
            raw = {}
        return cls(raw)

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        tmp = CONFIG_PATH.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(self.data, indent=2, ensure_ascii=False), encoding="utf-8")
        tmp.replace(CONFIG_PATH)

    def get(self, path: str, default: Any = None) -> Any:
        node: Any = self.data
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node

    def set(self, path: str, value: Any) -> None:
        parts = path.split(".")
        node = self.data
        for part in parts[:-1]:
            node = node.setdefault(part, {})
        node[parts[-1]] = value

    def reset(self) -> None:
        self.data = copy.deepcopy(DEFAULTS)

    @property
    def output_dir(self) -> Path:
        return Path(self.get("output.directory", str(DEFAULT_OUTPUT_DIR))).expanduser()

    def region_size(self) -> tuple[int, int]:
        """Tamaño del encuadre, forzado a par y a un mínimo utilizable."""
        width = max(160, int(self.get("region.width", 960)))
        height = max(120, int(self.get("region.height", 540)))
        return width - (width % 2), height - (height % 2)

    def aspect(self) -> float | None:
        from .selector import parse_aspect

        return parse_aspect(self.get("region.aspect", "16:9"))
