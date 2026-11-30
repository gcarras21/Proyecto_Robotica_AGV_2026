import cv2
import numpy as np
import pytest

from src.vision.calibration import (CameraCalibration, CalibrationError,
                                    calibrate_observations, calibrate_photos, checkerboard_points)


def board_views(count=18):
    model = checkerboard_points(9, 6, 20)
    k = np.array([[1000., 0, 640], [0, 1010., 480], [0, 0, 1]])
    d = np.array([-.06, .02, .0002, -.0001, 0.])
    views, poses = [], []
    for i in range(count):
        r = np.array([-.35 + .12 * (i % 6), -.25 + .22 * (i % 3), -.14 + .07 * (i % 5)])
        t = np.array([-160. + 55 * (i % 5), -100. + 50 * (i % 4), 510. + 40 * (i % 6)])
        views.append(cv2.projectPoints(model, r, t, k, d)[0])
        poses.append((r, t))
    return k, d, views, poses


def test_camera_intrinsics_recovered_from_varied_board_poses_and_saved(tmp_path):
    k, d, views, _ = board_views()
    result = calibrate_observations(views, (1280, 960))
    assert result.rms_px < .01
    np.testing.assert_allclose(result.camera_matrix, k, atol=.2)
    np.testing.assert_allclose(result.distortion.ravel(), d, atol=.003)
    path = tmp_path / 'cámara.json'
    result.save(path)
    recovered = CameraCalibration.load(path)
    np.testing.assert_allclose(recovered.camera_matrix, result.camera_matrix)
    assert recovered.details['physical_accuracy_verified'] is False
    with pytest.raises(CalibrationError, match='Resolución'):
        recovered.check_image_size(640, 480)


def test_insufficient_or_repeated_photos_are_not_a_calibration():
    _, _, views, _ = board_views()
    with pytest.raises(CalibrationError, match='al menos'):
        calibrate_observations(views[:4], (1280, 960))
    with pytest.raises(CalibrationError, match='diversidad'):
        calibrate_observations([views[0]] * 12, (1280, 960))


def test_calibrate_original_images_through_chessboard_detector(tmp_path):
    k, _, _, poses = board_views(10)
    # Tablero de 10×7 cuadros; las primeras esquinas interiores son (0,0).
    board = np.full((280, 400), 255, dtype=np.uint8)
    for row in range(7):
        for col in range(10):
            if (row + col) % 2 == 0:
                board[row * 40:(row + 1) * 40, col * 40:(col + 1) * 40] = 0
    world = np.float32([[-20, -20, 0], [180, -20, 0], [180, 120, 0], [-20, 120, 0]])
    source = np.float32([[0, 0], [400, 0], [400, 280], [0, 280]])
    paths = []
    for i, (r, t) in enumerate(poses):
        target = cv2.projectPoints(world, r, t, k, np.zeros(5))[0].reshape(4, 2)
        image = cv2.warpPerspective(board, cv2.getPerspectiveTransform(source, target), (1280, 960), borderValue=255)
        path = tmp_path / f'foto_{i}.png'
        cv2.imencode('.png', image)[1].tofile(str(path))
        paths.append(path)
    broken = tmp_path / 'dañada.png'
    broken.write_bytes(b'')
    paths.append(broken)
    result = calibrate_photos(paths)
    assert result.details['views'] >= 8
    assert str(broken) in result.details['rejected_images']
    assert result.rms_px < 1
    assert result.camera_matrix[0, 0] == pytest.approx(k[0, 0], rel=.035)
