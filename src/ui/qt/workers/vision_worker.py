"""Adaptador Qt: captura, detección, calibración y planificación fuera de la UI."""
from pathlib import Path
import time
import threading

import cv2
from PyQt6.QtCore import QThread, pyqtSignal
from PyQt6.QtGui import QImage

from src.controllers.vision_pick_controller import build_pick_plan
from src.core.kinematics import Kinematics
from src.vision.aruco_pipeline import ArucoVision, SceneConfig
from src.vision.calibration import CameraCalibration, calibrate_photos
from src.vision.aruco_calibration import calibrate_aruco_photos
from src.vision.camera import Camera
from src.vision.photo_archive import save_original_photo
from src.vision.session import VisionSession


VISION_DIR = Path(__file__).resolve().parents[3] / 'vision'

STATUS_LABELS = {
    'camera_calibration_required': 'Falta calibrar la cámara',
    'scene_measurements_required': 'Faltan medidas del marco, base o pieza',
    'reference_missing': 'No se ve el marco completo', 'base_missing': 'No se ve el marcador de base',
    'target_missing': 'No se ve el marcador de la pieza', 'duplicate_ids': 'Hay IDs repetidos',
    'resolution_mismatch': 'Resolución diferente de la calibración',
    'reference_geometry_invalid': 'Las medidas del marco no coinciden con la imagen',
    'validation_marker_mismatch': 'La quinta referencia no coincide con las medidas',
    'target_outside_reference': 'Pieza fuera de la zona medida', 'geometry_invalid': 'Revisar medidas y montaje',
    'collecting_frames': 'Comprobando estabilidad…', 'stable_observation': 'Medición estable',
    'position_unstable': 'Pieza o carrito en movimiento', 'base_yaw_unstable': 'El carrito está girando',
    'target_yaw_unstable': 'La pieza está girando', 'waiting_for_frame': 'Sin imagen reciente de la cámara',
    'stale_frame': 'La imagen no es reciente',
}


class VisionWorker(QThread):
    image_ready = pyqtSignal(QImage)
    status_changed = pyqtSignal(str)
    scan_completed = pyqtSignal(object)
    calibration_completed = pyqtSignal(object)
    photo_saved = pyqtSignal(str)
    detection_changed = pyqtSignal(object)
    failed = pyqtSignal(str)

    def __init__(self, mode, settings, parent=None):
        super().__init__(parent)
        self.mode, self.settings = mode, dict(settings)
        self._photo_requested = threading.Event()

    def request_photo(self):
        if self.mode == 'preview':
            self._photo_requested.set()

    def run(self):
        try:
            if self.isInterruptionRequested():
                return
            if self.mode == 'calibrate':
                self._calibrate()
            else:
                self._capture()
        except Exception as exc:
            if not self.isInterruptionRequested():
                self.failed.emit(str(exc))

    def _calibrate(self):
        self.status_changed.emit('Calibrando cámara con fotos originales…')
        s = self.settings
        if s.get('pattern', 'chessboard') == 'aruco':
            result = calibrate_aruco_photos(s['photos'], SceneConfig.load(s['scene_path']),
                                            cancel_requested=self.isInterruptionRequested)
        elif s.get('pattern', 'chessboard') == 'chessboard':
            result = calibrate_photos(s['photos'], s['columns'], s['rows'], s['square_mm'],
                                      cancel_requested=self.isInterruptionRequested)
        else:
            raise ValueError('Método de calibración desconocido')
        if self.isInterruptionRequested():
            return
        result.save(s['calibration_path'])
        self.calibration_completed.emit(result)

    def _capture(self):
        s = self.settings
        scene = SceneConfig.load(s['scene_path'])
        path = Path(s['calibration_path'])
        calibration = CameraCalibration.load(path) if path.is_file() else None
        if self.mode == 'scan' and (calibration is None or scene.missing_geometry()):
            raise ValueError('Para recoger: cargar calibración de cámara y completar medidas de la escena. '
                             + '; '.join(scene.missing_geometry()))
        width, height = calibration.image_size if calibration else (s['width'], s['height'])
        camera = Camera(s['camera_source'], width, height)
        session = VisionSession(ArucoVision(scene, calibration), camera)
        result = None
        self.status_changed.emit('Abriendo cámara del teléfono…')
        try:
            if self.isInterruptionRequested():
                return
            if not session.activate():
                raise ValueError('No se pudo abrir la cámara. Revisar índice/URL y programa del teléfono por USB.')
            deadline = time.monotonic() + s.get('timeout_s', 8)
            last_status = None
            while not self.isInterruptionRequested():
                result = session.sample()
                if result.observation is not None:
                    observation = result.observation
                    self.detection_changed.emit({'ids': observation.marker_ids, 'status': observation.status,
                        'metric_ready': observation.metric_ready, 'reference_rms_px': observation.reference_rms_px,
                        'validation_rms_px': observation.validation_rms_px})
                elif result.status != last_status and result.status != 'waiting_for_new_frame':
                    self.detection_changed.emit({'ids': [], 'status': result.status, 'metric_ready': False})
                if self._photo_requested.is_set():
                    raw = camera.read_sample()
                    if raw is not None:
                        folder = s.get('photo_folder', VISION_DIR / 'capturas_calibracion' / 'sin_sesion')
                        path = save_original_photo(raw.frame, folder, {
                            'camera_source': s['camera_source'],
                            'requested_size_px': [width, height], 'scene': scene.data})
                        self._photo_requested.clear()
                        self.photo_saved.emit(str(path))
                if result.status != last_status and result.status != 'waiting_for_new_frame':
                    reason = '; '.join(result.observation.reasons) if result.observation else ''
                    self.status_changed.emit(STATUS_LABELS.get(result.status, result.status) + (': ' + reason if reason else ''))
                    if session.last_annotation is None:
                        self.image_ready.emit(QImage())
                    last_status = result.status
                if session.last_annotation is not None and result.status != 'waiting_for_new_frame':
                    rgb = cv2.cvtColor(session.last_annotation, cv2.COLOR_BGR2RGB)
                    self.image_ready.emit(QImage(rgb.data, rgb.shape[1], rgb.shape[0], rgb.strides[0],
                                                  QImage.Format.Format_RGB888).copy())
                if self.mode == 'scan' and result.stable:
                    break
                if self.mode == 'scan' and time.monotonic() >= deadline:
                    detail = '; '.join(result.observation.reasons) if result.observation else result.status
                    raise ValueError('No se obtuvo una medición estable: ' + detail)
                self.msleep(15)
        finally:
            session.deactivate()
        if self.isInterruptionRequested() or self.mode != 'scan':
            return
        observation = result.observation
        self.status_changed.emit('Cámara cerrada. Validando la ruta completa…')
        plan = build_pick_plan(Kinematics(), s['initial_joints'], observation.grasp_point_arm_mm,
                               s['pitch_deg'], s['clearance_mm'], s['lift_mm'],
                               ground_z_mm=-observation.base_world_mm[2], obstacles=s.get('obstacles', ()))
        if not self.isInterruptionRequested():
            self.scan_completed.emit({'observation': observation, 'plan': plan,
                                      'max_age_s': scene.quality['max_frame_age_s'],
                                      'hardware': s['hardware']})
