# Control manual del brazo: mando y coordenadas

Esta guía describe el control manual. La visión y Pick & Place quedan fuera
de esta revisión; el botón A del mando asignado al AGV no inicia visión.

## Ejecutar y elegir la interfaz

- `python main_qt.py`: interfaz industrial PyQt6, recomendada para trabajar.
- `python main.py` o `python src/ui/app.py`: interfaz anterior CustomTkinter.
- Instalar primero `requirements.txt` en el entorno Python utilizado.
- Las dos interfaces usan la misma cinemática, límites y tabla de calibración.
- El hardware solo se conecta al pulsar su botón de conexión. Para probar el
  modelo matemático y los controles gráficos no hace falta conectar el robot.

## Organización del código

| Archivo | Responsabilidad en control manual |
| --- | --- |
| `config.py` | Límites B/H/C/P/Y/G y tablas separadas de calibración de servos y steppers |
| `src/hardware/joint_calibration.py` | Conversión compartida de órdenes y telemetría entre modelo y firmware |
| `src/core/kinematics.py` | Geometría física, FK, ramas de IK, validación y pasos cartesianos del mando |
| `src/core/path_planner.py` | RRT en cuatro articulaciones e interpolación de trayectorias |
| `src/ui/qt/workers/gamepad_worker.py` | Lectura XInput, asignación de mandos, botones, permisos y señales Qt |
| `src/ui/qt/main_window.py` | Conecta las señales y botones con el modelo, visor y transporte del brazo |
| `src/hardware/serial_manager.py` | Puerto USB y comandos `B:...`, `H:...`, `C:...`, `P:...`, `Y:...`, `G:...` |
| `src/ui/gui_pendant.py` | Interfaz anterior, con lectura XInput y animación Tk |
| `src/controllers/arm_controller.py`, `dual_operator_controller.py`, `src/core/robot_state.py` | API modular anterior; usa `SerialBridge`, cuyo protocolo físico es de tres articulaciones. No es el transporte utilizado por los dos pendants completos. |

## Convenciones del modelo

- El brazo tiene **cinco grados de libertad**: B (base), H (hombro), C (codo),
  P (muñeca Pitch) e Y (muñeca Roll). G es el gripper; su apertura/cierre no
  añade un grado de libertad a la pose del brazo.
- IK resuelve las cuatro articulaciones que determinan XYZ y Pitch. Roll se
  solicita y ejecuta también, como quinto eje axial independiente del TCP.
- Unidades: posición en **milímetros** y ángulos en **grados**.
- Coordenadas del brazo respecto a su base; no son coordenadas globales de la arena.
- B = 0° apunta hacia +X. La base admite −180° a +180°.
- H aumenta hacia abajo. El codo efectivo está desplazado por la geometría
  del hombro en L: `theta_hombro = 180° - H - atan2(120, 60)`.
- La convención conservada del proyecto define la orientación absoluta del
  antebrazo como `90° - C`, independiente de H. Debe contrastarse con el
  acoplamiento mecánico real antes de cambiar la calibración del equipo.
- P es relativo al antebrazo: `pitch_TCP = 90° - C - P`.
- Y representa **Roll**, el giro axial de la muñeca; no es otro giro horizontal
  independiente de la base. `90°` es el centro. Algunos identificadores
  internos conservan el nombre histórico `yaw` por compatibilidad.
- Garra G: 35° cerrada y 120° abierta, según `JOINT_LIMITS` actual.
- Home usa las posiciones `init` de `JOINT_LIMITS`: B=0, H=90, C=0, P=90,
  Y=90, G=35. Su TCP en el modelo es (230, 0, 242) mm y pitch=0°.

## Mando asignado al brazo

| Entrada | Acción |
| --- | --- |
| Stick izquierdo, arriba/abajo | Avanzar/retroceder radialmente, siguiendo hacia donde apunta la base |
| Stick izquierdo, izquierda/derecha | Girar directamente la base en ambos sentidos; no es una traslación Y global |
| Stick derecho, arriba/abajo | Subir/bajar TCP en Z |
| Stick derecho horizontal | Sin acción asignada |
| D-Pad arriba/abajo | Subir/bajar orientación de muñeca: disminuir/aumentar P; cambia también la posición del TCP |
| D-Pad izquierda/derecha | Disminuir/aumentar Roll Y |
| A | Alternar garra abierta/cerrada, una vez por pulsación |
| X | Volver a Home, una vez por pulsación |
| B, Y, bumpers y gatillos | Sin acción del brazo asignada |

El stick izquierdo prioriza su eje dominante. En PyQt6, el giro máximo pedido es 1.5° por ciclo (~30 Hz); se respetan los topes de −180° y +180° sin envolver de un extremo al otro. Se conserva el pitch cartesiano
durante el desplazamiento XYZ. Tras mover la muñeca, un slider, un preset o
Home, el siguiente paso parte de la FK de esa nueva postura.

El mando pide pasos pequeños. Si un paso se acerca a un límite, se intenta
una fracción menor. Se rechazan cambios que necesiten saltos mayores de 8°
en cualquier articulación por ciclo. Los objetivos rechazados no se acumulan.

## Asignación y mando del AGV

Con dos mandos, uno se asigna al AGV y otro al brazo. X del AGV alterna el
permiso de las acciones **del mando del brazo**, incluidas garra y Home.
Los botones locales de la interfaz siguen siendo controles locales.

Con un mando, «Intercambiar roles» alterna entre AGV y brazo. El mismo mando
nunca ocupa ambos roles simultáneamente. En modo de un mando, el brazo queda
autorizado. Las interfaces exigen entradas en neutro tras asignar/reconectar
un mando o intercambiar roles. PyQt6 también lo exige después de E-STOP.

| Entrada del AGV | Acción |
| --- | --- |
| RT / R2 | Avanzar |
| LT / L2 | Retroceder |
| Stick izquierdo horizontal | Girar |
| X | Alternar permiso del mando del brazo |
| A | Reservado para visión; sin acción en este flujo manual |

La ruta actual del AGV actualiza el modelo diferencial y su odometría. La
conducción física de las cuatro ruedas necesita su integración de hardware;
no forma parte de estas correcciones de IK del brazo.

## Botones de coordenadas y articulaciones (PyQt6)

| Control | Comportamiento |
| --- | --- |
| X, Y, Z | Objetivo del TCP respecto a la base del brazo |
| Pitch | Inclinación deseada del TCP; no es directamente el valor del servo P |
| Roll | Ángulo Y solicitado; se aplica también al ejecutar coordenadas |
| Salto Directo | Resuelve IK y envía la postura sin planificar una trayectoria libre de obstáculos |
| RRT Plan | Resuelve la postura y busca una ruta usando el modelo de colisiones existente |
| Home / Volver a Home | Cancela la trayectoria manual pendiente y aplica las posiciones iniciales |
| Sliders de articulaciones | Control directo; actualiza los objetivos cartesianos y cancela una ruta previa |
| Alternar Garra | Aplica los límites calibrados de apertura/cierre |
| Recto Extendido | H=90°, C=90°, P=0°, Roll=90°; garra alineada con el antebrazo |
| Escuadra Abajo | H=90°, C=180°, P=90°, Roll=90° |
| −10°, −1°, +1°, +10° de hombro | Ajuste articular dentro de sus límites; resincroniza la FK |
| Energizar / Desenergizar | Envía `STEP_EN`; no mide ni recalibra la posición física |
| Fijar Home del sensor | Solicita `SET_HOME`; actualiza H=90° solo tras confirmación del ESP32 y sin energizar automáticamente |
| Rearmar sensor del hombro | Envía `REARM_H` tras recuperar una lectura válida; sincroniza la postura medida y requiere sticks en neutro |
| Invertir lazo H (avanzado) | Cambia motor y encoder en NVS. No usar para corregir este montaje: el perfil del PC ya invierte H; exige steppers desenergizados |
| E-STOP | Cancela la ruta manual, bloquea nuevas órdenes y envía `STOP` si hay conexión |
| Rearmar control | Habilita las entradas sin repetir la ruta ni energizar automáticamente los steppers |

Después de rearmar: soltar botones, centrar sticks y usar el botón de
energización cuando corresponda. `STOP` depende de lo implementado por el
firmware conectado; no equivale a cortar físicamente la alimentación de servos.

## Correcciones de IK y criterios de aceptación

1. Se evalúan ambas ramas del codo y ambos signos del radio del TCP. Se elige
   la solución más próxima a B/H/C/P actuales, conservando la rama al mantener
   una pose. En el eje de la base se conserva su orientación de referencia.
2. Se respetan estrictamente los límites configurados. Solo se ajustan errores
   numéricos de coma flotante del orden de `1e-7`, no márgenes mecánicos de ±2°.
3. La solución numérica DLS solo se acepta después de comprobar con FK tanto
   posición (máximo 1 mm) como pitch (máximo 2°). Un pitch inalcanzable se informa
   como fallo; no se sustituye silenciosamente por otra orientación.
4. Los ángulos del modelo conservan decimales. Sliders y comandos físicos se
   redondean únicamente al presentarlos o transportarlos, usando la calibración
   de `config.py`. El redondeo del slider no vuelve a escribir la solución.
5. RRT admite base negativa e interpola la ejecución con pasos de hasta 2°
   por articulación, incluido Roll. Una nueva acción manual cancela la ruta
   anterior; E-STOP impide que los callbacks pendientes vuelvan a mover el brazo.

La tolerancia de IK corresponde al **modelo matemático**. La resolución del
protocolo, calibración, holgura, carga y montaje pueden producir diferencias
físicas mayores. El visor muestra FK del estado ordenado; no es una medición
completa de todos los ejes. La telemetría del AS5600 del hombro se muestra aparte.
Los límites de colisión de RRT son los del detector existente; no certifican
ausencia de autocolisiones o contacto con todo el chasis real.

## Verificación sin hardware

Desde la raíz del repositorio y con sus dependencias instaladas:

```powershell
python -m pytest -q
python tests/run_tests.py
```

Las pruebas simulan XInput y el transporte serial, usan widgets Qt fuera de
pantalla y comprueban round trips FK/IK, continuidad, límites, rechazo de
orientaciones erróneas, coordenadas, Roll, permisos, botones y cancelación de
rutas. No abren cámara ni puertos físicos, ni validan la precisión del robot real.

## Sentidos físicos de hombro y Pitch

La cinemática conserva sus convenciones. La calibración compartida de hardware
refleja los dos ejes que se reportaron invertidos, manteniendo su centro de 90°:

| Ángulo del modelo | Objetivo H del firmware (NEMA17) | Comando P del servo |
| --- | --- | --- |
| 0° | 180° | 180° |
| 87° | 93° | 93° |
| 90° | 90° | 90° |
| 93° | 87° | 87° |
| 180° | 0° | 0° |

H es un objetivo angular de lazo cerrado, no PWM de servo. La lectura del
AS5600 se convierte de vuelta al marco del modelo para mostrarla correctamente.
No se cambian pasos por grado, cables, DIR ni polaridad del encoder. Usar además
`INV_DIR` para la misma corrección produciría una segunda inversión. La tabla de
Pitch vive en `calibracion_brazo.json`, con el respaldo equivalente en `config.py`.

## AS5600: filtrado, fallos y recuperación

El firmware de este montaje está en
`codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino`, con
`shoulder_feedback.h` a su lado. Para activar el filtro y la recuperación hay
que cargar **esta carpeta actualizada** al ESP32. Actualizar únicamente Python
corrige mando y calibración, pero no cambia el programa que ya está en la placa.

Cambios del firmware:

- Mediana circular de 5 muestras para picos aislados y EMA adaptativa: alpha
  0.04 en reposo y 0.18 en movimiento. Trata correctamente el cruce 359°/0°.
- Banda muerta con histéresis: necesita más de 2.5° de error para arrancar y
  se detiene a 1°. Es una decisión para reducir hunting; no garantiza precisión
  física de 1 mm cuando el sensor está ruidoso.
- Muestreo continuo aun con drivers desenergizados, imán ausente o fallo previo.
  Se necesitan cinco muestras buenas para volver a considerar válida la lectura.
- Verifica el bit de detección del imán y la longitud de cada transacción I2C.
  No reutiliza el estado de una lectura vieja ni reemplaza errores por 90°.
- I2C a 100 kHz con timeout de 5 ms. Tras errores repetidos reinicializa el bus,
  a intervalos de al menos 500 ms, sin reiniciar todo el ESP32.
- Si desaparece el sensor, faltan muestras frescas durante más de 100 ms, el
  error diverge o el encoder no registra giro tras los pasos emitidos, se bloquean
  los pasos del hombro. No pasa automáticamente a lazo abierto ni reintenta
  continuamente el mismo movimiento fallido.
- Al recuperar lectura estable, **Rearmar sensor del hombro** permite continuar.
  El firmware retiene la postura medida y desecha el objetivo anterior. El PC
  sincroniza H con esa lectura; el rearme no energiza motores ni reproduce rutas.
- Home del sensor se guarda solo con lectura válida; calibrar el hombro no
  redefine a escondidas la referencia de la base.

Telemetría extendida, compatible con el prefijo anterior:

```text
TEL:H:100.00:T:100.00:M:1:VALID:1:FAULT:NONE:CALIB:1
```

H y T en esta trama son grados del firmware; con este perfil el PC muestra 80°.
M: 0 sin imán, 1 correcto, 2 débil, 3 fuerte. VALID=0 significa que el número H
es el último valor conocido y no una medida actual fiable. FAULT distingue
NO_MAGNET, I2C, STALE, JUMP, STALLED, DIVERGENCE y HOME_REQUIRED.

El filtro reduce ruido de una señal existente. No puede recuperar información
angular si el campo magnético deja de ser detectable. El fabricante describe
esta condición mediante MD=0 en el registro STATUS ([datasheet AS5600](https://cdn-learn.adafruit.com/assets/assets/000/138/130/original/Magnetic_Rotary_Position_Sensor_AS5600_Datasheet.pdf?1751470027=)).
Si persiste NO_MAGNET, hay que lograr detección física estable; si aparece I2C,
revisar alimentación, masa y conexión del bus. No debe usarse el filtro para
ocultar una señal ausente.

### Aplicación y comprobación en banco

1. Actualizar el repositorio en la computadora de operación y cerrar/reabrir
   `main_qt.py`. Los archivos de Python cargados por una ventana abierta no se
   actualizan con un pull.
2. Abrir en Arduino IDE el sketch `Pruebas_Brazo.ino` actualizado, conservando
   `shoulder_feedback.h` en la misma carpeta. Usar la placa ESP32 correspondiente
   y la biblioteca ESP32Servo. Cargarlo a la placa, después de cerrar la conexión
   serial de la aplicación. El puerto trabaja a 115200 baudios.
3. Con el brazo sin carga y sostenido/apoyado, comprobar que la lectura es válida
   y el imán se detecta. No corregir el sentido con `INV_DIR` además del perfil
   de calibración del PC. Las calibraciones NVS previas se conservan.
4. Desde una postura Home conocida, probar movimientos pequeños: H 90→87 debe
   subir el hombro y H 90→93 bajarlo. P 90→87 debe subir la punta y P 90→93 bajarla.
   Los 3° superan la nueva banda muerta de arranque; un paso aislado de 1° puede
   no producir movimiento físico inmediato.
5. Probar el stick horizontal desde ambos lados del centro. B debe atravesar 0°
   en los dos sentidos sin modificar H/C/P para un giro puro.
6. Si vuelve la señal después de un fallo, pulsar **Rearmar sensor del hombro**
   y centrar sticks. Si nunca llega una lectura válida, no repetir movimientos:
   identificar el mensaje NO_MAGNET, I2C o STALLED antes de actuar físicamente.

No se ha cargado automáticamente firmware ni se ha movido el brazo durante las
pruebas de desarrollo. El filtro se prueba ejecutando su C++ real en PC; la
validación de banco sigue siendo necesaria para confirmar ruido y montaje.
