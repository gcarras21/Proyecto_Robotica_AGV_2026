# Diagnóstico del AGV en pista

Muestras: 3830. Con orden correlacionada por ID: 3779.

Este informe observa; no modifica el control ni demuestra una causa eléctrica.
Corriente, voltaje y torque: **no medidos**. RPM es magnitud del encoder de un canal.
Los encoders no confirman la dirección real, deslizamiento ni desplazamiento del chasis.

| Rueda | PWM máximo observado | RPM máxima | Ventanas con PWM alto sin pulsos sostenidos |
| --- | --- | --- | --- |
| FL | 153/255 | 440.0 | 0 |
| FR | 153/255 | 75760.0 | 1 |
| RL | 153/255 | 840.0 | 2 |
| RR | 153/255 | 4000.0 | 4 |

Límites aplicados observados: 50%, 58%, 60%.
Identificadores de arranque observados: 4.

## Momentos para revisar

- 44.30 s; reposo: faltan muestras completas
- 44.62 s; reposo: ventana con cambio de orden o inicial; faltan muestras completas
- 44.95 s; adelante: ventana con rampa PWM; faltan muestras completas
- 47.91 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 49.00 s; giro_izquierda: ventana con rampa PWM; faltan muestras completas
- 50.75 s; atras: ventana con rampa PWM; faltan muestras completas
- 51.62 s; reposo: faltan muestras completas
- 52.28 s; reposo: faltan muestras completas
- 53.48 s; reposo: faltan muestras completas
- 54.80 s; reposo: faltan muestras completas
- 57.09 s; adelante: ventana con rampa PWM; faltan muestras completas
- 57.86 s; reposo: ventana con cambio de orden o inicial; faltan muestras completas
- 62.02 s; reposo: faltan muestras completas
- 62.45 s; reposo: faltan muestras completas
- 68.36 s; reposo: faltan muestras completas
- 69.56 s; reposo: faltan muestras completas
- 72.08 s; reposo: faltan muestras completas
- 74.59 s; reposo: faltan muestras completas
- 74.92 s; reposo: faltan muestras completas
- 76.12 s; reposo: faltan muestras completas
- 79.08 s; reposo: faltan muestras completas
- 80.50 s; reposo: faltan muestras completas
- 83.78 s; reposo: faltan muestras completas
- 85.20 s; reposo: faltan muestras completas
- 86.62 s; reposo: faltan muestras completas
- 86.95 s; reposo: faltan muestras completas
- 89.14 s; reposo: faltan muestras completas
- 90.23 s; reposo: faltan muestras completas
- 91.22 s; reposo: faltan muestras completas
- 91.98 s; reposo: faltan muestras completas
- 93.08 s; atras+giro_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 94.39 s; atras: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 94.72 s; atras: ventana con rampa PWM; faltan muestras completas
- 95.59 s; adelante: ventana con rampa PWM; faltan muestras completas
- 96.69 s; adelante: ventana con rampa PWM; faltan muestras completas
- 97.12 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 97.23 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 97.56 s; adelante+lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 101.72 s; adelante: respuesta desigual entre ruedas segun sus objetivos
- 103.69 s; adelante+lateral_izquierda: faltan muestras completas
- 104.78 s; atras: respuesta desigual entre ruedas segun sus objetivos
- 104.89 s; atras: respuesta desigual entre ruedas segun sus objetivos
- 105.11 s; atras: respuesta desigual entre ruedas segun sus objetivos
- 105.22 s; atras: respuesta desigual entre ruedas segun sus objetivos
- 105.33 s; atras: respuesta desigual entre ruedas segun sus objetivos
- 105.55 s; atras: respuesta desigual entre ruedas segun sus objetivos
- 108.83 s; atras: ventana con rampa PWM; faltan muestras completas
- 112.00 s; lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 112.22 s; lateral_izquierda: respuesta desigual entre ruedas segun sus objetivos
- 113.20 s; lateral_izquierda: RR: PWM alto sin pulsos sostenidos
- 113.31 s; lateral_izquierda: RR: PWM alto sin pulsos sostenidos
- 113.42 s; lateral_izquierda: RR: PWM alto sin pulsos sostenidos
- 113.64 s; lateral_izquierda: respuesta desigual entre ruedas segun sus objetivos
- 114.19 s; lateral_izquierda: faltan muestras completas
- 122.72 s; lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 123.16 s; lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 123.48 s; lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 124.14 s; lateral_izquierda: ventana con cambio de orden o inicial; faltan muestras completas
- 124.69 s; reposo: ventana con cambio de orden o inicial; faltan muestras completas
- 125.34 s; lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 125.78 s; lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 127.97 s; reposo: faltan muestras completas
- 130.38 s; reposo: faltan muestras completas
- 131.58 s; reposo: faltan muestras completas
- 133.99 s; reposo: ventana con cambio de configuración PWM; faltan muestras completas
- 134.86 s; reposo: faltan muestras completas
- 136.06 s; reposo: ventana con cambio de configuración PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 137.59 s; reposo: faltan muestras completas
- 139.02 s; reposo: faltan muestras completas
- 140.00 s; lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 140.66 s; lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 141.64 s; reposo: ventana con cambio de orden o inicial; faltan muestras completas
- 142.30 s; adelante: ventana con rampa PWM; faltan muestras completas
- 143.06 s; lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 143.28 s; reposo: ventana con rampa PWM; faltan muestras completas
- 143.94 s; atras: ventana con rampa PWM; faltan muestras completas
- 144.49 s; atras: ventana con rampa PWM; faltan muestras completas
- 146.12 s; adelante+lateral_izquierda: faltan muestras completas
- 147.22 s; lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 148.09 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 148.42 s; adelante+lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 148.97 s; adelante+lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 149.30 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 149.95 s; adelante+lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 150.39 s; adelante+lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 150.94 s; adelante+lateral_izquierda: faltan muestras completas
- 151.59 s; reposo: faltan muestras completas
- 151.81 s; atras: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 152.58 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 152.91 s; adelante+lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 153.24 s; adelante+lateral_izquierda: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 154.00 s; adelante+lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 154.22 s; adelante: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 155.31 s; reposo: ventana con rampa PWM; ventana con cambio de orden o inicial; faltan muestras completas
- 156.19 s; lateral_derecha: ventana con rampa PWM; faltan muestras completas
- 156.62 s; lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 157.28 s; lateral_izquierda: ventana con rampa PWM; faltan muestras completas
- 157.61 s; lateral_izquierda: respuesta desigual entre ruedas segun sus objetivos
- 158.16 s; adelante: ventana con rampa PWM; faltan muestras completas
- 158.59 s; adelante: ventana con rampa PWM; faltan muestras completas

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
