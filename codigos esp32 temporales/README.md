# Firmware de banco para ESP32: brazo de cinco ejes y gripper

Abrir `Pruebas_Brazo/Pruebas_Brazo.ino` junto con `shoulder_feedback.h` en la
misma carpeta. Firmware para ESP32 clásico, ESP32Servo y consola a 115200 baudios.
La prueba de compilación usa ESP32 Arduino core 3.3.8 y ESP32Servo 3.2.1.

| Elemento | GPIO / conexión |
| --- | --- |
| NEMA17 base STEP / DIR | 26 / 27 |
| NEMA17 hombro STEP / DIR | 25 / 33 |
| ENABLE común de steppers | 14; LOW energizado |
| AS5600 hombro SDA / SCL | 19 / 23, Wire1 a 100 kHz |
| AS5600 alimentación / DIR | 3.3 V / GND; DIR se conserva según el montaje existente |
| Servo codo 270° | 18 |
| Servo muñeca Pitch 180° | 5 |
| Servo muñeca Roll 180° | 4 |
| Gripper | 13 |

El hombro requiere lectura válida del AS5600 y Home calibrado. Usa mediana
circular y EMA adaptativa, control con histéresis y recuperación I2C. Sin sensor
no emite pasos del hombro ni pasa automáticamente a lazo abierto. Después de
recuperar señal, `REARM_H` rearma en la postura medida, sin reproducir destinos
anteriores. Los fallos STALLED/DIVERGENCE quedan retenidos hasta rearme.

`SET_HOME` guarda H=90° solo si la lectura es válida, sin redefinir la base.
`INV_DIR` invierte motor y encoder juntos, exige drivers desenergizados y no
se usa adicionalmente para la inversión del montaje ya corregida en el PC.

La conversión `H_firmware = 180 - H_modelo` y el sentido opuesto del servo Pitch
se configuran en Python (`config.py`, `calibracion_brazo.json`,
`src/hardware/joint_calibration.py`). No cambiar cableado ni DIR para duplicar
esa corrección. Los valores H de telemetría se convierten también en la UI.

Ver [CONTROL_MANUAL.md](../CONTROL_MANUAL.md) para botones, pruebas pequeñas,
diagnóstico y aplicación de cambios. La compilación no sustituye la prueba
física con el brazo sostenido y sin carga.
