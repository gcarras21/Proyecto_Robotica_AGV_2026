# Tablero portátil de 49 × 47 cm

Perfil: `tablero_490x470_6x6.json`. Usa el centro del ArUco 4 como origen (0,0,0),
+X a la derecha y +Y hacia arriba de la foto anotada; +Z sale del tablero.
Las medidas confirmadas por el usuario son entre centros, no entre bordes:
490 mm entre columnas, 470 mm entre filas, 230 mm del 4 a la fila superior,
240 mm a la inferior y 245 mm a cada columna. Los cinco lados negros miden 50 mm.

## IDs comprobados en la foto

Los rótulos dibujados sobre la foto no coinciden con los códigos impresos. La
detección con OpenCV dio este orden, que es el que utiliza el perfil:

| Posición en la foto | Rótulo del dibujo | ID leído | X mm | Y mm |
| --- | --- | --- | --- | --- |
| Arriba izquierda | 0 | 3 | -245 | 230 |
| Arriba derecha | 1 | 0 | 245 | 230 |
| Abajo derecha | 2 | 1 | 245 | -240 |
| Abajo izquierda | 3 | 2 | -245 | -240 |
| Centro | 4 | 4 | 0 | 0 |

Las cuatro esquinas se detectaron con los diccionarios 6x6_50/100/250/1000,
que comparten esos códigos; no se identificaron con 4x4_50. Se elige 6x6_250
como diccionario compatible. El marcador del robot y el de la pieza deben usar
ese mismo diccionario. El perfil general 4x4 del proyecto se conserva para otros montajes.

Los impresos de la foto están girados aproximadamente un cuarto de vuelta
horario respecto al patrón canónico: `yaw_deg=-90`. Verificar su alineación
al probar el video calibrado. Si se gira o se vuelve a pegar un marcador,
hay que actualizar su orientación; mover el tablero entero no altera estos offsets.

La foto actualizada se verificó con el detector normal y refinamiento subpíxel:
se detectaron automáticamente los cinco IDs 0,1,2,3,4, incluido el central 4.
No se forzó su aceptación ni se redujo la comprobación del quinto marcador.
Esto verifica lectura de códigos en esa foto; no calibra la lente ni demuestra
por sí solo que las dimensiones físicas coincidan exactamente con el perfil.

Al reemplazar los impresos, conservar cada ID en su posición y orientación,
lado negro de 50 mm, borde completo, margen blanco y superficie plana. Volver a
medir entre centros después de pegarlos. Si cambia alguna medida, actualizar el
perfil antes de calcular coordenadas para recoger; no compensarlo suponiendo
que los nuevos centros quedaron iguales.

Está disponible el [ArUco 4 listo en A4](aruco_4_6x6_50mm_A4.svg), con lado negro
50 mm y el giro de este perfil ya incorporado. La parte superior de la hoja
se orienta hacia la fila de los IDs 3 y 0. No requiere un giro adicional.
Imprimir al 100 %, sin ajuste a página, y comprobar los 50 mm con regla.

Como alternativa, para generar **solo el 4 canónico** con el generador:

```powershell
python -m src.vision patterns --dictionary DICT_6X6_250 --marker-mm 50 --ids 4 --output src/vision/local/reimpresion_4
```

Se crean un SVG individual y una hoja A4 canónicos, además del patrón de ajedrez habitual.
En esa alternativa, para conservar `yaw_deg=-90`, colocar el marcador girado 90°
en sentido horario respecto al SVG canónico, visto desde arriba de este tablero.

## Cargar en la interfaz naranja

1. Sincronizar el código y abrir `main_qt.py`.
2. En **Visión Artificial → Cargar medidas del marco/base/pieza**, elegir
   `src/vision/profiles/tablero_490x470_6x6.json`.
3. En la computadora identificada por el usuario, **Cámara / video = 1**.
4. Usar **Iniciar Cámara** para comprobar los cinco IDs; la vista previa permite
   detectar sin calibración y sin mover el brazo.

Para completar las medidas que falten, guardar una copia de este perfil en
`src/vision/local/scene.json` y rellenar los campos pendientes. Los de la base
siguen en `null`; no se asigna automáticamente el tamaño de los marcadores del marco al del robot.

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
del brazo mediante la posición y orientación medidas del marcador 6.

El tamaño 22 mm es nominal por ser una medida aproximada. Revisarlo con regla o
calibre antes de la validación física. La foto se usó para leer códigos y ver el
montaje, no para obtener K/distorsión ni posiciones métricas de la pieza.

El tablero puede transportarse a la entrega: si conserva medidas y rigidez, estas
coordenadas siguen sirviendo. Se recalcula la pose respecto a la cámara en cada frame.
Debe quedar plano; doblarlo o despegar/reubicar sus marcadores cambia la geometría.

El robot no necesita una posición fija respecto al tablero: el ArUco 6 localiza su
montaje. Sí se necesita el offset **fijo del 6 respecto al origen del brazo**, además
de las alturas de los marcadores y del offset del marcador de la pieza al punto de agarre.

## Calibrar la lente sin imprimir otro patrón

Se puede usar este mismo marco. En la interfaz seleccionar **Calibrar con → Marco ArUco
existente**. El ajedrez ya no es requisito y los datos de la base no bloquean
esta calibración. En terminal, el equivalente es:

```powershell
python -m src.vision calibrate --pattern aruco --scene src/vision/profiles/tablero_490x470_6x6.json --images src/vision/local/fotos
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

Las fotos de contexto ya enviadas se usaron para verificar códigos y montaje. Para calibrar
el flujo real necesitamos las originales de Camo. La calibración de lente requiere esa
serie de vistas; una sola foto con las medidas del marco no sustituye el ajuste de K/distorsión.
La precisión física sigue pendiente de comprobar con distancias reales tras la calibración.

El [tablero de ajedrez](calibracion_ajedrez_9x6_20mm_A4.svg) queda como alternativa opcional:
A4 horizontal, 9×6 esquinas interiores y cuadros nominales de 20 mm. Solo quien elija ese
método necesita imprimirlo y medir sus cuadros; este montaje puede usar directamente los ArUco.
