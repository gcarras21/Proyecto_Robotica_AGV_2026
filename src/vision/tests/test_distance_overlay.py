"""Cotas desde geometría conocida y lecturas independientes de permisos de movimiento."""
import copy

import numpy as np
import pytest

from src.vision.aruco_pipeline import ArucoVision, SceneConfig
from src.vision.distance_overlay import measure_distances
from src.vision.tests.test_aruco_geometry import synthetic_scene, render_markers


def test_distances_to_reference_origin_and_between_elevated_markers():
    data, calibration, corners, _ = synthetic_scene()
    reading = measure_distances(ArucoVision(SceneConfig(data), calibration), corners, (1280, 960))
    assert reading['reference_valid']
    # ID4 está en (0,70,0); las cotas se refieren a ese centro.
    target = reading['entities']['rescate']
    base = reading['entities']['brazo']
    np.testing.assert_allclose(target['relative_mm'], (100, -100, 35), atol=.001)
    np.testing.assert_allclose(base['relative_mm'], (-100, -120, 80), atol=.001)
    assert target['distance_xy_mm'] == pytest.approx(np.sqrt(20000), abs=.001)
    assert target['distance_3d_mm'] == pytest.approx(np.sqrt(21225), abs=.001)
    assert reading['between_markers_mm']['xy'] == pytest.approx(np.sqrt(40400), abs=.001)
    assert reading['between_markers_mm']['spatial'] == pytest.approx(np.sqrt(42425), abs=.001)


def test_piece_can_be_measured_without_inventing_base_or_enabling_pickup():
    data, calibration, corners, _ = synthetic_scene()
    data['base_marker'].update(length_mm=None, height_above_reference_mm=None,
                               pose_in_arm_base={'xyz_mm': None, 'yaw_deg': None})
    corners = [(i, p) for i, p in corners if i != 6]
    pipeline = ArucoVision(SceneConfig(data), calibration)
    observation = pipeline.locate(corners, (1280, 960))
    reading = measure_distances(pipeline, corners, (1280, 960))
    assert not observation.metric_ready and observation.grasp_point_arm_mm is None
    assert reading['entities']['rescate']['world_mm'] is not None
    assert reading['entities']['brazo']['world_mm'] is None
    assert reading['entities']['brazo']['pending'] == 'faltan medidas'
    assert reading['between_markers_mm'] is None


def test_configured_board_and_height_are_distinct_from_uncalibrated_distances():
    data, _, corners, _ = synthetic_scene()
    pipeline = ArucoVision(SceneConfig(data))
    reading = measure_distances(pipeline, corners, (1280, 960))
    assert not reading['reference_valid']
    assert sorted(edge['length_mm'] for edge in reading['configured_edges']) == [300, 300, 440, 440]
    assert reading['configured_grasp_height_mm'] == 20
    assert reading['entities']['rescate']['configured_height_mm'] == 35
    assert reading['entities']['rescate']['relative_mm'] is None
    assert reading['entities']['rescate']['distance_xy_mm'] is None
    assert reading['between_markers_mm'] is None


@pytest.mark.parametrize('failure', ['duplicate', 'validation', 'resolution', 'missing_reference'])
def test_bad_or_missing_reference_never_reuses_previous_distance(failure):
    data, calibration, corners, _ = synthetic_scene()
    pipeline = ArucoVision(SceneConfig(data), calibration)
    assert measure_distances(pipeline, corners, (1280, 960))['reference_valid']
    size = (1280, 960)
    if failure == 'duplicate':
        corners = corners + [corners[0]]
    elif failure == 'validation':
        corners = [(i, p + [25, 0] if i == 4 else p) for i, p in corners]
    elif failure == 'resolution':
        size = (640, 480)
    else:
        corners = [(i, p) for i, p in corners if i != 4]
    reading = measure_distances(pipeline, corners, size)
    assert not reading['reference_valid'] and reading['reference_problem']
    assert all(entity['world_mm'] is None for entity in reading['entities'].values())
    assert reading['between_markers_mm'] is None


def test_wrong_piece_size_does_not_hide_valid_base_distance():
    data, calibration, corners, _ = synthetic_scene()
    data['target_marker']['length_mm'] = 65
    reading = measure_distances(ArucoVision(SceneConfig(data), calibration), corners, (1280, 960))
    assert reading['reference_valid']
    assert reading['entities']['rescate']['world_mm'] is None
    assert reading['entities']['brazo']['world_mm'] is not None
    assert reading['between_markers_mm'] is None


def test_overlay_preserves_original_pixels_size_and_control_coordinates():
    data, calibration, corners, expected = synthetic_scene(distortion=False)
    pipeline = ArucoVision(SceneConfig(data), calibration)
    frame = render_markers(corners, pipeline.scene.dictionary)
    original = frame.copy()
    observation, annotated = pipeline.analyze(frame)
    np.testing.assert_array_equal(frame, original)
    assert annotated.shape == frame.shape and not np.array_equal(annotated, frame)
    assert observation.metric_ready
    np.testing.assert_allclose(observation.grasp_point_arm_mm, expected, atol=3)


def test_incomplete_reference_layout_has_no_configured_or_measured_distances():
    data, calibration, corners, _ = synthetic_scene()
    data = copy.deepcopy(data)
    data['reference_markers'][0]['center_xy_mm'] = None
    reading = measure_distances(ArucoVision(SceneConfig(data), calibration), corners, (1280, 960))
    assert not reading['configured_edges'] and not reading['reference_valid']
    assert all(entity['world_mm'] is None for entity in reading['entities'].values())
