# Plan de corrección por peso del AGV

**Estado: propuesta para revisión del equipo. Implementación pendiente.**

**Fecha de publicación: 30 de noviembre de 2026.**

Este documento reúne el plan de control ajustable de PWM y arranque progresivo
para conducir el AGV con carga. Su publicación es únicamente documental y no
constituye autorización para implementar los cambios descritos.

## 1. Objetivo y decisiones acordadas

Añadir un ajuste que permita encontrar una conducción estable con el brazo
montado, conservando el manejo que ya funciona bien sin carga.

| Ajuste | Propuesta |
| --- | --- |
| Control principal | Un slider **«PWM máximo del carrito»**, de 0 a 100%, en pasos de 1% |
| Valor inicial | **60%**, equivalente a un techo de **153/255** |
| Arranque progresivo | Rampa fija inicial de **600 ms** desde cero hasta el techo |
| Corrección por encoders | Activa por defecto, con interruptor para comparar encendida/apagada |
| Persistencia | Cada sesión comienza nuevamente en 60%; no recuerda un 100% anterior |
| Diagnóstico | Mantener registro de órdenes, PWM, encoders y reinicios |

El 60% y los 600 ms son **valores iniciales de ensayo**, no valores ya validados
para su carga. El porcentaje representa duty cycle máximo, no porcentaje de
velocidad, torque o corriente.

Se conservarán RT/LT, ambos sticks, A/X y el control del brazo. No se añadirán
watchdogs, bloqueos por encoders ni paradas automáticas nuevas.

## 2. Interfaz y uso durante la conducción

Añadir una tarjeta encima de los controles direccionales de la pestaña
**AGV & Odometría**, con:

- Slider y etiqueta: **«PWM máximo: 60% — 153/255»**.
- Indicador separado del valor **solicitado** y del **confirmado por el ESP32**.
- Texto fijo: **«Arranque progresivo: 600 ms»**.
- Casilla **«Aplicar corrección por encoders»**, inicialmente activada.

El ajuste se podrá cambiar mientras conducen:

- Bajar el límite hará que el ESP32 cumpla el nuevo techo inmediatamente después
  de recibirlo.
- Subirlo permitirá aumentar la salida mediante la rampa, sin un salto brusco.
- **0% será una orden explícita del usuario de dejar las ruedas sin PWM**.
- **100% permitirá toda la salida disponible**, conservando el arranque progresivo.

La simulación reflejará una aproximación lineal del límite y la rampa sobre las
velocidades nominales. Seguirá identificada como estimación; el PWM real será
el confirmado por el receptor.

## 3. Comportamiento del ESP32 y comunicación

### Conversión proporcional y techo real

El cambio se hará en el ESP32 del carrito. Cambiar solamente la escala de
velocidad de la PC podría seguir produciendo PWM completo con el gatillo a fondo.

La conversión utilizará todo el recorrido del mando:

- Un gatillo a la mitad seguirá solicitando menos PWM que uno a fondo.
- El máximo de la curva se ajustará al techo elegido; no se limitará simplemente
  recortando toda la mitad superior del gatillo.
- Se conservará inicialmente el mínimo nominal actual de 55, reducido cuando sea
  necesario para que nunca supere el techo solicitado.
- Después de sumar la corrección de encoders, se aplicará un **límite conjunto a
  las cuatro ruedas**, escalándolas con el mismo factor cuando alguna exceda el techo.
- Ningún mínimo, corrección ni redondeo podrá superar ese límite.

Las pruebas individuales `AGV:W` también respetarán el techo. Mantendrán su pulso
de diagnóstico actual, sin aplicarles la rampa de conducción.

### Rampa sin esperas

La salida tendrá un estado interno con decimales y se actualizará cada **5 ms**,
independientemente del ajuste de encoders de 80 ms.

- Se interpolarán conjuntamente las cuatro salidas hacia sus objetivos.
- La variación máxima corresponderá a recorrer de cero al techo en 600 ms.
- Se limitará el intervalo utilizado por cada actualización a 20 ms para evitar
  saltos tras un retraso del programa.
- Una inversión de sentido pasará primero por PWM cero y luego crecerá en el
  sentido contrario, sin una pausa fija.
- **Soltar las entradas, STOP y E-STOP conservarán su respuesta inmediata**;
  no esperarán la rampa.
- No se utilizarán `delay`, bucles de espera ni confirmaciones que detengan el
  procesamiento del mando.

### Comparación de encoders

Al apagar la corrección, los cuatro valores Trim pasarán a cero; los encoders
continuarán midiéndose y registrándose.

Al reactivarla, el corrector empezará sin correcciones acumuladas. No se cambiarán
en esta versión sus ganancias ni se filtrarán los pulsos crudos: primero queremos
comparar ambas condiciones.

### Configuración confirmada

Mantener intacto el comando de movimiento `AGV:D` y añadir:

```text
AGV:CFG:<limite_pct>,<rampa_ms>,<correccion_0_o_1>
```

El receptor responderá con los ajustes aplicados y su identificador de arranque.
Una configuración inválida conservará la anterior y devolverá un error.

La aplicación agrupará los cambios del slider a un máximo de 10 envíos por
segundo, enviará el valor final al soltarlo y reiterará la configuración vigente
una vez por segundo. Los mensajes de configuración **no renovarán la edad del
comando de movimiento**.

Si falta confirmación o el firmware es antiguo, la interfaz lo indicará sin
bloquear el mando ni afirmar que el techo está aplicado. No será necesario
modificar el Maestro ESP-NOW ni el firmware del brazo.

## 4. Diagnóstico y comprobaciones automáticas

Ampliar el registro para guardar:

- Límite solicitado y límite realmente aplicado.
- Rampa y estado de la corrección de encoders.
- PWM solicitado antes del techo y PWM finalmente aplicado por rueda.
- Estado de rampa y un identificador nuevo por cada arranque del ESP32.

Usar telemetría **D3**, con las partes actuales de orden, ruedas y encoders, más
una parte de configuración. Todas compartirán número de muestra y respetarán
los 127 caracteres disponibles por paquete. Mantener lectura de los registros D2
anteriores, sin rellenar campos ausentes con valores inventados.

La gráfica de PWM mostrará también el techo aplicado. Las ventanas con cambios
de configuración o rampa activa quedarán identificadas. Corriente y voltaje
seguirán como **no medidos**.

Las pruebas deberán verificar:

- Límites de 0%, 60% y 100%, incluidos techos inferiores a 55.
- Proporcionalidad del gatillo y conservación de los patrones Mecanum.
- Techo respetado incluso con Trim de ±45 y pulsos anómalos.
- Arranque progresivo, cambios de sentido y reducción del límite en movimiento.
- Paradas inmediatas y ausencia de reproducción de movimientos antiguos.
- Corrección apagada con Trim cero, conservando los conteos.
- Pérdida de confirmaciones, reinicio del receptor y configuraciones repetidas.
- Compatibilidad con registros anteriores, tamaño de paquetes y controles A/X existentes.

Se ejecutarán las pruebas Python y C++ y la compilación del firmware ESP32 antes
de entregar la implementación.

## 5. Prueba en pista y criterio para elegir el límite

1. Verificar primero el funcionamiento sin brazo y registrar una sesión de referencia.
2. Montar el brazo y comenzar en **60%, rampa de 600 ms y corrección activada**.
3. Probar avance, reversa, giro y lateral por separado, soltando el mando entre
   intentos y marcando cualquier fallo.
4. Repetir exactamente las mismas maniobras y el mismo límite con la corrección
   desactivada. Así aislamos su efecto.
5. Si falta fuerza para arrancar, aumentar manualmente el techo en pasos de
   **5 puntos porcentuales**. Si aparece un reinicio, registrar el resultado y
   volver al último ajuste estable.
6. Validar el ajuste elegido durante **cinco minutos de maniobras representativas
   con carga**, sin reinicios inesperados y con control predecible.

Si retirar el brazo también desconectó sus motores, incluir una comparación con
peso inerte equivalente para separar peso mecánico y consumo eléctrico.

La prueba física determinará el límite operativo. Si no existe un ajuste que
consiga arrancar con carga y mantenga estable la alimentación, se documentará
ese resultado: el software no puede garantizar resolverlo.

La entrega de la futura implementación incluirá la aplicación actualizada, el ZIP
del receptor y una guía de ensayo. Los registros permanecerán fuera de Git.
**La publicación de este plan no implementa ninguna de estas modificaciones.**
