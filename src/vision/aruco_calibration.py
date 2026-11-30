"""Calibración de lente con el marco existente: cuatro referencias y quinta de control."""
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

from .aruco_pipeline import ArucoVision, marker_corners_world
from .calibration import CalibrationError, calibrate_point_sets


def _models(scene):
    missing = scene.missing_reference_geometry()
    if missing:
        raise CalibrationError('Completar las medidas del marco: ' + '; '.join(missing))
    fit = [m for m in scene.references if m['id'] != scene.validation_id]
    centers = np.array([m['center_xy_mm'] for m in fit], dtype=float)
    singular = np.linalg.svd(centers - centers.mean(axis=0), compute_uv=False)
    if singular[-1] < 1e-3 * max(singular[0], 1):
        raise CalibrationError('Las referencias del marco deben rodear una zona, sin estar alineadas')
    validation = next(m for m in scene.references if m['id'] == scene.validation_id)
    return fit, validation


def calibrate_aruco_observations(observations, image_size, scene, min_views=12, max_rms_px=2.0,
                                 max_validation_rms_px=None, cancel_requested=None):
    """Cada vista es un mapa ID -> cuatro esquinas canónicas en píxeles.

    Solo se usan los cuatro ArUco de ajuste. El quinto nunca entra al ajuste
    de K ni a las poses; sus esquinas comprueban el resultado en cada foto.
    La base y la pieza (elevada/móvil) se ignoran incluso si aparecen en las fotos.
    """
    if min_views < 12:
        raise CalibrationError('La calibración ArUco requiere al menos 12 vistas diferentes')
    fit, validation = _models(scene)
    required = {m['id'] for m in scene.references}
    model = np.concatenate([marker_corners_world(m) for m in fit]).astype(np.float32)
    images, control = [], []
    for view in observations:
        if cancel_requested is not None and cancel_requested():
            raise CalibrationError('Calibración cancelada')
        if not required.issubset(view):
            raise CalibrationError('Cada vista debe mostrar los cinco ArUco del marco')
        try:
            points = {i: np.asarray(view[i], dtype=np.float32).reshape(4, 2) for i in required}
        except (ValueError, TypeError):
            raise CalibrationError('Esquinas ArUco incompletas')
        if any(not np.isfinite(p).all() for p in points.values()):
            raise CalibrationError('Esquinas ArUco no finitas')
        images.append(np.concatenate([points[m['id']] for m in fit]))
        control.append(points[validation['id']])
    calibration, rotations, translations = calibrate_point_sets(
        [model.copy() for _ in images], images, image_size, min_views, max_rms_px,
        min_normal_span_deg=15.0, cancel_requested=cancel_requested, details={
            'pattern': 'aruco_board', 'dictionary': scene.dictionary_name,
            'fit_marker_ids': [m['id'] for m in fit], 'validation_marker_id': validation['id'],
            'reference_markers': scene.references, 'validation_used_for_fitting': False})
    k = calibration.camera_matrix
    width, height = calibration.image_size
    if not (0 < k[0, 2] < width and 0 < k[1, 2] < height
            and .1 * width < k[0, 0] < 10 * max(width, height)
            and .1 * height < k[1, 1] < 10 * max(width, height)):
        raise CalibrationError('Intrínsecos poco plausibles; incluir más posiciones e inclinaciones del marco')
    limit = scene.quality['max_validation_rms_px'] if max_validation_rms_px is None else max_validation_rms_px
    if not np.isfinite(limit) or limit <= 0:
        raise CalibrationError('El umbral de validación debe ser positivo')
    errors = []
    for corners, rvec, tvec in zip(control, rotations, translations):
        projected = cv2.projectPoints(marker_corners_world(validation), rvec, tvec,
                                      k, calibration.distortion)[0].reshape(4, 2)
        errors.append(float(np.sqrt(np.mean(np.sum((projected - corners) ** 2, axis=1)))))
    if max(errors) > limit:
        index = int(np.argmax(errors)) + 1
        raise CalibrationError(f'La quinta referencia no valida la calibración: vista {index}, '
                               f'{max(errors):.2f} px > {limit:.2f} px. Revisar nitidez, planitud, medidas y giros.')
    calibration.details.update(validation_rms_px=errors, max_validation_rms_px=max(errors))
    return calibration


def calibrate_aruco_photos(paths, scene, min_views=12, max_rms_px=2.0, cancel_requested=None):
    """Fotos originales del MISMO video de Camo y marco rígido desde diversas vistas."""
    if cancel_requested is not None and cancel_requested():
        raise CalibrationError('Calibración cancelada')
    _models(scene)  # Las medidas de la base/pieza no son requisito para la lente.
    pipeline = ArucoVision(scene)
    required = {m['id'] for m in scene.references}
    accepted, rejected, observations = [], {}, []
    image_size = None
    for entry in paths:
        if cancel_requested is not None and cancel_requested():
            raise CalibrationError('Calibración cancelada')
        path = Path(entry)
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
        found = pipeline.detect(image)
        counts = Counter(i for i, _ in found if i in required)
        if any(value > 1 for value in counts.values()):
            rejected[str(path)] = 'IDs del marco repetidos'
            continue
        if not required.issubset(counts):
            rejected[str(path)] = f'faltan IDs del marco {sorted(required - counts.keys())}'
            continue
        view = {i: p for i, p in found if i in required}
        ordered = np.concatenate([view[i] for i in sorted(required)])
        if any(np.sqrt(np.mean((ordered - previous) ** 2)) < .2 for previous in observations):
            rejected[str(path)] = 'vista repetida o prácticamente idéntica'
            continue
        image_size = size
        accepted.append(str(path))
        observations.append(ordered)
    if cancel_requested is not None and cancel_requested():
        raise CalibrationError('Calibración cancelada')
    if len(observations) < min_views:
        raise CalibrationError(f'Se necesitan al menos {min_views} vistas válidas y diferentes del marco; '
                               f'se aceptaron {len(observations)} y se descartaron {len(rejected)}. '
                               'Guardar 15–25 fotos con los cinco IDs visibles, posiciones e inclinaciones distintas.')
    views = [{marker_id: points[index * 4:(index + 1) * 4]
              for index, marker_id in enumerate(sorted(required))} for points in observations]
    result = calibrate_aruco_observations(views, image_size, scene, min_views, max_rms_px,
                                         cancel_requested=cancel_requested)
    result.details.update(accepted_images=accepted, rejected_images=rejected)
    return result
