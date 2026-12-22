"""Buscar, descargar e instalar versiones nuevas desde las releases de GitHub.

Sin interfaz: la ventana está en update_dialog.py. Todo lo de red corre en un
hilo aparte; nada de este módulo toca Tk.

La descarga se verifica contra el SHA-256 que publica GitHub para cada asset
(o, en releases viejas, el que figura en el cuerpo de la release). Si no
coincide, el instalador no se ejecuta.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
import ssl
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from . import __version__

REPO = "BrekeSFH/TrackShot"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
ASSET_PATTERN = re.compile(r"^Trackshot-[\d.]+-setup\.exe$", re.IGNORECASE)
DOWNLOAD_DIR = Path(tempfile.gettempdir()) / "Trackshot-update"
TIMEOUT = 15
CHUNK = 256 * 1024


class UpdateError(Exception):
    """Algo salió mal; el mensaje está pensado para mostrárselo al usuario."""


PROXY_AUTH = ("La red usa un proxy que pide usuario y contraseña, y Trackshot no puede "
              "pasarlo solo. Bajá el instalador desde GitHub con el navegador.")


@dataclass
class Release:
    version: tuple[int, ...]
    tag: str
    page_url: str
    asset_name: str
    asset_url: str
    size: int
    sha256: str | None
    notes: str

    @property
    def label(self) -> str:
        return "v" + ".".join(str(part) for part in self.version)


def parse_version(text: str) -> tuple[int, ...] | None:
    """'v1.2.0' → (1, 2, 0). None si no parece una versión."""
    match = re.match(r"^\s*v?(\d+(?:\.\d+)*)", text or "")
    if not match:
        return None
    return tuple(int(part) for part in match.group(1).split("."))


def current_version() -> tuple[int, ...]:
    return parse_version(__version__) or (0,)


def is_newer(candidate: tuple[int, ...], current: tuple[int, ...]) -> bool:
    # Se rellena con ceros para que 1.2 y 1.2.0 sean la misma versión.
    width = max(len(candidate), len(current))
    pad = lambda v: v + (0,) * (width - len(v))  # noqa: E731
    return pad(candidate) > pad(current)


def can_self_update() -> bool:
    """Solo la app instalada puede reemplazarse sola; desde el código es git pull."""
    return bool(getattr(sys, "frozen", False))


def _request(url: str, accept: str) -> urllib.request.Request:
    return urllib.request.Request(url, headers={
        "Accept": accept,
        "User-Agent": f"Trackshot/{__version__}",
        "X-GitHub-Api-Version": "2022-11-28",
    })


def _context() -> ssl.SSLContext:
    # Usa los certificados de Windows: en redes corporativas con proxy que
    # inspecciona TLS, el certificado de la empresa está ahí y no en certifi.
    return ssl.create_default_context()


def _is_proxy_auth(exc: BaseException) -> bool:
    """El proxy pidió usuario y contraseña. Con HTTPS llega como «Tunnel
    connection failed: 407» dentro de un URLError, no como HTTPError."""
    if isinstance(exc, urllib.error.HTTPError):
        return exc.code == 407
    return "407" in str(getattr(exc, "reason", exc))


def _open(request: urllib.request.Request):
    """Abre la URL por el proxy de Windows y, si ese proxy no deja pasar, directo.

    En redes corporativas es común que el proxy pida credenciales que urllib no
    sabe dar (NTLM/Kerberos) mientras la salida directa a GitHub está permitida:
    pasa con la descarga del instalador, que redirige a otro dominio."""
    https = urllib.request.HTTPSHandler(context=_context())
    openers = [urllib.request.build_opener(https)]
    if urllib.request.getproxies().get(request.type):
        openers.append(urllib.request.build_opener(urllib.request.ProxyHandler({}), https))

    first_error: BaseException | None = None
    for index, opener in enumerate(openers):
        last = index == len(openers) - 1
        # Un pedido nuevo por intento: al pasar por un proxy, urllib le cambia el
        # destino al objeto, y reusarlo mandaría el intento directo al proxy otra vez.
        attempt = urllib.request.Request(request.full_url, headers=dict(request.headers))
        try:
            return opener.open(attempt, timeout=TIMEOUT)
        except urllib.error.HTTPError as exc:
            # Un error de GitHub (404, 403…) no se arregla cambiando de camino.
            if exc.code != 407 or (last and first_error is None):
                raise
            first_error = first_error or exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if not last:
                first_error = exc
                continue
            # Si tampoco hay salida directa, lo que explica el problema es que el
            # proxy pidió credenciales, no que la conexión directa esté cerrada.
            if first_error is not None and _is_proxy_auth(first_error):
                raise first_error from exc
            raise
        if last and first_error is not None:
            raise first_error
    raise AssertionError("inalcanzable")


def _release_notes(body: str) -> str:
    """Lo que vale la pena mostrar del cuerpo de la release: la sección de
    novedades si la hay, y si no, todo menos las instrucciones de instalación."""
    sections = re.split(r"(?m)^## ", body or "")
    news = [s for s in sections[1:] if s.lower().startswith("novedades")]
    if news:
        # El título sobra: la ventana ya lo muestra en el rótulo del recuadro.
        text = "\n\n".join(s.split("\n", 1)[-1].strip() for s in news)
    else:
        rest = [s for s in sections[1:]
                if not s.lower().startswith(("instalación", "instalacion"))]
        text = "\n\n".join("## " + s.strip() for s in rest).strip()
    # Fuera los separadores y el pie de licencia, que no son novedades.
    text = re.split(r"(?m)^---\s*$", text)[0].strip()
    return text[:4000]


def fetch_latest(url: str = LATEST_URL) -> Release:
    """Consulta la última release publicada. Lanza UpdateError si no se puede."""
    try:
        with _open(_request(url, "application/vnd.github+json")) as response:
            data = json.load(response)
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise UpdateError("Todavía no hay versiones publicadas.") from exc
        if exc.code == 407:
            raise UpdateError(PROXY_AUTH) from exc
        if exc.code == 403:
            raise UpdateError("GitHub limitó las consultas por un rato. "
                              "Probá de nuevo en unos minutos.") from exc
        raise UpdateError(f"GitHub respondió con un error ({exc.code}).") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if _is_proxy_auth(exc):
            raise UpdateError(PROXY_AUTH) from exc
        raise UpdateError("No se pudo conectar con GitHub. "
                          "Revisá la conexión a internet.") from exc
    except ValueError as exc:
        raise UpdateError("La respuesta de GitHub no se pudo leer.") from exc

    tag = str(data.get("tag_name") or "")
    version = parse_version(tag)
    if version is None:
        raise UpdateError(f"La última release tiene una versión rara: «{tag}».")

    asset = next((a for a in data.get("assets") or []
                  if ASSET_PATTERN.match(str(a.get("name", "")))), None)
    if asset is None:
        raise UpdateError(f"La versión {tag} no trae instalador para descargar.")

    body = str(data.get("body") or "")
    digest = str(asset.get("digest") or "")
    if digest.lower().startswith("sha256:"):
        sha256 = digest.split(":", 1)[1].lower()
    else:
        found = re.search(r"SHA256:\s*([0-9a-fA-F]{64})", body)
        sha256 = found.group(1).lower() if found else None

    return Release(
        version=version,
        tag=tag,
        page_url=str(data.get("html_url") or RELEASES_PAGE),
        asset_name=str(asset["name"]),
        asset_url=str(asset["browser_download_url"]),
        size=int(asset.get("size") or 0),
        sha256=sha256,
        notes=_release_notes(body),
    )


def download(
    release: Release,
    on_progress: Callable[[int, int], None] | None = None,
    should_cancel: Callable[[], bool] | None = None,
    folder: Path = DOWNLOAD_DIR,
) -> Path:
    """Baja el instalador, verifica su SHA-256 y devuelve dónde quedó."""
    # Lo que haya quedado de actualizaciones anteriores ya no sirve.
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / release.asset_name
    partial = target.with_suffix(".part")

    digest = hashlib.sha256()
    done = 0
    try:
        with _open(_request(release.asset_url, "application/octet-stream")) as response, \
                open(partial, "wb") as out:
            total = int(response.headers.get("Content-Length") or release.size or 0)
            while True:
                if should_cancel and should_cancel():
                    raise UpdateError("Descarga cancelada.")
                chunk = response.read(CHUNK)
                if not chunk:
                    break
                out.write(chunk)
                digest.update(chunk)
                done += len(chunk)
                if on_progress:
                    on_progress(done, total)
    except UpdateError:
        partial.unlink(missing_ok=True)
        raise
    except urllib.error.HTTPError as exc:
        partial.unlink(missing_ok=True)
        if exc.code == 407:
            raise UpdateError(PROXY_AUTH) from exc
        raise UpdateError(f"GitHub respondió con un error ({exc.code}) al descargar.") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        partial.unlink(missing_ok=True)
        if _is_proxy_auth(exc):
            raise UpdateError(PROXY_AUTH) from exc
        raise UpdateError("Se cortó la descarga. Probá de nuevo.") from exc

    if release.size and done != release.size:
        partial.unlink(missing_ok=True)
        raise UpdateError("La descarga quedó incompleta. Probá de nuevo.")
    if release.sha256 and digest.hexdigest().lower() != release.sha256:
        partial.unlink(missing_ok=True)
        raise UpdateError("El instalador descargado no coincide con el publicado, "
                          "así que no se va a ejecutar. Probá de nuevo más tarde.")

    partial.replace(target)
    return target


def launch_installer(installer: Path) -> None:
    """Arranca el instalador en modo silencioso, desacoplado de este proceso.

    Inno Setup cierra Trackshot antes de copiar los archivos y, en modo
    silencioso, lo vuelve a abrir al terminar. Muestra solo su barra de progreso."""
    log = installer.with_name("instalacion.log")
    flags = 0x00000008 | 0x00000200  # DETACHED_PROCESS | CREATE_NEW_PROCESS_GROUP
    try:
        subprocess.Popen(
            [str(installer), "/SILENT", "/SP-", "/SUPPRESSMSGBOXES", "/NORESTART",
             f"/LOG={log}"],
            creationflags=flags, close_fds=True,
        )
    except OSError as exc:
        raise UpdateError(f"No se pudo abrir el instalador: {exc}") from exc
