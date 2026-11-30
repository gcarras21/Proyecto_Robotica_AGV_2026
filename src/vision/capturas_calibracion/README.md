# Fotos originales para calibrar con el marco ArUco

La pestaña **Visión Artificial** guarda cada PNG original y su JSON de contexto en
una subcarpeta de sesión dentro de esta carpeta. Los nombres incluyen fecha UTC y
un identificador para distinguir capturas de varias computadoras.

1. Actualizar el proyecto y abrir la interfaz naranja.
2. Seleccionar la cámara de Camo (en la computadora de pruebas se identificó como **1**).
3. Pulsar **Iniciar Cámara** y **Guardar foto original para calibrar** en cada pose.
4. Tomar 15–25 fotos con los cinco ArUco del marco completos, distintas posiciones,
   distancias e inclinaciones; conservar el tablero plano y las medidas del perfil.
5. Pulsar **Cerrar cámara** y luego **Subir fotos a GitHub**.
6. Esperar **fotos compartidas** y avisar al agente. **Ver fotos en GitHub** abre
   exactamente la carpeta publicada. No hace falta enviar los PNG por el chat.

Guardar una foto no la sube por sí solo. El botón de subida necesita conexión y la
autenticación Git de la computadora. Si falla, los originales siguen guardados y
se puede reintentar. El selector **…** permite recuperar una sesión anterior.

La publicación crea una rama `vision/fotos-calibracion-…` con los PNG y sus JSON.
No cambia `main`, la rama local, los cambios de código pendientes ni lo que otros
desarrolladores hayan preparado para commit. No hace falta fusionar la rama para
que el agente descargue y analice las fotos. No envía comandos al robot.

Los JSON conservan hora UTC, resolución real, fuente de cámara, resolución solicitada
y el perfil de escena usado al capturar. Las fotos no tienen anotaciones, recortes ni
reescalado de la ventana. Todavía deben pasar la detección y validación de calibración.
