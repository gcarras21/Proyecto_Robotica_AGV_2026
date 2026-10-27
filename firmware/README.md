# Firmware para Arduino / ESP32

Este directorio contiene el código que se graba directamente en la placa controladora del robot.

## Instrucciones de Carga
1. Abre el Arduino IDE o la extensión PlatformIO en VS Code / Antigravity IDE.
2. Abre el archivo `arduino_esp32_firmware/arduino_esp32_firmware.ino`.
3. Selecciona tu placa:
   - Para ESP32: `DOIT ESP32 DEVKIT V1` o similar (instalar librería `ESP32Servo`).
   - Para Arduino: `Arduino Uno` o `Arduino Nano` (usa la librería `Servo` integrada).
4. Conecta por USB, selecciona el puerto COM correspondiente y presiona **Subir (Upload)**.
5. El firmware corre a **115200 baudios**.
