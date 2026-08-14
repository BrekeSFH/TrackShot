"""Genera los manifiestos de winget para una release ya publicada.

    .venv\\Scripts\\python.exe tools\\make_winget_manifest.py 1.0.0

Baja el instalador de la release, calcula su SHA256 y escribe los tres archivos
YAML en packaging/winget/<version>/. Después hay que abrir un PR con esa carpeta
en https://github.com/microsoft/winget-pkgs bajo
manifests/b/BrekeSFH/Trackshot/<version>/
"""

from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_BASE = ROOT / "packaging" / "winget"

REPO = "BrekeSFH/TrackShot"
PACKAGE_ID = "BrekeSFH.Trackshot"
MANIFEST_VERSION = "1.6.0"


def download(url: str, destination: Path) -> None:
    """curl y no urllib: en redes con proxy autenticado urllib devuelve 407."""
    result = subprocess.run(
        ["curl", "-sSL", "--fail", url, "-o", str(destination)],
        capture_output=True, text=True,
    )
    if result.returncode != 0:
        raise SystemExit(f"No se pudo bajar {url}\n{result.stderr}")


def main() -> int:
    if len(sys.argv) < 2:
        print(__doc__)
        return 1
    version = sys.argv[1].lstrip("v")
    asset = f"Trackshot-{version}-setup.exe"
    url = f"https://github.com/{REPO}/releases/download/v{version}/{asset}"

    with tempfile.TemporaryDirectory() as tmp:
        local = Path(tmp) / asset
        print(f"Bajando {url}…")
        download(url, local)
        digest = hashlib.sha256(local.read_bytes()).hexdigest().upper()
        size_mb = local.stat().st_size / 1024 / 1024
    print(f"  {size_mb:.0f} MB   SHA256 {digest}")

    out = OUT_BASE / version
    out.mkdir(parents=True, exist_ok=True)

    (out / f"{PACKAGE_ID}.installer.yaml").write_text(f"""# Generado por tools/make_winget_manifest.py
PackageIdentifier: {PACKAGE_ID}
PackageVersion: {version}
InstallerType: inno
Scope: user
InstallModes:
  - interactive
  - silent
  - silentWithProgress
UpgradeBehavior: install
ReleaseDate: {_today()}
Installers:
  - Architecture: x64
    InstallerUrl: {url}
    InstallerSha256: {digest}
ManifestType: installer
ManifestVersion: {MANIFEST_VERSION}
""", encoding="utf-8")

    (out / f"{PACKAGE_ID}.locale.es-AR.yaml").write_text(f"""PackageIdentifier: {PACKAGE_ID}
PackageVersion: {version}
PackageLocale: es-AR
Publisher: BrekeSFH
PublisherUrl: https://github.com/BrekeSFH
PackageName: Trackshot
PackageUrl: https://github.com/{REPO}
License: GPL-3.0
LicenseUrl: https://github.com/{REPO}/blob/main/LICENSE
ShortDescription: Grabador de pantalla que sigue al puntero, para documentar procedimientos.
Description: |-
  Trackshot vive en la bandeja de Windows y graba una zona de tamaño configurable que
  sigue al puntero del mouse. Se define el área arrastrando y al soltar empieza a grabar.
  Incluye una ventana para pegar varias capturas en un solo video, con cortes o fundidos.
  Guarda en MP4, WebM o GIF. Funciona sin conexión y no envía nada a ningún servidor.
Tags:
  - captura-de-pantalla
  - grabador
  - video
  - screencast
  - tutoriales
ManifestType: defaultLocale
ManifestVersion: {MANIFEST_VERSION}
""", encoding="utf-8")

    (out / f"{PACKAGE_ID}.yaml").write_text(f"""PackageIdentifier: {PACKAGE_ID}
PackageVersion: {version}
DefaultLocale: es-AR
ManifestType: version
ManifestVersion: {MANIFEST_VERSION}
""", encoding="utf-8")

    print(f"\nManifiestos en {out}")
    for item in sorted(out.iterdir()):
        print(f"  {item.name}")
    print(
        "\nValidalos y subilos con:\n"
        f"  winget validate --manifest {out}\n"
        f"  winget install --manifest {out}      (prueba local)\n"
        "  gh repo fork microsoft/winget-pkgs --clone\n"
        f"  # copiar a manifests/b/BrekeSFH/Trackshot/{version}/ y abrir el PR"
    )
    return 0


def _today() -> str:
    from datetime import date

    return date.today().isoformat()


if __name__ == "__main__":
    sys.exit(main())
