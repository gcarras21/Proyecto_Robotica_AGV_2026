"""Marco de cinco ArUco + base móvil + pieza, para cámara fija sobre una zona plana.

Solo calcula observaciones. No importa controladores, cinemática del brazo ni
puertos. Todas las posiciones se expresan en mm; el origen del brazo es B=0° +X.
"""
from collections import Counter
from dataclasses import asdict, dataclass, field
import json
import math
from pathlib import Path
from typing import Optional, Tuple

import cv2
import numpy as np

from .calibration import CameraCalibration, CalibrationError


DEFAULT_QUALITY = {
    'max_reference_rms_px': 2.0, 'max_validation_rms_px': 3.0,
    'max_marker_shape_error_fraction': 0.1, 'stable_frames': 5,
    'max_position_spread_mm': 3.0, 'max_base_yaw_spread_deg': 2.0,
    'max_target_yaw_spread_deg': 2.0,
    'max_frame_age_s': 0.5, 'max_stable_window_s': 1.0,
}


def _vector(value, size):
    try:
        values = np.asarray(value, dtype=np.float64)
        return values if values.shape == (size,) and np.isfinite(values).all() else None
    except (TypeError, ValueError):
        return None


def _number(value, minimum=None):
    return (isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)
            and (minimum is None or value >= minimum))


def rotation_z(degrees):
    angle = math.radians(degrees)
    return np.array([[math.cos(angle), -math.sin(angle), 0],
                     [math.sin(angle), math.cos(angle), 0], [0, 0, 1]], dtype=np.float64)


def marker_corners_world(marker):
    half = marker['length_mm'] / 2.0
    # Orden canónico de ArUco: TL, TR, BR, BL. +Y del marcador apunta arriba.
    corners = np.array([[-half, half, 0], [half, half, 0],
                        [half, -half, 0], [-half, -half, 0]], dtype=np.float64)
    origin = np.array([*marker['center_xy_mm'], 0.0])
    return corners @ rotation_z(marker.get('yaw_deg', 0)).T + origin


class SceneConfig:
    def __init__(self, data):
        if not isinstance(data, dict) or data.get('schema') != 'agv-vision-scene/1':
            raise ValueError('Formato de escena inválido: usar scene_template.json')
        self.data = data
        self.dictionary_name = data.get('dictionary', 'DICT_4X4_50')
        if not hasattr(cv2, 'aruco') or not hasattr(cv2.aruco, self.dictionary_name):
            raise ValueError('OpenCV no dispone del diccionario ArUco solicitado')
        self.dictionary = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, self.dictionary_name))
        self.references = data.get('reference_markers', [])
        self.base = data.get('base_marker', {})
        self.target = data.get('target_marker', {})
        self.validation_id = data.get('validation_marker_id', 4)
        if not isinstance(self.references, list) or len(self.references) != 5:
            raise ValueError('El marco debe contener exactamente cinco marcadores de referencia')
        markers = self.references + [self.base, self.target]
        if any(not isinstance(m, dict) for m in markers):
            raise ValueError('Cada marcador debe ser un objeto JSON')
        ids = [marker.get('id') for marker in markers]
        if any(isinstance(i, bool) or not isinstance(i, int) or not 0 <= i < len(self.dictionary.bytesList) for i in ids):
            raise ValueError('ID ArUco fuera de rango')
        if len(set(ids)) != 7 or self.validation_id not in [m['id'] for m in self.references]:
            raise ValueError('Los siete IDs deben ser distintos y la validación debe pertenecer al marco')
        self.quality = dict(DEFAULT_QUALITY)
        overrides = data.get('quality', {})
        if set(overrides) - set(self.quality):
            raise ValueError('Parámetros de calidad desconocidos')
        self.quality.update(overrides)
        if any(not _number(v, 0) or v == 0 for v in self.quality.values()):
            raise ValueError('Los umbrales de calidad deben ser números positivos')
        count = self.quality['stable_frames']
        if int(count) != count or not 2 <= count <= 120:
            raise ValueError('stable_frames debe ser un entero entre 2 y 120')
        self.quality['stable_frames'] = int(count)

    @classmethod
    def load(cls, path):
        return cls(json.loads(Path(path).read_text(encoding='utf-8')))

    def missing_reference_geometry(self):
        """Solo el marco: permite calibrar sin tener el robot ni la pieza."""
        missing = []
        for marker in self.references:
            name = f'referencia {marker["id"]}'
            if _vector(marker.get('center_xy_mm'), 2) is None:
                missing.append(f'{name}: medir center_xy_mm')
            if not _number(marker.get('length_mm'), 0) or marker['length_mm'] == 0:
                missing.append(f'{name}: medir length_mm (lado negro exterior)')
            if not _number(marker.get('yaw_deg', 0)):
                missing.append(f'{name}: yaw_deg inválido')
        return missing

    def missing_geometry(self):
        missing = self.missing_reference_geometry()
        for role, marker in (('base', self.base), ('pieza', self.target)):
            if not _number(marker.get('length_mm'), 0) or marker['length_mm'] == 0:
                missing.append(f'{role}: medir length_mm')
            if not _number(marker.get('height_above_reference_mm'), 0):
                missing.append(f'{role}: medir height_above_reference_mm')
        pose = self.base.get('pose_in_arm_base') or {}
        if _vector(pose.get('xyz_mm'), 3) is None or not _number(pose.get('yaw_deg')):
            missing.append('base: medir pose_in_arm_base (posición y orientación del marcador respecto al brazo)')
        if _vector(self.target.get('grasp_offset_marker_mm'), 3) is None:
            missing.append('pieza: medir grasp_offset_marker_mm (del marcador al punto de agarre)')
        return missing


@dataclass
class VisionObservation:
    status: str
    marker_ids: list = field(default_factory=list)
    reasons: list = field(default_factory=list)
    metric_ready: bool = False
    source: str = 'offline_image'
    captured_monotonic_s: Optional[float] = None
    reference_rms_px: Optional[float] = None
    validation_rms_px: Optional[float] = None
    camera_world_mm: Optional[Tuple[float, float, float]] = None
    base_world_mm: Optional[Tuple[float, float, float]] = None
    base_world_yaw_deg: Optional[float] = None
    target_marker_world_mm: Optional[Tuple[float, float, float]] = None
    grasp_point_world_mm: Optional[Tuple[float, float, float]] = None
    grasp_point_arm_mm: Optional[Tuple[float, float, float]] = None
    target_yaw_arm_deg: Optional[float] = None
    units: str = 'mm/degrees'
    motion_executed: bool = False

    def as_dict(self):
        return asdict(self)


class ArucoVision:
    def __init__(self, scene: SceneConfig, calibration: Optional[CameraCalibration] = None):
        self.scene, self.calibration = scene, calibration
        parameters = (cv2.aruco.DetectorParameters() if hasattr(cv2.aruco, 'DetectorParameters')
                      else cv2.aruco.DetectorParameters_create())
        parameters.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
        self.detector = (cv2.aruco.ArucoDetector(scene.dictionary, parameters)
                         if hasattr(cv2.aruco, 'ArucoDetector') else None)
        self.parameters = parameters

    def detect(self, frame):
        if frame is None or not isinstance(frame, np.ndarray) or frame.ndim not in (2, 3):
            raise ValueError('Se requiere una imagen válida')
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY) if frame.ndim == 3 else frame
        if gray.dtype != np.uint8 or gray.size == 0:
            raise ValueError('La imagen debe ser uint8 y no estar vacía')
        if self.detector:
            corners, ids, _ = self.detector.detectMarkers(gray)
        else:
            corners, ids, _ = cv2.aruco.detectMarkers(gray, self.scene.dictionary, parameters=self.parameters)
        found = [] if ids is None else [(int(i), np.asarray(c, dtype=np.float64).reshape(4, 2))
                                       for i, c in zip(ids.ravel(), corners)]
        return found

    def analyze(self, frame, timestamp=None):
        found = self.detect(frame)
        annotated = cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR) if frame.ndim == 2 else frame.copy()
        if found:
            cv2.aruco.drawDetectedMarkers(annotated, [p.astype(np.float32).reshape(1, 4, 2) for _, p in found],
                                         np.array([[i] for i, _ in found], dtype=np.int32))
        observation = self.locate(found, (frame.shape[1], frame.shape[0]), timestamp)
        cv2.putText(annotated, observation.status, (12, 24), cv2.FONT_HERSHEY_SIMPLEX,
                    0.55, (0, 160, 0) if observation.metric_ready else (0, 80, 230), 2)
        return observation, annotated

    def locate(self, found, image_size, timestamp=None):
        """Localiza SOLO a partir de este frame; no reutiliza poses anteriores."""
        observation = VisionObservation('markers_detected', marker_ids=sorted(i for i, _ in found),
                                        source='camera_frame' if timestamp is not None else 'offline_image',
                                        captured_monotonic_s=timestamp)
        def fail(status, message):
            observation.status = status
            observation.reasons.append(message)
            return observation

        wanted = {m['id'] for m in self.scene.references} | {self.scene.base['id'], self.scene.target['id']}
        duplicates = [i for i, count in Counter(i for i, _ in found).items() if count > 1 and i in wanted]
        if duplicates:
            return fail('duplicate_ids', f'IDs repetidos en la imagen: {duplicates}')
        try:
            points = {i: np.asarray(p, dtype=np.float64).reshape(4, 2) for i, p in found}
        except (TypeError, ValueError):
            return fail('invalid_corners', 'Se requieren cuatro esquinas 2D por marcador')
        if any(not np.isfinite(p).all() for p in points.values()):
            return fail('invalid_corners', 'Esquinas no finitas')
        if self.calibration is None:
            return fail('camera_calibration_required', 'Se detectan IDs, pero faltan intrínsecos de esta cámara')
        try:
            self.calibration.check_image_size(*image_size)
        except CalibrationError as exc:
            return fail('resolution_mismatch', str(exc))
        missing = self.scene.missing_geometry()
        if missing:
            observation.reasons.extend(missing)
            observation.status = 'scene_measurements_required'
            return observation
        absent = [m['id'] for m in self.scene.references if m['id'] not in points]
        if absent:
            return fail('reference_missing', f'No se ve el marco completo; faltan IDs {absent}')
        for role, marker in (('base', self.scene.base), ('target', self.scene.target)):
            if marker['id'] not in points:
                return fail(f'{role}_missing', f'No se ve el marcador {marker["id"]}')
        try:
            pose, ref_error, validation_error = self._reference_pose(points)
            observation.reference_rms_px, observation.validation_rms_px = ref_error, validation_error
            if ref_error > self.scene.quality['max_reference_rms_px']:
                return fail('reference_geometry_invalid', 'Reproyección del marco demasiado alta; revisar medidas y orientación')
            if validation_error > self.scene.quality['max_validation_rms_px']:
                return fail('validation_marker_mismatch', 'El quinto ArUco no coincide con la geometría declarada')
            camera_world = -pose[:3, :3].T @ pose[:3, 3]
            observation.camera_world_mm = tuple(map(float, camera_world))
            base_center, base_marker_yaw = self._marker_on_plane(points[self.scene.base['id']], self.scene.base, pose)
            target_center, target_marker_yaw = self._marker_on_plane(points[self.scene.target['id']], self.scene.target, pose)
            # El origen y B=0° del brazo son independientes de la rotación del servo B.
            mounting = self.scene.base['pose_in_arm_base']
            base_yaw = base_marker_yaw - mounting['yaw_deg']
            world_from_base = rotation_z(base_yaw)
            base_origin = base_center - world_from_base @ np.asarray(mounting['xyz_mm'], dtype=float)
            grasp_world = target_center + rotation_z(target_marker_yaw) @ np.asarray(
                self.scene.target['grasp_offset_marker_mm'], dtype=float)
            grasp_base = world_from_base.T @ (grasp_world - base_origin)
            hull = cv2.convexHull(np.float32([m['center_xy_mm'] for m in self.scene.references
                                           if m['id'] != self.scene.validation_id]))
            if cv2.pointPolygonTest(hull, tuple(map(float, target_center[:2])), False) < 0:
                return fail('target_outside_reference', 'La pieza está fuera del marco medido')
            observation.base_world_mm = tuple(map(float, base_origin))
            observation.base_world_yaw_deg = normalize_angle(base_yaw)
            observation.target_marker_world_mm = tuple(map(float, target_center))
            observation.grasp_point_world_mm = tuple(map(float, grasp_world))
            observation.grasp_point_arm_mm = tuple(map(float, grasp_base))
            observation.target_yaw_arm_deg = normalize_angle(target_marker_yaw - base_yaw)
            observation.status, observation.metric_ready = 'metric_ready', True
            return observation
        except (ValueError, cv2.error, np.linalg.LinAlgError) as exc:
            return fail('geometry_invalid', str(exc))

    def _reference_pose(self, points):
        fit_markers = [m for m in self.scene.references if m['id'] != self.scene.validation_id]
        centers = np.array([m['center_xy_mm'] for m in fit_markers], dtype=float)
        singular = np.linalg.svd(centers - centers.mean(axis=0), compute_uv=False)
        if singular[-1] < 1e-3 * max(singular[0], 1):
            raise ValueError('Los cuatro ArUco de ajuste están alineados o demasiado juntos')
        object_points = np.concatenate([marker_corners_world(m) for m in fit_markers])
        image_points = np.concatenate([points[m['id']] for m in fit_markers])
        validation = next(m for m in self.scene.references if m['id'] == self.scene.validation_id)
        k, d = self.calibration.camera_matrix, self.calibration.distortion
        solutions = cv2.solvePnPGeneric(object_points, image_points, k, d, flags=cv2.SOLVEPNP_IPPE)
        poses = list(zip(solutions[1], solutions[2])) if solutions[0] else []
        # IPPE puede degenerar en la vista cenital perfectamente frontal.
        # El ajuste iterativo usa los mismos cuatro marcadores, nunca el quinto.
        ok, rvec, tvec = cv2.solvePnP(object_points, image_points, k, d, flags=cv2.SOLVEPNP_ITERATIVE)
        if ok:
            poses.append((rvec, tvec))
        candidates = []
        for rvec, tvec in poses:
            if not np.isfinite(rvec).all() or not np.isfinite(tvec).all():
                continue
            rotation = cv2.Rodrigues(rvec)[0]
            translation = tvec.reshape(3)
            if (-rotation.T @ translation)[2] <= 0:
                continue
            if np.any((object_points @ rotation.T + translation)[:, 2] <= 0):
                continue
            fit_projected = cv2.projectPoints(object_points, rvec, tvec, k, d)[0].reshape(-1, 2)
            validation_projected = cv2.projectPoints(marker_corners_world(validation), rvec, tvec, k, d)[0].reshape(-1, 2)
            fit_error = float(np.sqrt(np.mean(np.sum((fit_projected - image_points) ** 2, axis=1))))
            validation_error = float(np.sqrt(np.mean(np.sum((validation_projected - points[validation['id']]) ** 2, axis=1))))
            if not np.isfinite([fit_error, validation_error]).all():
                continue
            pose = np.eye(4)
            pose[:3, :3], pose[:3, 3] = rotation, translation
            score = max(fit_error / self.scene.quality['max_reference_rms_px'],
                        validation_error / self.scene.quality['max_validation_rms_px'])
            candidates.append((score, pose, fit_error, validation_error))
        if not candidates:
            raise ValueError('No se encontró una pose de cámara encima del plano de referencia')
        _, pose, fit_error, validation_error = min(candidates, key=lambda c: c[0])
        return pose, fit_error, validation_error

    def _marker_on_plane(self, pixels, marker, camera_from_world):
        corners = pixels_at_height(pixels, marker['height_above_reference_mm'], camera_from_world, self.calibration)
        sides = np.roll(corners, -1, axis=0) - corners
        lengths = np.linalg.norm(sides, axis=1)
        length_error = np.max(np.abs(lengths - marker['length_mm'])) / marker['length_mm']
        unit = sides / np.maximum(lengths[:, None], 1e-9)
        angle_error = np.max(np.abs(np.sum(unit * np.roll(unit, -1, axis=0), axis=1)))
        if max(length_error, angle_error) > self.scene.quality['max_marker_shape_error_fraction']:
            raise ValueError(f'Marcador {marker["id"]}: tamaño/forma inconsistente; revisar altura, medida o inclinación')
        direction = corners[1] - corners[0]
        yaw = math.degrees(math.atan2(direction[1], direction[0]))
        return corners.mean(axis=0), yaw


def pixels_at_height(pixels, height_mm, camera_from_world, calibration):
    normalized = cv2.undistortPoints(np.asarray(pixels, dtype=np.float64).reshape(-1, 1, 2),
                                     calibration.camera_matrix, calibration.distortion).reshape(-1, 2)
    rotation = camera_from_world[:3, :3]
    camera_world = -rotation.T @ camera_from_world[:3, 3]
    rays_world = np.column_stack([normalized, np.ones(len(normalized))]) @ rotation
    denominators = rays_world[:, 2]
    if np.any(np.abs(denominators) < 1e-8):
        raise ValueError('Vista casi paralela al plano: cambiar orientación de la cámara')
    distances = (height_mm - camera_world[2]) / denominators
    if not np.isfinite(distances).all() or np.any(distances <= 0):
        raise ValueError('La altura declarada queda detrás de la cámara')
    return camera_world + rays_world * distances[:, None]


def normalize_angle(degrees):
    return (float(degrees) + 180.0) % 360.0 - 180.0
