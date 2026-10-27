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
| Gabriel | Integración Cinemática DH, FK e IK real de 5 servos | `src/core/kinematics.py`, `src/core/collision.py` | 2026-10-27 |
| Gabriel | Base móvil diferencial 2-DOF AGV con odometría discreta | `src/rover/differential_drive.py` | 2026-10-27 |
| Gabriel | Controlador Dual (2 Personas / Carro maestro + Brazo) | `src/controllers/dual_operator_controller.py` | 2026-10-27 |
| Gabriel | Pipeline de Visión: ArUco ID 5 + Segmentación HSV y Homografía | `src/vision/tracker.py`, `camera.py`, `homography.py` | 2026-10-27 |
| Gabriel | Estructura base del proyecto y reglas de colaboración | Repositorio general | Inicial |

---

## 📌 BACKLOG / Tareas Pendientes para el Equipo
- [ ] **Módulo GUI 1**: Stream de video en vivo con HUD de ArUco y cápsula (`src/ui/views/`)
- [ ] **Módulo GUI 2**: Teleoperación multi-modo con Gamepad Xbox (Mando 1 Carro / Mando 2 Brazo)
- [ ] **Módulo GUI 3**: Monitor de diagnósticos de cinemática (Matriz T04, manipulabilidad Yoshikawa w(q), comparación analítica vs numérica)
- [ ] **Módulo GUI 4**: Lienzo interactivo de trazado de trayectorias (Waypoints y quintic polynomial)
- [ ] **Firmware PCB**: Integrar firmware para ESP32/Arduino con drivers de motores de ruedas y servos en la PCB shield comercial