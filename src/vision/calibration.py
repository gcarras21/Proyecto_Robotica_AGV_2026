"""Intrínsecos desde correspondencias métricas; detector de ajedrez opcional."""
from dataclasses import dataclass, field
from datetime import datetime, timezone
import json
from pathlib import Path
from typing import Optional, Sequence, Tuple

import cv2
import numpy as np


class CalibrationError(ValueError):
    pass


@dataclass
class CameraCalibration:
    image_size: Tuple[int, int]
    camera_matrix: np.ndarray
    distortion: np.ndarray
    rms_px: Optional[float] = None
    details: dict = field(default_factory=dict)

    def __post_init__(self):
        self.image_size = tuple(self.image_size)
        if (len(self.image_size) != 2 or any(isinstance(v, bool) or int(v) != v or v <= 0
                                             for v in self.image_size)):
            raise CalibrationError('image_size debe ser [ancho, alto] en píxeles')
        self.image_size = tuple(map(int, self.image_size))
        self.camera_matrix = np.asarray(self.camera_matrix, dtype=np.float64)
        self.distortion = np.asarray(self.distortion, dtype=np.float64).reshape(-1, 1)
        k = self.camera_matrix
        if (k.shape != (3, 3) or not np.isfinite(k).all() or k[0, 0] <= 0 or k[1, 1] <= 0 or
                not np.allclose(k[2], [0, 0, 1]) or abs(k[0, 1]) > 1e-6 or abs(k[1, 0]) > 1e-6):
            raise CalibrationError('Matriz intrínseca inválida')
        if self.distortion.size not in (4, 5, 8, 12, 14) or not np.isfinite(self.distortion).all():
            raise CalibrationError('Coeficientes de distorsión inválidos')
        if self.rms_px is not None and (not np.isfinite(self.rms_px) or self.rms_px < 0):
            raise CalibrationError('RMS de calibración inválido')

    def check_image_size(self, width, height):
        if (width, height) != self.image_size:
            raise CalibrationError(f'Resolución {(width, height)} distinta de la calibrada {self.image_size}; '
                                   'no recortar ni redimensionar las fotos')

    def as_dict(self):
        return {'schema': 'agv-camera-calibration/1', 'image_size': list(self.image_size),
                'camera_matrix': self.camera_matrix.tolist(), 'distortion': self.distortion.ravel().tolist(),
                'rms_px': self.rms_px, 'details': self.details}

    def save(self, path):
        destination = Path(path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(json.dumps(self.as_dict(), ensure_ascii=False, indent=2), encoding='utf-8')

    @classmethod
    def load(cls, path):
        data = json.loads(Path(path).read_text(encoding='utf-8'))
        if data.get('schema') != 'agv-camera-calibration/1':
            raise CalibrationError('Se requiere calibración intrínseca nueva; la antigua homografía H no es válida aquí')
        return cls(tuple(data['image_size']), data['camera_matrix'], data['distortion'],
                   data.get('rms_px'), data.get('details', {}))


def checkerboard_points(columns, rows, square_mm):
    if columns < 3 or rows < 3 or not np.isfinite(square_mm) or square_mm <= 0:
        raise CalibrationError('Indicar esquinas interiores (al menos 3×3) y lado real del cuadro en mm')
    points = np.zeros((rows * columns, 3), dtype=np.float32)
    points[:, :2] = np.mgrid[0:columns, 0:rows].T.reshape(-1, 2) * square_mm
    return points


def calibrate_point_sets(object_points, image_points, image_size, min_views=8,
                          max_rms_px=2.0, min_normal_span_deg=8.0, details=None,
                          cancel_requested=None):
    """Ajuste común para patrones planos. Devuelve calibración y poses por vista."""
    if min_views < 3 or len(image_points) < min_views:
        raise CalibrationError(f'Se necesitan al menos {min_views} vistas válidas y diferentes')
    if not np.isfinite(max_rms_px) or max_rms_px <= 0:
        raise CalibrationError('max_rms_px debe ser positivo')
    models = [np.asarray(p, dtype=np.float32).reshape(-1, 3) for p in object_points]
    images = [np.asarray(p, dtype=np.float32).reshape(-1, 1, 2) for p in image_points]
    if len(models) != len(images) or any(
            len(model) < 4 or len(model) != len(image) or not np.isfinite(model).all()
            or not np.isfinite(image).all() for model, image in zip(models, images)):
        raise CalibrationError('Observaciones incompletas o no finitas')
    width, height = image_size
    if width <= 0 or height <= 0:
        raise CalibrationError('Resolución inválida')
    centers = np.array([p[:, 0].mean(axis=0) for p in images]) / [width, height]
    scales = np.array([np.ptp(p[:, 0], axis=0).max() for p in images])
    if np.ptp(centers, axis=0).max() < 0.1 and np.ptp(scales) / max(scales.max(), 1) < 0.2:
        raise CalibrationError('Falta diversidad: mover e inclinar el tablero y variar la distancia')
    if cancel_requested is not None and cancel_requested():
        raise CalibrationError('Calibración cancelada')
    rms, k, distortion, rvecs, tvecs = cv2.calibrateCamera(
        models, images, (int(width), int(height)), None, None)
    if cancel_requested is not None and cancel_requested():
        raise CalibrationError('Calibración cancelada')
    if not np.isfinite(rms) or rms > max_rms_px:
        raise CalibrationError(f'Error de reproyección {rms:.3f} px supera {max_rms_px:.3f} px')
    normals = np.array([cv2.Rodrigues(r)[0][:, 2] for r in rvecs])
    cosines = np.clip(normals @ normals.T, -1, 1)
    pose_span = float(np.degrees(np.arccos(cosines.min())))
    if pose_span < min_normal_span_deg:
        raise CalibrationError('Vistas casi frontales: incluir inclinaciones en varios sentidos')
    errors = []
    for model, image, r, t in zip(models, images, rvecs, tvecs):
        projected = cv2.projectPoints(model, r, t, k, distortion)[0]
        errors.append(float(np.sqrt(np.mean(np.sum((projected - image) ** 2, axis=2)))))
    calibration = CameraCalibration((width, height), k, distortion, float(rms), {
        'created_utc': datetime.now(timezone.utc).isoformat(), 'views': len(images),
        'per_view_rms_px': errors, 'normal_span_deg': pose_span,
        'opencv': cv2.__version__, 'physical_accuracy_verified': False, **(details or {})})
    return calibration, rvecs, tvecs


def calibrate_observations(observations: Sequence[np.ndarray], image_size, columns=9, rows=6,
                           square_mm=20.0, min_views=8, max_rms_px=2.0):
    """Ajedrez: conserva su API y sus comprobaciones, sin guardar archivos."""
    model = checkerboard_points(columns, rows, square_mm)
    result, _, _ = calibrate_point_sets([model.copy() for _ in observations], observations, image_size,
                                        min_views, max_rms_px, details={'pattern': 'chessboard',
                                        'inner_corners': [columns, rows], 'square_mm': square_mm})
    return result


def calibrate_photos(paths, columns=9, rows=6, square_mm=20.0, min_views=8, max_rms_px=2.0,
                     cancel_requested=None):
    model = checkerboard_points(columns, rows, square_mm)
    accepted, rejected, observations = [], {}, []
    image_size = None
    for path in paths:
        if cancel_requested is not None and cancel_requested():
            raise CalibrationError('Calibración cancelada')
        path = Path(path)
        # imdecode funciona con nombres de archivo Unicode en Windows.
        try:
            buffer = np.fromfile(str(path), dtype=np.uint8) if path.is_file() else np.array([], dtype=np.uint8)
            image = cv2.imdecode(buffer, cv2.IMREAD_GRAYSCALE) if buffer.size else None
        except (OSError, cv2.error):
            image = None
        if image is None:
            rejected[str(path)] = 'archivo no legible'
            continue
        size = (image.shape[1], image.shape[0])
        if image_size is not None and size != image_size:
            rejected[str(path)] = 'resolución diferente; no se redimensionó'
            continue
        if hasattr(cv2, 'findChessboardCornersSB'):
            ok, corners = cv2.findChessboardCornersSB(image, (columns, rows), flags=cv2.CALIB_CB_NORMALIZE_IMAGE)
        else:
            ok, corners = cv2.findChessboardCorners(image, (columns, rows))
            if ok:
                corners = cv2.cornerSubPix(image, corners, (11, 11), (-1, -1),
                                          (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 40, 0.001))
        if not ok or corners is None or len(corners) != len(model):
            rejected[str(path)] = 'no se ven todas las esquinas interiores'
            continue
        if any(np.sqrt(np.mean((corners - previous) ** 2)) < 0.2 for previous in observations):
            rejected[str(path)] = 'vista repetida o prácticamente idéntica'
            continue
        image_size = size
        observations.append(corners)
        accepted.append(str(path))
    if image_size is None:
        raise CalibrationError('No se detectó el tablero en ninguna foto')
    if cancel_requested is not None and cancel_requested():
        raise CalibrationError('Calibración cancelada')
    result = calibrate_observations(observations, image_size, columns, rows, square_mm, min_views, max_rms_px)
    result.details.update(accepted_images=accepted, rejected_images=rejected)
    return result
