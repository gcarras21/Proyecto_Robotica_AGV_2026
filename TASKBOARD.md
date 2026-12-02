# 📋 Robotics Shared Taskboard

> **Instrucciones Obligatorias para los Agentes de Antigravity**:
> 1. **Lectura Previa**: Revisa esta tabla antes de editar cualquier archivo.
> 2. **Bloqueo Activo**: Si un archivo aparece en `🟡 IN PROGRESS`, **NO** lo toques; implementa tu lógica en otra capa o espera a que se libere.
> 3. **Registrar Tarea**: Al iniciar una tarea, usa obligatoriamente `python scripts/agent_guard.py start --dev "<Nombre>" --task "<Tarea>" --files "<Archivos>"`.
> 4. **Liberar Sección**: Al terminar y probar tu código, usa obligatoriamente `python scripts/agent_guard.py finish --dev "<Nombre>" --msg "<Commit Msg>"`.

---

## 🟡 IN PROGRESS (Archivos Bloqueados)
| Desarrollador | Tarea | Archivos Afectados | Inicio |
| :--- | :--- | :--- | :--- |

---

## 🟢 COMPLETED (DONE - Archivos Liberados)
| Desarrollador | Tarea | Archivos Modificados | Terminado |
| :--- | :--- | :--- | :--- |
| Gabriel | Enumerar figuras y tablas, generar indice completo y PDF final docs/technical_report.pdf | `docs/technical_report.pdf` | 2026-12-02 |
| Gabriel | Estructurar repositorio SAR_Team02 con CAD, PCB, firmware, gui, vision, kinematics, simulation y docs | `README.md`, `firmware/README.md` | 2026-12-01 |
| Gabriel | Actualizar reporte tecnico IMEC4410 (PDF y DOCX) con guia oficial y cambios recientes del proyecto | `scripts/generate_pdf_report.py`, `scripts/generate_report_figures.py`, `scripts/make_screenshots.py` | 2026-12-01 |
| Gabriel | Calibrar L1=165mm (desde base AGV) y Pitch fisico theta_forearm+(90-P) segun fotos con flexometro | `src/core/kinematics.py`, `src/ui/qt/main_window.py`, `src/ui/qt/widgets/gl_viewport.py`, `tests/test_kinematics.py`, `tests/test_manual_control.py` | 2026-11-30 |
| Gabriel | Acoplar codo al angulo real del hombro (180-H-C), fijar altura base 63mm y restaurar Pitch init 90 | `config.py`, `src/core/kinematics.py`, `src/ui/qt/main_window.py`, `src/ui/qt/widgets/gl_viewport.py`, `tests/test_manual_control.py` | 2026-11-30 |
| Gabriel | Ajustar Pitch inicial a 0 grados (viendo hacia arriba) en simulacion y Home | `config.py`, `src/ui/qt/main_window.py`, `tests/test_manual_control.py` | 2026-11-30 |
| Gabriel | Activar ESP-NOW directo en Brazo y apagar puente UART2 tras retiro de ESP32 AGV | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-30 |
| Gabriel | Ajustar ancho panel lateral, botones y pestañas para evitar recorte visual en UI Qt | `src/ui/qt/main_window.py` | 2026-11-30 |
| Gabriel | Integrar altura real AGV (63+85=148mm) en FK/IK, colisiones y visor 3D | `config.py`, `src/core/collision.py`, `src/ui/qt/widgets/gl_viewport.py`, `src/ui/qt/main_window.py`, `tests/test_manual_control.py` | 2026-11-30 |
| Balterris | Sincronizar vision con firmware GPIO4, sensores I2C y nueva calibracion Home; verificar compatibilidad | `src/vision/README.md`, `src/vision/profiles/README.md` | 2026-11-30 |
| Gabriel | Ajuste I2C AS5600 y pin Gripper a GPIO4 | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-30 |
| Balterris | Verificar calibracion provisional Camo, montaje y colocacion inicial del rescate | `src/vision/profiles/camera_camo_1280x720_provisional.json`, `src/vision/profiles/tablero_455x477_prueba_provisional.json`, `src/vision/profiles/README.md`, `src/vision/local/camera.json`, `src/vision/local/ui_settings.json`, `src/vision/tests/test_aruco_calibration.py` | 2026-11-30 |
| Balterris | Definir montaje ID12 con XYZ 90,0,-106 mm y altura de hombro aproximada 230 mm | `src/vision/profiles/tablero_490x470_6x6.json`, `src/vision/profiles/README.md`, `tests/test_vision_integration.py`, `src/vision/.gitignore` | 2026-11-30 |
| Balterris | Registrar medidas confirmadas ID12 de 22mm a altura64mm y documentar offsets por confirmar | `src/vision/profiles/tablero_490x470_6x6.json`, `src/vision/profiles/README.md`, `tests/test_vision_integration.py` | 2026-11-30 |
| Balterris | Registrar ArUco real ID12 de la base y mantener montaje pendiente | `src/vision/profiles/tablero_490x470_6x6.json`, `src/vision/profiles/README.md`, `src/vision/README.md`, `src/vision/tests/test_ui_settings.py` | 2026-11-30 |
| Balterris | Organizar interfaz de vision con perfil fijo, preferencias locales y formulario de base | `src/ui/qt/main_window.py`, `src/ui/qt/widgets/vision_panel.py`, `src/ui/qt/workers/vision_worker.py`, `src/vision/ui_settings.py`, `src/vision/profiles/tablero_490x470_6x6.json`, `src/vision/tests/test_ui_settings.py`, `tests/test_vision_integration.py`, `tests/test_manual_control.py`, `src/vision/README.md` | 2026-11-30 |
| Balterris | Incorporar giros individuales estimados de ArUco y verificar calibracion con fotos reservadas | `src/vision/profiles/tablero_490x470_6x6.json`, `src/vision/profiles/README.md` | 2026-11-30 |
| Gabriel | Control continuo de garra con L1 y R1 | `src/ui/qt/workers/gamepad_worker.py`, `src/ui/qt/main_window.py`, `tests/test_manual_control.py` | 2026-11-30 |
| Balterris | Actualizar medidas del tablero a 455x477 mm confirmadas y recalcular calibracion | `src/vision/profiles/tablero_490x470_6x6.json`, `src/vision/profiles/README.md`, `src/vision/README.md` | 2026-11-30 |
| Gabriel | Ajuste calibracion gripper a 35 abierto y 160 cerrado | `config.py`, `calibracion_brazo.json`, `src/ui/qt/main_window.py`, `tests/test_manual_control.py` | 2026-11-30 |
| Balterris | Mostrar distancias y coordenadas de vision con medidas parciales y validar fotos de Camo | `src/vision/distance_overlay.py`, `src/vision/aruco_pipeline.py`, `src/vision/tests/test_distance_overlay.py`, `src/vision/README.md` | 2026-11-30 |
| Gabriel | Calibracion Gripper 160 cerrado 120 abierto y toggle A | `config.py`, `calibracion_brazo.json`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino`, `src/controllers/vision_pick_controller.py`, `src/ui/qt/main_window.py`, `tests/test_manual_control.py` | 2026-11-30 |
| Gabriel | Diagnostico Brazo AS5600 y Rampas Suaves Servos | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino`, `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino`, `src/diagnostics/arm_diagnostics.py`, `src/ui/qt/widgets/arm_diagnostics_panel.py`, `src/ui/qt/main_window.py`, `tests/test_arm_diagnostics.py` | 2026-11-30 |
| Gabriel | Restaurar firmware del brazo a version limpia original | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-30 |
| Gabriel | Reactivar diagnostico I2C y robustez de lectura AS5600 | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-30 |
| Gabriel | Diagnostico I2C y robustez de lectura AS5600 en Base | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-30 |
| Balterris | Guardar y compartir fotos originales de calibracion en carpeta de vision | `src/vision/photo_archive.py`, `src/vision/capturas_calibracion/README.md`, `src/ui/qt/workers/vision_worker.py`, `src/ui/qt/workers/photo_upload_worker.py`, `src/ui/qt/main_window.py`, `src/vision/README.md`, `src/vision/tests/test_photo_archive.py`, `tests/test_vision_integration.py` | 2026-11-30 |
| Gabriel | Ajustar enlace UART2 bidireccional entre ESP32 AGV y Brazo (preguntas y comandos inter-chip) | `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-30 |
| Gabriel | Ajustar pines del brazo, lazo cerrado AS5600 en base con 1/8 pasos y persistencia de Home en JSON y NVS | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino`, `calibracion_brazo.json`, `src/ui/qt/main_window.py` | 2026-11-30 |
| Balterris | Calibrar lente con el marco ArUco existente sin imprimir ajedrez | `src/vision/calibration.py`, `src/vision/aruco_calibration.py`, `src/vision/aruco_pipeline.py`, `src/vision/__main__.py`, `src/ui/qt/workers/vision_worker.py`, `src/ui/qt/main_window.py`, `src/vision/README.md`, `src/vision/profiles/README.md`, `src/vision/tests/test_aruco_calibration.py`, `tests/test_vision_integration.py` | 2026-11-30 |
| Balterris | Registrar marcador real de la pieza ID11 de lado negro aproximado 22 mm | `src/vision/profiles/tablero_490x470_6x6.json`, `src/vision/profiles/README.md`, `src/vision/profiles/calibracion_ajedrez_9x6_20mm_A4.svg` | 2026-11-30 |
| Balterris | Verificar nueva foto con deteccion completa de los cinco ArUco del tablero | `src/vision/profiles/tablero_490x470_6x6.json`, `src/vision/profiles/README.md` | 2026-11-30 |
| Balterris | Configurar tablero real de 49x47 cm con ArUco 6x6 de 5 cm y origen en marcador 4 | `src/vision/profiles/tablero_490x470_6x6.json`, `src/vision/profiles/README.md`, `src/vision/patterns.py`, `src/vision/__main__.py`, `src/vision/tests/test_patterns.py`, `src/vision/profiles/aruco_4_6x6_50mm_A4.svg` | 2026-11-30 |
| Balterris | Integrar vision ArUco con mando A e interfaz Qt y recogida validada por etapas | `src/ui/qt/main_window.py`, `src/ui/qt/workers/gamepad_worker.py`, `src/ui/qt/workers/vision_worker.py`, `src/controllers/vision_pick_controller.py`, `src/vision/README.md`, `src/vision/session.py`, `tests/test_vision_integration.py`, `tests/test_manual_control.py`, `src/hardware/serial_manager.py`, `tests/test_serial_telemetry.py`, `src/vision/camera.py`, `src/vision/__main__.py`, `CONTROL_MANUAL.md`, `src/vision/calibration.py` | 2026-11-30 |
| Gabriel | Subir sesiones de diagnosticos_agv a GitHub | `.gitignore` | 2026-11-30 |
| David | Implementar y probar corrección por peso y límite PWM del AGV | `PLAN_CORRECCION_PESO.md`, `PRUEBA_PWM_AGV.md`, `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino`, `codigos esp32 temporales/AGV_ESPNow/agv_diagnostics.h`, `codigos esp32 temporales/AGV_ESPNow/agv_drive_pwm.h`, `src/hardware/agv_link.py`, `src/rover/differential_drive.py`, `src/diagnostics/agv_diagnostics.py`, `src/ui/qt/main_window.py`, `src/ui/qt/widgets/agv_diagnostics_panel.py`, `tests/test_agv_pwm.py`, `tests/test_agv_firmware.py`, `tests/firmware/test_agv_pwm.cpp`, `tests/firmware/test_agv_diagnostics.cpp`, `tests/test_manual_control.py` | 2026-11-30 |
| Balterris | Publicar solo el plan de correccion por peso; implementacion pendiente | `PLAN_CORRECCION_PESO.md` | 2026-11-30 |
| David | Verificar sincronización de GitHub al aclarar la instalación de dependencias | `README.md` | 2026-11-29 |
| Gabriel | Modo Terracota Tech UI | `src/ui/qt/styles/tokyo_night.py`, `src/ui/qt/main_window.py`, `src/ui/qt/widgets/gl_viewport.py`, `src/ui/qt/widgets/arena_2d_widget.py`, `main_qt.py` | 2026-11-29 |
| Balterris | Diagnostico pasivo en pista de mando, orden recibida, PWM y encoders sin nuevos bloqueos | `.gitignore`, `CONTROL_MANUAL.md`, `DIAGNOSTICO_AGV.md`, `src/hardware/agv_link.py`, `src/hardware/serial_manager.py`, `src/diagnostics/__init__.py`, `src/diagnostics/agv_diagnostics.py`, `src/ui/qt/main_window.py`, `src/ui/qt/widgets/agv_diagnostics_panel.py`, `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino`, `codigos esp32 temporales/AGV_ESPNow/agv_diagnostics.h`, `tests/test_agv_diagnostics.py`, `tests/test_agv_firmware.py`, `tests/test_serial_telemetry.py`, `tests/firmware/test_agv_diagnostics.cpp`, `tests/test_manual_control.py` | 2026-11-29 |
| Gabriel | Correccion de imports y compatibilidad de tests y camara | `pytest.ini`, `tests/test_agv_control.py`, `tests/test_agv_firmware.py`, `tests/test_joint_calibration.py`, `tests/test_kinematics.py`, `tests/test_manual_control.py`, `src/vision/camera.py`, `main_qt.py` | 2026-11-29 |
| Gabriel | Rediseño estético paleta Golden Taupe | `src/ui/qt/styles/tokyo_night.py`, `src/ui/qt/main_window.py`, `src/ui/qt/widgets/arena_2d_widget.py`, `src/ui/qt/widgets/gl_viewport.py` | 2026-11-29 |
| Balterris | Corregir mando Mecanum, coherencia de simulacion y respuesta ESP-NOW sin modificar A ni X | `CONTROL_MANUAL.md`, `config.py`, `src/rover/differential_drive.py`, `src/hardware/agv_link.py`, `src/ui/qt/main_window.py`, `src/ui/qt/workers/gamepad_worker.py`, `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino`, `codigos esp32 temporales/AGV_ESPNow/mecanum_control.h`, `tests/test_agv_control.py`, `tests/test_agv_firmware.py`, `tests/test_manual_control.py`, `tests/firmware/test_mecanum_control.cpp` | 2026-11-29 |
| Gabriel | Corregir QFont float en arena_2d_widget | `src/ui/qt/widgets/arena_2d_widget.py` | 2026-11-29 |
| Gabriel | Inicializar pose del robot en zona DEPLOY (250, 250, 90 deg) | `src/rover/differential_drive.py`, `src/ui/qt/main_window.py` | 2026-11-29 |
| Gabriel | Corregir polaridad 4 ruedas Mecanum y actualizar pista oficial 2x2m con bloques B1-B3 y Gate-1 | `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino`, `src/rover/differential_drive.py`, `src/ui/qt/widgets/arena_2d_widget.py`, `src/ui/qt/widgets/gl_viewport.py`, `src/ui/qt/main_window.py` | 2026-11-29 |
| Gabriel | Diagnóstico individual de ruedas y verificación de tracción | `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino` | 2026-11-29 |
| Gabriel | Ajuste controles mando estilo carreras y polaridad ruedas Mecanum | `src/ui/qt/workers/gamepad_worker.py`, `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino` | 2026-11-29 |
| Gabriel | Implementar AGV_ESPNow 4 ruedas Mecanum con puente UART2 RX/TX hacia Brazo y control omnidireccional | `codigos esp32 temporales/AGV_ESPNow/espnow_protocol.h`, `codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino`, `codigos esp32 temporales/Maestro_ESPNow/Maestro_ESPNow.ino`, `src/rover/differential_drive.py`, `src/ui/qt/workers/gamepad_worker.py`, `src/ui/qt/widgets/arena_2d_widget.py`, `src/ui/qt/main_window.py`, `tests/run_tests.py`, `tests/test_manual_control.py` | 2026-11-29 |
| Gabriel | Implementar comunicacion ESP-NOW bidireccional entre Maestro_ESPNow y Pruebas_Brazo | `codigos esp32 temporales/Maestro_ESPNow/espnow_protocol.h`, `codigos esp32 temporales/Maestro_ESPNow/Maestro_ESPNow.ino`, `codigos esp32 temporales/Pruebas_Brazo/espnow_protocol.h`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-29 |
| Gabriel | Adaptar firmware a micropasos 1/8, rampa suave en hombro y lectura 0x0E AS5600 | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-29 |
| Gabriel | Estabilizar filtro AS5600 del hombro y quitar bloqueo por desconexion para respetar cinematica | `codigos esp32 temporales/Pruebas_Brazo/shoulder_feedback.h`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino`, `src/ui/qt/main_window.py`, `tests/firmware/test_shoulder_feedback.cpp`, `tests/test_manual_control.py` | 2026-11-29 |
| Gabriel | Filtro antioscilacion reforzado AS5600 y auto-recuperacion en senal debil sin bloqueo por rearme | `codigos esp32 temporales/Pruebas_Brazo/shoulder_feedback.h`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino`, `tests/firmware/test_shoulder_feedback.cpp` | 2026-11-29 |
| Balterris | Corregir base del mando, sentidos H/P y filtrado y recuperacion AS5600 | `CONTROL_MANUAL.md`, `calibracion_brazo.json`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino`, `codigos esp32 temporales/Pruebas_Brazo/shoulder_feedback.h`, `codigos esp32 temporales/README.md`, `config.py`, `src/core/kinematics.py`, `src/hardware/joint_calibration.py`, `src/hardware/serial_manager.py`, `src/ui/gui_pendant.py`, `src/ui/qt/main_window.py`, `src/ui/qt/workers/gamepad_worker.py`, `tests/firmware/test_shoulder_feedback.cpp`, `tests/test_joint_calibration.py`, `tests/test_kinematics.py`, `tests/test_manual_control.py`, `tests/test_shoulder_firmware.py` | 2026-11-29 |
| Balterris | Corregir cinematica inversa y control manual por mando y coordenadas | `src/core/kinematics.py`, `src/core/path_planner.py`, `src/core/robot_state.py`, `src/controllers/arm_controller.py`, `src/controllers/dual_operator_controller.py`, `src/ui/qt/main_window.py`, `src/ui/qt/workers/gamepad_worker.py`, `src/ui/gui_pendant.py`, `tests/test_robotics_stack.py`, `tests/run_tests.py`, `tests/test_kinematics.py`, `tests/test_manual_control.py`, `CONTROL_MANUAL.md`, `pytest.ini` | 2026-11-28 |
| Gabriel | Ajustar sentido de giro y centro inicial de Roll en 90 grados | `config.py`, `src/ui/qt/main_window.py`, `src/ui/qt/workers/gamepad_worker.py`, `src/ui/gui_pendant.py`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-28 |
| Gabriel | Integrar calibracion 3 puntos de servos desde calibracion_brazo.json | `config.py`, `calibracion_brazo.json` | 2026-11-28 |
| Gabriel | Calibracion Sim-to-Real codo y estabilizacion lazo cerrado hombro | `config.py`, `src/ui/qt/main_window.py`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-22 |
| Gabriel | Eliminar auto-inversion del watchdog y estabilizar lazo cerrado hombro con filtro reforzado | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-21 |
| Gabriel | Selector dinamico de puertos COM en interfaz y actualizacion config.py | `config.py`, `src/ui/qt/main_window.py` | 2026-11-21 |
| Gabriel | Restaurar estabilidad de lazo cerrado en Home y corregir sentido cinemático de hombro | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-21 |
| Gabriel | Invertir unicamente el sentido de giro del motor del hombro | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-21 |
| Gabriel | Revertir ultimo cambio danado a commit 08452fb | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-21 |
| Gabriel | Invertir sentido de movimiento de hombro en lazo cerrado AS5600 con persistencia NVS | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-21 |
| Gabriel | Proteccion antidesbocamiento y correccion de sentido lazo cerrado AS5600 | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-21 |
| Gabriel | Calibracion Home persistente NVS con panel UI y filtrado antivibracion AS5600 | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino`, `src/ui/qt/main_window.py` | 2026-11-21 |
| Gabriel | Integrar sensor AS5600 en hombro para control de lazo cerrado | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-21 |
| Gabriel | Tema visual naranja aesthetic en suite PyQt6 | `src/ui/qt/styles/tokyo_night.py`, `src/ui/qt/main_window.py`, `src/ui/qt/widgets/arena_2d_widget.py`, `src/ui/qt/widgets/gl_viewport.py` | 2026-11-16 |
| Gabriel | Alinear convencion angular de hombro en cinematica y firmware con calibracion real | `src/core/kinematics.py`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-16 |
| Gabriel | Corregir seguimiento absoluto de pasos en hombro y base sin perdida por streaming serial | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-16 |
| Gabriel | Corregir cinematica de pitch relativo a antebrazo y optimizar firmware ESP32 sin bloqueo | `src/core/kinematics.py`, `src/ui/qt/main_window.py`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-16 |
| Gabriel | Corregir inversion fisica de codo en envio serial y mapear calibracion de pitch 16 deg recto | `src/ui/qt/main_window.py`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-16 |
| Gabriel | Corregir cinematica directa inversa y postura Home para replicar exactamente foto 2 | `src/core/kinematics.py`, `config.py`, `src/ui/qt/main_window.py`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-16 |
| Gabriel | Corregir inversion de codo y postura Home horizontal en cinematica y firmware | `src/core/kinematics.py`, `config.py`, `src/ui/qt/main_window.py`, `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-16 |
| Gabriel | Crear firmware ESP32 temporal Pruebas_Brazo con direccion hombro invertida | `codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino` | 2026-11-16 |
| Gabriel | Actualizar medidas reales brazo L1=60 L2_L=60x120 L3=122 L5=110 muneca Pitch-Roll y calibraciones | `src/core/kinematics.py`, `src/ui/qt/widgets/gl_viewport.py`, `src/ui/qt/main_window.py`, `config.py` | 2026-11-16 |
| Gabriel | Rediseno UI Industrial y articulacion de garra 3D | `src/ui/qt/main_window.py`, `src/ui/qt/widgets/gl_viewport.py`, `src/ui/qt/styles/tokyo_night.py` | 2026-11-04 |
| Gabriel | Corregir swap 1 control y suavidad cartesiana brazo | `src/ui/qt/workers/gamepad_worker.py`, `src/ui/qt/main_window.py` | 2026-11-04 |
| Gabriel | Reparar suavidad y sincronizacion de brazo con Mando 2 | `src/ui/qt/workers/gamepad_worker.py`, `src/ui/qt/main_window.py` | 2026-11-04 |
| Gabriel | Integracion de mapa 2D de arena y telemetria 4 ruedas AGV | `src/ui/qt/main_window.py` | 2026-11-03 |
| Gabriel | Verificacion de respaldo y bloqueo | `config.py` | 2026-11-03 |
| Gabriel | Suite Industrial PyQt6 con Viewport GPU 60 FPS y control multihilo dual | `main_qt.py`, `src/ui/qt/*` | 2026-11-03 |
| Gabriel | Integración Cinemática DH, FK e IK real de 5 servos | `src/core/kinematics.py`, `src/core/collision.py` | 2026-10-27 |
| Gabriel | Base móvil diferencial 2-DOF AGV con odometría discreta | `src/rover/differential_drive.py` | 2026-10-27 |
| Gabriel | Controlador Dual (2 Personas / Carro maestro + Brazo) | `src/controllers/dual_operator_controller.py` | 2026-10-27 |
| Gabriel | Pipeline de Visión: ArUco ID 5 + Segmentación HSV y Homografía | `src/vision/tracker.py`, `camera.py`, `homography.py` | 2026-10-27 |
| Gabriel | Estructura base del proyecto y reglas de colaboración | Repositorio general | Inicial |

---

## 📌 BACKLOG / Tareas Pendientes para el Equipo
- [ ] **Módulo AGV 1**: Control de 4 motores DC con 2x puentes H TB6612FNG y 4 llantas omnidireccionales 60MM-K
- [ ] **Módulo Brazo 1**: Reemplazo de articulaciones de base y hombro por 2 motores a pasos con sensores de efecto Hall
- [ ] **Módulo Visión 1**: Calibración de plano de agarre y Pick & Place con cámara USB
- [ ] **Módulo GUI**: Pulido de layout y telemetría de motores en la suite PyQt6