# Diagnóstico del AGV en pista

Muestras: 827. Con orden correlacionada por ID: 654.

Este informe observa; no modifica el control ni demuestra una causa eléctrica.
Corriente, voltaje y torque: **no medidos**. RPM es magnitud del encoder de un canal.
Los encoders no confirman la dirección real, deslizamiento ni desplazamiento del chasis.

| Rueda | PWM máximo observado | RPM máxima | Ventanas con PWM alto sin pulsos sostenidos |
| --- | --- | --- | --- |
| FL | 241/255 | 225.0 | 0 |
| FR | 239/255 | 38625.0 | 0 |
| RL | 242/255 | 340.0 | 0 |
| RR | 242/255 | 9640.0 | 0 |

## Momentos para revisar

- 1.05 s; reposo: faltan muestras completas
- 2.14 s; reposo: faltan muestras completas
- 4.66 s; reposo: faltan muestras completas
- 6.62 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 6.73 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 6.95 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 7.06 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 7.72 s; adelante: faltan muestras completas
- 9.03 s; reposo: faltan muestras completas
- 9.36 s; reposo: faltan muestras completas
- 10.23 s; reposo: faltan muestras completas
- 12.31 s; reposo: faltan muestras completas
- 14.62 s; reposo: faltan muestras completas
- 20.19 s; reposo: faltan muestras completas
- 20.41 s; reposo: faltan muestras completas
- 31.23 s; reposo: faltan muestras completas
- 31.45 s; reposo: faltan muestras completas
- 32.66 s; reposo: faltan muestras completas
- 36.48 s; reposo: faltan muestras completas
- 37.69 s; reposo: faltan muestras completas
- 40.97 s; reposo: faltan muestras completas
- 46.77 s; reposo: faltan muestras completas
- 51.91 s; reposo: faltan muestras completas
- 55.52 s; reposo: faltan muestras completas
- 61.53 s; adelante: ventana con cambio de orden o inicial; faltan muestras completas
- 62.08 s; adelante: faltan muestras completas
- 64.70 s; reposo: faltan muestras completas
- 65.25 s; reposo: faltan muestras completas
- 67.33 s; reposo: faltan muestras completas
- 69.73 s; reposo: faltan muestras completas
- 70.61 s; reposo: faltan muestras completas
- 97.84 s; reposo: ventana con cambio de orden o inicial; faltan muestras completas
- 98.28 s; reposo: faltan muestras completas
- 102.00 s; lateral_izquierda: ventana con cambio de orden o inicial; faltan muestras completas
- 114.80 s; reposo: faltan muestras completas
- 115.67 s; reposo: faltan muestras completas
- 116.22 s; reposo: faltan muestras completas
- 116.88 s; reposo: faltan muestras completas
- 118.08 s; reposo: faltan muestras completas
- 121.25 s; reposo: faltan muestras completas
- 140.50 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 140.83 s; adelante: ventana con cambio de orden o inicial; faltan muestras completas
- 141.81 s; adelante: faltan muestras completas
- 148.70 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 148.92 s; adelante: respuesta desigual entre ruedas segun sus objetivos
El ESP32 informa BROWNOUT como motivo de su último arranque. Puede ser previo a esta sesión; no es un voltímetro.

## Marcas del operador

- 48.61 s: Estaba apretando el boton de retroceder y no retrocedia 
- 76.00 s: Intente girar hacia la derecha y no gira 
- 96.36 s: los joysticks estan invertidos y le cuesta

## Qué probar después según el registro

- Si arranca solo con PWM mayor y responde bien después: calibrar mínimo PWM por rueda o ensayar un impulso de arranque breve; aún no se aplicó ninguno.
- Si las RPM son desiguales con órdenes proporcionales: revisar correspondencia motor/encoder y después ajustar compensación por rueda y rampa.
- PWM alto sin pulsos puede significar carga, rozamiento, alimentación, motor o encoder. Comparar la misma orden con el carro vacío y cargado.
- Si llega a 255/255 y no gira, el software ya no tiene margen de PWM; hace falta identificar el límite físico. No permite deducir amperios ni voltios.
- Revisar ventanas de cambios, muestras perdidas y órdenes sin ID antes de interpretar falta de respuesta como falta de fuerza.

Los eventos completos y los datos crudos siguen en eventos.csv y muestras.csv. Cada encoder usa el CPR que declara el firmware, no el valor histórico del simulador.

![Órdenes, PWM y RPM durante la sesión](graficas.png)
