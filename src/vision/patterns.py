"""Patrones SVG con medidas físicas para imprimir a tamaño real."""
from pathlib import Path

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


def generate_patterns(output_dir):
    """A4, tablero 9×6 esquinas interiores y ArUco 0–6 de lado negro 40 mm."""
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
    dictionary = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
    sheet = ['<text x="105" y="15" font-size="4" text-anchor="middle">'
             'DICT_4X4_50 | black side 40 mm | print 100%</text>']
    files = [board]
    for marker_id in range(7):
        role = 'REFERENCE' if marker_id < 5 else ('TARGET' if marker_id == 5 else 'ARM BASE')
        title = f'ID {marker_id} - {role}'
        single = marker_cells(dictionary, marker_id, 10, 10, 40)
        single.append(f'<text x="30" y="61" text-anchor="middle" font-size="3">{title}</text>')
        path = destination / f'aruco_{marker_id}_40mm.svg'
        path.write_text(_svg(60, 70, single), encoding='utf-8')
        files.append(path)
        x, y = 20 + (marker_id % 3) * 65, 30 + (marker_id // 3) * 80
        sheet.extend(marker_cells(dictionary, marker_id, x, y, 40))
        sheet.append(f'<text x="{x + 20}" y="{y + 52}" text-anchor="middle" font-size="3">{title}</text>')
    path = destination / 'arucos_0_a_6_40mm_A4.svg'
    path.write_text(_svg(210, 297, sheet), encoding='utf-8')
    files.append(path)
    return files
