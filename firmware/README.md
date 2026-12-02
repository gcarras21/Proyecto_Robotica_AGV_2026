# Firmware (`firmware/`)

Embedded C++/Arduino firmware for the **ESP32-WROOM-32** nodes of the AGV 7-DOF Search-and-Rescue robot.

## Production Firmware (`firmware/src/`)
- `agv_chassis/AGV_ESPNow.ino` — 4WD Mecanum drive controller (TB6612FNG, 20-slot optical encoders, PWM ceiling & 600 ms soft-start ramp, ESP-NOW receiver, UART2 bridge to Arm ESP32).
- `robotic_arm/Pruebas_Brazo.ino` — 5-DOF Arm + Gripper controller (NEMA 17 steppers at 1/8 microstepping with dual AS5600 closed-loop feedback, servo slew-rate ramps, NVS home persistence, UART2 link).
- `espnow_master/Maestro_ESPNow.ino` — USB Serial ↔ ESP-NOW wireless bridge connected to the host Teach Pendant PC.

> **Note**: The active development copies used by Arduino IDE remain synced under `codigos esp32 temporales/`, and legacy baseline sketches remain under `firmware/ArduinoBrazo/` and `firmware/arduino_esp32_firmware/`.
