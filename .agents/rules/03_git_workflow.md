# Flujo de Trabajo en Git para el Equipo

Para evitar colisiones entre commits de ambos programadores y sus agentes en GitHub:

1. **Ramas Descriptivas**:
   - Para Gabriel: `feat/gabriel/<nombre-tarea>` (ej. `feat/gabriel-arm-ui-redesign`)
   - Para Compañera: `feat/compañera/<nombre-tarea>` (ej. `feat/compañera-arm-play-stop`)
2. **Sincronización Previa (`git pull`)**:
   - Antes de iniciar cualquier tarea, ejecutar siempre `git pull origin main` para tener los últimos cambios del otro compañero.
3. **Commits Atómicos**:
   - Commits pequeños y con mensajes semánticos:
     - `feat(ui): rediseño moderno del panel de control del brazo`
     - `feat(controller): agregar métodos play, pause y stop con validación de seguridad`
4. **Merge Limpio**:
   - Al seguir la arquitectura en capas, cada rama modificará archivos distintos (`src/ui` vs `src/controllers`), por lo que los Pull Requests o merges a `main` se integrarán limpiamente sin conflictos.
