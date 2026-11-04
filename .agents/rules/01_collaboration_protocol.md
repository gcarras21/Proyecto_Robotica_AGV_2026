# Protocolo de Colaboración Multi-Agente (Antigravity & AI)

Este proyecto está configurado para un entorno de desarrollo en equipo con **múltiples agentes de Antigravity** operando en paralelo sobre el mismo repositorio.

Cualquier agente de Antigravity que opere en este espacio de trabajo **DEBE** cumplir estrictamente las siguientes reglas automáticas:

---

## 1. Regla Pre-Flight Obligatoria (Antes de Modificar Código)

Antes de proponer un plan definitivo o modificar archivos:
1. **Ejecutar `agent_guard start`**:
   ```bash
   python scripts/agent_guard.py start --dev "<Nombre>" --task "<Descripción>" --files "<Archivos>"
   ```
   * Esto ejecuta automáticamente `git pull --rebase origin main`, descarga el código más reciente de la compañera, genera una copia de seguridad en `backups/` y bloquea el archivo en `TASKBOARD.md`.
2. **Acción ante conflicto (Código de salida 2)**:
   * Si el archivo ya está en `🟡 IN PROGRESS` por el otro compañero/a, **NO LO MODIFIQUES**.
   * Avisa al usuario de inmediato: *"El archivo [nombre] está siendo modificado actualmente por [compañera/o]. Esperaremos a que finalice o trabajaremos en otra capa."*

---

## 2. Regla Post-Flight Obligatoria (Al Concluir la Tarea)

Una vez terminadas y probadas las modificaciones:
1. **Ejecutar `agent_guard finish`**:
   ```bash
   python scripts/agent_guard.py finish --dev "<Nombre>" --msg "<Commit Message>"
   ```
   * Esto mueve la tarea a `🟢 COMPLETED` en `TASKBOARD.md`.
   * Hace `git pull --rebase origin main`, `git add .`, `git commit` y `git push origin main` automáticamente.

---

## 3. Respeto Estricto de la Arquitectura en Capas
- La interfaz (`src/ui/`) **NUNCA** debe contener comandos seriales directos ni cálculos cinemáticos pesados.
- La comunicación serial vive exclusivamente en `src/hardware/` (o `src/comms/`).
- La lógica cinemática y de estados vive exclusivamente en `src/core/`.
- La odometría y cinemática del AGV vive exclusivamente en `src/rover/`.
