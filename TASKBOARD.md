# 📋 Robotics Shared Taskboard

> **Instrucciones Obligatorias para los Agentes de Antigravity**:
> 1. **Lectura Previa**: Revisa esta tabla antes de editar cualquier archivo.
> 2. **Bloqueo Activo**: Si un archivo aparece en `🟡 IN PROGRESS`, **NO** lo toques; implementa tu lógica en otra capa o espera a que se libere.
> 3. **Registrar Tarea**: Al iniciar una tarea, agrégala en `IN PROGRESS` (o usa `python scripts/taskboard_tool.py claim ...`).
> 4. **Liberar Sección**: Al terminar y probar tu código, muévela a `🟢 COMPLETED` (o usa `python scripts/taskboard_tool.py release ...`).

---

## 🟡 IN PROGRESS (Archivos Bloqueados)
| Desarrollador | Tarea | Archivos Afectados | Inicio |
| :--- | :--- | :--- | :--- |

---

## 🟢 COMPLETED (DONE - Archivos Liberados)
| Desarrollador | Tarea | Archivos Modificados | Terminado |
| :--- | :--- | :--- | :--- |
| Gabriel | Rediseño Arm UI | src/ui/views/arm_view.py | 2026-10-27 15:28 |
| Gabriel | Estructura base del proyecto y reglas de colaboración | Repositorio general | Inicial |

---

## 📌 BACKLOG / Tareas Pendientes
- [ ] Conexión y auto-detección de puerto serial con ESP32 / Arduino (`src/comms/`)
- [ ] Cinemática directa e inversa del brazo robótico de 3/4/6 DOF (`src/core/`)
- [ ] Interfaz gráfica moderna con panel oscuro y sliders de articulaciones (`src/ui/`)
- [ ] Lógica de control para ejecución de secuencias (Play, Pause, Stop) (`src/controllers/`)
- [ ] Firmware en Arduino/ESP32 para decodificar tramas y mover servos (`firmware/`)