"""Fija la versión en todos los lugares donde aparece.

    .venv\\Scripts\\python.exe tools\\stamp_version.py 1.2.3

Sin argumento, muestra la versión actual. Lo usa el workflow de CI a partir del tag.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
INIT = ROOT / "trackshot" / "__init__.py"
VERSION_INFO = ROOT / "packaging" / "version_info.txt"
INSTALLER = ROOT / "packaging" / "installer.iss"


def current() -> str:
    match = re.search(r'__version__\s*=\s*"([^"]+)"', INIT.read_text(encoding="utf-8"))
    return match.group(1) if match else "0.0.0"


def stamp(version: str) -> None:
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise SystemExit(f"Versión inválida: {version!r} (se espera X.Y.Z)")
    parts = version.split(".")
    quad = ", ".join([*parts, "0"])

    INIT.write_text(
        re.sub(r'__version__\s*=\s*"[^"]+"', f'__version__ = "{version}"',
               INIT.read_text(encoding="utf-8")),
        encoding="utf-8",
    )

    text = VERSION_INFO.read_text(encoding="utf-8")
    text = re.sub(r"filevers=\([^)]*\)", f"filevers=({quad})", text)
    text = re.sub(r"prodvers=\([^)]*\)", f"prodvers=({quad})", text)
    text = re.sub(r'(StringStruct\("FileVersion", ")[^"]+', rf"\g<1>{version}", text)
    text = re.sub(r'(StringStruct\("ProductVersion", ")[^"]+', rf"\g<1>{version}", text)
    VERSION_INFO.write_text(text, encoding="utf-8")

    text = INSTALLER.read_text(encoding="utf-8")
    text = re.sub(r'(#define AppVersion\s+")[^"]+', rf"\g<1>{version}", text)
    INSTALLER.write_text(text, encoding="utf-8")

    print(f"Versión fijada en {version}:")
    for path in (INIT, VERSION_INFO, INSTALLER):
        print(f"  {path.relative_to(ROOT)}")


def main() -> int:
    if len(sys.argv) < 2:
        print(current())
        return 0
    stamp(sys.argv[1].lstrip("v"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
