"""Calibración sin ajedrez: geometría real del marco y fotos sintéticas decodificadas."""
import copy
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.vision.aruco_pipeline import SceneConfig
from src.vision.aruco_calibration import calibrate_aruco_observations, calibrate_aruco_photos
from src.vision.calibration import CalibrationError, CameraCalibration
from src.vision.__main__ import main
from src.vision.tests.test_aruco_geometry import render_markers


def aruco_views(count=18, distortion=True, tilted=True):
    path = Path(__file__).parents[1] / 'profiles' / 'tablero_490x470_6x6.json'
    data = json.loads(path.read_text(encoding='utf-8'))
    scene = SceneConfig(data)
    k = np.array([[1000., 0, 640], [0, 1010., 480], [0, 0, 1]])
    d = np.array([-.08, .015, .0003, -.0002, 0]) if distortion else np.zeros(5)
    views = []
    for i in range(count):
        tilt = [-.375 + .15 * (i % 6), -.27 + .18 * (i % 4), -.12 + .12 * (i % 3)] if tilted else [0., 0., 0.]
        rotation = cv2.Rodrigues(np.array(tilt))[0] @ np.diag([1., -1., -1.])
        rvec = cv2.Rodrigues(rotation)[0]
        tvec = np.array([-130. + 65 * (i % 5), -70. + 70 * (i % 3), 850. + 70 * (i % 5)])
        view = {}
        for marker in data['reference_markers']:
            angle = np.deg2rad(marker['yaw_deg'])
            z = np.array([[np.cos(angle), -np.sin(angle), 0],
                          [np.sin(angle), np.cos(angle), 0], [0, 0, 1]])
            h = marker['length_mm'] / 2
            local = np.array([[-h, h, 0], [h, h, 0], [h, -h, 0], [-h, -h, 0]])
            corners = local @ z.T + [*marker['center_xy_mm'], 0]
            view[marker['id']] = cv2.projectPoints(corners, rvec, tvec, k, d)[0].reshape(4, 2)
        views.append(view)
    return scene, k, d, views


def write_aruco_photos(folder, count=16):
    folder.mkdir(parents=True, exist_ok=True)
    scene, k, _, views = aruco_views(count, distortion=False)
    scene_path = folder / 'scene.json'
    scene_path.write_text(json.dumps(scene.data), encoding='utf-8')
    paths = []
    for index, view in enumerate(views):
        frame = render_markers(list(view.items()), scene.dictionary)
        path = folder / f'foto_{index}.png'
        cv2.imencode('.png', frame)[1].tofile(str(path))
        paths.append(path)
    return scene, k, scene_path, paths


def test_recovers_intrinsics_without_robot_and_excludes_elevated_piece():
    scene, k, d, views = aruco_views()
    # Este caso prueba una base sin medir, aunque el perfil real ya tenga altura.
    scene.base['height_above_reference_mm'] = None
    assert scene.base['height_above_reference_mm'] is None
    for view in views:
        view[11] = np.full((4, 2), np.nan)  # La pieza no pertenece al marco de calibración.
    result = calibrate_aruco_observations(views, (1280, 960), scene)
    np.testing.assert_allclose(result.camera_matrix, k, atol=.2)
    np.testing.assert_allclose(result.distortion.ravel(), d, atol=.002)
    assert result.details['pattern'] == 'aruco_board'
    assert result.details['fit_marker_ids'] == [0, 1, 2, 3]
    assert result.details['validation_marker_id'] == 4
    assert result.details['validation_used_for_fitting'] is False
    assert result.details['max_validation_rms_px'] < .01
    assert result.details['physical_accuracy_verified'] is False


def test_fifth_marker_detects_geometry_that_was_not_used_to_fit_camera():
    scene, _, _, views = aruco_views()
    for view in views:
        view[4] += [15, 0]
    with pytest.raises(CalibrationError, match='quinta referencia'):
        calibrate_aruco_observations(views, (1280, 960), scene)


def test_one_photo_and_repeated_views_do_not_calibrate_a_lens():
    scene, _, _, views = aruco_views()
    with pytest.raises(CalibrationError, match='al menos 12'):
        calibrate_aruco_observations(views[:1], (1280, 960), scene)
    with pytest.raises(CalibrationError, match='diversidad'):
        calibrate_aruco_observations([views[0]] * 12, (1280, 960), scene)
    frontal_scene, _, _, frontal = aruco_views(distortion=False, tilted=False)
    with pytest.raises(CalibrationError):
        calibrate_aruco_observations(frontal, (1280, 960), frontal_scene)


def test_missing_reference_measure_or_marker_and_cancellation_are_explicit():
    scene, _, _, views = aruco_views()
    broken = copy.deepcopy(scene.data)
    broken['reference_markers'][0]['length_mm'] = None
    with pytest.raises(CalibrationError, match='medidas del marco'):
        calibrate_aruco_observations(views, (1280, 960), SceneConfig(broken))
    del views[0][4]
    with pytest.raises(CalibrationError, match='cinco ArUco'):
        calibrate_aruco_observations(views, (1280, 960), scene)
    with pytest.raises(CalibrationError, match='cancelada'):
        calibrate_aruco_photos([], scene, cancel_requested=lambda: True)


def test_original_photo_detection_and_cli_create_calibration_without_chessboard(tmp_path):
    scene, k, scene_path, paths = write_aruco_photos(tmp_path)
    duplicate = tmp_path / 'repetida.png'
    duplicate.write_bytes(paths[0].read_bytes())
    wrong_size = tmp_path / 'otra_resolucion.png'
    cv2.imencode('.png', np.full((480, 640, 3), 255, dtype=np.uint8))[1].tofile(str(wrong_size))
    result = calibrate_aruco_photos(paths + [duplicate, wrong_size], scene)
    assert result.details['views'] >= 12
    assert 'repetida' in result.details['rejected_images'][str(duplicate)]
    assert 'resolución' in result.details['rejected_images'][str(wrong_size)]
    assert result.rms_px < 1.0
    assert result.details['max_validation_rms_px'] < 3
    assert result.camera_matrix[0, 0] == pytest.approx(k[0, 0], rel=.04)
    destination = tmp_path / 'camera.json'
    assert main(['calibrate', '--pattern', 'aruco', '--scene', str(scene_path),
                 '--images', str(tmp_path), '--output', str(destination)]) == 0
    assert CameraCalibration.load(destination).details['pattern'] == 'aruco_board'
