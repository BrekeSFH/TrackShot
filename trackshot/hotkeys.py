"""Atajos globales vía RegisterHotKey, en su propio hilo con bucle de mensajes."""

from __future__ import annotations

import ctypes
import threading
from ctypes import wintypes
from typing import Callable

from . import win32c as w

w.user32.GetMessageW.argtypes = [ctypes.POINTER(wintypes.MSG), wintypes.HWND, wintypes.UINT, wintypes.UINT]
w.user32.GetMessageW.restype = ctypes.c_int

VK_NAMES: dict[str, int] = {
    "printscreen": 0x2C, "prtsc": 0x2C, "imprpant": 0x2C, "snapshot": 0x2C,
    "pause": 0x13, "scrolllock": 0x91,
    "insert": 0x2D, "delete": 0x2E, "home": 0x24, "end": 0x23,
    "pageup": 0x21, "pagedown": 0x22,
    "up": 0x26, "down": 0x28, "left": 0x25, "right": 0x27,
    "space": 0x20, "tab": 0x09, "enter": 0x0D, "escape": 0x1B, "esc": 0x1B,
    "backspace": 0x08,
    "plus": 0xBB, "minus": 0xBD, "numplus": 0x6B, "numminus": 0x6D,
}

# Los atajos de la fase de encuadre se registran y sueltan en caliente, así que
# usan un rango de ids propio para no pisar a los permanentes.
TEMP_ID_BASE = 1000
WM_SYNC_TEMP = 0x8001  # WM_APP + 1
for _n in range(1, 25):
    VK_NAMES[f"f{_n}"] = 0x6F + _n
for _c in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789":
    VK_NAMES[_c.lower()] = ord(_c)

MOD_NAMES = {
    "ctrl": w.MOD_CONTROL, "control": w.MOD_CONTROL,
    "alt": w.MOD_ALT,
    "shift": w.MOD_SHIFT, "mayus": w.MOD_SHIFT, "mayús": w.MOD_SHIFT,
    "win": w.MOD_WIN, "super": w.MOD_WIN,
}


class HotkeyError(ValueError):
    pass


def parse(spec: str) -> tuple[int, int]:
    """'Ctrl+Shift+PrintScreen' -> (modificadores, virtual-key)."""
    parts = [p.strip().lower() for p in str(spec).split("+") if p.strip()]
    if not parts:
        raise HotkeyError("atajo vacío")
    mods = 0
    for part in parts[:-1]:
        if part not in MOD_NAMES:
            raise HotkeyError(f"modificador desconocido: {part}")
        mods |= MOD_NAMES[part]
    key = parts[-1].replace(" ", "")
    if key not in VK_NAMES:
        raise HotkeyError(f"tecla desconocida: {parts[-1]}")
    return mods | w.MOD_NOREPEAT, VK_NAMES[key]


def describe(spec: str) -> str:
    """Etiqueta para el menú, en el mismo formato que muestra Windows."""
    pretty = {"ctrl": "Ctrl", "control": "Ctrl", "alt": "Alt", "shift": "Mayús",
              "mayus": "Mayús", "mayús": "Mayús", "win": "Win", "super": "Win",
              "printscreen": "Impr Pant", "prtsc": "Impr Pant", "imprpant": "Impr Pant"}
    out = []
    for part in str(spec).split("+"):
        token = part.strip()
        out.append(pretty.get(token.lower(), token.upper() if len(token) == 1 else token))
    return " + ".join(out)


class HotkeyManager(threading.Thread):
    """Registra los atajos y dispara cada callback en un hilo aparte."""

    def __init__(self) -> None:
        super().__init__(daemon=True, name="trackshot-hotkeys")
        self._bindings: dict[int, tuple[int, int, Callable[[], None]]] = {}
        self._labels: dict[int, str] = {}
        self._next_id = 1
        self._thread_id = 0
        self.ready = threading.Event()
        self.failed: list[str] = []
        self._temp_lock = threading.Lock()
        self._pending_temp: list[tuple[str, Callable[[], None]]] = []
        self._temp_active: dict[int, Callable[[], None]] = {}

    def bind(self, label: str, spec: str, callback: Callable[[], None]) -> None:
        """Registra un atajo. Llamar antes de start()."""
        if not spec:
            return
        try:
            mods, vk = parse(spec)
        except HotkeyError as exc:
            self.failed.append(f"{label} ({spec}): {exc}")
            return
        hotkey_id = self._next_id
        self._next_id += 1
        self._bindings[hotkey_id] = (mods, vk, callback)
        self._labels[hotkey_id] = f"{label} ({describe(spec)})"

    def set_temporary(self, bindings: list[tuple[str, Callable[[], None]]]) -> None:
        """Reemplaza los atajos temporales. Lista vacía = soltarlos todos.

        Se puede llamar desde cualquier hilo: el registro real ocurre en el hilo
        del bucle de mensajes, que es el único dueño de esos atajos.
        """
        with self._temp_lock:
            self._pending_temp = list(bindings)
        if self._thread_id:
            w.user32.PostThreadMessageW(self._thread_id, WM_SYNC_TEMP, 0, 0)

    def _sync_temporary(self) -> None:
        """Aplica los atajos temporales pendientes. Solo en el hilo del bucle."""
        with self._temp_lock:
            pending = list(self._pending_temp)
        for hotkey_id in self._temp_active:
            w.user32.UnregisterHotKey(None, hotkey_id)
        self._temp_active.clear()
        for offset, (spec, callback) in enumerate(pending):
            try:
                mods, vk = parse(spec)
            except HotkeyError:
                continue
            hotkey_id = TEMP_ID_BASE + offset
            if w.user32.RegisterHotKey(None, hotkey_id, mods, vk):
                self._temp_active[hotkey_id] = callback

    def run(self) -> None:
        self._thread_id = ctypes.windll.kernel32.GetCurrentThreadId()
        registered: list[int] = []
        for hotkey_id, (mods, vk, _cb) in self._bindings.items():
            if w.user32.RegisterHotKey(None, hotkey_id, mods, vk):
                registered.append(hotkey_id)
            else:
                self.failed.append(f"{self._labels[hotkey_id]}: ya lo usa otra aplicación")
        self.ready.set()

        msg = wintypes.MSG()
        try:
            while w.user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                if msg.message == WM_SYNC_TEMP:
                    self._sync_temporary()
                elif msg.message == w.WM_HOTKEY:
                    hotkey_id = int(msg.wParam)
                    callback = self._temp_active.get(hotkey_id)
                    if callback is None:
                        binding = self._bindings.get(hotkey_id)
                        callback = binding[2] if binding else None
                    if callback:
                        threading.Thread(target=callback, daemon=True).start()
        finally:
            for hotkey_id in (*registered, *self._temp_active):
                w.user32.UnregisterHotKey(None, hotkey_id)

    def stop(self) -> None:
        if self._thread_id:
            w.user32.PostThreadMessageW(self._thread_id, w.WM_QUIT, 0, 0)
