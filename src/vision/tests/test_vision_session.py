from dataclasses import replace
import time
from types import SimpleNamespace

import numpy as np
import pytest

from src.vision.aruco_pipeline import DEFAULT_QUALITY, VisionObservation
from src.vision.camera import Camera, FrameSample
from src.vision.session import VisionSession


class FakeCamera:
    def __init__(self):
        self.opens = self.closes = 0
        self.sample = None

    def start(self):
        self.opens += 1
        return True

    def stop(self):
        self.closes += 1

    def read_sample(self, **kwargs):
        return self.sample


def setup_session():
    quality = dict(DEFAULT_QUALITY)
    observation = VisionObservation('metric_ready', metric_ready=True, base_world_mm=(0, 0, 50),
                                    grasp_point_world_mm=(100, 20, 15), grasp_point_arm_mm=(100, 20, -35),
                                    base_world_yaw_deg=0, target_yaw_arm_deg=0)
    def analyze(frame, timestamp):
        return replace(pipeline.observation, captured_monotonic_s=timestamp), frame
    pipeline = SimpleNamespace(scene=SimpleNamespace(quality=quality), observation=observation, analyze=analyze)
    camera = FakeCamera()
    now = [10.0]
    session = VisionSession(pipeline, camera, clock=lambda: now[0])
    return session, camera, pipeline, now


def feed(session, camera, now, sequence):
    now[0] += .04
    camera.sample = FrameSample(np.zeros((4, 4, 3), dtype=np.uint8), now[0] - .001, sequence)
    return session.sample()


def test_off_by_default_five_distinct_frames_required_and_stop_clears_state():
    session, camera, _, now = setup_session()
    assert camera.opens == 0 and session.sample().status == 'inactive'
    assert session.activate()
    assert feed(session, camera, now, 1).frames == 1
    for _ in range(10):
        assert session.sample().status == 'waiting_for_new_frame'
    for i in range(2, 5):
        assert not feed(session, camera, now, i).stable
    assert feed(session, camera, now, 5).stable
    session.deactivate()
    assert camera.closes == 1
    assert session.sample().observation is None
    session.activate()
    assert feed(session, camera, now, 6).frames == 1


def test_stale_or_missing_markers_clear_stability():
    session, camera, pipeline, now = setup_session()
    session.activate()
    feed(session, camera, now, 1)
    now[0] += 1
    assert session.sample().status == 'stale_frame'
    assert feed(session, camera, now, 2).frames == 1
    pipeline.observation = VisionObservation('base_missing')
    assert feed(session, camera, now, 3).status == 'base_missing'
    assert not session._history


@pytest.mark.parametrize('attribute,value,status', [
    ('base_world_mm', (20, 0, 50), 'position_unstable'),
    ('base_world_yaw_deg', 10, 'base_yaw_unstable'),
    ('target_yaw_arm_deg', 15, 'target_yaw_unstable'),
])
def test_chassis_motion_and_piece_rotation_prevent_stable_report(attribute, value, status):
    session, camera, pipeline, now = setup_session()
    session.activate()
    for i in range(4):
        feed(session, camera, now, i)
    pipeline.observation = replace(pipeline.observation, **{attribute: value})
    assert feed(session, camera, now, 4).status == status


def test_scan_releases_camera_on_timeout_and_processing_exception():
    session, camera, pipeline, _ = setup_session()
    session.clock = time.monotonic
    assert session.scan_once(.02).status.startswith('timeout:')
    assert camera.opens == camera.closes == 1
    camera.sample = FrameSample(np.zeros((4, 4, 3), dtype=np.uint8), time.monotonic(), 1)
    def explode(*args):
        raise RuntimeError('fallo de procesamiento')
    pipeline.analyze = explode
    with pytest.raises(RuntimeError, match='procesamiento'):
        session.scan_once(.1)
    assert camera.opens == camera.closes == 2
    assert not session.active


def test_camera_lazy_open_fallback_release_and_no_frames_after_stop(monkeypatch):
    captures = []
    class Capture:
        def __init__(self, *args):
            self.opened = len(captures) != 0
            self.released = False
            captures.append(self)
        def isOpened(self):
            return self.opened
        def set(self, *args):
            pass
        def read(self):
            return True, np.zeros((10, 10, 3), dtype=np.uint8)
        def release(self):
            self.released = True
    monkeypatch.setattr('src.vision.camera.cv2.VideoCapture', Capture)
    camera = Camera()
    assert captures == []
    try:
        assert camera.start()
        deadline = time.monotonic() + 1
        while camera.read_sample() is None and time.monotonic() < deadline:
            time.sleep(.005)
        assert camera.read_sample() is not None
        assert camera.start() and len(captures) == 2
    finally:
        camera.stop()
    assert all(c.released for c in captures)
    assert camera.read() is None
    assert camera.cap is None
