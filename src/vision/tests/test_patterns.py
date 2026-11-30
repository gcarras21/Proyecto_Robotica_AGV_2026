"""Los SVG se rasterizan con Qt y se decodifican con OpenCV, sin cámara."""
import os
import xml.etree.ElementTree as ET

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import cv2
import numpy as np
import pytest
from PyQt6.QtGui import QImage, QPainter
from PyQt6.QtSvg import QSvgRenderer
from PyQt6.QtWidgets import QApplication

from src.vision.__main__ import main
from src.vision.patterns import generate_patterns


@pytest.fixture(scope='session')
def svg_app():
    return QApplication.instance() or QApplication([])


def rasterize(path, pixels_per_mm=4):
    root = ET.parse(path).getroot()
    width = float(root.attrib['width'].removesuffix('mm'))
    height = float(root.attrib['height'].removesuffix('mm'))
    renderer = QSvgRenderer(str(path))
    assert renderer.isValid()
    image = QImage(round(width * pixels_per_mm), round(height * pixels_per_mm), QImage.Format.Format_RGBA8888)
    image.fill(0xffffffff)
    painter = QPainter(image)
    try:
        renderer.render(painter)
    finally:
        painter.end()
    data = image.bits()
    data.setsize(image.sizeInBytes())
    return np.frombuffer(data, dtype=np.uint8).reshape(image.height(), image.width(), 4).copy()


def test_cli_generates_matching_6x6_marker4_with_physical_50mm_side(tmp_path, svg_app):
    assert main(['patterns', '--dictionary', 'DICT_6X6_250', '--marker-mm', '50', '--ids', '4',
                 '--output', str(tmp_path)]) == 0
    path = tmp_path / 'aruco_4_50mm.svg'
    frame = rasterize(path)
    detector = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_6X6_250))
    corners, ids, _ = detector.detectMarkers(cv2.cvtColor(frame, cv2.COLOR_RGBA2GRAY))
    assert ids.ravel().tolist() == [4]
    sides = np.linalg.norm(np.roll(corners[0][0], -1, axis=0) - corners[0][0], axis=1)
    np.testing.assert_allclose(sides / 4, 50, atol=.6)
    assert len(list(tmp_path.glob('*.svg'))) == 3


def test_default_sheet_still_contains_all_seven_4x4_codes(tmp_path, svg_app):
    files = generate_patterns(tmp_path)
    assert len(files) == 9
    frame = rasterize(tmp_path / 'arucos_0_a_6_40mm_A4.svg')
    detector = cv2.aruco.ArucoDetector(cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50))
    _, ids, _ = detector.detectMarkers(cv2.cvtColor(frame, cv2.COLOR_RGBA2GRAY))
    assert sorted(ids.ravel().tolist()) == list(range(7))


def test_invalid_print_settings_create_no_partial_files(tmp_path):
    output = tmp_path / 'invalid'
    with pytest.raises(ValueError):
        generate_patterns(output, 'DICT_6X6_250', 100, [4])
    assert not output.exists()
