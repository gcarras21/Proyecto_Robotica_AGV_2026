# Diagnóstico del AGV en pista

Muestras: 365. Con orden correlacionada por ID: 188.

Este informe observa; no modifica el control ni demuestra una causa eléctrica.
Corriente, voltaje y torque: **no medidos**. RPM es magnitud del encoder de un canal.
Los encoders no confirman la dirección real, deslizamiento ni desplazamiento del chasis.

| Rueda | PWM máximo observado | RPM máxima | Ventanas con PWM alto sin pulsos sostenidos |
| --- | --- | --- | --- |
| FL | 153/255 | 400.0 | 0 |
| FR | 153/255 | 215140.0 | 0 |
| RL | 151/255 | 96638.0 | 0 |
| RR | 153/255 | 19050.0 | 0 |

Límites aplicados observados: 60%.
Identificadores de arranque observados: 11.

## Momentos para revisar

- 0.69 s; reposo: faltan muestras completas
- 1.78 s; reposo: faltan muestras completas
- 2.22 s; reposo: faltan muestras completas
- 2.66 s; reposo: faltan muestras completas
- 3.31 s; reposo: faltan muestras completas
- 3.97 s; reposo: faltan muestras completas
- 5.61 s; reposo: faltan muestras completas
- 6.81 s; reposo: faltan muestras completas
- 7.14 s; reposo: faltan muestras completas
- 7.47 s; reposo: faltan muestras completas
- 7.91 s; reposo: faltan muestras completas
- 8.56 s; reposo: faltan muestras completas
- 9.00 s; reposo: faltan muestras completas
- 9.44 s; reposo: faltan muestras completas
- 9.88 s; reposo: faltan muestras completas
- 10.20 s; reposo: faltan muestras completas
- 10.42 s; reposo: faltan muestras completas
- 10.75 s; reposo: faltan muestras completas
- 11.19 s; reposo: faltan muestras completas
- 11.95 s; reposo: faltan muestras completas
- 13.27 s; reposo: faltan muestras completas
- 13.81 s; reposo: faltan muestras completas
- 14.47 s; reposo: faltan muestras completas
- 15.12 s; atras: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 15.56 s; reposo: ventana con rampa PWM; faltan muestras completas
- 16.11 s; atras: ventana con rampa PWM; faltan muestras completas
- 16.88 s; atras: ventana con rampa PWM; faltan muestras completas
- 17.53 s; atras: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 17.86 s; atras: ventana con rampa PWM; faltan muestras completas
- 18.30 s; atras: ventana con rampa PWM; faltan muestras completas
- 18.52 s; atras: faltan muestras completas
- 19.06 s; reposo: faltan muestras completas
- 19.61 s; reposo: faltan muestras completas
- 22.34 s; reposo: faltan muestras completas
- 22.56 s; reposo: faltan muestras completas
- 23.11 s; reposo: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 23.33 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 23.77 s; reposo: ventana con rampa PWM; faltan muestras completas
- 24.53 s; reposo: faltan muestras completas
- 25.95 s; reposo: faltan muestras completas
- 26.39 s; reposo: faltan muestras completas
- 27.16 s; reposo: faltan muestras completas
- 28.36 s; reposo: ventana con cambio de orden o inicial; faltan muestras completas
- 29.23 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 29.56 s; reposo: ventana con rampa PWM; faltan muestras completas
- 30.11 s; adelante+lateral_derecha+giro_derecha: ventana con rampa PWM; faltan muestras completas
- 30.55 s; adelante+giro_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 31.20 s; adelante+giro_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 32.19 s; adelante: ventana con rampa PWM; faltan muestras completas
- 32.62 s; adelante+giro_derecha: ventana con rampa PWM; faltan muestras completas
- 32.95 s; adelante+giro_derecha: ventana con rampa PWM; faltan muestras completas
- 33.72 s; reposo: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 34.59 s; atras+giro_derecha: ventana con rampa PWM; faltan muestras completas
- 35.03 s; atras+giro_derecha: ventana con rampa PWM; faltan muestras completas
- 35.80 s; adelante+giro_izquierda: ventana con rampa PWM; faltan muestras completas
- 36.12 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 37.00 s; giro_derecha: ventana con rampa PWM; faltan muestras completas
- 38.64 s; giro_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 39.08 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 39.62 s; adelante: ventana con rampa PWM; faltan muestras completas
- 40.17 s; adelante: ventana con rampa PWM; faltan muestras completas
- 40.50 s; reposo: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 40.83 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 44.66 s; reposo: faltan muestras completas
- 48.92 s; atras: ventana con rampa PWM; faltan muestras completas
- 74.95 s; reposo: faltan muestras completas
- 75.39 s; reposo: faltan muestras completas
- 75.83 s; adelante: ventana con rampa PWM; faltan muestras completas
- 86.88 s; reposo: faltan muestras completas
- 87.53 s; reposo: faltan muestras completas
- 88.52 s; reposo: faltan muestras completas
- 88.95 s; reposo: faltan muestras completas
- 89.28 s; reposo: faltan muestras completas
- 90.05 s; reposo: faltan muestras completas
- 90.81 s; reposo: faltan muestras completas
- 102.84 s; reposo: faltan muestras completas
- 103.50 s; giro_izquierda: ventana con rampa PWM; faltan muestras completas
- 111.92 s; reposo: faltan muestras completas
- 112.36 s; reposo: faltan muestras completas
- 113.34 s; reposo: faltan muestras completas
- 114.11 s; reposo: faltan muestras completas
- 114.77 s; reposo: faltan muestras completas
- 115.42 s; reposo: faltan muestras completas
- 121.22 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 125.48 s; reposo: faltan muestras completas
- 125.81 s; reposo: faltan muestras completas
El ESP32 informa BROWNOUT como motivo de su último arranque. Puede ser previo a esta sesión; no es un voltímetro.

## Marcas del operador

Sin marcas.

## Qué probar después según el registro

- Si arranca solo con PWM mayor y responde bien después: calibrar mínimo PWM por rueda o ensayar un impulso de arranque breve; aún no se aplicó ninguno.
- Si las RPM son desiguales con órdenes proporcionales: revisar correspondencia motor/encoder y después ajustar compensación por rueda y rampa.
- PWM alto sin pulsos puede significar carga, rozamiento, alimentación, motor o encoder. Comparar la misma orden con el carro vacío y cargado.
- Si llega a 255/255 y no gira, el software ya no tiene margen de PWM; hace falta identificar el límite físico. No permite deducir amperios ni voltios.
- Revisar ventanas de cambios, muestras perdidas y órdenes sin ID antes de interpretar falta de respuesta como falta de fuerza.

Los eventos completos y los datos crudos siguen en eventos.csv y muestras.csv. Cada encoder usa el CPR que declara el firmware, no el valor histórico del simulador.

![Órdenes, PWM y RPM durante la sesión](graficas.png)
