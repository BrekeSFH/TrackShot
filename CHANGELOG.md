# Cambios

## Sin publicar

### Arreglos

- **Buscar actualizaciones** ya funciona en redes con un proxy que pide usuario y
  contraseña: si el proxy no deja pasar, la descarga va directo a GitHub. Si tampoco hay
  salida directa, la ventana lo explica y ofrece bajar el instalador con el navegador.

## 1.2.0

### Seguimiento

- El recuadro ya no se queda atrás del mouse: por rápido que lo muevas, el puntero
  nunca sale del cuadro. Con movimientos bruscos la cámara va pegada, y cuando el mouse
  se calma vuelve a la zona muerta con el suavizado de siempre.
- La cámara se mueve 60 veces por segundo, no solo una vez por cuadro del video: el
  marco en pantalla acompaña fluido en vez de a saltos, y cada cuadro sale con la
  posición más reciente.
- El suavizado se mide en tiempo: se siente igual grabando a 15 que a 60 fps.

### Interfaz nueva

- Todas las ventanas pasan a un mismo lenguaje visual: papel y tinta, con el verde
  fósforo como única señal de lo que está activo.
- Tipografía pixel monoespaciada (Departure Mono, OFL), cargada solo para la app.
- Cada ventana abre con una cabecera de tinta y se centra en el monitor donde está el
  mouse, así el pie con los botones no queda debajo de la barra de tareas.
- Preferencias: los valores van en celdas rotuladas y las opciones cortas (tamaños
  rápidos, aspecto, formato) quedan todas a la vista en vez de en listas desplegables.
  Zona muerta y suavizado se ajustan con una fila de barras.
- Ensamblador: cada captura lleva su número grande, que se pone verde al elegirla; la
  transición se elige con `CORTE | FUNDIDO`; el resumen se lee como un visor y el
  progreso como un medidor de bloques.
- Al definir el área, la indicación y las medidas van en carteles opacos, que se leen
  sobre cualquier fondo. El marco de grabación suma esquinas de visor.
- Ícono nuevo: un ojo con rayos, en tiza sobre negro, con TRACK / SHOT en los tamaños
  grandes. Cada tamaño está dibujado aparte (el de 16 px, píxel por píxel) y la bandeja
  usa el que corresponde en vez de achicar uno grande. Grabando, el iris se pone rojo.
- `--diagnostico` verifica también que la tipografía esté disponible.
- Se quitó la preferencia *Color del marco*: no tenía efecto, el marco siempre salía
  verde al encuadrar y rojo al grabar.

### Actualizaciones

- **Buscar actualizaciones…** en la bandeja: si hay una versión nueva, muestra sus
  novedades y la descarga e instala con un clic. Trackshot se cierra, se actualiza y
  vuelve a abrirse solo.
- La descarga se verifica contra el SHA-256 publicado antes de ejecutarla.
- Las releases incluyen las novedades del CHANGELOG, que son las que muestra la app.

## 1.1.0

### Procedimientos

- Las tomas de un mismo procedimiento se agrupan en su carpeta y se numeran solas
  (`alta-de-usuario-01.mp4`, `-02`, …), en vez de quedar con nombres opacos con fecha
  y hora que no dicen a qué grupo pertenecen.
- El nombre se convierte a algo válido para Windows: acentos, símbolos y nombres
  reservados como `CON` se resuelven solos.
- La numeración se calcula mirando la carpeta, así borrar o agregar tomas a mano no la
  descoloca.
- El menú de la bandeja muestra el procedimiento activo y cuántas tomas lleva; el cartel
  de grabación muestra qué toma se está haciendo.
- El ensamblador carga un procedimiento entero de una, ya en orden, y propone el nombre
  del video final a partir de él.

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
