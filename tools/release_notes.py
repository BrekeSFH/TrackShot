"""Arma el texto de una release de GitHub: novedades del CHANGELOG e instalación.

La sección «## Novedades» es la que muestra la ventana de actualizaciones de la
app, así que sale tal cual del CHANGELOG.md para esa versión.

    python tools/release_notes.py 1.2.0 <sha256> release-notes.md

Escribe el archivo directamente en UTF-8: redirigir con > en PowerShell puede
pasar el texto por la página de códigos de la consola y romper los acentos.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

INSTALL = """## Instalación

Bajá `Trackshot-{version}-setup.exe` y ejecutalo.
Se instala por usuario, sin pedir permisos de administrador, y trae ffmpeg
adentro: no hace falta instalar nada más.

Si ya tenés Trackshot, también podés actualizar desde la bandeja:
**Buscar actualizaciones…**

Windows SmartScreen puede avisar que no reconoce el programa, porque el
instalador no está firmado con un certificado comercial. Es
**Más información → Ejecutar de todas formas**.

`SHA256: {sha256}`

---
Trackshot es software libre bajo GPL v3 e incluye FFmpeg (también GPL).
Ver `LICENSE` y `THIRD-PARTY.md`.
"""


def changelog_section(version: str, text: str) -> str:
    """El cuerpo de «## <versión>» en el CHANGELOG, sin el título."""
    match = re.search(
        rf"(?ms)^## {re.escape(version)}\s*$(.*?)(?=^## |\Z)", text
    )
    return match.group(1).strip() if match else ""


def build(version: str, sha256: str) -> str:
    changes = changelog_section(version, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    parts = []
    if changes:
        parts.append(f"## Novedades\n\n{changes}\n")
    parts.append(INSTALL.format(version=version, sha256=sha256))
    return "\n".join(parts)


def main() -> int:
    if len(sys.argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2
    version, sha256, out = sys.argv[1].lstrip("v"), sys.argv[2], Path(sys.argv[3])
    out.write_text(build(version, sha256), encoding="utf-8")
    print(f"{out}  ({out.stat().st_size} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
