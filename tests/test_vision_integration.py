"""Interfaz/mando/visión/controlador reales; cámara, puertos y motores simulados."""
from dataclasses import replace
from pathlib import Path
import json
import threading
import time
from unittest.mock import Mock

import cv2
import numpy as np
import pytest
from PyQt6.QtCore import QTimer
from PyQt6.QtGui import QImage

from test_manual_control import app, window, pad
from config import JOINT_LIMITS, GRIPPER_CLOSED_DEG, GRIPPER_OPEN_DEG
from src.controllers.vision_pick_controller import (build_pick_plan, PickPlan, PickStage,
                                                    ShoulderFeedback, VisionPickController)
from src.core.kinematics import Kinematics
from src.ui.qt.workers import vision_worker
from src.vision.aruco_pipeline import SceneConfig, VisionObservation
from src.vision.camera import FrameSample, parse_camera_source
from src.vision.tests.test_aruco_geometry import synthetic_scene, render_markers


def valid_plan(initial=None):
    initial = initial or {k: v['init'] for k, v in JOINT_LIMITS.items()}
    return build_pick_plan(Kinematics(), initial, (224, -65, -30), -45, ground_z_mm=-50)


def begin_scan(window, monkeypatch, *, hardware=False):
    monkeypatch.setattr(vision_worker.VisionWorker, 'start', lambda self: None)
    window.is_hardware_connected = hardware
    if hardware:
        window._shoulder_feedback = ShoulderFeedback(90, 90, True, True, time.monotonic())
    window.execute_autonomous_pick()
    worker = window._vision_worker
    assert worker is not None and worker.mode == 'scan'
    observation = VisionObservation('metric_ready', metric_ready=True, source='camera_frame',
                                    captured_monotonic_s=time.monotonic(), grasp_point_arm_mm=(224, -65, -30))
    payload = {'observation': observation, 'plan': valid_plan(window.servos), 'max_age_s': .5, 'hardware': hardware}
    return worker, payload


def accept_scan(window, worker, payload):
    worker.scan_completed.emit(payload)
    worker.finished.emit()
    window._vision_timer.stop()  # Los tests avanzan el reloj explícitamente.


def test_full_simulated_pick_uses_detected_point_and_keeps_roll(window, monkeypatch):
    worker, payload = begin_scan(window, monkeypatch)
    accept_scan(window, worker, payload)
    assert window._vision_pick.active
    clock = [time.monotonic()]
    monkeypatch.setattr(time, 'monotonic', lambda: clock[0])
    for _ in range(1500):
        clock[0] += .09
        window._advance_vision_pick()
        if not window._vision_pick.active:
            break
    assert not window._vision_pick.active
    assert window._vision_pick.status.startswith('recogida terminada')
    pose = window.kin.get_ee_pose(*(window.servos[k] for k in ('B', 'H', 'C', 'P', 'Y')))
    np.testing.assert_allclose(pose[:3], (224, -65, 30), atol=.001)
    assert window.servos['Y'] == 90
    assert window.servos['G'] == GRIPPER_CLOSED_DEG
    window.serial_manager.send_command.assert_not_called()


@pytest.mark.parametrize('source,age', [('offline_image', 0), ('camera_frame', 3)])
def test_old_photo_and_stale_capture_never_move(window, monkeypatch, source, age):
    worker, payload = begin_scan(window, monkeypatch)
    payload['observation'] = replace(payload['observation'], source=source,
                                      captured_monotonic_s=time.monotonic() - age)
    before = dict(window.servos)
    accept_scan(window, worker, payload)
    assert window.servos == before and not window._vision_pick.active


def test_manual_agv_motion_invalidates_queued_result_without_blocking_drive(window, monkeypatch):
    worker, payload = begin_scan(window, monkeypatch)
    before = dict(window.servos)
    window.drive_agv(130, 0)
    accept_scan(window, worker, payload)
    assert window.servos == before and not window._vision_pick.active
    assert window.rover.pose.y != 250  # Pose inicial apunta al eje +Y.
    assert not window._emergency_stopped and window.gamepad_worker.inputs_enabled


def test_arm_manual_override_cancels_pick_and_remains_responsive(window, monkeypatch):
    worker, payload = begin_scan(window, monkeypatch)
    accept_scan(window, worker, payload)
    window.on_arm_jog_cmd(0, -1.5, 0)
    assert not window._vision_pick.active
    assert window.servos['B'] == -1.5
    assert not window._vision_timer.isActive()


def test_failed_hardware_send_cancels_before_gripper_and_preserves_ui_state(window, monkeypatch):
    worker, payload = begin_scan(window, monkeypatch, hardware=True)
    accept_scan(window, worker, payload)
    before = dict(window.servos)
    window.serial_manager.send_command.return_value = False
    window._advance_vision_pick()
    assert not window._vision_pick.active
    assert 'no se pudo aplicar' in window._vision_pick.status
    assert window.servos == before
    assert all(c.args[0] != 'G' for c in window.serial_manager.send_command.call_args_list)


def test_a_is_not_replayed_after_inputs_disabled_or_permission_removed(pad):
    worker, device = pad
    requests = []
    worker.vision_pick_requested.connect(lambda: requests.append(1))
    worker.set_inputs_enabled(False)
    device.data[0]['buttons'] = {'A': True}
    worker.poll_once()
    worker.set_inputs_enabled(True)
    worker.poll_once()
    assert not requests
    device.data[0]['buttons'] = {}
    worker.poll_once()
    worker.set_arm_authorized(False)
    device.data[0]['buttons'] = {'A': True}
    worker.poll_once()
    worker.set_arm_authorized(True)
    worker.poll_once()
    assert not requests
    device.data[0]['buttons'] = {}
    worker.poll_once()
    device.data[0]['buttons'] = {'A': True}
    worker.poll_once()
    worker.poll_once()
    assert requests == [1]


def test_gripper_waits_for_measured_shoulder_not_just_timer():
    initial = {k: v['init'] for k, v in JOINT_LIMITS.items()}
    plan = PickPlan([PickStage('descenso', [{'H': 120}]), PickStage('cerrar', [{'G': 35}])],
                    initial, (0, 0, 0), 0)
    controller = VisionPickController()
    sent = []
    send = lambda q: sent.append(q) or True
    controller.start(plan, 10, hardware=True)
    controller.tick(10, send, ShoulderFeedback(90, 90, True, True, 10))
    controller.tick(12, send, ShoulderFeedback(110, 120, True, True, 12))
    assert sent == [{'H': 120}]
    controller.tick(13, send, ShoulderFeedback(119, 120, True, True, 13))
    controller.tick(13.1, send, ShoulderFeedback(119, 120, True, True, 13.1))
    assert sent == [{'H': 120}, {'G': 35}]


def test_lost_shoulder_feedback_cancels_only_automatic_sequence():
    controller = VisionPickController()
    controller.start(valid_plan(), 10, hardware=True)
    send = Mock(return_value=True)
    controller.tick(11, send, ShoulderFeedback(90, 90, True, True, 10))
    assert not controller.active
    send.assert_not_called()


def test_capture_requires_measured_shoulder_to_match_initial_pose(window, monkeypatch):
    monkeypatch.setattr(vision_worker.VisionWorker, 'start', Mock())
    window._shoulder_feedback = ShoulderFeedback(110, 110, True, True, time.monotonic())
    window.execute_autonomous_pick()
    assert window._vision_worker is None
    assert 'alcance la postura' in window.lbl_detect_status.text()
    vision_worker.VisionWorker.start.assert_not_called()


def test_controller_change_discards_pending_capture(window, monkeypatch):
    window.on_gamepad_telemetry({'agv_slot': 0, 'arm_slot': 1})
    worker, payload = begin_scan(window, monkeypatch)
    window.on_gamepad_telemetry({'agv_slot': 0, 'arm_slot': -1})
    accept_scan(window, worker, payload)
    assert not window._vision_pick.active


def test_closing_waits_for_vision_thread_without_leaving_motion_active(window, monkeypatch, app):
    entered = threading.Event()
    def capture(self):
        entered.set()
        while not self.isInterruptionRequested():
            self.msleep(5)
        self.msleep(80)
    monkeypatch.setattr(vision_worker.VisionWorker, '_capture', capture)
    window.toggle_camera()
    deadline = time.monotonic() + 2
    while not entered.is_set() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.002)
    assert entered.is_set()
    window.close()
    assert not window._trajectory_timer.isActive()
    assert not window.telemetry_timer.isActive()
    window.serial_manager.close.assert_called_once()
    while window._vision_worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.002)
    assert window._vision_worker is None


def test_whole_plan_rejects_unreachable_target_and_registered_obstacles():
    initial = {k: v['init'] for k, v in JOINT_LIMITS.items()}
    with pytest.raises(ValueError, match='fuera de alcance'):
        build_pick_plan(Kinematics(), initial, (1000, 0, 20), -45)
    with pytest.raises(ValueError, match='obstáculo'):
        build_pick_plan(Kinematics(), initial, (224, -65, -30), -45, ground_z_mm=-50,
                        obstacles=[{'center': [0, 0, 40], 'radius': 100}])


def test_preview_processing_runs_off_gui_and_qt_timer_keeps_ticking(window, monkeypatch, app):
    main_thread = threading.get_ident()
    processing_threads, heartbeats = [], []
    def capture(self):
        processing_threads.append(threading.get_ident())
        self.status_changed.emit('preview de prueba')
        until = time.monotonic() + .15
        while time.monotonic() < until and not self.isInterruptionRequested():
            self.msleep(5)
    monkeypatch.setattr(vision_worker.VisionWorker, '_capture', capture)
    QTimer.singleShot(20, lambda: heartbeats.append(threading.get_ident()))
    window.toggle_camera()
    until = time.monotonic() + 2
    while window._vision_worker is not None and time.monotonic() < until:
        app.processEvents()
        time.sleep(.002)
    assert window._vision_worker is None
    assert processing_threads and processing_threads[0] != main_thread
    assert heartbeats == [main_thread]
    assert 'preview de prueba' in window.lbl_detect_status.text()


def test_queued_image_is_owned_and_displayed_in_gui(window, monkeypatch):
    monkeypatch.setattr(vision_worker.VisionWorker, 'start', lambda self: None)
    window.toggle_camera()
    worker = window._vision_worker
    image = QImage(1280, 720, QImage.Format.Format_RGB888)
    image.fill(0)
    worker.image_ready.emit(image)
    assert not window.lbl_cam_view.pixmap().isNull()
    worker.image_ready.emit(QImage())
    assert window.lbl_cam_view.pixmap().isNull()
    window.cancel_vision_operation(all_tasks=True)
    worker.finished.emit()


def test_manual_input_cancels_scan_queued_after_closing_preview(window, monkeypatch, app):
    starts = []
    monkeypatch.setattr(vision_worker.VisionWorker, 'start', lambda self: starts.append(self.mode))
    window.is_hardware_connected = False
    window.toggle_camera()
    preview = window._vision_worker
    window.execute_autonomous_pick()
    assert window._vision_pending_scan
    preview.finished.emit()
    window.on_arm_jog_cmd(0, -1.5, 0)
    app.processEvents()
    assert starts == ['preview']
    assert window._vision_worker is None


def test_gui_calibrates_existing_aruco_board_in_worker_without_robot(window, monkeypatch, app, tmp_path):
    from src.vision.tests.test_aruco_calibration import write_aruco_photos
    from src.vision.calibration import CameraCalibration
    _, _, scene_path, photos = write_aruco_photos(tmp_path)
    destination = tmp_path / 'camera_gui.json'
    window.vision_scene_path.setText(str(scene_path))
    assert window.vision_calibration_pattern.currentData() == 'aruco'
    assert not window.vision_columns.isEnabled()
    monkeypatch.setattr(window.__class__.__module__ + '.QFileDialog.getOpenFileNames',
                        lambda *args: ([str(path) for path in photos], ''))
    monkeypatch.setattr(window.__class__.__module__ + '.QFileDialog.getSaveFileName',
                        lambda *args: (str(destination), ''))
    heartbeat = []
    QTimer.singleShot(20, lambda: heartbeat.append(True))
    window.start_vision_calibration()
    assert window._vision_worker is not None and window._vision_mode == 'calibrate'
    deadline = time.monotonic() + 15
    try:
        while window._vision_worker is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.003)
    finally:
        if window._vision_worker is not None:
            window._vision_worker.requestInterruption()
            window._vision_worker.wait(3000)
            app.processEvents()
    assert window._vision_worker is None
    assert destination.is_file(), window.lbl_detect_status.text()
    assert CameraCalibration.load(destination).details['pattern'] == 'aruco_board'
    assert heartbeat
    window.serial_manager.send_command.assert_not_called()
    window.vision_calibration_pattern.setCurrentIndex(1)
    assert window.vision_columns.isEnabled()  # La alternativa de ajedrez conserva su flujo.


def test_vision_panel_remembers_local_preferences_with_camera_off(window):
    window.vision_source.setText('1')
    window.vision_pitch.setValue(-60)
    window.vision_lift.setValue(80)
    window._save_vision_preferences(report=True)
    other = window.__class__()
    try:
        assert other.vision_source.text() == '1'
        assert other.vision_pitch.value() == -60 and other.vision_lift.value() == 80
        assert other._vision_worker is None
        assert 'apagada' in other._vision_panel.status_labels['camera'].text()
        assert other._vision_panel.advanced_body.isHidden()
        assert other._vision_panel.chessboard_group.isHidden()
        assert '455' in other._vision_panel.profile_summary.text()
        assert '2.53' in other._vision_panel.status_labels['calibration'].text()
        fields = other._vision_panel.base_fields
        assert float(fields['length_mm'].text()) == 22
        assert float(fields['height_mm'].text()) == 64
        assert float(fields['yaw_deg'].text()) == 0
        assert float(fields['x_mm'].text()) == 90
        assert float(fields['y_mm'].text()) == 0
        assert float(fields['z_mm'].text()) == -106
    finally:
        other.close()
    window.serial_manager.send_command.assert_not_called()


def test_base_form_saves_local_scene_and_never_changes_the_shared_profile(window):
    source = Path(window.vision_scene_path.text())
    original = source.read_bytes()
    values = {'length_mm': '25.4', 'height_mm': '80', 'x_mm': '0', 'y_mm': '-12', 'z_mm': '30', 'yaw_deg': '15'}
    for key, value in values.items():
        window._vision_panel.base_fields[key].setText(value)
    window.btn_save_vision_base.click()
    saved = Path(window.vision_scene_path.text())
    assert saved == window._vision_panel.settings_path.parent / 'scene.json'
    scene = SceneConfig.load(saved)
    assert scene.base['length_mm'] == 25.4 and scene.base['pose_in_arm_base']['xyz_mm'] == [0, -12, 30]
    assert not scene.missing_geometry() and source.read_bytes() == original
    window.serial_manager.send_command.assert_not_called()


def test_detection_cards_distinguish_visible_ids_from_metric_validation(window, monkeypatch):
    monkeypatch.setattr(vision_worker.VisionWorker, 'start', lambda self: None)
    window.toggle_camera()
    worker = window._vision_worker
    worker.detection_changed.emit({'ids': [0, 1, 2, 3, 4, 11, 12], 'status': 'camera_calibration_required',
                                   'metric_ready': False})
    labels = window._vision_panel.status_labels
    assert '5/5' in labels['reference'].text() and 'validación pendiente' in labels['reference'].text()
    assert 'ID 11' in labels['target'].text() and 'detectado' in labels['target'].text()
    assert 'Base ID 12: detectada' == labels['base'].text()
    worker.image_ready.emit(QImage(1280, 720, QImage.Format.Format_RGB888))
    assert 'Video recibido: 1280 × 720' == window._vision_panel.lbl_resolution.text()
    assert 'recibiendo' in labels['camera'].text()
    window.cancel_vision_operation(all_tasks=True)
    worker.finished.emit()
    assert 'apagada' in labels['camera'].text() and 'esperando' in labels['reference'].text()
    window.serial_manager.send_command.assert_not_called()


def synthetic_settings(tmp_path):
    data, calibration, corners, _ = synthetic_scene(distortion=False)
    scene_path, calibration_path = tmp_path / 'scene.json', tmp_path / 'camera.json'
    scene_path.write_text(json.dumps(data), encoding='utf-8')
    calibration.save(calibration_path)
    frame = render_markers(corners, SceneConfig(data).dictionary)
    settings = {'scene_path': scene_path, 'calibration_path': calibration_path, 'camera_source': 2,
                'width': 640, 'height': 480, 'initial_joints': {k: v['init'] for k, v in JOINT_LIMITS.items()},
                'hardware': False, 'pitch_deg': -45, 'clearance_mm': 40, 'lift_mm': 60, 'timeout_s': 3}
    return settings, frame


def install_fake_camera(monkeypatch, frame):
    class FakeCamera:
        instances = []
        def __init__(self, source, width, height):
            self.source, self.size = source, (width, height)
            self.closes = self.sequence = 0
            self.instances.append(self)
        def start(self):
            return True
        def stop(self):
            self.closes += 1
        def read_sample(self, **kwargs):
            self.sequence += 1
            return FrameSample(frame.copy(), time.monotonic(), self.sequence)
    monkeypatch.setattr(vision_worker, 'Camera', FakeCamera)
    return FakeCamera


def test_worker_detects_real_aruco_plans_and_closes_camera(tmp_path, monkeypatch):
    settings, frame = synthetic_settings(tmp_path)
    camera = install_fake_camera(monkeypatch, frame)
    worker = vision_worker.VisionWorker('scan', settings)
    results, failures = [], []
    worker.scan_completed.connect(results.append)
    worker.failed.connect(failures.append)
    worker.run()
    assert not failures, failures
    assert len(results) == 1
    assert camera.instances[0].size == (1280, 960)  # Se respeta la calibración, no el tamaño de vista.
    assert camera.instances[0].closes == 1
    np.testing.assert_allclose(results[0]['plan'].target_mm, (224, -65, -30), atol=3)


def test_preview_saves_original_pixels_not_annotation_or_scaled_view(tmp_path, monkeypatch, app):
    settings, frame = synthetic_settings(tmp_path)
    settings['photo_folder'] = tmp_path / 'capturas_calibracion' / 'camo'
    camera = install_fake_camera(monkeypatch, frame)
    monkeypatch.setattr(vision_worker, 'VISION_DIR', tmp_path)
    worker = vision_worker.VisionWorker('preview', settings)
    photos = []
    def saved(path):
        photos.append(path)
        worker.requestInterruption()
    worker.photo_saved.connect(saved)
    worker.request_photo()
    worker.start()
    deadline = time.monotonic() + 3
    try:
        while worker.isRunning() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.003)
    finally:
        worker.requestInterruption()
        worker.wait(2000)
    app.processEvents()
    assert not worker.isRunning()
    assert len(photos) == 1
    assert Path(photos[0]).parent == settings['photo_folder']
    context = json.loads(Path(photos[0]).with_suffix('.json').read_text(encoding='utf-8'))
    assert context['camera_source'] == 2 and context['image_size_px'] == [1280, 960]
    np.testing.assert_array_equal(cv2.imdecode(np.fromfile(photos[0], dtype=np.uint8), cv2.IMREAD_COLOR), frame)
    assert camera.instances[0].closes == 1


def test_gui_uploads_photos_in_background_without_blocking_manual_control(window, monkeypatch, app, tmp_path):
    from src.ui.qt import main_window
    from src.ui.qt.workers import photo_upload_worker
    from src.vision.photo_archive import new_capture_folder, save_original_photo, publish_photos
    from src.vision.tests.test_photo_archive import make_repository, git
    repo, remote = make_repository(tmp_path)
    folder = new_capture_folder(repo / 'src/vision')
    save_original_photo(np.zeros((40, 60, 3), np.uint8), folder)
    monkeypatch.setattr(main_window, 'VISION_DIR', repo / 'src/vision')
    def slow_publish(*args, **kwargs):
        time.sleep(.12)
        return publish_photos(*args, **kwargs)
    monkeypatch.setattr(photo_upload_worker, 'publish_photos', slow_publish)
    window.vision_photo_folder.setText(str(folder))
    window.is_hardware_connected = False
    window._refresh_vision_controls()
    assert window.btn_vision_upload.isEnabled()
    heartbeat = []
    QTimer.singleShot(20, lambda: heartbeat.append(True))
    window.btn_vision_upload.click()
    assert window._photo_upload_worker is not None and not window.btn_vision_upload.isEnabled()
    window.on_arm_jog_cmd(0, -1.5, 0)
    assert window.servos['B'] == -1.5 and window.gamepad_worker.inputs_enabled
    deadline = time.monotonic() + 10
    try:
        while window._photo_upload_worker is not None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.003)
    finally:
        if window._photo_upload_worker is not None:
            window._photo_upload_worker.requestInterruption()
            window._photo_upload_worker.wait(3000)
            app.processEvents()
    assert window._photo_upload_worker is None
    assert '1 foto compartida' in window.lbl_vision_photo_status.text(), window.lbl_vision_photo_status.text()
    assert len(git(remote, 'for-each-ref', '--format=%(refname)', 'refs/heads').splitlines()) == 2
    assert git(repo, 'branch', '--show-current') == 'main' and heartbeat
    window.serial_manager.send_command.assert_not_called()


def test_closing_waits_for_photo_upload_thread(window, monkeypatch, app, tmp_path):
    from src.ui.qt.workers import photo_upload_worker
    entered = threading.Event()
    def publish(repo, folder, *, cancel_requested):
        entered.set()
        while not cancel_requested():
            time.sleep(.005)
        time.sleep(.08)
        raise ValueError('Subida cancelada')
    monkeypatch.setattr(photo_upload_worker, 'publish_photos', publish)
    window.vision_photo_folder.setText(str(tmp_path))
    window.upload_vision_photos()
    deadline = time.monotonic() + 3
    while not entered.is_set() and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.003)
    assert entered.is_set()
    window.close()
    window.serial_manager.close.assert_called_once()
    while window._photo_upload_worker is not None and time.monotonic() < deadline:
        app.processEvents()
        time.sleep(.003)
    assert window._photo_upload_worker is None


def test_missing_measurements_never_open_camera_and_failure_releases_device(tmp_path, monkeypatch):
    settings, frame = synthetic_settings(tmp_path)
    camera = install_fake_camera(monkeypatch, frame)
    settings['calibration_path'] = tmp_path / 'absent.json'
    worker = vision_worker.VisionWorker('scan', settings)
    errors = []
    worker.failed.connect(errors.append)
    worker.run()
    assert errors and camera.instances == []
    settings, _ = synthetic_settings(tmp_path)
    monkeypatch.setattr(vision_worker.ArucoVision, 'analyze', Mock(side_effect=RuntimeError('fallo procesando')))
    worker = vision_worker.VisionWorker('scan', settings)
    worker.failed.connect(errors.append)
    worker.run()
    assert 'fallo procesando' in errors[-1]
    assert camera.instances[0].closes == 1


@pytest.mark.parametrize('source,expected', [('0', 0), ('2', 2), (' http://127.0.0.1:8080/video ', 'http://127.0.0.1:8080/video')])
def test_phone_capture_source_accepts_windows_index_or_video_url(source, expected):
    assert parse_camera_source(source) == expected
