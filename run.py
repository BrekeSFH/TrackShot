"""Punto de entrada para el ejecutable empaquetado."""

import sys

if "--diagnostico" in sys.argv or "--selftest" in sys.argv:
    from trackshot.selftest import main as diagnostico

    sys.exit(diagnostico())

from trackshot.app import main  # noqa: E402

sys.exit(main())
