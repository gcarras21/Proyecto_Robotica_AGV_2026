# Prueba del PWM del AGV con carga

## Simular sin hardware

Abre la aplicación Qt desde la raíz del proyecto.

```powershell
py -3.13 -m pip install -r requirements.txt
py -3.13 main_qt.py
```

En **AGV & Odometría**, mueve el slider **PWM máximo del carrito**.
Prueba **60%**, **0%** y **100%** con el mando o manteniendo pulsado un
botón direccional. La velocidad estimada sube en rampa y cae a cero al soltar.
El valor inicial de cada sesión es **60% (153/255)**. La estimación usa
velocidades nominales y un escalado lineal del límite.

## Preparar el carrito

1. Abre `AGV_ESPNow/AGV_ESPNow.ino` desde el ZIP descomprimido. Compila y
   cárgalo al ESP32 receptor del chasis desde Arduino IDE. La compilación de
   referencia usa la placa **ESP32 Dev Module** (`esp32:esp32:esp32`) y el
   core Arduino ESP32 **3.3.8**.
2. Conecta en la aplicación el puerto USB del Maestro ESP-NOW. El Maestro y
   el firmware del brazo conservan sus versiones actuales.
3. Comprueba el valor **Confirmado por ESP32** antes de evaluar el límite
   físico. Si indica **Sin confirmación**, revisa la versión del receptor y
   el enlace. Deja las ruedas libres para la primera comprobación.
4. Inicia **Diagnóstico en pista**. Verifica que **0%** confirmado deja las
   ruedas sin PWM incluso al mandar avance. Después ajusta a **60%** y observa
   que cada **PWM real** queda entre **−153 y +153**. Compara el gatillo a
   media carrera y a fondo. Suelta el mando entre pruebas.

## Comparar en pista

1. Registra primero una sesión sin el brazo y marca el inicio del ensayo.
2. Con el brazo montado, empieza en **60%, 600 ms y corrección por encoders
   activada**. Prueba avance, reversa, giro y lateral por separado.
3. Repite la misma secuencia con la corrección desactivada. Los valores
   **Trim** deben quedar en cero y los conteos de **Pulsos** seguir visibles.
4. Si le falta fuerza al arrancar, aumenta el límite en pasos de **5 puntos
   porcentuales**. Si se reinicia, marca el evento y vuelve al último ajuste
   estable. Valida durante cinco minutos de maniobras con carga.
5. Si retirar el brazo también desconecta sus accionamientos, repite con
   peso inerte equivalente para distinguir el efecto de la carga mecánica.

Al finalizar el registro, **Abrir carpeta** muestra el CSV, el informe y la
gráfica. La línea discontinua de la gráfica marca el techo aplicado. El CSV
registra el techo solicitado y aplicado, la rampa, los pulsos crudos, los
reinicios y el PWM previo al techo y final por rueda. El duty cycle es el
porcentaje de encendido del PWM. La corriente, el voltaje y el límite estable
con la carga se evalúan con la prueba física y la instrumentación disponible.

Para verificar la implementación sin hardware, ejecuta `py -3.13 -m pytest -q`.
Las pruebas C++ usan `g++`, `clang++` o el paquete Python `ziglang`.
