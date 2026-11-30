# Tablero portátil de 45.5 × 47.7 cm

Perfil: `tablero_490x470_6x6.json`. Usa el centro del ArUco 4 como origen (0,0,0),
+X a la derecha y +Y hacia arriba de la foto anotada; +Z sale del tablero.
Las medidas actuales aceptadas por el usuario son entre centros, no entre bordes:
455 mm entre columnas y 477 mm entre filas. Sustituyen los 490 × 470 mm iniciales.
El nombre del JSON se conserva para compatibilidad con las interfaces existentes.
Los cinco lados negros declarados son de 50 mm.

Se mantiene el 4 a mitad de las columnas (227.5 mm por lado). Los offsets verticales
233.4/243.6 mm conservan provisionalmente la proporción anterior de 230/240 mm;
son valores derivados, pendientes de comprobar desde el centro real del marcador 4.
El quinto marcador continúa fuera del ajuste para comprobar esa geometría.

## IDs comprobados en la foto

Los rótulos dibujados sobre la foto no coinciden con los códigos impresos. La
detección con OpenCV dio este orden, que es el que utiliza el perfil:

| Posición en la foto | Rótulo del dibujo | ID leído | X mm | Y mm |
| --- | --- | --- | --- | --- |
| Arriba izquierda | 0 | 3 | -227.5 | 233.4 |
| Arriba derecha | 1 | 0 | 227.5 | 233.4 |
| Abajo derecha | 2 | 1 | 227.5 | -243.6 |
| Abajo izquierda | 3 | 2 | -227.5 | -243.6 |
| Centro | 4 | 4 | 0 | 0 |

Las cuatro esquinas se detectaron con los diccionarios 6x6_50/100/250/1000,
que comparten esos códigos; no se identificaron con 4x4_50. Se elige 6x6_250
como diccionario compatible. El marcador del robot y el de la pieza deben usar
ese mismo diccionario. El perfil general 4x4 del proyecto se conserva para otros montajes.

Los impresos están cerca de un cuarto de vuelta horario respecto al patrón canónico.
Se incorporaron sus giros individuales estimados en el plano del tablero:

| ID | `yaw_deg` estimado | Desviación respecto a −90° |
| --- | --- | --- |
| 0 | −87.7° | +2.3° |
| 1 | −92.5° | −2.5° |
| 2 | −86.9° | +3.1° |
| 3 | −89.6° | +0.4° |
| 4 | −89.1° | +0.9° |

El signo positivo indica giro antihorario respecto a la colocación nominal,
mirando el tablero desde arriba. Se rectificaron por los centros exteriores las
17 fotos completas del tramo 1–18 de la sesión `20261130_120255_UTC_5deb9d54`,
se estimó el giro rígido con las cuatro esquinas y se tomó la mediana por ID.
La dispersión entre vistas fue de aproximadamente 0.4–1.0°; la décima de grado
expresa el valor guardado, no una garantía de precisión física.

Las fotos 19–26 no se usaron para estimar giros: siete tienen el marco completo
y se reservaron para comprobación. El ID4 sigue sin ajustar K ni poses, pero su
giro se estimó en las fotos iniciales; por eso su validación independiente se
comprueba en las reservadas. La lente aún no está validada y estos valores no
miden una inclinación fuera del plano. Si se gira o se vuelve a pegar un marcador,
hay que actualizar su orientación; mover el tablero entero no altera estos offsets.

La foto actualizada se verificó con el detector normal y refinamiento subpíxel:
se detectaron automáticamente los cinco IDs 0,1,2,3,4, incluido el central 4.
No se forzó su aceptación ni se redujo la comprobación del quinto marcador.
Esto verifica lectura de códigos en esa foto; no calibra la lente ni demuestra
por sí solo que las dimensiones físicas coincidan exactamente con el perfil.

Las 26 fotos originales de Camo se respaldaron con sus JSON y hashes SHA256. El
detector del calibrador encuentra el marco completo en 24; las fotos 10 y 25 no
dan las cinco referencias de forma estable. El ajuste con 455 × 477 mm mejora el
RMS de 6.558 a 2.915 px; incorporar los giros individuales lo reduce a **2.527 px**
en las 24 vistas completas. Todavía no pasa el límite de 2 px y la quinta referencia
llega a 8.569 px, por encima de sus 3 px. En la comprobación independiente, K se
estima con las 17 fotos iniciales: RMS de ajuste 1.431 px, RMS combinado de marco
en las siete fotos reservadas 4.947 px y peor quinta referencia 9.773 px. La mejora
del ajuste no significa que la calibración ya generalice a otras vistas.
Se conserva la serie para repetir el cálculo al comprobar medidas y planitud.
El perfil habitual mantiene los umbrales de 2/3 px. Tras aceptar el usuario el
ajuste aproximado, se preparó el perfil provisional de prueba descrito al final.

Al reemplazar los impresos, conservar cada ID en su posición y orientación,
lado negro de 50 mm, borde completo, margen blanco y superficie plana. Volver a
medir entre centros después de pegarlos. Si cambia alguna medida, actualizar el
perfil antes de calcular coordenadas para recoger; no compensarlo suponiendo
que los nuevos centros quedaron iguales.

Está disponible el [ArUco 4 listo en A4](aruco_4_6x6_50mm_A4.svg), con lado negro
50 mm y giro nominal de −90°. La parte superior de la hoja se orienta hacia la
fila de los IDs 3 y 0. El −89.1° estimado corresponde al impreso ya instalado;
si se reemplaza, comprobar su nueva orientación y actualizar el perfil.
Imprimir al 100 %, sin ajuste a página, y comprobar los 50 mm con regla.

Como alternativa, para generar **solo el 4 canónico** con el generador:

```powershell
python -m src.vision patterns --dictionary DICT_6X6_250 --marker-mm 50 --ids 4 --output src/vision/local/reimpresion_4
```

Se crean un SVG individual y una hoja A4 canónicos, además del patrón de ajedrez habitual.
En esa alternativa, la colocación nominal es un giro de 90° en sentido horario
respecto al SVG canónico, visto desde arriba. Registrar la orientación final del
impreso nuevo en el perfil.

## Cargar en la interfaz naranja

1. Sincronizar el código y abrir `main_qt.py`.
2. En **Visión Artificial → Cargar medidas del marco/base/pieza**, elegir
   `src/vision/profiles/tablero_490x470_6x6.json`.
3. Seleccionar la fuente que muestre Camo: se identificó **1** en la otra computadora;
   las 26 capturas tomadas en esta computadora registran la fuente **0**.
4. Usar **Iniciar Cámara** para comprobar los cinco IDs; la vista previa permite
   detectar sin calibración y sin mover el brazo.

Las medidas actuales de la base ID12 están configuradas. Para ajustar el montaje
en otra computadora, usar el formulario de base en **Configuración avanzada**;
se guarda una copia local en `src/vision/local/scene.json`.

## Pieza actual: marcador leído como 11

En la foto de la pieza verde, OpenCV detectó los IDs 0,1,2,3,4,11 con el mismo
diccionario 6x6_250. El marcador llamado inicialmente "5" se lee realmente como
**11**; este perfil usa `target_marker.id=11`, sin pedir reimprimir la etiqueta.
La plantilla general sigue usando 5; cargar este perfil para trabajar con esta pieza.

Medidas recibidas del usuario:

| Dato | Valor |
| --- | --- |
| Lado negro, sin margen blanco | Aproximadamente 22 mm |
| Plano impreso del marcador sobre la cartulina | 60 mm |
| Punta de la garra al sujetar, sobre la cartulina | 40 mm |
| Offset vertical del marcador al agarre | -20 mm |

Se configura `grasp_offset_marker_mm=[0,0,-20]`, suponiendo que la punta debe
quedar debajo del centro del marcador. Si el marcador está fuera del centro del
agarre deseado, medir los offsets X/Y y corregirlos. No inferirlos de una foto sin escala.
El objetivo Z=40 mm pertenece al marco del tablero; después se transforma al origen
del brazo mediante la posición y orientación medidas del marcador 12.

El tamaño 22 mm es nominal por ser una medida aproximada. Revisarlo con regla o
calibre antes de la validación física. La foto se usó para leer códigos y ver el
montaje, no para obtener K/distorsión ni posiciones métricas de la pieza.

El tablero puede transportarse a la entrega: si conserva medidas y rigidez, estas
coordenadas siguen sirviendo. Se recalcula la pose respecto a la cámara en cada frame.
Debe quedar plano; doblarlo o despegar/reubicar sus marcadores cambia la geometría.

El robot no necesita una posición fija respecto al tablero: el ArUco 12 localiza su
montaje. Sí se necesita el offset **fijo del 12 respecto al origen del brazo**, además
de las alturas de los marcadores y del offset del marcador de la pieza al punto de agarre.

## Base actual: marcador ID 12

El usuario confirmó **ID 12**, leído también en la vista previa de Camo con
`DICT_6X6_250`. Sustituye al 6 que se había reservado antes; la plantilla genérica
conserva su ID 6. El usuario informó estas medidas del ID12:

| Dato | Valor configurado |
| --- | --- |
| Lado negro exterior | 22 mm |
| Altura de la cara impresa sobre la cartulina | 64 mm |
| Giro de montaje | 0° aproximado |
| Desplazamiento X desde el origen del brazo | +90 mm: delante de la base |
| Desplazamiento Y desde el origen del brazo | 0 mm |
| Altura del centro del eje del hombro sobre cartulina | Aproximadamente 230 mm |
| Altura del origen del brazo sobre cartulina | 170 mm, derivada con L1 = 60 mm |
| Desplazamiento Z desde el origen del brazo | −106 mm, derivado de 64 − 170 |

El usuario aclaró que el ID12 está **90 mm delante de la base, en horizontal**.
En el modelo, **frente con B=0 es +X**, +Y es lateral izquierdo y +Z es vertical.
Se guarda `pose_in_arm_base.xyz_mm=[90,0,-106]`. El vector guardado va **del origen del brazo al
marcador**, no en sentido contrario. La descripción inicial «arriba» se refería
a la dirección en el plano, no a una diferencia de altura de 90 mm.

La altura de marcador (64 mm sobre cartulina) es distinta de su desplazamiento
Z respecto al origen del brazo. El eje del hombro del modelo está 60 mm sobre
ese origen: si se mide su altura física `h` desde cartulina, el offset Z del
marcador será `64 - (h - 60)` mm. Esta relación usa el L1 actual del modelo.
El usuario informó `h ≈ 230 mm`, por lo que el origen queda a 170 mm sobre
cartulina y el marcador 106 mm por debajo de él. Se registró como dato aproximado:
esa derivación es consistente con el modelo y aún requiere comprobación física.
El usuario confirmó que el impreso queda fijo al soporte y horizontal, sin girar
con B. Los campos del montaje quedan completos en la interfaz; la calibración de
lente y la precisión física permanecen pendientes. Completar estos campos no
aprueba la calibración de cámara ni elimina las comprobaciones de captura.

## Calibrar la lente sin imprimir otro patrón

Se puede usar este mismo marco. En la interfaz seleccionar **Calibrar con → Marco ArUco
existente**. El ajedrez ya no es requisito y los datos de la base no bloquean
esta calibración. En terminal, el equivalente es:

```powershell
python -m src.vision calibrate --pattern aruco --scene src/vision/profiles/tablero_490x470_6x6.json --images src/vision/capturas_calibracion/NOMBRE_DE_LA_SESION
```

Guardar 15–25 fotos originales desde la vista previa de Camo, con los cinco IDs visibles.
Variar posición, distancia e inclinación relativa de cámara/tablero en ambos ejes (unos
15–30° en diferentes direcciones); mantener el cartón plano y rígido, sin reubicar etiquetas.
Mover el teléfono o el tablero según sea cómodo, conservando enfoque, zoom y resolución.
Usar el botón **Guardar foto original**; el marco puede estar sin robot ni pieza.

Se requieren al menos 12 vistas aceptadas. Los cuatro exteriores ajustan K/distorsión y
poses; el 4 central se reserva como comprobación y no entra en ese ajuste. El método
descarta fotos repetidas, resoluciones mezcladas y referencias incompletas, y rechaza
vistas sin suficiente diversidad o errores por encima de los umbrales de calidad.

Las fotos iniciales de contexto se usaron para verificar códigos y montaje. Ya se recibieron
y respaldaron 26 originales de Camo; su ajuste todavía no pasa la validación indicada arriba.
La calibración de lente requiere esa serie de vistas; una sola foto con las medidas del
marco no sustituye el ajuste de K/distorsión.
La precisión física sigue pendiente de comprobar con distancias reales tras la calibración.

El [tablero de ajedrez](calibracion_ajedrez_9x6_20mm_A4.svg) queda como alternativa opcional:
A4 horizontal, 9×6 esquinas interiores y cuadros nominales de 20 mm. Solo quien elija ese
método necesita imprimirlo y medir sus cuadros; este montaje puede usar directamente los ArUco.

## Primera prueba con la calibración provisional aceptada

Archivos preparados con las 26 fotos originales de la sesión publicada en el
commit `3443c24` (24 vistas completas aceptadas; fotos 10 y 25 descartadas):

- [Calibración Camo 1280×720 provisional](camera_camo_1280x720_provisional.json).
- [Escena 455×477 para prueba provisional](tablero_455x477_prueba_provisional.json).

El RMS global del ajuste es **2.527 px** y el peor error del ID4 en esa serie es
**8.569 px**. Son medidas de ajuste en imagen; no garantizan una precisión de
agarre en milímetros. La comprobación previa con siete vistas reservadas obtuvo
4.947 px en referencias y hasta 9.773 px en el ID4, usando otra K ajustada solo
en las 17 vistas iniciales. Ese resultado se conserva en los metadatos; la
calibración provisional final usa las 24 vistas y aún no tiene validación física.

Solo la escena provisional admite **3 px** en las referencias y **10 px** en
el ID4. Conserva las demás comprobaciones de geometría, estabilidad y ruta.
Las medidas del tablero, los IDs y el montaje del brazo son iguales a los del
perfil habitual. El límite ampliado del ID4 permite probar el ajuste aceptado;
no reduce el error de las observaciones.

Para usar los archivos en la interfaz naranja:

1. Abrir **Visión Artificial → Configuración avanzada**.
2. En **Cargar medidas del marco / base / pieza**, elegir la escena provisional.
3. En **Cargar calibración de cámara**, elegir el archivo Camo provisional.
4. Mantener salida **1280×720** y el mismo teléfono, lente, zoom, enfoque y
   orientación de salida usados en las fotos. Seleccionar la fuente que muestre
   Camo (0 en esta computadora, 1 en la otra computadora identificada antes).
5. Iniciar la vista previa y comprobar distancias con una regla. Probar primero
   la ruta en simulación y después el agarre físico. No hace falta tomar más
   fotos para cargar este ajuste aproximado. El botón de recalibración conserva
   su criterio de ajuste habitual de 2 px; cargar estos JSON para esta prueba.

La actualización de firmware `af018d5` mueve la garra a GPIO4 y cambia la lectura
I2C y los offsets de Home. Los perfiles conservan sus medidas, calibración de
cámara e IDs: el pin se resuelve en firmware y la recogida usa las órdenes de
articulación habituales. Comprobar que el frente físico con **B=0** siga siendo
el usado para medir el montaje del ID12. Si ahora apunta a otro lado, medir y
actualizar el giro del montaje con el formulario local antes del rescate físico.
No convertir automáticamente el cambio del offset crudo del sensor en un giro
del marcador. Si B=0 conserva el mismo frente, este cambio de Home no requiere
ajustar el giro del perfil de visión.

En esta computadora también se guardaron una copia local de la calibración y
las rutas seleccionadas en las preferencias locales. Al abrir una ventana nueva
se pueden cargar estas preferencias; si una ventana anterior conserva otra
selección, elegir explícitamente ambos archivos.

### Dónde colocar el rescate para empezar

Empezar **cerca del ArUco 4 central**, dejando aproximadamente **8–10 cm entre
su centro y el centro de la pieza**, sin cubrir el código, su margen blanco ni
los otros marcadores. Es una disposición inicial cómoda para observar el
rescate; no implica que se haya medido menor error de cámara en ese punto.

Estacionar el carrito con la pieza **de frente al brazo, a unos 29 cm en
horizontal del eje de giro B**. Con el montaje informado, equivale a unos
**20 cm por delante del centro del ID12**. No medir desde el borde del carrito
ni usar la distancia diagonal desde el hombro.

El planificador actual produjo rutas completas de aproximación, descenso y
retirada a 27.5, 28.75 y 30 cm, desde la postura inicial configurada, con punta
de garra a 40 mm sobre cartulina, hombro a aproximadamente 230 mm, pitch −45°,
aproximación de 40 mm y retirada de 60 mm. A 25 y 32.5 cm no obtuvo esa ruta.
Esta comprobación usa el modelo, no motores. Otra postura, altura o pitch
pueden cambiar el alcance. Mantener visibles los IDs 0–4, 11 y 12.

Como la base viaja con el AGV, ningún ArUco del tablero garantiza por sí solo
que el brazo alcance: se conserva la posición de la pieza y se aproxima el
carrito hasta conseguir esa separación y una ruta aceptada.
