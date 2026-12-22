# Componentes de terceros

Trackshot se distribuye bajo la **GNU General Public License v3.0** (ver `LICENSE`).
Esta página lista lo que viaja adentro y bajo qué términos.

## FFmpeg

Trackshot incluye binarios de FFmpeg (`ffmpeg.exe` y `ffprobe.exe`) en la subcarpeta
`ffmpeg/`, usados para codificar los videos y para pegar clips.

- **Proyecto:** https://ffmpeg.org
- **Build distribuido:** «essentials» de Gyan Doshi — https://www.gyan.dev/ffmpeg/builds/
- **Versión exacta:** ver `ffmpeg/VERSION.txt`, que incluye la URL de descarga original
- **Licencia:** GPL v3 (build compilado con `--enable-gpl`, incluye libx264 y libx265).
  El texto completo está en `ffmpeg/LICENSE`.
- **Código fuente:** https://github.com/FFmpeg/FFmpeg — la versión concreta está indicada
  en `ffmpeg/VERSION.txt` y en la salida de `ffmpeg -version`.

Como FFmpeg se distribuye bajo GPL v3, Trackshot adopta la misma licencia. El código
fuente completo de Trackshot está en https://github.com/BrekeSFH/TrackShot

## Bibliotecas de Python

| Componente | Licencia | Uso |
|---|---|---|
| [Python](https://www.python.org) | PSF License | Intérprete embebido |
| [Pillow](https://python-pillow.org) | MIT-CMU | Íconos de bandeja y miniaturas |
| [pystray](https://github.com/moses-palmer/pystray) | LGPL v3 | Ícono y menú de la bandeja |
| Tcl/Tk | BSD | Ventanas de preferencias, selección y armado |

pystray se usa como biblioteca sin modificar; su licencia LGPL v3 es compatible con la
GPL v3 de este proyecto.

## Tipografía

La interfaz usa **Departure Mono**, de Helena Zhang, en `trackshot/fonts/`. Se carga solo
para el proceso de Trackshot: no se instala en Windows.

- **Proyecto:** https://departuremono.com — https://github.com/rektdeckard/departure-mono
- **Versión:** 1.500
- **Licencia:** SIL Open Font License 1.1. El texto completo viaja junto a la fuente, en
  `trackshot/fonts/OFL-DepartureMono.txt`.

## Sin componentes de terceros

Toda la interacción con Windows (captura GDI, cursor, monitores, DPI, ventanas, atajos
globales y exclusión de captura) está escrita directamente sobre `ctypes` en
`trackshot/win32c.py`. No se usa `pywin32` ni ningún otro wrapper.
