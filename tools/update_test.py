"""Prueba la búsqueda e instalación de actualizaciones, sin instalar nada.

La descarga se prueba contra un servidor HTTP local; la consulta, contra GitHub
de verdad (si no hay red, ese paso se informa y se saltea).

    .venv\\Scripts\\python.exe tools\\update_test.py
"""

from __future__ import annotations

import hashlib
import http.server
import os
import sys
import tempfile
import threading
import time
import tkinter as tk
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trackshot import update_dialog, updater  # noqa: E402
from trackshot import win32c as w  # noqa: E402
from tools.release_notes import build  # noqa: E402


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'ok' if ok else 'FALLA'}] {label}{'  ' + detail if detail else ''}")
    return ok


def fake_release(version=(9, 9, 9), url="", sha256=None, size=0, notes="") -> updater.Release:
    return updater.Release(
        version=version, tag="v" + ".".join(map(str, version)),
        page_url="https://example.invalid", asset_name="Trackshot-9.9.9-setup.exe",
        asset_url=url, size=size, sha256=sha256, notes=notes,
    )


def serve(folder: Path) -> tuple[http.server.HTTPServer, int]:
    handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(  # noqa: E731
        *a, directory=str(folder), **kw)
    http.server.SimpleHTTPRequestHandler.log_message = lambda *_a: None
    server = http.server.HTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, server.server_address[1]


def pump(root: tk.Tk, until, seconds: float = 5.0) -> None:
    end = time.time() + seconds
    while time.time() < end and not until():
        root.update()
        time.sleep(0.03)


def texts(widget: tk.Misc) -> list[str]:
    found = []
    for child in widget.winfo_children():
        try:
            found.append(str(child.cget("text")))
        except tk.TclError:
            pass
        found += texts(child)
    return found


def main() -> int:
    passed = True
    # El servidor de prueba es local: que no pase por un proxy del sistema, si hay.
    os.environ["NO_PROXY"] = os.environ["no_proxy"] = "127.0.0.1,localhost"

    print("\n1. Versiones")
    passed &= check("lee la v del tag", updater.parse_version("v1.2.0") == (1, 2, 0))
    passed &= check("tolera sufijos", updater.parse_version("1.10.0-beta") == (1, 10, 0))
    passed &= check("1.10 es más nueva que 1.9", updater.is_newer((1, 10), (1, 9, 5)))
    passed &= check("1.2 y 1.2.0 son la misma", not updater.is_newer((1, 2), (1, 2, 0)))
    passed &= check("no ofrece bajar de versión", not updater.is_newer((1, 0, 0), (1, 1, 0)))

    print("\n2. Novedades")
    body = build("1.1.0", "ab" * 32)
    notes = updater._release_notes(body)  # noqa: SLF001
    passed &= check("toma la sección del CHANGELOG", "Procedimientos" in notes, notes[:40])
    passed &= check("deja afuera la instalación", "SmartScreen" not in notes)
    plain = update_dialog._plain(notes)  # noqa: SLF001
    passed &= check("pasa el markdown a texto",
                    "//PROCEDIMIENTOS" in plain and "**" not in plain and "`" not in plain)
    passed &= check("une las líneas cortadas a mano", "se numeran solas (alta" in plain)

    print("\n3. Consulta a GitHub")
    try:
        latest = updater.fetch_latest()
        passed &= check("lee la última release", bool(latest.version), latest.label)
        passed &= check("encuentra el instalador", latest.asset_name.endswith("-setup.exe"),
                        latest.asset_name)
        passed &= check("trae el SHA-256 para verificar", bool(latest.sha256))
    except updater.UpdateError as exc:
        print(f"  [--] sin acceso a GitHub, se saltea: {exc}")

    print("\n4. Descarga")
    tmp = Path(tempfile.mkdtemp())
    payload = bytes(range(256)) * 4096  # 1 MB
    (tmp / "setup.exe").write_bytes(payload)
    server, port = serve(tmp)
    url = f"http://127.0.0.1:{port}/setup.exe"
    good = hashlib.sha256(payload).hexdigest()
    dest = tmp / "bajadas"

    steps: list[int] = []
    path = updater.download(fake_release(url=url, sha256=good, size=len(payload)),
                            on_progress=lambda d, _t: steps.append(d), folder=dest)
    passed &= check("baja y verifica", path.read_bytes() == payload, path.name)
    passed &= check("informa el avance", steps and steps[-1] == len(payload),
                    f"{len(steps)} avisos")

    try:
        updater.download(fake_release(url=url, sha256="0" * 64, size=len(payload)),
                         folder=dest)
        passed &= check("rechaza un hash distinto", False)
    except updater.UpdateError as exc:
        passed &= check("rechaza un hash distinto", "no coincide" in str(exc))
    passed &= check("y no deja el archivo", not any(dest.glob("*")),
                    str([p.name for p in dest.glob("*")]))

    try:
        updater.download(fake_release(url=url, sha256=good, size=len(payload)),
                         should_cancel=lambda: True, folder=dest)
        passed &= check("se puede cancelar", False)
    except updater.UpdateError as exc:
        passed &= check("se puede cancelar", "cancelada" in str(exc))

    # Como en una red corporativa: el proxy de Windows pide credenciales (407).
    class Proxy407(http.server.BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802
            self.send_response(407, "Proxy Authentication Required")
            self.send_header("Proxy-Authenticate", "NTLM")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def log_message(self, *_args) -> None:
            pass

    proxy = http.server.HTTPServer(("127.0.0.1", 0), Proxy407)
    threading.Thread(target=proxy.serve_forever, daemon=True).start()
    saved = {key: os.environ.pop(key, None) for key in ("NO_PROXY", "no_proxy")}
    os.environ["HTTP_PROXY"] = f"http://127.0.0.1:{proxy.server_address[1]}"
    try:
        path = updater.download(fake_release(url=url, sha256=good, size=len(payload)),
                                folder=dest)
        passed &= check("si el proxy pide credenciales, baja directo",
                        path.read_bytes() == payload)
    except updater.UpdateError as exc:
        passed &= check("si el proxy pide credenciales, baja directo", False, str(exc))

    closed = "http://127.0.0.1:1/setup.exe"  # nadie escucha ahí: no hay salida directa
    try:
        updater.download(fake_release(url=closed, sha256=good, size=len(payload)),
                         folder=dest)
        passed &= check("sin salida directa avisa del proxy", False)
    except updater.UpdateError as exc:
        passed &= check("sin salida directa avisa del proxy", "proxy" in str(exc), str(exc)[:50])
    finally:
        del os.environ["HTTP_PROXY"]
        os.environ.update({k: v for k, v in saved.items() if v is not None})
        proxy.shutdown()
    server.shutdown()

    print("\n5. Ventana")
    w.enable_dpi_awareness()
    root = tk.Tk()
    root.withdraw()
    installed: list[Path] = []
    updater.can_self_update = lambda: True

    updater.fetch_latest = lambda: fake_release(version=(0, 0, 1))
    dialog = update_dialog.UpdateDialog(root, installed.append)
    dialog.win.withdraw()
    pump(root, lambda: any("AL DÍA" in s for s in texts(dialog.body)))
    passed &= check("sin versión nueva dice que está al día",
                    any("AL DÍA" in s for s in texts(dialog.body)))
    dialog.close()

    def boom():
        raise updater.UpdateError("No se pudo conectar con GitHub.")

    updater.fetch_latest = boom
    dialog = update_dialog.UpdateDialog(root, installed.append)
    dialog.win.withdraw()
    pump(root, lambda: "REINTENTAR" in texts(dialog.footer))
    passed &= check("sin red ofrece reintentar", "REINTENTAR" in texts(dialog.footer))
    dialog.close()

    (tmp / "setup.exe").write_bytes(payload)
    server, port = serve(tmp)
    url = f"http://127.0.0.1:{port}/setup.exe"
    updater.fetch_latest = lambda: fake_release(url=url, sha256=good, size=len(payload),
                                                notes="## Novedades\n\n- Algo nuevo")
    dialog = update_dialog.UpdateDialog(root, installed.append)
    dialog.win.withdraw()
    pump(root, lambda: "DESCARGAR E INSTALAR" in texts(dialog.footer))
    passed &= check("con versión nueva ofrece descargar e instalar",
                    "DESCARGAR E INSTALAR" in texts(dialog.footer))
    dialog._download()  # noqa: SLF001 - lo mismo que tocar el botón
    pump(root, lambda: bool(installed), seconds=10)
    passed &= check("descarga y pasa el instalador para instalar",
                    bool(installed) and installed[0].read_bytes() == payload,
                    installed[0].name if installed else "nada")
    dialog.close()
    server.shutdown()
    root.destroy()

    print("\n" + ("TODO OK" if passed else "HUBO FALLAS"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
