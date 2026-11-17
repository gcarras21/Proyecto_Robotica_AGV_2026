# 📁 Códigos ESP32 Temporales de Prueba

Esta carpeta contiene firmwares temporales para probar módulos individuales en el banco de pruebas (por ejemplo, el brazo robótico aislado sin el chasis AGV).

> **Nota:** Esta carpeta es temporal y podrá eliminarse cuando se integre el sistema maestro-esclavo final del robot completo.

---

## 🦾 `Pruebas_Brazo/Pruebas_Brazo.ino`

Firmware dedicado para controlar el **Brazo Robótico 5/6 DOF** desde un solo **ESP32** conectado por USB Serial a `main_qt.py`.

### Características:
1. **Sentido del Hombro Corregido:**
   * La dirección del motor NEMA 17 del hombro está invertida (`DIR_INVERT_HOMBRO = true`), por lo que sumar grados (+) lo eleva hacia adelante/arriba y restar (-) lo baja/mueve hacia atrás.
2. **Motores NEMA 17 (Paso a Paso en 1/16 micropasos):**
   * **Base:** STEP = GPIO 26, DIR = GPIO 27
   * **Hombro:** STEP = GPIO 25, DIR = GPIO 33
   * **Enable Común:** GPIO 14
3. **Servomotores:**
   * **Codo (35 kg):** GPIO 18 (0° a 180°)
   * **Muñeca Pitch:** GPIO 5 (0° a 180°)
   * **Muñeca Roll:** GPIO 4 (0° a 180°)
   * **Gripper / Pinza:** GPIO 13 (35° cerrado a 120° abierto)
4. **Velocidad Serial:** `115200` baudios. Compatible con los comandos automáticos `B:ang`, `H:ang`, `C:ang`, `P:ang`, `Y:ang`, `G:ang` de la suite PyQt6.
