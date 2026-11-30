# Visión con cámara fija y brazo sobre AGV

Percepción e integración de recogida para Balterris, Gabriel y Mich.
La percepción, patrones y calibraciones viven en `src/vision/`; su integración autorizada
con interfaz, mandos y secuencia está en `src/ui/qt/` y `src/controllers/`.
La cámara queda fija mirando desde arriba. La plantilla general usa `DICT_4X4_50`;
el [tablero real de 45.5×47.7 cm](profiles/README.md) usa `DICT_6X6_250`, pieza ID 11 y base ID 12.

| IDs predeterminados | Función |
| --- | --- |
| 0–3 | Cuatro referencias medidas para localizar la cámara respecto al plano |
| 4 | Quinta referencia medida para comprobar el resultado de manera independiente |
| 5 | Pieza/víctima que puede cambiar de posición |
| 6 | Referencia fija del montaje del brazo sobre el carrito |

Los IDs y el diccionario se pueden cambiar en la escena. Se requieren siete IDs distintos.
El perfil real usa **ID 12** para la base, comprobado en el video de Camo; el 6 de
la tabla pertenece a la plantilla general. El marcador de base va rígido y horizontal
en la **plataforma fija del brazo**, visible desde arriba.
No debe girar con el motor B ni estar en la muñeca/TCP: debe conservar su transformación
respecto al origen donde se monta el brazo, aunque se muevan sus articulaciones.

## Estado y alcance

- Detecta los siete ArUco y calcula la posición de agarre en mm respecto al montaje del brazo,
  compensando traslación y giro del carrito, distorsión de la cámara y altura de los marcadores.
- Permite calibrar con fotos y analizar imágenes sin cámara conectada.
- Permite calibrar la lente con el propio marco ArUco medido: no exige imprimir
  ajedrez. Usa las cuatro referencias exteriores y comprueba la quinta sin incluirla en el ajuste.
- `VisionSession` mantiene la cámara cerrada hasta `activate()` o `scan_once()`.
  Una captura de diagnóstico se cierra al terminar, agotar tiempo o producirse una excepción.
- Una observación estable requiere cinco frames recientes y distintos, con pieza y chasis
  estables en posición y orientación. Los umbrales son configurables.
- La biblioteca de percepción y su CLI no envían comandos de motores ni puertos:
  `motion_executed: false` describe exclusivamente esa observación/diagnóstico.
  El controlador de recogida de la interfaz sí ejecuta los comandos cuando se solicita recoger.

**Integrado con A del mando del carrito y la pestaña Visión de la interfaz naranja.**
`src/ui/qt/workers/vision_worker.py` captura, detecta, calibra fotos y calcula la ruta en
un QThread. `src/controllers/vision_pick_controller.py` valida y ejecuta etapas incrementales
sin Qt, sleeps ni acceso directo a serial. Se eliminó el destino fijo del antiguo Pick & Place.
La interfaz usa directamente la nueva API, evitando el intercambio erróneo de imagen/detecciones
del tracker antiguo. No se modifica el contrato de `tracker.py`, que conserva su uso anterior.

El flujo anterior (`tracker.py`, `homography.py`, `calib_matrix.json`) conserva su configuración.
Su homografía y correcciones empíricas pertenecen a otro montaje y no calibran este flujo.
`camera.py` conserva `start/stop/read/get_frame`, añade muestras con tiempo y secuencia,
libera los intentos de apertura fallidos y elimina imágenes antiguas al cerrar o fallar la lectura.

## Compatibilidad con el firmware y Home actualizados

Se revisaron los cambios de `af018d5` (2026-11-30): garra en GPIO4, buses de los
AS5600 a 100 kHz, lectura de sensores cada 10 ms y nuevos offsets de Home en
`calibracion_brazo.json`. La telemetría `TEL:H` y `TEL:ARM` continúa cada 100 ms.

Visión entrega ángulos de articulación a la ruta de control existente. El firmware
resuelve el GPIO de la garra; los perfiles de cámara y tablero no contienen pines.
La recogida utiliza la apertura/cierre configurados en `config.py` (actualmente
35°/160°) y conserva la conversión de hombro, codo y pitch de la capa de hardware.
La cadencia de telemetría sigue siendo compatible con la comprobación de lectura
reciente del hombro. Estos cambios no requieren modificar las tolerancias de visión.

Los offsets crudos de Home pertenecen a los sensores del brazo. No se copian a
la posición del ArUco 12 ni a la matriz de cámara. La calibración de lente guardada
sigue siendo aplicable con el mismo teléfono, lente, zoom, enfoque y salida 1280×720.

Después de actualizar, abrir una ventana nueva del programa y cargar los dos
[archivos provisionales de prueba](profiles/README.md#primera-prueba-con-la-calibración-provisional-aceptada).
Antes de probar el rescate físico, comprobar que **B=0 sigue apuntando al frente
del carrito** usado al medir el montaje ID12. Si el nuevo Home cambió esa dirección
física, hay que medir de nuevo el giro del marcador respecto a ese frente y guardar
el dato con el formulario local de montaje. No deducir un giro físico restando los
offsets crudos del sensor ni modificar a ciegas el `yaw_deg=0` aproximado del perfil.

La revisión verificó 150 casos de percepción, calibración, integración de recogida,
mandos, conversión de articulaciones y telemetría con dispositivos simulados.
También se comprobó una ruta completa a 290 mm del eje B con el perfil provisional.
Estas comprobaciones no encienden la cámara ni envían órdenes al robot físico.

## Uso desde la interfaz naranja y teléfono por USB

La vista principal contiene cámara, botones de operación, estado del marco/pieza/base
y resumen del perfil. **Configuración avanzada** despliega resolución, archivos,
parámetros de recogida, montaje de base y gestión de fotos/calibración. Los campos
de ajedrez aparecen solo al seleccionar ese método opcional.

La configuración de cámara, resolución, archivos y parámetros de recogida se guarda
al cerrar, o con **Guardar configuración de esta computadora**, en
`src/vision/local/ui_settings.json` (local, ignorado por Git). Cada computadora
conserva su índice de cámara; abrir la interfaz nunca enciende la cámara automáticamente.
Se muestra tanto la resolución solicitada como la que llega realmente al visor.

En **Configuración avanzada → Montaje de base · ID 12**, introducir el lado negro,
altura sobre el tablero y X/Y/Z/giro respecto al origen físico del brazo. El marcador
debe permanecer en un soporte fijo respecto al montaje, aunque gire B. Los campos
vacíos significan pendientes; un cero solo se guarda cuando se escribe explícitamente.
**Guardar medidas de base en perfil local** conserva el marco y la pieza, guarda
`src/vision/local/scene.json` y selecciona esa copia. Permite guardar medidas parciales
y mantiene pendientes las restantes. El perfil compartido en Git no se sobrescribe.

Las tarjetas distinguen IDs detectados de geometría validada. El ajuste de lente
disponible es **provisional · RMS 2.53 px**. El perfil real ya incluye el montaje
ID12: lado negro 22 mm, cara impresa a 64 mm, offset `[90,0,-106]` mm y giro
aproximado 0°. Su precisión física y la alineación después de Home se comprueban
en el montaje real. La guía del perfil explica cómo cargar la calibración provisional.

1. Conectar el teléfono por USB con el mismo método/programa que exponía el video en la práctica.
   Tener el cable conectado no garantiza que aparezca una webcam: Windows debe recibir el video
   mediante el modo webcam o el puente que utilicen. Visual Studio/VS Code ejecuta el código;
   el transporte de video lo proporciona el teléfono/puente. No se instala uno automáticamente.
2. Abrir **Visión Artificial** y seleccionar en `Cámara / video` el índice de Windows:
   `0`, `1`, `2`… Pulsar **Iniciar Cámara** para reconocer el teléfono en la vista previa.
   La cámara permanece apagada al iniciar la aplicación. También se acepta una URL de video
   `http://…`, `https://…` o `rtsp://…` si su método USB publica un stream local.
3. Cargar el perfil del marco con sus medidas. Se preselecciona el perfil local si existe,
   o el del tablero real de 45.5×47.7 cm. Abrir **Configuración avanzada** para tomar fotos:
   elegir ancho/alto, mostrar los cinco
   ArUco del marco completos y pulsar **Guardar foto original**
   en cada pose. Guarda PNG del frame recibido en `src/vision/capturas_calibracion/<sesión>/`,
   sin anotaciones ni reducir al tamaño de la ventana, más un JSON por foto con resolución real,
   cámara, fecha UTC y medidas de la escena. Esta resolución puede diferir de la foto de la app
   del teléfono. El campo **Fotos** muestra la carpeta; **…** permite recuperar una sesión anterior.
4. Cerrar la vista previa. En **Calibrar con**, elegir **Marco ArUco existente**
   y pulsar **Calibrar cámara con fotos**; seleccionar las fotos originales y el JSON de salida.
   La alternativa **Ajedrez (opcional)** habilita filas, columnas y tamaño de cuadro.
   La calibración se ejecuta en segundo plano. Para que el agente revise las fotos desde otra
   computadora, pulsar **Subir fotos a GitHub**, esperar la confirmación y avisarle. Publica
   únicamente los PNG y sus JSON en una rama `vision/fotos-calibracion-…`, con un enlace para
   verlos, sin cambiar `main` ni el código pendiente. Guardarlas no las sube automáticamente.
   Requiere Git instalado y autenticado; si falla la subida, conserva los originales para reintentar.
5. **Cargar medidas del marco/base/pieza** y **Cargar calibración de cámara**. La plantilla
   incompleta permite diagnosticar IDs, pero no iniciar movimientos con medidas inventadas.
6. Ajustar pitch de agarre, altura de aproximación y retirada. Son parámetros de planificación,
   no una calibración física ya comprobada. Se conserva el roll actual de la muñeca.
7. Dejar quieto el carrito después de su rampa (mínimo 1 s) y pulsar **A del carrito** o
   **Capturar y recoger**. Si hay vista previa, se cierra y se solicita una captura nueva.
   Se requieren cinco frames distintos/estables, se cierra la cámara y se valida toda la ruta.

Secuencia: aproximación → abrir garra → descenso vertical → cerrar garra → retirada vertical.
Termina con la pieza elevada: no inventa un punto de depósito ni ejecuta Home con la pieza.
No confirma que la pieza haya quedado sujeta, porque no hay sensor de agarre.
La trayectoria comprueba límites, alcance, continuidad, plano de referencia y obstáculos
registrados en el modelo; no reconstruye obstáculos desconocidos de la imagen.

En simulación usa la pose del modelo. En hardware exige motores energizados, Home finalizado,
permiso del brazo y telemetría de hombro reciente, válida y calibrada. El avance espera al
hombro en cada etapa (tolerancia 3°, consistente con la banda de arranque de 2.5° del firmware).
No se acumula más ruta si H está retrasado respecto al objetivo anterior. Los comandos se
limitan a 1° por paso, a intervalos de al menos 80 ms; hay 1 s de asentamiento al finalizar
cada etapa y una espera máxima de 20 s por su llegada. Base y servos no tienen confirmación
de posición física: esos tiempos son estimaciones que deben probarse con el montaje real.

Mover el carrito, intervenir con el brazo, retirar permiso con **X**, cambiar conexión/potencia,
calibrar Home o cancelar descarta la captura y los comandos automáticos pendientes. El mando
manual conserva su funcionamiento y el ajuste PWM del AGV. **Cancelar secuencia** no garantiza
frenado instantáneo del destino ya recibido por un actuador; el E-STOP existente sigue disponible.
Los fallos de visión no envían STOP ni cambian el límite PWM del carrito.

La captura es una medición inicial para una recogida estática; la pieza debe permanecer quieta
durante la ruta, con el chasis nivelado. Esta versión no hace seguimiento visual continuo
durante el descenso. Imágenes antiguas, resultados de tareas canceladas, cambios de postura
y conexión durante la captura se descartan antes de comenzar a mover.

## 1. Impresos opcionales

### Cotas visibles para la entrega

La vista anotada muestra los bordes del marco con sus longitudes en mm, el origen
de distancias en el ArUco central de validación (ID 4) y etiquetas de rescate y brazo.
**cfg** significa **medida configurada**, no una medición independiente de la cámara:
incluye los lados del marco, la altura declarada de la pieza y la altura de agarre.
En el perfil real son 455 × 477 mm, 60 mm hasta la cara impresa de la pieza y
40 mm de altura de agarre. Las fotos originales se siguen guardando sin estas anotaciones.

Con lente calibrada, misma resolución y las cinco referencias validadas, añade:

- X/Y/Z de los centros de los marcadores de pieza y brazo respecto al centro del ID 4.
- Distancias desde ese origen: **dXY** sobre el plano y **d3D** en el espacio.
- Separación **brazo–rescate**, tanto en XY como en 3D, cuando ambos se pueden medir.
- Si ya están completas las medidas del montaje del brazo, también las coordenadas
  de agarre respecto a su origen físico, diferenciadas de las del marcador.

Permite mostrar la pieza aunque falten medidas del brazo. Si no se conoce el lado
negro o la altura del marcador de base, indica **faltan medidas** y deja esas distancias
pendientes. No supone que el marcador de la base esté en el suelo ni que su centro
coincida con el origen del brazo. Si falta calibración o no valida el marco, no
presenta coordenadas de cámara en mm como si fueran mediciones correctas.
Las cotas son informativas: no cambian permisos, secuencias ni controles del robot.

El marco ArUco que ya tienen sirve para calibrar; no hace falta imprimir otro patrón.
Esta sección permite generar etiquetas de reemplazo o un ajedrez alternativo.

Desde la raíz del proyecto, con el entorno Python del proyecto:

```powershell
python -m src.vision patterns
python -m src.vision init-scene
```

Se generan en `src/vision/local/` (ignorado por Git):

- `patrones/tablero_9x6_cuadro20mm_A4.svg`: A4 horizontal, **10×7 cuadros**, es decir,
  **9×6 esquinas interiores**; cada cuadro mide nominalmente 20 mm.
- `patrones/arucos_0_a_6_40mm_A4.svg`: A4 con los siete marcadores; lado negro exterior nominal 40 mm.
- Un SVG individual por marcador y `scene.json` para las medidas reales.

Imprimir al **100 %, sin ajustar a página**, sobre superficie plana y rígida. Medir con regla
el cuadro y el lado negro exterior después de imprimir. El borde blanco NO forma parte
de `length_mm`. Conservar margen blanco alrededor de cada ArUco y no cubrir el patrón.
Se pueden usar otros tamaños; registrar sus medidas reales en los parámetros correspondientes.

## 2. Fotos para calibrar la cámara

Se pueden compartir con **Subir fotos a GitHub** desde la interfaz, usando la carpeta
[capturas_calibracion](capturas_calibracion/README.md), o por el chat en un ZIP para conservarlas.
Necesitamos:

1. **15–25 fotos nítidas** del marco con los cinco ArUco 0–4 completos, tomadas desde
   el mismo video de Camo que usará el sistema. La base del robot no hace falta para calibrar.
2. Variar posición dentro de la imagen, distancia e inclinación relativa de cámara/tablero
   en ambos ejes; incluir inclinaciones de unos 15–30° en varias direcciones, centro y bordes.
   Se puede mover el teléfono o el tablero, manteniendo el cartón plano y rígido.
   No usar una serie de imágenes frontales casi idénticas.
3. Mantener resolución, enfoque y zoom que se usarán en la prueba. Desactivar autoenfoque
   si permite mantener una distancia de trabajo enfocada y repetible.
4. Enviar los archivos originales, sin recortar ni redimensionar; una foto de un teléfono
   diferente no calibra la cámara del sistema.
5. Mantener fijas las posiciones y giros de los marcadores pegados. Sus medidas son las del
   perfil de escena cargado: centros, lados negros y orientación. La pieza y la base no se
   usan para calibrar; pueden estar fuera de la imagen y no deben tapar los cinco del marco.

Con el propio marco, desde terminal (reemplazar `NOMBRE_DE_LA_SESION` por la carpeta guardada):

```powershell
python -m src.vision calibrate --pattern aruco --scene src/vision/profiles/tablero_490x470_6x6.json --images src/vision/capturas_calibracion/NOMBRE_DE_LA_SESION
```

El ajuste usa las esquinas de las cuatro referencias exteriores. El marcador central 4 se
reserva para comprobar la calibración en cada foto y no participa ni en K/distorsión ni en
las poses de ajuste. Se requiere un mínimo de 12 vistas aceptadas, diversidad de posiciones/
escalas y al menos 15° de diversidad de normales estimadas. Se rechaza un error de ajuste
superior a 2 px o una validación del quinto superior al umbral del perfil (3 px por defecto).
Una sola foto del marco permite detectar códigos, pero no satisface esta calibración de lente.

Como alternativa opcional, si ya se dispone de ajedrez: indicar número de esquinas interiores
y lado medido del cuadro en mm. El patrón proporcionado tiene 9×6 esquinas y cuadros nominales de 20 mm.

```powershell
python -m src.vision calibrate --pattern chessboard --images src/vision/local/fotos --columns 9 --rows 6 --square-mm 20
```

También acepta archivos individuales o un comodín entre comillas. Guarda `local/camera.json`
con K, distorsión, resolución, método, RMS y errores por foto. Con ajedrez el mínimo técnico
se mantiene en ocho vistas; con ArUco son doce. Rechaza fotos ilegibles, de distinta resolución,
repetidas o sin el patrón requerido. La diversidad geométrica y un RMS bajo son comprobaciones parciales:
la precisión física se verifica después con distancias conocidas en la zona real.

La calibración de lente puede reutilizarse en otra pista si no cambian cámara, resolución,
enfoque, zoom ni procesamiento de la imagen. Mover la cámara exige recalcular su pose,
lo que hace este módulo en cada frame. No se escala K automáticamente para otra resolución.

## 3. Medir la escena de cada pista

Completar `src/vision/local/scene.json`. Los `null` de la plantilla son medidas pendientes;
no se sustituyen por dimensiones supuestas. **El marco ArUco y sus medidas sirven para localizar
la escena y también para calibrar la lente usando varias vistas**. La calibración de lente
se obtiene con una serie de fotos; la pose del marco se recalcula después en cada frame.

Convención: plano de referencia Z=0, +Z arriba, +X y +Y perpendiculares formando un sistema
de mano derecha. Por ejemplo, vistos desde arriba, +X a la derecha y +Y hacia arriba.
Los valores son mm y los ángulos son grados. Se mide todo respecto a ese mismo sistema.

| Campo | Cómo obtenerlo |
| --- | --- |
| Referencias `center_xy_mm` | Centro de cada ArUco 0–4 en el plano elegido. Medir ambos ejes. |
| Referencias `length_mm` | Lado negro exterior de cada marcador. |
| Referencias `yaw_deg` | Giro impreso en el plano. A 0°, derecha del patrón = +X y arriba = +Y. Giro positivo antihorario visto desde arriba. |
| Base y pieza `length_mm` | Sus lados negros exteriores reales. |
| Base y pieza `height_above_reference_mm` | Altura del plano impreso de cada marcador sobre Z=0, no altura de su centro en píxeles. |
| Base `pose_in_arm_base.xyz_mm` | Vector del origen fijo del modelo del brazo al centro del marcador de base (ID 12 en el perfil real), expresado en ejes del montaje del brazo. |
| Base `pose_in_arm_base.yaw_deg` | Giro del +X impreso del marcador respecto al +X del montaje del brazo cuando B=0°. |
| Pieza `grasp_offset_marker_mm` | Vector desde el centro impreso del 5 hasta el punto que se quiere agarrar, en ejes del marcador. +Z sale hacia arriba. |

El origen del brazo debe coincidir con el usado por `src/core/kinematics.py`: no confundir
la plataforma del AGV, el eje del hombro, el centro del marcador y la punta de la garra.
Por ejemplo, un marcador colocado 20 mm por encima del punto de agarre necesita una
componente Z de −20 mm en `grasp_offset_marker_mm`; ese ejemplo no sustituye la medida.

Colocar las cuatro referencias de ajuste alrededor de la zona de trabajo, no alineadas.
Colocar la quinta en una posición conocida y visible. Se requieren **las cinco visibles**
en cada observación métrica; la pieza debe quedar dentro del polígono de centros de las
cuatro referencias de ajuste. El marcador de base puede quedar fuera de ese polígono,
pero debe verse completo. Evitar que el brazo tape referencias y pieza al observar.

Para esta primera versión, las referencias son coplanares y los marcadores de base y pieza
están horizontales, a las alturas declaradas; el chasis debe estar nivelado. Si la pieza
se inclina o cambia la altura del marcador, hay que actualizar el modelo. La cámara
debe quedar por encima de los marcadores. Una imagen monocular con estos supuestos no
mide por sí sola una altura desconocida. Registrar alturas corrige la perspectiva;
proyectar todo al suelo daría coordenadas equivocadas para objetos elevados.

Mañana, si cambia la colocación del marco, preparar otra escena con las nuevas medidas.
Las fotos para intrínsecos no necesitan mostrar la pista completa.

## 4. Probar fotos y luego cámara

```powershell
# Solo detección 2D: funciona incluso antes de calibrar y medir.
python -m src.vision analyze --image src/vision/local/prueba.jpg

# Coordenadas con intrínsecos y medidas reales.
python -m src.vision analyze --image src/vision/local/prueba.jpg --scene src/vision/local/scene.json --calibration src/vision/local/camera.json

# Diagnóstico visual bajo demanda; Q o Esc cierra la cámara.
python -m src.vision preview --camera 0 --scene src/vision/local/scene.json --calibration src/vision/local/camera.json

# Una medición estable; cierra la cámara incluso si no consigue medir.
python -m src.vision scan --camera 0 --timeout 5 --scene src/vision/local/scene.json --calibration src/vision/local/camera.json
```

`analyze` guarda JSON e imagen anotada. `scan` guarda `local/scan.json` y devuelve código 2
si no obtuvo una observación estable. La cámara solicita la resolución de la calibración;
si el dispositivo entrega otra, se informa la discrepancia en vez de inventar escala.
Las coordenadas de una foto guardada tienen `source: offline_image`: no son una lectura
actual para ejecutar un agarre. `metric_ready` significa que pasó las comprobaciones
geométricas; `stable` exige además la comprobación temporal de la sesión.

Estados como `camera_calibration_required`, `scene_measurements_required`, `reference_missing`,
`base_missing`, `target_missing`, `duplicate_ids`, `resolution_mismatch`,
`validation_marker_mismatch` o `geometry_invalid` explican qué falta. Al faltar un marcador
o perderse frames se descarta la estabilidad anterior. Nunca se reutiliza una pose vieja
de la cámara ni una posición antigua de la pieza como nueva medición válida.

## Cálculo y contrato para la futura integración

`ArucoVision.analyze(frame)` devuelve `(VisionObservation, imagen_anotada)`. Su contrato es
distinto del antiguo `VisionTracker.process_frame`; no se pueden intercambiar sin un adaptador.

1. Detectar IDs/esquinas con refinamiento subpíxel.
2. Resolver pose de cámara con las 16 esquinas de las cuatro referencias medidas
   (IPPE e iterativo como alternativa para la vista vertical); verificar reproyección
   del quinto marcador sin incluirlo en el ajuste.
3. Desdistorsionar los rayos de las esquinas del 5 y 6 e intersectarlos con sus planos
   de altura medida. Verificar tamaño y forma para detectar inconsistencias grandes.
4. Obtener posición y yaw del montaje del brazo a partir del marcador de base y su offset conocido.
5. Aplicar el offset de agarre del 5 y transformar el resultado al montaje del brazo:
   `p_brazo = R_mundo_brazo.T @ (p_agarre_mundo - origen_brazo_mundo)`.

`grasp_point_arm_mm` es el destino cartesiano para una futura etapa de cinemática inversa.
`target_yaw_arm_deg` describe orientación en el plano; **no es directamente el servo Y**,
que en este brazo corresponde a roll de muñeca. La visión no cambia los cinco ejes
B/H/C/P/Y ni G (garra). Lecturas de articulaciones y longitudes entran en la posterior
planificación/IK, no son necesarias para localizar la pieza respecto al montaje fijo.

La integración ejecuta captura/procesamiento y planificación en `VisionWorker`, usa la IK
existente y ejecuta un comando incremental por tick de UI. `scan_once` sigue siendo síncrono
y **no se llama desde el hilo de la UI o el bucle del mando**. La percepción conserva su
independencia de motores y serial; el controlador decide los movimientos y la capa hardware los envía.
Los tiempos de frame son de recepción monotónica del lector, no sincronización de exposición
del sensor; la latencia real de cámara y enlace debe medirse en la prueba física.

## Pruebas reproducibles y límites

```powershell
python -B -m pytest src/vision/tests -q -p no:cacheprovider --basetemp=src/vision/.test-tmp
python -B -m pytest tests/test_vision_integration.py tests/test_manual_control.py tests/test_serial_telemetry.py -q -p no:cacheprovider
```

Las pruebas usan geometría sintética conocida, detección real de ArUco en imágenes renderizadas,
calibración desde tableros renderizados, distorsión, alturas, chasis trasladado/girado,
cámara vertical, oclusiones, quinta referencia incorrecta y sesiones con captura simulada.
No abren cámaras ni conectan hardware. No sustituyen fotos reales, medidas de montaje ni
verificación del error físico con regla en varios puntos de la pista.

Fuentes de las convenciones y APIs: [calibración de cámara de OpenCV](https://legacy-docs.opencv.org/4.x/d4/d94/tutorial_camera_calibration.html),
[calibración con ArUco](https://legacy-docs.opencv.org/4.x/da/d13/tutorial_aruco_calibration.html),
[solvePnP y transformaciones de pose](https://legacy-docs.opencv.org/4.x/d5/d1f/calib3d_solvePnP.html),
[detección y esquinas de ArUco](https://legacy-docs.opencv.org/4.x/d5/dae/tutorial_aruco_detection.html).
Las URL de video usan los tiempos de apertura/lectura del backend FFmpeg descritos en
[propiedades de VideoCapture](https://legacy-docs.opencv.org/4.x/d4/d15/group__videoio__flags__base.html);
la disponibilidad del video USB depende del puente del teléfono instalado en Windows.
