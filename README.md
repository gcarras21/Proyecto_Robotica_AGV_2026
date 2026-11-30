# Proyecto Robótica 2 (Espacio de Trabajo Colaborativo Multi-Agente)

Plataforma fullstack de robótica articulada desarrollada con **Google Antigravity**, diseñada para la programación colaborativa simultánea entre dos desarrolladores y sus respectivos agentes de IA.

---

## 🏗️ Arquitectura del Sistema (Clean Layered Architecture)

Para evitar desorden y colisiones de código entre ambos programadores y sus agentes de IA:

| Capa / Directorio | Lenguaje / Entorno | Responsabilidad |
| :--- | :--- | :--- |
| `firmware/` | C/C++ (Arduino / ESP32) | Control PWM de servos y telemetría por USB Serial |
| `src/comms/` | Python | Puente serial bidireccional y modo simulación |
| `src/core/` | Python | Cinemática directa e inversa y límites articulares |
| `src/controllers/` | Python | Máquina de estados, secuencias (Play/Pause/Stop) y eventos |
| `src/ui/` | Python (PyQt6) | Interfaz visual moderna, sliders y tarjetas de estado |

---

## 🤝 Protocolo de Colaboración (`TASKBOARD.md`)

Antes de realizar modificaciones, los agentes de Antigravity leen automáticamente las directivas en `.agents/rules/01_collaboration_protocol.md` y comprueban `TASKBOARD.md`.

### Comandos de Utilidad (`scripts/taskboard_tool.py`):
- **Ver estado de bloqueos**:
  ```bash
  python scripts/taskboard_tool.py status
  ```
- **Verificar si un archivo está libre**:
  ```bash
  python scripts/taskboard_tool.py check --file "src/ui/views/arm_view.py"
  ```
- **Bloquear una tarea para un desarrollador**:
  ```bash
  python scripts/taskboard_tool.py claim --dev "Gabriel" --task "Rediseño UI" --files "src/ui/views/arm_view.py"
  ```
- **Liberar y mover a DONE**:
  ```bash
  python scripts/taskboard_tool.py release --dev "Gabriel"
  ```

---

## 🚀 Inicio Rápido

### 1. Requisitos
```bash
python -m pip install -r requirements.txt
```

### 2. Ejecutar Pruebas
```bash
python tests/run_tests.py
```

### 3. Iniciar la Interfaz de Control
```bash
python src/ui/app.py
```
*(Si no tienes el robot físico conectado, la aplicación arrancará automáticamente en **Modo Simulación**).*

---

## 📖 Guía para la Compañera de Equipo
Consulta [COLABORACION_GUIA.md](COLABORACION_GUIA.md) para ver cómo clonar el repositorio y cómo ver los cambios en vivo en tiempo real usando **Live Share** en Antigravity IDE.
