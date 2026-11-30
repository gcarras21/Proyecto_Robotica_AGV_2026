"""Patrones SVG con medidas físicas para imprimir a tamaño real."""
from pathlib import Path
import math

import cv2


def _svg(width, height, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}mm" height="{height}mm" '
            f'viewBox="0 0 {width} {height}">\n'
            f'<rect width="{width}" height="{height}" fill="white"/>\n' + '\n'.join(body) + '\n</svg>\n')


def marker_cells(dictionary, marker_id, x, y, side_mm):
    bits = int(dictionary.markerSize) + 2  # borde negro de una celda
    if hasattr(cv2.aruco, 'generateImageMarker'):
        image = cv2.aruco.generateImageMarker(dictionary, marker_id, bits)
    else:
        image = cv2.aruco.drawMarker(dictionary, marker_id, bits)
    step = side_mm / bits
    return [f'<rect x="{x + column * step:.6f}" y="{y + row * step:.6f}" '
            f'width="{step:.6f}" height="{step:.6f}" fill="black"/>'
            for row in range(bits) for column in range(bits) if image[row, column] == 0]


def generate_patterns(output_dir, dictionary_name='DICT_4X4_50', marker_mm=40.0, marker_ids=None):
    """Tablero 9×6 y ArUco SVG medidos. Por defecto conserva 4×4, 40 mm, IDs 0–6."""
    if not isinstance(dictionary_name, str) or not dictionary_name.startswith('DICT_') or not hasattr(cv2.aruco, dictionary_name):
        raise ValueError('Diccionario ArUco desconocido')
    dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, dictionary_name))
    if not math.isfinite(marker_mm) or not 10 <= marker_mm <= 50:
        raise ValueError('El lado negro debe estar entre 10 y 50 mm para estos impresos A4')
    ids = list(range(7)) if marker_ids is None else list(marker_ids)
    if (not 1 <= len(ids) <= 9 or len(ids) != len(set(ids)) or
            any(isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(dictionary.bytesList) for i in ids)):
        raise ValueError('Indicar entre 1 y 9 IDs distintos y válidos para el diccionario')
    destination = Path(output_dir)
    destination.mkdir(parents=True, exist_ok=True)
    body = ['<text x="148.5" y="20" font-size="4" text-anchor="middle">'
            '9 x 6 inner corners | square 20 mm | print 100%</text>']
    # 10×7 cuadros -> 9×6 esquinas interiores. Patrón centrado en A4 horizontal.
    for row in range(7):
        for column in range(10):
            if (row + column) % 2 == 0:
                body.append(f'<rect x="{48.5 + column * 20}" y="{35 + row * 20}" '
                            'width="20" height="20" fill="black"/>')
    body.append('<text x="148.5" y="190" font-size="4" text-anchor="middle">'
                'Measure printed squares. Disable fit to page.</text>')
    board = destination / 'tablero_9x6_cuadro20mm_A4.svg'
    board.write_text(_svg(297, 210, body), encoding='utf-8')
    side = float(marker_mm)
    side_label = f'{side:g}'
    sheet = ['<text x="105" y="15" font-size="4" text-anchor="middle">'
             f'{dictionary_name} | black side {side_label} mm | print 100%</text>']
    files = [board]
    for index, marker_id in enumerate(ids):
        role = 'REFERENCE' if marker_id < 5 else ('TARGET' if marker_id == 5 else ('ARM BASE' if marker_id == 6 else 'MARKER'))
        title = f'ID {marker_id} - {role}'
        single = marker_cells(dictionary, marker_id, 10, 10, side)
        single.append(f'<text x="{(side + 20) / 2}" y="{side + 21}" text-anchor="middle" font-size="3">{title}</text>')
        single.append(f'<text x="{(side + 20) / 2}" y="{side + 30}" text-anchor="middle" font-size="3">{dictionary_name}</text>')
        path = destination / f'aruco_{marker_id}_{side_label}mm.svg'
        path.write_text(_svg(side + 20, side + 40, single), encoding='utf-8')
        files.append(path)
        x, y = (index % 3 + .5) * 70 - side / 2, 35 + (index // 3) * 85
        sheet.extend(marker_cells(dictionary, marker_id, x, y, side))
        sheet.append(f'<text x="{x + side / 2}" y="{y + side + 12}" text-anchor="middle" font-size="3">{title}</text>')
    group = '0_a_6' if ids == list(range(7)) else '_'.join(map(str, ids))
    path = destination / f'arucos_{group}_{side_label}mm_A4.svg'
    path.write_text(_svg(210, 297, sheet), encoding='utf-8')
    files.append(path)
    return files
