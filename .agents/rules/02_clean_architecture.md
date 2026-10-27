# Arquitectura en Capas Limpia (Robótica Fullstack)

Para mantener el orden absoluto del proyecto y garantizar que dos desarrolladores (y sus respectivos agentes) puedan programar simultáneamente sin conflictos de código, este repositorio sigue estrictamente una **Clean Layered Architecture**.

---

## Estructura y Responsabilidades de Capas

```
Proyecto_Robotica_2/
├── firmware/         <- C/C++ para ESP32 / Arduino (Bajo Nivel)
├── src/
│   ├── comms/       <- Comunicación Host-Hardware (Serial/Wi-Fi)
│   ├── core/        <- Modelado matemático, Cinemática y Estado
│   ├── controllers/ <- Controladores de flujo, secuencias y acciones
│   └── ui/          <- Presentación visual (Views, Widgets, Temas)
```

### 1. `firmware/` (ESP32 / Arduino)
- **Responsabilidad**: Control directo de hardware (PWM, lectura analógica/digital de encoders y sensores, servomotores).
- **Prohibido**: No debe contener lógica de interfaz de usuario ni cinemática inversa compleja. Solo recibe paquetes (ej. JSON o texto delimitado) y reporta telemetría.

### 2. `src/comms/` (Serial Bridge)
- **Responsabilidad**: Manejo del puerto serial (pyserial), detección de puertos COM, reconexión automática y parseo de tramas entre Python y el microcontrolador.
- **Prohibido**: No debe decidir qué ángulos debe tener el robot, solo transportar datos.

### 3. `src/core/` (Lógica de Dominio y Cinemática)
- **Responsabilidad**:
  - `kinematics.py`: Cinemática directa (Forward Kinematics) y cinemática inversa (Inverse Kinematics).
  - `robot_state.py`: Almacena los ángulos actuales, velocidades, límites mecánicos y posiciones (X, Y, Z).
- **Prohibido**: No importar PyQt ni librerías de UI aquí. Este módulo debe poder probarse 100% sin entorno gráfico.

### 4. `src/controllers/` (Orquestadores de Eventos)
- **Responsabilidad**:
  - `arm_controller.py`: Recibe las intenciones del usuario (Play secuencia, Stop de emergencia, Home, Mover a punto X/Y/Z), valida con `core/` y ordena el envío a través de `comms/`.
- **Regla clave**: Si tu compañera agrega un botón "Play" o "Stop", los métodos `play()`, `pause()`, `stop()` se crean aquí.

### 5. `src/ui/` (Interfaz de Usuario)
- **Responsabilidad**:
  - `views/arm_view.py`: Layout visual, sliders, botones y paneles.
  - `styles/theme.py`: Estilos CSS, paleta de colores, tipografías.
- **Regla clave**: Cuando Gabriel rediseñe la interfaz, solo modifica la disposición y estilos en `src/ui/`. Se conecta al controlador mediante señales o callbacks simples.
