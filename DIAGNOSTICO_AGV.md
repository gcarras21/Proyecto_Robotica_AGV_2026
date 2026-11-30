# Diagnóstico del AGV durante conducción en pista

Esta revisión **solo mide y registra**. Iniciar/finalizar el diagnóstico no
cambia PWM, rampas, ganancias, permisos ni la asignación de los mandos. No añade
watchdogs, condiciones de bloqueo ni paros por falta de pulsos. A y X conservan
sus funciones. Los paros y el timeout de enlace que ya tenía el proyecto no se
modificaron.

## ¿Se puede conseguir más torque por código?

Se puede aprovechar el margen de PWM que todavía no se esté usando: calibrar
el mínimo necesario para arrancar cada rueda, probar un impulso breve de
arranque, ajustar la rampa o la compensación por encoders. Son posibles cambios
**después de observar la prueba**; no se aplicaron durante este diagnóstico.

El código no puede crear corriente ni voltaje adicionales. Si el puente ya
aplica PWM 255/255 y el motor no vence la carga, no queda margen de PWM. El
torque disponible depende del motor, su reductora, alimentación y puente. El
fabricante [Pololu explica la relación entre carga, corriente y alimentación
de motores DC](https://www.pololu.com/docs/0J73/4.1). El [datasheet del TB6612FNG
de Toshiba](https://toshiba.semicon-storage.com/info/TB6612FNG_datasheet_en_20141001.pdf?did=10660&prodName=TB6612FNG)
describe los límites y las protecciones internas del puente; el PWM no elimina
esos límites.

## Qué se observa y qué no se puede deducir

| Dato | Procedencia y significado |
| --- | --- |
| RT, LT, stick izquierdo X, stick derecho X/Y | Lectura del mando en PC, guardada junto con las órdenes enviadas |
| Intención: avance/reversa, giro, lateral, combinaciones | Orden del modelo antes del transporte |
| Orden enviada e ID | Trama que la PC pudo escribir al USB; aún no confirma llegada al AGV |
| Orden recibida e ID | El ESP32 repite la orden que aceptó, permitiendo unirla con la enviada |
| Objetivo de cada rueda (%) | Mezcla Mecanum que realmente calculó el receptor |
| PWM firmado y ajuste Trim | Salida lógica del firmware, antes de las inversiones eléctricas por rueda |
| Pulsos de cada encoder y ventana en ms | Conteo independiente de la ventana del controlador de motores |
| RPM magnitud | Pulsos × 60000 / (CPR × ms); usa el CPR declarado por el firmware |
| Edad de orden, muestras incompletas y pérdidas de cola/radio | Indicios de problemas de comunicación o de cobertura del registro |
| Motivo del último arranque del ESP32 | Puede informar BROWNOUT, según el ESP32; no mide la tensión de batería |
| Corriente, voltaje, torque | **No medidos: no hay sensores para estos datos** |
| Dirección real, movimiento del chasis y deslizamiento | **No medidos** por estos encoders de un canal |

Un PWM alto sin pulsos es compatible con carga, rozamiento, alimentación
insuficiente, motor que no arranca o encoder que no entrega señal. No permite
decir cuántos amperios faltan ni cuál es el voltaje real. Si las ruedas giran
pero el chasis no se mueve, los encoders solos no distinguen patinaje, montaje
de rodillos o contacto deficiente; marcarlo visualmente durante la prueba.

El código actual declara **20 pulsos por vuelta** en el receptor. El histórico
330 del simulador no se utiliza para este diagnóstico. Confirmar físicamente
el número de pulsos por vuelta del eje que se quiera expresar en RPM; hasta
entonces, los pulsos y el intervalo son el dato directo y la escala RPM es
la declarada por el firmware.

## Preparación

1. Actualizar el proyecto de la PC y reiniciar `python main_qt.py`.
2. Cargar **solo al ESP32 del carrito** el sketch actualizado
   `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino`, manteniendo a su lado
   `espnow_protocol.h`, `mecanum_control.h` y **`agv_diagnostics.h`**.
   La versión de diagnóstico es `2026-11-29-D1`.
3. Usar el Maestro ESP-NOW y el enlace UART al brazo como ya estaban. No hace
   falta cargar firmware del brazo ni cambiar el Maestro para esta versión.
4. Conectar hardware desde la interfaz. El registro puede iniciarse también
   antes de conectar; en ese caso guardará intenciones y mostrará que faltan
   lecturas hasta recibir telemetría.

## Prueba en pista con el mando

En la pestaña **AGV & Odometría**, el panel **Diagnóstico en pista · Solo
lectura** está debajo de los controles direccionales; desplazar el panel si
no cabe en pantalla.

1. Pulsar **Iniciar registro**. Continuar conduciendo con el mando habitual.
   El diagnóstico no cambia la habilitación ni exige una nueva postura de
   sticks. La conexión hardware conserva su requisito de neutro preexistente.
2. Hacer tramos separados, sosteniendo cada entrada unos segundos para poder
   distinguir el arranque y la respuesta estable: RT, LT, giro a ambos lados,
   lateral a ambos lados. Después probar las combinaciones que fallen.
3. Repetir la misma secuencia con carga menor y con la carga habitual, en el
   mismo suelo. Identificar las condiciones en las marcas del operador.
4. Cuando ocurra algo visible, escribir por ejemplo “no arrancó con RT”,
   “rueda trasera derecha quieta”, “giró cuando pedí lateral” o “con carga” y
   pulsar **Marcar evento**. La marca no ejecuta una orden de movimiento.
5. Mirar la tabla en vivo: objetivo %, PWM, RPM magnitud, pulsos y Trim de
   FL/FR/RL/RR. Si falta telemetría, se borran los números viejos y se indica
   “sin datos frescos”; esto **no detiene ni limita el mando**.
6. Pulsar **Finalizar registro**. Solo termina la captura: pueden seguir
   conduciendo. El CSV se cierra y el informe/gráfica se generan en un hilo
   separado. Esperar a que indique “registro finalizado” antes de cerrar la
   aplicación si se quiere revisar de inmediato el informe.
7. Pulsar **Abrir carpeta** para ver los archivos.

Los archivos se vacían a disco al menos cada medio segundo mientras hay datos.
Codex puede leerlos durante la prueba desde la misma computadora, sin abrir un
segundo puerto COM ni competir con la aplicación por la conexión al robot.
La vista y el informe no sustituyen la observación del movimiento en pista.

## Archivos de cada sesión

Se crean en `diagnosticos_agv/AAAA-MM-DD_HH-MM-SS_microsegundos/` dentro del
proyecto. Están ignorados por Git: los datos de las pruebas no se suben al
repositorio por el protocolo de colaboración.

| Archivo | Contenido |
| --- | --- |
| `muestras.csv` | Una fila por muestra completa: orden, ID, ventana, PWM, objetivos, Trim y encoders de cuatro ruedas |
| `eventos.csv` | Intenciones, intentos de envío USB, tramas recibidas sin reinterpretar y marcas del operador |
| `sesion.json` | Configuración, unidades, sensores ausentes y número de eventos descartados por el escritor |
| `informe.md` | Resumen, momentos para revisar y posibles pruebas posteriores |
| `graficas.png` | Órdenes recibidas, PWM aplicado y RPM frente al tiempo |

Para reconstruir el informe sin volver a conducir:

```powershell
python -m src.diagnostics.agv_diagnostics "diagnosticos_agv\NOMBRE_DE_SESION"
```

## Interpretación y límites temporales

- La telemetría extendida se captura cada 150 ms. El PWM/Trim es el del instante
  de captura; los pulsos cubren la ventana indicada. No son una medida continua
  de corriente ni un osciloscopio de PWM.
- La muestra inicial no tiene una ventana previa y su RPM queda vacía, no en
  cero. Cambios de orden dentro de una ventana quedan señalados y se excluyen
  del indicio sostenido de falta de pulsos.
- Un único intervalo de cero pulsos puede ser normal a bajas RPM. El indicio
  “PWM alto sin pulsos sostenidos” necesita 900 ms consecutivos de ventanas
  estables, objetivo de al menos 25%, PWM de al menos 180/255 y orden fresca.
  **Solo añade texto al registro. No llama a ninguna función de freno.**
- “Respuesta desigual” compara RPM magnitud dividida por el porcentaje objetivo
  de las ruedas activas, no exige las mismas RPM en una maniobra combinada.
- La diferencia de tiempo entre envío y recepción en PC incluye espera hasta
  la muestra y envío de telemetría. No es latencia de radio de una sola vía;
  PC y ESP32 no tienen sus relojes sincronizados.
- Si faltan partes, no se rellenan con ceros ni se asume motor parado. Si hay
  firmware anterior, se guardan PWM/RPM básicos como datos **sin correlación**.
- BROWNOUT es el motivo del último arranque, que pudo ser anterior a la sesión.
  [Espressif documenta esta lectura](https://docs.espressif.com/projects/esp-idf/en/stable/esp32/api-reference/system/misc_system_api.html).
  No confirma una caída de la batería del motor ni su magnitud.
- Corriente y voltaje permanecen vacíos, nunca calculados a partir de PWM/RPM.

## Cómo conserva la conducción

El observador no importa clases de motor, serial ni mandos y no puede emitir
órdenes. La escritura usa una cola con inserción no bloqueante y un hilo de
disco. Si se llena la cola o falla el disco, se pierden eventos de diagnóstico,
se muestra el error y las órdenes del mando siguen su ruta habitual.

El receptor separa la telemetría en tres paquetes de hasta 127 caracteres,
unidos por número de muestra; los transmite espaciados sin `delay` y después
de procesar el control. Activar/desactivar solo cambia el envío de telemetría.
La frecuencia del control y la compensación por encoders se mantienen.

La lectura USB ahora conserva las líneas parciales y consume solo bytes ya
disponibles; enviar comandos del brazo ya no borra el buffer de telemetría.
Durante un registro se agrega un ID opcional al final de `AGV:D`; sus tres
componentes de movimiento y la limitación de frecuencia de envío no cambian.

Las pruebas automatizadas usan datos sintéticos y el C++ real del observador;
no accionan motores ni constituyen una prueba del peso, montaje o alimentación
del carro físico.
