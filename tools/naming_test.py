"""Verifica los nombres de archivo: slugs, numeración y detección de procedimientos.

    .venv\\Scripts\\python.exe tools\\naming_test.py
"""

from __future__ import annotations

import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from trackshot.config import Config  # noqa: E402
from trackshot.naming import (  # noqa: E402
    clip_name, list_sessions, natural_key, next_clip_index, slugify,
)
from trackshot.recorder import Recorder  # noqa: E402


def check(label: str, ok: bool, detail: str = "") -> bool:
    print(f"  [{'ok' if ok else 'FALLA'}] {label}{'  ' + detail if detail else ''}")
    return ok


def touch(folder: Path, *names: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_bytes(b"x")


def main() -> int:
    passed = True

    print("\n1. Slugs")
    cases = [
        ("Alta de usuario en SARP", "alta-de-usuario-en-sarp"),
        ("Configuración de red", "configuracion-de-red"),
        ("  Cambio   de   equipo  ", "cambio-de-equipo"),
        ("Reporte #12 (v2)", "reporte-12-v2"),
        ("Ñandú áéíóú", "nandu-aeiou"),
        ("C:/ruta\\rara?*", "c-ruta-rara"),
        ("", "procedimiento"),
        ("!!!", "procedimiento"),
        ("CON", "procedimiento"),  # nombre reservado por Windows
    ]
    for raw, expected in cases:
        got = slugify(raw)
        passed &= check(f"{raw!r:32} -> {got}", got == expected,
                        "" if got == expected else f"esperaba {expected}")

    print("\n2. Numeración")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        folder = root / "alta"
        passed &= check("carpeta vacía empieza en 1", next_clip_index(folder, "alta") == 1)
        touch(folder, "alta-01.mp4", "alta-02.mp4")
        passed &= check("sigue después de la última", next_clip_index(folder, "alta") == 3)
        touch(folder, "alta-10.mp4")
        passed &= check("toma el mayor, no la cantidad",
                        next_clip_index(folder, "alta") == 11,
                        str(next_clip_index(folder, "alta")))
        (folder / "alta-02.mp4").unlink()
        passed &= check("borrar del medio no reusa el número",
                        next_clip_index(folder, "alta") == 11)
        touch(folder, "otra-cosa.mp4", "notas.txt", "alta-final.mp4")
        passed &= check("ignora archivos que no siguen el patrón",
                        next_clip_index(folder, "alta") == 11)
        passed &= check("respeta el formato del nombre",
                        clip_name("alta", 7, ".mp4") == "alta-07.mp4",
                        clip_name("alta", 7, ".mp4"))
        passed &= check("tres dígitos si se pide",
                        clip_name("alta", 7, ".webm", "{slug}-{n:03d}") == "alta-007.webm")

    print("\n3. Orden natural")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        touch(root, "t-1.mp4", "t-2.mp4", "t-10.mp4", "t-11.mp4")
        got = [p.name for p in sorted(root.iterdir(), key=natural_key)]
        expected = ["t-1.mp4", "t-2.mp4", "t-10.mp4", "t-11.mp4"]
        passed &= check("10 va después de 2, no antes", got == expected, str(got))

    print("\n4. Detección de procedimientos")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        touch(root / "alta", "alta-01.mp4", "alta-02.mp4", "alta-03.mp4")
        touch(root / "baja", "baja-01.mp4")
        touch(root / "vacia")
        touch(root, "suelta.mp4")
        sessions = list_sessions(root)
        by_slug = {s.slug: s for s in sessions}
        passed &= check("encuentra las carpetas con tomas", set(by_slug) == {"alta", "baja"},
                        str(sorted(by_slug)))
        passed &= check("cuenta bien", by_slug["alta"].count == 3)
        passed &= check("las devuelve en orden",
                        [p.name for p in by_slug["alta"].clips]
                        == ["alta-01.mp4", "alta-02.mp4", "alta-03.mp4"])

    print("\n5. El recorder usa el procedimiento activo")
    with tempfile.TemporaryDirectory() as tmp:
        config = Config()
        config.set("output.directory", tmp)
        config.save = lambda: None
        recorder = Recorder(config)

        first = recorder._target_path()
        passed &= check("sin procedimiento usa la fecha",
                        first.parent == Path(tmp) and first.stem.startswith("trackshot-"),
                        first.name)

        config.set("state.session", {"name": "Alta de usuario", "slug": "alta-de-usuario"})
        path = recorder._target_path()
        passed &= check("con procedimiento va a su carpeta",
                        path.parent.name == "alta-de-usuario", str(path.parent.name))
        passed &= check("primera toma es -01", path.name == "alta-de-usuario-01.mp4", path.name)

        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
        passed &= check("la siguiente es -02",
                        recorder._target_path().name == "alta-de-usuario-02.mp4",
                        recorder._target_path().name)

        config.set("video.format", "webm")
        passed &= check("cambiar de formato no reinicia la cuenta",
                        recorder._target_path().name == "alta-de-usuario-02.webm",
                        recorder._target_path().name)

    print("\n" + ("TODO OK" if passed else "HUBO FALLAS"))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
