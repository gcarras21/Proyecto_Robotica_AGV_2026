"""Sesiones de percepción bajo demanda. No envían órdenes al robot."""
from collections import deque
from dataclasses import dataclass
import math
import time

import numpy as np

from .aruco_pipeline import normalize_angle


@dataclass
class SessionResult:
    status: str
    stable: bool = False
    observation: object = None
    frames: int = 0

    def as_dict(self):
        return {'status': self.status, 'stable': self.stable, 'frames': self.frames,
                'observation': self.observation.as_dict() if self.observation else None,
                'motion_executed': False}


class VisionSession:
    def __init__(self, pipeline, camera, clock=time.monotonic):
        self.pipeline, self.camera, self.clock = pipeline, camera, clock
        self.active = False
        self.last_annotation = None
        self._history = deque(maxlen=pipeline.scene.quality['stable_frames'])
        self._last_sequence = None
        self._last_capture = None

    def activate(self):
        if self.active:
            return True
        self._history.clear()
        self._last_sequence = self._last_capture = None
        self.active = bool(self.camera.start())
        return self.active

    def deactivate(self):
        try:
            self.camera.stop()
        finally:
            self.active = False
            self._history.clear()
            self.last_annotation = None
            self._last_sequence = self._last_capture = None

    def sample(self):
        if not self.active:
            return SessionResult('inactive')
        quality = self.pipeline.scene.quality
        sample = self.camera.read_sample(max_age_s=quality['max_frame_age_s'])
        if sample is None:
            self._history.clear()
            self.last_annotation = None
            return SessionResult('waiting_for_frame')
        age = self.clock() - sample.captured_monotonic_s
        if not math.isfinite(age) or not 0 <= age <= quality['max_frame_age_s']:
            self._history.clear()
            self.last_annotation = None
            return SessionResult('stale_frame')
        if sample.sequence == self._last_sequence or sample.captured_monotonic_s == self._last_capture:
            return SessionResult('waiting_for_new_frame', frames=len(self._history))
        if self._last_capture is not None and sample.captured_monotonic_s < self._last_capture:
            self._history.clear()
        self._last_sequence, self._last_capture = sample.sequence, sample.captured_monotonic_s
        observation, self.last_annotation = self.pipeline.analyze(sample.frame, sample.captured_monotonic_s)
        if self.clock() - sample.captured_monotonic_s > quality['max_frame_age_s']:
            self._history.clear()
            self.last_annotation = None
            return SessionResult('stale_frame')
        if not observation.metric_ready:
            self._history.clear()
            return SessionResult(observation.status, observation=observation)
        self._history.append(observation)
        while self._history and sample.captured_monotonic_s - self._history[0].captured_monotonic_s > quality['max_stable_window_s']:
            self._history.popleft()
        if len(self._history) < quality['stable_frames']:
            return SessionResult('collecting_frames', observation=observation, frames=len(self._history))
        # Comprobar pieza y chasis: la transformación relativa sola ocultaría
        # que ambos se están moviendo juntos frente a la cámara fija.
        for attribute in ('grasp_point_arm_mm', 'grasp_point_world_mm', 'base_world_mm'):
            positions = np.array([getattr(o, attribute) for o in self._history])
            spread = np.linalg.norm(positions[:, None] - positions[None, :], axis=2).max()
            if spread > quality['max_position_spread_mm']:
                return SessionResult('position_unstable', observation=observation, frames=len(self._history))
        for attribute, limit, status in (
                ('base_world_yaw_deg', 'max_base_yaw_spread_deg', 'base_yaw_unstable'),
                ('target_yaw_arm_deg', 'max_target_yaw_spread_deg', 'target_yaw_unstable')):
            yaws = [getattr(o, attribute) for o in self._history]
            if max(abs(normalize_angle(a - b)) for a in yaws for b in yaws) > quality[limit]:
                return SessionResult(status, observation=observation, frames=len(self._history))
        return SessionResult('stable_observation', True, observation, len(self._history))

    def scan_once(self, timeout_s=5.0):
        """Abrir, medir y cerrar incluso con errores. Ejecutar en un worker, no en la UI."""
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError('timeout_s debe ser positivo')
        if self.active:
            raise RuntimeError('scan_once requiere una sesión inicialmente inactiva')
        last = SessionResult('no_frames')
        try:
            if not self.activate():
                return SessionResult('camera_open_failed')
            deadline = self.clock() + timeout_s
            while self.clock() < deadline:
                last = self.sample()
                if last.stable:
                    return last
                time.sleep(0.01)
            return SessionResult('timeout:' + last.status, observation=last.observation, frames=last.frames)
        finally:
            self.deactivate()
