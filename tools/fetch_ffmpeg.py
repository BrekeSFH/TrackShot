"""Descarga ffmpeg y lo deja en vendor/ffmpeg/ para empaquetarlo con la app.

Usamos el build "essentials" de Gyan: tiene libx264, libvpx y todos los filtros que
Trackshot necesita, en menos de la mitad del tamaño del build completo.

Se guarda también su LICENSE, que la GPL exige distribuir junto al binario.

    .venv\\Scripts\\python.exe tools\\fetch_ffmpeg.py
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
VENDOR = ROOT / "vendor" / "ffmpeg"
API = "https://api.github.com/repos/GyanD/codexffmpeg/releases/latest"
WANTED = ("ffmpeg.exe", "ffprobe.exe")


def _curl(url: str, destination: Path | None = None) -> str:
    """Descarga con curl, que respeta la configuración de proxy del sistema.

    urllib no la toma y en redes con proxy corporativo devuelve 407.
    """
    cmd = ["curl", "-sSL", "--fail", url]
    cmd += ["-o", str(destination)] if destination else []
    result = subprocess.run(cmd, capture_output=True, text=not destination)
    if result.returncode != 0:
        stderr = result.stderr if isinstance(result.stderr, str) else result.stderr.decode()
        raise RuntimeError(f"No se pudo descargar {url}\n{stderr}")
    return result.stdout if not destination else ""


def main() -> int:
    VENDOR.mkdir(parents=True, exist_ok=True)
    if all((VENDOR / name).exists() for name in WANTED):
        print("ffmpeg ya está en vendor/ffmpeg. Borrá la carpeta para volver a bajarlo.")
        for name in WANTED:
            print(f"  {(VENDOR / name).stat().st_size / 1024 / 1024:7.1f} MB  {name}")
        return 0

    print("Consultando la última versión…")
    release = json.loads(_curl(API))

    asset = next(
        (a for a in release["assets"] if a["name"].endswith("essentials_build.zip")), None
    )
    if asset is None:
        print("No se encontró el build essentials.", file=sys.stderr)
        return 1

    size_mb = asset["size"] / 1024 / 1024
    print(f"Bajando {asset['name']} ({size_mb:.0f} MB)…")
    with tempfile.TemporaryDirectory() as tmp:
        archive_path = Path(tmp) / asset["name"]
        _curl(asset["browser_download_url"], archive_path)

        print("Extrayendo…")
        with zipfile.ZipFile(archive_path) as archive:
            for member in archive.namelist():
                name = Path(member).name
                if name in WANTED or name in ("LICENSE", "README.txt"):
                    with archive.open(member) as src, open(VENDOR / name, "wb") as dst:
                        shutil.copyfileobj(src, dst)

    (VENDOR / "VERSION.txt").write_text(
        f"{release['tag_name']}\n{asset['name']}\n{asset['browser_download_url']}\n",
        encoding="utf-8",
    )

    missing = [n for n in WANTED if not (VENDOR / n).exists()]
    if missing:
        print(f"Faltaron: {', '.join(missing)}", file=sys.stderr)
        return 1

    print(f"\nListo en {VENDOR}")
    for item in sorted(VENDOR.iterdir()):
        print(f"  {item.stat().st_size / 1024 / 1024:7.1f} MB  {item.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
