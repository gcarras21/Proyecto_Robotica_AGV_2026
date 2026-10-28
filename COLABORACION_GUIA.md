# Guía de Colaboración: ¿Cómo entra tu compañera y cómo ven cambios en tiempo real?

Esta guía explica el flujo exacto para que ambos desarrolladores trabajen en sincronía usando sus agentes de Antigravity.

---

## Opción 1: Flujo con GitHub (Asíncrono y Autónomo)

Este es el método estándar cuando cada quien programa en su casa o en computadoras separadas.

### Repositorio Oficial en GitHub:
`https://github.com/gcarras21/Proyecto_Robotica_AGV_2026`

### ¿Cómo entra ella? (Ella lo hace en su máquina una sola vez)
1. Tu compañera abre su terminal y ejecuta:
   ```bash
   git clone https://github.com/gcarras21/Proyecto_Robotica_AGV_2026.git
   ```
2. Abre la carpeta clonada en su **Antigravity IDE** (`File` -> `Open Folder...`).
3. ¡Listo! Su agente de Antigravity detectará en automático la carpeta `.agents/rules/` y respetará el protocolo de colaboración.

### Paso 3: ¿Cómo se actualizan los cambios?
- **Antes de pedirle algo a su agente**, ella (o su agente) simplemente ejecuta:
  ```bash
  git pull
  ```
- **Cuando ella termine su tarea**:
  ```bash
  git add .
  git commit -m "feat(controller): agregar botones play y stop"
  git push
  ```
- Gracias a la arquitectura desacoplada y al `TASKBOARD.md`, **nunca tendrán colisiones**.

---

## Opción 2: Ver Cambios "Al Momento" en Tiempo Real (Live Share)

Si están trabajando al mismo tiempo (ej. en llamada por Discord/Google Meet o juntos en el laboratorio) y quieren ver los cambios **al segundo**, sin tener que hacer `git push` y `git pull` a cada rato:

### Antigravity IDE soporta VS Code Live Share:
1. En tu Antigravity IDE, ve a la pestaña de Extensiones (`Ctrl`+`Shift`+`X`).
2. Busca e instala **Live Share** (de Microsoft).
3. Haz clic en el botón **Live Share** en la barra de estado inferior.
4. Se generará un enlace (ej: `https://prod.liveshare.vsengsaas.visualstudio.com/join?...`).
5. Pásale ese enlace a tu compañera:
   - Ella abre ese enlace en su propio Antigravity IDE o navegador.
   - **¡Ambos ven el mismo código en vivo!**
   - Si tu agente modifica `arm_view.py`, ella ve cómo el código se escribe en su pantalla en tiempo real.
