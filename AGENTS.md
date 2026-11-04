# 🤖 Reglas Obligatorias para Agentes de Inteligencia Artificial (Antigravity & AI Assistants)

Bienvenido. Este repositorio pertenece a un proyecto colaborativo de robótica (Base Móvil AGV + Brazo Robótico 5/6 DOF).
Para evitar que los desarrolladores humanos tengan que realizar tareas manuales de Git o resolución de conflictos, **los agentes de IA son los responsables absolutos de mantener la sincronización y la integridad del código**.

Cualquier agente que opere en este repositorio **DEBE CUMPLIR ESTRICTAMENTE** las siguientes directivas:

---

## 🛑 PROTOCOLO OBLIGATORIO PRE-FLIGHT (Antes de editar cualquier archivo)

Antes de realizar cualquier modificación, crear archivos o proponer planes de edición:

1. **Ejecutar obligatoriamente el comando de inicio seguro**:
   ```bash
   python scripts/agent_guard.py start --dev "<Nombre_Desarrollador>" --task "<Breve_Descripción>" --files "<Archivo1,Archivo2>"
   ```
   * *Ejemplo para Gabriel*:
     `python scripts/agent_guard.py start --dev "Gabriel" --task "Ajuste de odometría" --files "src/rover/differential_drive.py"`
   * *Ejemplo para la compañera*:
     `python scripts/agent_guard.py start --dev "Compañera" --task "Segmentación de color" --files "src/vision/tracker.py"`

2. **Acción ante archivo bloqueado (Código de salida 2)**:
   * Si `agent_guard` reporta que el archivo está en `🟡 IN PROGRESS` por el otro desarrollador, el agente **TIENE PROHIBIDO TOCAR ESE ARCHIVO**.
   * Debe detenerse de inmediato y notificar al usuario:
     > *"El archivo [nombre] está actualmente siendo modificado por [compañero/a] en la tarea [tarea]. Para no sobreescribir su trabajo, esperaremos a que termine o podemos trabajar en otro módulo desacoplado."*

3. **Copia de seguridad automática (*Backup Copy*)**:
   * `agent_guard start` genera automáticamente una copia de respaldo con fecha y hora en `backups/`. Si algo sale mal, el archivo se puede restaurar en cualquier momento.

---

## 🚀 PROTOCOLO OBLIGATORIO POST-FLIGHT (Al terminar la tarea)

Una vez que el código ha sido modificado y probado:

1. **Verificar que el código compile**:
   ```bash
   python -m py_compile <archivos_modificados>
   ```

2. **Ejecutar obligatoriamente la liberación y sincronización con GitHub**:
   ```bash
   python scripts/agent_guard.py finish --dev "<Nombre_Desarrollador>" --msg "feat(<módulo>): <descripción_del_cambio>"
   ```
   * Esto moverá la tarea a `🟢 COMPLETED` en `TASKBOARD.md`.
   * Hará `git pull --rebase origin main` para asegurar que no haya desincronización.
   * Hará `git add .`, creará el commit y ejecutará `git push origin main` automáticamente.

---

## ⏪ REVERSIÓN RÁPIDA (Si algo sale mal)

Si el usuario solicita deshacer o el código no funcionó como se esperaba:
```bash
python scripts/agent_guard.py restore --file "<ruta_del_archivo>"
```
El archivo regresará de inmediato a la copia de seguridad previa al cambio.

