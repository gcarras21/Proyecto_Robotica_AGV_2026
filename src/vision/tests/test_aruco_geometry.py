import copy
import json
from pathlib import Path

import cv2
import numpy as np
import pytest

from src.vision.aruco_pipeline import ArucoVision, SceneConfig
from src.vision.calibration import CameraCalibration


def z_rotation(angle):
    radians = np.deg2rad(angle)
    return np.array([[np.cos(radians), -np.sin(radians), 0],
                     [np.sin(radians), np.cos(radians), 0], [0, 0, 1]])


def synthetic_scene(base_center=(-100, -50, 80), base_yaw=35,
                    target_center=(100, -30, 35), target_yaw=-12,
                    camera_center=(0, -50, 850), distortion=True, camera_tilt=(.13, -.09, .025)):
    """Escena física conocida; las expectativas no dependen del localizador."""
    centers = [(-220, 150), (220, 150), (220, -150), (-220, -150), (0, 70)]
    references = [dict(id=i, center_xy_mm=list(xy), length_mm=40, yaw_deg=0)
                  for i, xy in enumerate(centers)]
    data = {'schema': 'agv-vision-scene/1', 'dictionary': 'DICT_4X4_50',
            'reference_markers': references, 'validation_marker_id': 4,
            'base_marker': {'id': 6, 'length_mm': 40, 'height_above_reference_mm': 80,
                            'pose_in_arm_base': {'xyz_mm': [25, -12, 30], 'yaw_deg': 15}},
            'target_marker': {'id': 5, 'length_mm': 40, 'height_above_reference_mm': 35,
                              'grasp_offset_marker_mm': [5, 0, -15]}}
    k = np.array([[1100, 0, 640], [0, 1090, 480], [0, 0, 1]], dtype=float)
    d = np.array([-.08, .015, .0004, -.0003, 0]) if distortion else np.zeros(5)
    calibration = CameraCalibration((1280, 960), k, d)
    rotation = cv2.Rodrigues(np.array(camera_tilt, dtype=float))[0] @ np.diag([1., -1., -1.])
    rvec = cv2.Rodrigues(rotation)[0]
    tvec = -rotation @ np.array(camera_center, dtype=float)
    local = np.array([[-20, 20, 0], [20, 20, 0], [20, -20, 0], [-20, -20, 0]], dtype=float)
    markers = [(i, (*xy, 0), 0) for i, xy in enumerate(centers)]
    markers += [(6, base_center, base_yaw), (5, target_center, target_yaw)]
    corners = [(i, cv2.projectPoints(local @ z_rotation(yaw).T + center, rvec, tvec, k, d)[0].reshape(4, 2))
               for i, center, yaw in markers]
    arm_rotation = z_rotation(base_yaw - 15)
    arm_origin = np.array(base_center) - arm_rotation @ [25, -12, 30]
    grasp_world = np.array(target_center) + z_rotation(target_yaw) @ [5, 0, -15]
    expected = arm_rotation.T @ (grasp_world - arm_origin)
    return data, calibration, corners, expected


def render_markers(corners, dictionary):
    canvas = np.full((960, 1280), 255, dtype=np.uint8)
    source = np.float32([[0, 0], [239, 0], [239, 239], [0, 239]])
    for marker_id, quad in corners:
        if hasattr(cv2.aruco, 'generateImageMarker'):
            marker = cv2.aruco.generateImageMarker(dictionary, marker_id, 240)
        else:
            marker = cv2.aruco.drawMarker(dictionary, marker_id, 240)
        transform = cv2.getPerspectiveTransform(source, np.float32(quad))
        warped = cv2.warpPerspective(marker, transform, (1280, 960), borderValue=255)
        canvas = np.minimum(canvas, warped)
    return cv2.cvtColor(canvas, cv2.COLOR_GRAY2BGR)


@pytest.mark.parametrize('base_center,base_yaw,camera_center', [
    ((-100, -50, 80), 35, (0, -50, 850)),
    ((-80, -80, 80), -72, (50, 10, 950)),
    ((30, -100, 80), 160, (-40, -30, 750)),
])
def test_mobile_base_coordinates_with_distortion_and_marker_heights(base_center, base_yaw, camera_center):
    data, calibration, corners, expected = synthetic_scene(base_center, base_yaw, camera_center=camera_center)
    result = ArucoVision(SceneConfig(data), calibration).locate(corners, (1280, 960))
    assert result.metric_ready, result.reasons
    np.testing.assert_allclose(result.grasp_point_arm_mm, expected, atol=.001)
    np.testing.assert_allclose(result.camera_world_mm, camera_center, atol=.001)
    assert result.base_world_yaw_deg == pytest.approx(base_yaw - 15, abs=.001)
    assert result.source == 'offline_image'
    assert result.motion_executed is False


def test_real_aruco_detector_to_metric_coordinates():
    data, calibration, corners, expected = synthetic_scene(distortion=False)
    pipeline = ArucoVision(SceneConfig(data), calibration)
    image = render_markers(corners, pipeline.scene.dictionary)
    observation, annotation = pipeline.analyze(image)
    assert observation.marker_ids == list(range(7))
    assert observation.metric_ready, observation.reasons
    np.testing.assert_allclose(observation.grasp_point_arm_mm, expected, atol=3)
    assert annotation.shape == image.shape


def test_exactly_vertical_camera_handles_planar_solver_degeneracy():
    data, calibration, corners, expected = synthetic_scene(camera_center=(0, 0, 850), camera_tilt=(0, 0, 0))
    result = ArucoVision(SceneConfig(data), calibration).locate(corners, (1280, 960))
    assert result.metric_ready, result.reasons
    np.testing.assert_allclose(result.grasp_point_arm_mm, expected, atol=.001)


@pytest.mark.parametrize('missing,status', [(0, 'reference_missing'), (4, 'reference_missing'),
                                           (5, 'target_missing'), (6, 'base_missing')])
def test_occlusion_never_reuses_previous_coordinates(missing, status):
    data, calibration, corners, _ = synthetic_scene()
    pipeline = ArucoVision(SceneConfig(data), calibration)
    assert pipeline.locate(corners, (1280, 960)).metric_ready
    result = pipeline.locate([(i, p) for i, p in corners if i != missing], (1280, 960))
    assert result.status == status
    assert result.grasp_point_arm_mm is None


def test_fifth_marker_independently_detects_wrong_reference_layout():
    data, calibration, corners, _ = synthetic_scene()
    corners = [(i, p + [12, 0] if i == 4 else p) for i, p in corners]
    result = ArucoVision(SceneConfig(data), calibration).locate(corners, (1280, 960))
    assert result.status == 'validation_marker_mismatch'
    assert result.reference_rms_px < .001
    assert result.validation_rms_px > 10
    assert result.grasp_point_arm_mm is None


def test_duplicate_ids_and_wrong_resolution_are_rejected():
    data, calibration, corners, _ = synthetic_scene()
    pipeline = ArucoVision(SceneConfig(data), calibration)
    assert pipeline.locate(corners + [corners[-1]], (1280, 960)).status == 'duplicate_ids'
    assert pipeline.locate(corners, (640, 480)).status == 'resolution_mismatch'


def test_incomplete_setup_only_detects_ids_without_fabricating_coordinates():
    data, calibration, corners, _ = synthetic_scene()
    assert ArucoVision(SceneConfig(data)).locate(corners, (1280, 960)).status == 'camera_calibration_required'
    template = json.loads((Path(__file__).parents[1] / 'scene_template.json').read_text())
    result = ArucoVision(SceneConfig(template), calibration).locate(corners, (1280, 960))
    assert result.status == 'scene_measurements_required'
    assert result.grasp_point_arm_mm is None
    assert result.reasons


def test_wrong_size_or_height_and_target_outside_frame():
    data, calibration, corners, _ = synthetic_scene()
    bad = copy.deepcopy(data)
    bad['base_marker']['length_mm'] = 60
    assert ArucoVision(SceneConfig(bad), calibration).locate(corners, (1280, 960)).status == 'geometry_invalid'
    bad['base_marker']['length_mm'] = 40
    bad['base_marker']['height_above_reference_mm'] = 400
    assert not ArucoVision(SceneConfig(bad), calibration).locate(corners, (1280, 960)).metric_ready
    data, calibration, corners, _ = synthetic_scene(target_center=(350, 0, 35))
    assert ArucoVision(SceneConfig(data), calibration).locate(corners, (1280, 960)).status == 'target_outside_reference'


def test_reference_marker_orientation_is_configurable():
    data, calibration, corners, expected = synthetic_scene()
    # Rotar un marcador impreso cambia el orden de sus esquinas, no su centro.
    data['reference_markers'][0]['yaw_deg'] = 90
    corners[0] = (0, np.roll(corners[0][1], 1, axis=0))
    result = ArucoVision(SceneConfig(data), calibration).locate(corners, (1280, 960))
    assert result.metric_ready, result.reasons
    np.testing.assert_allclose(result.grasp_point_arm_mm, expected, atol=.001)
