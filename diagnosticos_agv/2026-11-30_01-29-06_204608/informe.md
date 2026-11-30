# Diagnóstico del AGV en pista

Muestras: 2098. Con orden correlacionada por ID: 2097.

Este informe observa; no modifica el control ni demuestra una causa eléctrica.
Corriente, voltaje y torque: **no medidos**. RPM es magnitud del encoder de un canal.
Los encoders no confirman la dirección real, deslizamiento ni desplazamiento del chasis.

| Rueda | PWM máximo observado | RPM máxima | Ventanas con PWM alto sin pulsos sostenidos |
| --- | --- | --- | --- |
| FL | 153/255 | 2400.0 | 1 |
| FR | 153/255 | 572200.0 | 16 |
| RL | 153/255 | 3960.0 | 24 |
| RR | 153/255 | 7620.0 | 4 |

Límites aplicados observados: 30%, 31%, 33%, 35%, 36%, 38%, 39%, 41%, 42%, 43%, 44%, 46%, 47%, 48%, 49%, 50%, 60%.
Identificadores de arranque observados: 1.

## Momentos para revisar

- 1.41 s; reposo: faltan muestras completas
- 1.86 s; reposo: faltan muestras completas
- 3.81 s; reposo: faltan muestras completas
- 4.36 s; reposo: faltan muestras completas
- 4.69 s; reposo: faltan muestras completas
- 9.50 s; reposo: faltan muestras completas
- 9.83 s; reposo: faltan muestras completas
- 10.38 s; reposo: faltan muestras completas
- 11.14 s; reposo: faltan muestras completas
- 11.80 s; reposo: faltan muestras completas
- 12.67 s; reposo: faltan muestras completas
- 16.39 s; adelante: ventana con rampa PWM; faltan muestras completas
- 17.48 s; adelante: ventana con rampa PWM; faltan muestras completas
- 18.25 s; adelante: faltan muestras completas
- 18.47 s; reposo: faltan muestras completas
- 19.45 s; adelante: ventana con rampa PWM; faltan muestras completas
- 20.00 s; giro_derecha: ventana con rampa PWM; faltan muestras completas
- 20.44 s; adelante: ventana con rampa PWM; faltan muestras completas
- 20.77 s; adelante: ventana con rampa PWM; faltan muestras completas
- 22.30 s; adelante: ventana con rampa PWM; faltan muestras completas
- 23.95 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 25.14 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 25.69 s; reposo: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 26.36 s; adelante: ventana con rampa PWM; faltan muestras completas
- 26.56 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 27.33 s; reposo: ventana con cambio de orden o inicial; faltan muestras completas
- 28.09 s; adelante+lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 28.86 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 30.17 s; adelante+lateral_derecha: respuesta desigual entre ruedas segun sus objetivos
- 30.39 s; adelante+lateral_derecha: respuesta desigual entre ruedas segun sus objetivos
- 30.50 s; adelante+lateral_derecha: respuesta desigual entre ruedas segun sus objetivos
- 30.94 s; adelante+lateral_derecha: faltan muestras completas
- 31.38 s; adelante+lateral_derecha: faltan muestras completas
- 34.44 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 34.66 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 34.98 s; lateral_derecha: respuesta desigual entre ruedas segun sus objetivos
- 35.09 s; lateral_derecha: respuesta desigual entre ruedas segun sus objetivos
- 35.42 s; adelante+lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 35.77 s; adelante: ventana con rampa PWM; faltan muestras completas
- 36.08 s; adelante+lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 37.06 s; atras+giro_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 37.50 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 38.05 s; adelante+lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 38.59 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 39.27 s; adelante+lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 39.80 s; adelante: ventana con rampa PWM; faltan muestras completas
- 40.23 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 40.36 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 41.44 s; adelante+lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 43.73 s; lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 44.30 s; reposo: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 45.81 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 47.56 s; lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 47.89 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 48.22 s; adelante: ventana con rampa PWM; faltan muestras completas
- 48.66 s; lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 49.53 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 50.19 s; lateral_derecha: faltan muestras completas
- 50.30 s; lateral_derecha: respuesta desigual entre ruedas segun sus objetivos
- 50.52 s; lateral_derecha: respuesta desigual entre ruedas segun sus objetivos
- 51.39 s; adelante+lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 51.61 s; adelante: ventana con rampa PWM; faltan muestras completas
- 52.27 s; adelante+lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 52.59 s; lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 53.14 s; adelante: ventana con rampa PWM; faltan muestras completas
- 53.47 s; adelante+lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 53.91 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 54.56 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 55.00 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 55.44 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 56.64 s; adelante: ventana con rampa PWM; faltan muestras completas
- 56.86 s; adelante: ventana con rampa PWM; faltan muestras completas
- 57.30 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 57.84 s; adelante: ventana con rampa PWM; faltan muestras completas
- 58.06 s; adelante: ventana con rampa PWM; faltan muestras completas
- 58.72 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 59.92 s; lateral_derecha: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 60.38 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 62.44 s; adelante: ventana con rampa PWM; faltan muestras completas
- 63.53 s; adelante+lateral_derecha: respuesta desigual entre ruedas segun sus objetivos
- 64.08 s; adelante+lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 64.52 s; adelante: ventana con rampa PWM; faltan muestras completas
- 64.95 s; reposo: faltan muestras completas
- 65.28 s; reposo: faltan muestras completas
- 65.72 s; reposo: faltan muestras completas
- 66.05 s; reposo: faltan muestras completas
- 66.70 s; reposo: faltan muestras completas
- 68.78 s; reposo: faltan muestras completas
- 69.98 s; reposo: faltan muestras completas
- 70.31 s; reposo: faltan muestras completas
- 71.19 s; reposo: faltan muestras completas
- 72.17 s; reposo: faltan muestras completas
- 72.61 s; reposo: faltan muestras completas
- 73.27 s; reposo: faltan muestras completas
- 73.70 s; reposo: faltan muestras completas
- 74.80 s; reposo: faltan muestras completas
- 75.45 s; reposo: faltan muestras completas
- 77.31 s; reposo: faltan muestras completas
- 77.75 s; reposo: faltan muestras completas
- 78.41 s; reposo: faltan muestras completas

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
