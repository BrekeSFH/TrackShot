# Trackshot

[![Licencia: GPL v3](https://img.shields.io/badge/licencia-GPLv3-blue.svg)](LICENSE)
[![Windows](https://img.shields.io/badge/Windows-10%20%7C%2011-0078D6.svg)](#instalar)
[![Descargar](https://img.shields.io/github/v/release/BrekeSFH/TrackShot?label=descargar)](https://github.com/BrekeSFH/TrackShot/releases/latest)

Inspirada en Greenshot, pero para video. Vive en la bandeja de Windows y graba una zona de tamaño
configurable que **sigue al puntero**, para documentar procesos y procedimientos sin
tener que grabar la pantalla entera ni editar después.

Apretás una tecla, arrastrás para marcar el área, y ya está grabando. Después podés
pegar varias capturas en un solo video con cortes o fundidos, sin saber editar.

Corre 100% local. No sube nada a ningún lado.

---

## Instalar

Bajá el instalador de la [última versión](https://github.com/BrekeSFH/TrackShot/releases/latest)
y ejecutalo. Se instala **por usuario, sin pedir
permisos de administrador**, y trae ffmpeg adentro: no hay que instalar nada más.

Durante la instalación podés tildar *Iniciar Trackshot junto con Windows*.

> La primera vez, Windows SmartScreen puede avisar que no reconoce el programa, porque
> el instalador no está firmado con un certificado comercial. Es *Más información →
> Ejecutar de todas formas*.

Si algo no anda, el diagnóstico te dice qué falta:

```powershell
"$env:LOCALAPPDATA\Programs\Trackshot\Trackshot.exe" --diagnostico
```

## Correr desde el código

Doble clic en **`Trackshot.bat`**. La primera vez crea el entorno solo. Necesita Python
3.10+ y ffmpeg en el PATH (`winget install Gyan.FFmpeg`).

`Trackshot.vbs` hace lo mismo sin mostrar consola, y `agregar-al-inicio.ps1` lo engancha
al arranque de Windows (con `-Quitar` lo saca).

## Compilar el instalador

```powershell
.\build.ps1              # ejecutable + instalador
.\build.ps1 -SoloExe     # solo el ejecutable
.\build.ps1 -Limpiar     # borra build/ y dist/ primero
```

Baja ffmpeg a `vendor/` la primera vez (~106 MB), genera el ícono, arma el ejecutable con
PyInstaller y el instalador con Inno Setup (`winget install JRSoftware.InnoSetup`).

El resultado son ~236 MB en disco y un instalador de ~66 MB, casi todo ffmpeg.

---

## Cómo se usa

Tres pasos y ninguna confirmación de más:

```
1. Impr Pant   →  la pantalla se oscurece
2. Arrastrás   →  definís el tamaño del área (forzado a 16:9)
   Al soltar   →  empieza a grabar sola, sin apretar nada más
3. Esc         →  detiene y guarda
```

Lo que definís es el **tamaño** del recuadro. A partir de ahí ese recuadro persigue al
puntero y graba lo que hagas, arrancando centrado donde lo dibujaste.

`Esc` durante el arrastre cancela sin grabar nada. Mientras grabás, un marco rojo te
muestra exactamente qué está entrando, con el tiempo transcurrido. Ese marco y su cartel
**no salen en el video**: se excluyen de la captura a nivel de Windows.

### Relación de aspecto

La selección se fuerza a **16:9** para que el video salga en formato horizontal estándar,
sin bandas negras en ningún reproductor. Dibujes la forma que dibujes, el resultado es
16:9. Se cambia en *Preferencias → Captura* (16:10, 21:9, 4:3 o libre).

### Atajos

| Acción | Atajo |
|---|---|
| Definir área y grabar | `Impr Pant` |
| Grabar ya con el último tamaño | `Mayús + Impr Pant` |
| Grabar la ventana activa | `Alt + Impr Pant` |
| Grabar pantalla completa | `Ctrl + Impr Pant` |
| **Detener y guardar** | **`Esc`** |
| Detener (alternativo) | `Ctrl + Mayús + Impr Pant` |

⚠️ **`Esc` queda tomado solo mientras grabás.** El resto del tiempo Trackshot no lo toca.
Pero durante la grabación, `Esc` no le llega a la aplicación que estás mostrando: si el
procedimiento que documentás necesita apretar `Esc` (cerrar un diálogo, cancelar algo),
usá el atajo alternativo para detener y cambiá `hotkeys.stop` por otra tecla en
*Preferencias → Atajos*.

Volver a apretar el atajo de grabar también detiene. Clic izquierdo en el ícono de la
bandeja hace lo mismo.

### ⚠️ Choque con Greenshot

Greenshot usa exactamente las mismas teclas. **El que arranca primero se queda con
ellas**, y el otro se queda sin atajos. Si querés tener los dos abiertos al mismo tiempo,
cambiá los de Trackshot en *Preferencias → Atajos*, por ejemplo:

```
Grabar siguiendo el puntero   Ctrl+Alt+R
Detener                       Ctrl+Alt+S
```

Cuando un atajo no se puede registrar, Trackshot avisa con un globo en la bandeja al
arrancar. Si no ves ese aviso, quedaron todos tomados bien.

---

## Cómo sigue al puntero

El encuadre no va pegado al mouse: si lo hiciera, el video temblaría con cada
movimiento y sería inmirable. En cambio hay dos parámetros, en *Preferencias → Captura*:

- **Zona muerta** (35% por defecto) — el porcentaje central del encuadre donde el mouse
  se puede mover **sin** arrastrar la cámara. Subila si el video te marea; bajala si
  sentís que el cursor se te va del cuadro.
- **Suavizado** (18% por defecto) — cuánto persigue la cámara por frame cuando el cursor
  sí salió de la zona muerta. Bajo = movimiento lento y cinematográfico. Alto = pegado
  al cursor.

Y por rápido que muevas el mouse, el puntero **nunca queda fuera del cuadro**: si el
suavizado no llega, la cámara lo acompaña pegada, con un margen del 12% del borde, y
cuando el mouse se calma vuelve a llevarlo a la zona muerta. La cámara se actualiza 60
veces por segundo aunque el video tenga menos cuadros, así el marco en pantalla
acompaña sin escalones.

La cámara nunca se sale de los bordes de la pantalla.

---

## Procedimientos: varias tomas que van juntas

Un procedimiento largo sale mejor en varias tomas cortas. El problema es que después
`trackshot-20260814-101337.mp4` no te dice nada sobre qué toma es ni con cuáles va.

Desde la bandeja, **📁 Empezar un procedimiento…** te pide un nombre y a partir de ahí
cada toma se guarda sola, agrupada y numerada:

```
Videos\Trackshot\alta-de-usuario\alta-de-usuario-01.mp4
                                 alta-de-usuario-02.mp4
                                 alta-de-usuario-03.mp4
```

El nombre se convierte en algo que Windows acepta: *«Configuración de red»* queda como
`configuracion-de-red`. Mientras grabás, el cartel te muestra qué toma estás haciendo.

La numeración se calcula mirando los archivos que ya están, no con un contador guardado.
Si borrás una toma fallida o copiás otra a mano, la cuenta sigue siendo coherente con lo
que hay en la carpeta.

En el menú, el procedimiento activo muestra cuántas tomas lleva y desde ahí se abre su
carpeta, se arma su video o se lo cierra. Sin ninguno activo, las tomas sueltas siguen
guardándose con fecha y hora como siempre.

## Armar un video con varias capturas

Un procedimiento largo sale mejor en varias tomas cortas que en una sola. El menú de la
bandeja tiene **🎬 Armar un video con varias capturas…**, que las pega en uno solo.

La ventana se lee de arriba hacia abajo: cada captura es una fila con su miniatura,
duración y tamaño, y **entre dos filas está la transición**, con las dos opciones a la
vista, sin menús escondidos:

```
[▣] 1. trackshot-…mp4    0:07 · 960×540
        ──── ( ) Corte   (•) Fundido ────
[▣] 2. trackshot-…mp4    0:12 · 960×540
```

- **Corte** — una captura termina y arranca la siguiente. Es el default.
- **Fundido** — se disuelve una sobre otra. La duración se ajusta con el deslizador
  (0,5 s por defecto) y vale para todos los fundidos.
- **Aparecer desde negro y terminar en negro** — le da terminación al video final.

**📁 Cargar un procedimiento…** trae todas sus tomas de una, ya en orden — que es
justamente para lo que sirve agruparlas. *Agregar sueltas* deja elegir videos a mano.

Se reordena con ↑ ↓, se saca con *Quitar*, y con doble clic se ve una captura en el
reproductor. Abajo siempre está la duración final y el tamaño de salida. El video final
se propone con el nombre del procedimiento (`alta-de-usuario-final.mp4`).

**Si son todos cortes y las capturas tienen el mismo tamaño, se guarda al instante**, sin
recodificar: se pegan los archivos tal cual. Con cualquier fundido hay que recodificar y
tarda algo más, con barra de progreso y opción de cancelar.

Capturas de distinto tamaño se centran sobre un lienzo negro del tamaño más frecuente,
así no se deforma nada.

## Formatos

| Formato | Cuándo usarlo |
|---|---|
| **MP4 / H.264** | Por defecto. Reproduce en cualquier navegador, WhatsApp, Slack, Drive. |
| **WebM / VP9** | Bastante más chico a igual calidad. Ideal para incrustar en una web. |
| **GIF** | Solo para clips de pocos segundos: pesa ~7 veces más que el WebM equivalente. |

Referencia real medida en esta máquina, mismo clip de 2,3 s a 480×270:
WebM 33 KB · GIF 244 KB. Y 5 s a 960×540 en MP4 = 264 KB.

El MP4 sale con `+faststart`, así que empieza a reproducir sin descargarse entero.

**Ancho máximo** (en *Salida*) reescala si el encuadre es más grande que ese valor.
Sirve para grabar en 1280×720 pero entregar en 960 y que pese menos. 0 = no reescalar.

---

## El puntero en el video

En *Preferencias → Puntero*:

- **Dibujar el puntero** — la captura de Windows no incluye el cursor, así que Trackshot
  lo dibuja encima con su forma real (flecha, I-beam, manito, redimensionar…).
- **Halo** — un círculo ámbar fino alrededor del cursor (radio 17 px por defecto). Hace
  mucho más legible un tutorial.
- **Marcar los clics** — un anillo rojo mientras el botón está apretado, para que se vea
  *dónde* hiciste clic y no solo que algo cambió.

Más abajo en la misma pestaña está el **marco del área**: si lo mostrás o no, y su grosor.
Verde mientras encuadrás, rojo mientras grabás.

---

## Menú de la bandeja

```
Definir área y grabar                    Impr Pant
Grabar con el último tamaño (960×540)    Mayús + Impr Pant
Grabar una ventana…                      Alt + Impr Pant
Grabar pantalla completa                 Ctrl + Impr Pant
─────────
Grabar un área fija (sin seguir el puntero)…
─────────
🎬  Armar un video con varias capturas…
─────────
Abrir última grabación
Abrir carpeta de grabaciones
─────────
Tamaño  (960×540) >
Formato           >
Preferencias…
─────────
Ayuda
Acerca de Trackshot
Buscar actualizaciones…
─────────
Salir
```

Mientras grabás, todas esas entradas se reemplazan por **Detener y guardar**. El iris
del ojo del ícono se pone rojo y el globito del mouse muestra el tiempo transcurrido.

*Grabar un área fija* usa el mismo arrastre 16:9, pero el recuadro se queda quieto en vez
de seguir al puntero. Sirve para filmar un panel o una ventana que no se mueve.

Nota: *Grabar una ventana* desde el **menú** abre una lista para elegir; desde el
**atajo** toma directamente la ventana activa (desde el menú no se puede, porque la
ventana activa pasaría a ser el propio menú).

---

## Actualizar

Desde la bandeja, **Buscar actualizaciones…** consulta la última versión publicada en
GitHub. Si hay una más nueva, muestra sus novedades y ofrece **Descargar e instalar**:
baja el instalador, comprueba que sea idéntico al publicado (SHA-256) y lo ejecuta.
Trackshot se cierra, se actualiza y vuelve a abrirse solo. La configuración y los
videos no se tocan.

Si la red usa un proxy con usuario y contraseña, Trackshot no puede pasarlo: la ventana
lo avisa y ofrece bajar el instalador desde GitHub con el navegador.

Corriendo desde el código, la ventana avisa de la versión nueva pero no instala nada:
ahí se actualiza con `git pull`.

---

## Rendimiento

La captura usa GDI (`BitBlt`), que se sincroniza con el refresco del monitor: ~16,7 ms
por frame a cualquier tamaño hasta 1280×720, y ~33 ms a pantalla completa. A 15 fps
(66 ms de presupuesto por frame) sobra margen. El techo práctico es ~60 fps en regiones
chicas y ~30 fps a pantalla completa.

Si la captura se atrasa, Trackshot rellena los frames faltantes duplicando el último,
para que la **duración del video coincida con la duración real** en vez de acelerarse.

Hay un corte de seguridad de 30 minutos (configurable) por si te olvidás una grabación
abierta.

---

## Dónde queda todo

| Qué | Dónde |
|---|---|
| Videos | `%USERPROFILE%\Videos\Trackshot\` |
| Configuración | `%APPDATA%\Trackshot\config.json` |
| Errores de ffmpeg | `%APPDATA%\Trackshot\trackshot.log` |

---

## Si algo falla

**No aparece el ícono en la bandeja** — puede estar oculto en el `^` de la barra de
tareas. Arrastralo afuera para fijarlo.

**Los atajos no responden** — casi siempre es Greenshot u otra app que se quedó con la
tecla. Ver la sección de arriba.

**El video sale en negro** — alguna app dibuja con aceleración por hardware que GDI no
ve. Probá activar *Capturar ventanas por capas* en *Preferencias → Captura*.

**Falló la grabación** — mirá `%APPDATA%\Trackshot\trackshot.log`, que tiene la salida
cruda de ffmpeg.

**El marco no aparece** — en Windows anteriores a la 10 versión 2004 no existe la
exclusión de captura. Si además tenés activo *capturar ventanas por capas*, Trackshot
apaga el marco a propósito para no grabarlo dentro del video, y te avisa.

**Verificar que todo esté sano:**

```powershell
.\.venv\Scripts\python.exe tools\smoke_test.py      # captura, seguimiento y encoding
.\.venv\Scripts\python.exe tools\overlay_test.py    # que el marco NO salga en el video
.\.venv\Scripts\python.exe tools\flow_test.py       # arrastrar → grabar → Esc guarda
.\.venv\Scripts\python.exe tools\naming_test.py     # slugs, numeración, procedimientos
.\.venv\Scripts\python.exe tools\assemble_test.py   # cortes, fundidos y escalado
.\.venv\Scripts\python.exe tools\editor_test.py     # la ventana de armado, por código
.\.venv\Scripts\python.exe tools\update_test.py     # buscar, verificar y bajar versiones
```

`flow_test` levanta la app de verdad y la maneja con teclado y mouse sintéticos:
comprueba que el selector no grabe por sí solo, que la grabación arranque al soltar el
botón, que `Esc` guarde, y que un arrastre 2:1 termine igual en un video 16:9. Usa F9 y
restaura tu configuración al terminar.

---

## Estructura

```
trackshot/
  win32c.py     Bindings ctypes de Win32 (GDI, cursor, monitores, DPI, ventanas)
  capture.py    Captura BitBlt + dibujo del puntero → BGRA crudo
  tracker.py    Cámara con zona muerta y suavizado
  encoder.py    Pipe a ffmpeg (MP4 / WebM / GIF)
  recorder.py   Hilo de grabación y ritmo de frames
  hotkeys.py    Atajos globales, permanentes y los temporales de la grabación
  overlay.py    Marco del área y cartel de estado, excluidos de la captura
  selector.py   Overlay para definir el área, con aspecto fijo
  naming.py     Slugs, numeración de tomas y detección de procedimientos
  assembler.py  Pegado de clips con cortes y fundidos (solo ffmpeg, sin interfaz)
  editor.py     Ventana para armar el video final
  dialogs.py    Elegir ventana, Acerca de
  prefs.py      Preferencias
  icons.py      Íconos de bandeja generados con Pillow
  theme.py      Tema visual: colores, tipografía, estilos y widgets propios
  fonts/        Departure Mono (OFL), la tipografía de la interfaz
  app.py        Menú de bandeja y coordinación
```

Sin `pywin32`: todo Win32 va por `ctypes`. Las únicas dependencias son `pystray` y
`Pillow`.

```
packaging/    installer.iss (Inno Setup) y el recurso de versión del .exe
tools/        descarga de ffmpeg, generación del ícono y las pruebas
vendor/       ffmpeg descargado (no va al repositorio)
```

---

## Licencia

Trackshot es software libre bajo la **GNU General Public License v3.0** — ver
[`LICENSE`](LICENSE).

Incluye binarios de **FFmpeg**, también bajo GPL v3, que es el motivo por el que este
proyecto adopta esa licencia. El detalle de componentes de terceros, sus licencias y
dónde conseguir su código fuente está en [`THIRD-PARTY.md`](THIRD-PARTY.md).

En resumen: podés usarlo, copiarlo, modificarlo y repartirlo libremente, siempre que
publiques el código de lo que distribuyas.
