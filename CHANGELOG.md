# Cambios

## 1.0.0

Primera versión.

### Grabar

- Grabación siguiendo al puntero: se define el área arrastrando y al soltar empieza a
  grabar sola. `Esc` detiene y guarda.
- La selección se fuerza a **16:9** (configurable a 16:10, 21:9, 4:3 o libre), así el
  video sale en formato horizontal estándar.
- La cámara persigue al puntero con **zona muerta** y **suavizado**, para que el video
  quede estable en vez de temblar con cada movimiento.
- Modos alternativos: último tamaño usado, ventana activa, pantalla completa y área fija
  que no sigue al puntero.
- **Marco en pantalla** que muestra qué está entrando en la grabación, con el tiempo
  transcurrido. Se excluye de la captura, así que no aparece en el video.
- El puntero se dibuja dentro del video con su forma real, con halo opcional y marca de
  clic — pensado para tutoriales.
- Salida en MP4 (H.264), WebM (VP9) o GIF.

### Armar videos

- Ventana para pegar varias capturas en un solo video.
- Transición entre clips a elección: **corte** o **fundido**, con duración ajustable.
- Fundido desde y hacia negro al principio y al final.
- Si son todos cortes y los clips tienen el mismo tamaño, se guarda al instante sin
  recodificar.
- Clips de distinto tamaño se centran sobre un lienzo negro, sin deformarse.

### Otros

- Ícono de bandeja con atajos globales configurables.
- Instalador por usuario, sin permisos de administrador, con ffmpeg incluido.
- `Trackshot.exe --diagnostico` verifica que todo lo necesario esté disponible.
