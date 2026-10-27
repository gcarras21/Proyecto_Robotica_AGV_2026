# Protocolo de Colaboración Multi-Agente (Antigravity)

Este proyecto está configurado para un entorno de desarrollo en equipo con **múltiples agentes de Antigravity** operando en paralelo sobre el mismo repositorio.

Cualquier agente de Antigravity que opere en este espacio de trabajo **DEBE** cumplir estrictamente las siguientes reglas antes de realizar modificaciones.

---

## 1. Regla Pre-Flight (Lectura Obligatoria de `TASKBOARD.md`)

Antes de proponer un plan, modificar código o crear archivos:
1. **Inspeccionar `TASKBOARD.md`**:
   - Revisa la sección `## 🟡 IN PROGRESS (Archivos Bloqueados)`.
   - Si el archivo o módulo que pretendes modificar está listado allí por otro desarrollador, **NO LO MODIFIQUES DIRECTAMENTE**.
2. **Acción ante conflicto detectado**:
   - Notifica inmediatamente al usuario: *"El archivo [nombre] está siendo modificado actualmente por [desarrollador]. Para evitar colisiones, trabajaremos en su capa complementaria o esperaremos a que finalice."*
   - Si la tarea es una nueva funcionalidad (por ejemplo, agregar botones Play/Stop mientras se rediseña la UI), colócala en `src/controllers/` o crea un componente desacoplado en vez de editar el archivo en conflicto.
3. **Reclamar bloqueo (Claim)**:
   - Antes de escribir código, añade tu tarea a la sección `IN PROGRESS` en `TASKBOARD.md` con tu nombre, tarea y archivos que vas a tocar (o ejecuta `python scripts/taskboard_tool.py claim --dev "<nombre>" --task "<tarea>" --files "<archivos>"`).

---

## 2. Regla Post-Flight (Liberación de Bloqueo a `DONE`)

Una vez que hayas terminado tu tarea y verificado que el código compila/funciona:
1. Actualiza `TASKBOARD.md`:
   - Mueve tu entrada de `IN PROGRESS` a `## 🟢 COMPLETED (DONE - Archivos Liberados)`.
   - O ejecuta `python scripts/taskboard_tool.py release --dev "<nombre>"`.
2. Proporciona un resumen claro de los archivos modificados para facilitar el commit y merge en Git.

---

## 3. Respeto Estricto de la Arquitectura en Capas
- No mezclar capas: la interfaz (`src/ui/`) **NUNCA** debe contener comandos seriales directos ni cálculos cinemáticos.
- La comunicación serial vive exclusivamente en `src/comms/`.
- La lógica cinemática y de estados vive exclusivamente en `src/core/`.
- La orquestación y eventos viven exclusivamente en `src/controllers/`.
