"""Cotas de presentación: medidas configuradas y lecturas métricas independientes del mando."""
from collections import Counter
import math

import cv2
import numpy as np


def _number(value, positive=False):
    return (isinstance(value, (float, int)) and not isinstance(value, bool)
            and math.isfinite(value) and (value > 0 if positive else value >= 0))


def measure_distances(pipeline, found, image_size):
    """Permite medir pieza/marcador de base aunque falte el montaje respecto al brazo.

    No cambia metric_ready, no calcula órdenes de motores y nunca reutiliza otra imagen.
    Las distancias de los objetos se refieren a sus marcadores, no al TCP del robot.
    """
    scene = pipeline.scene
    result = {'origin_id': scene.validation_id, 'configured_edges': [], 'reference_valid': False,
              'reference_problem': '', 'entities': {}, 'between_markers_mm': None}
    for name, marker in (('rescate', scene.target), ('brazo', scene.base)):
        result['entities'][name] = {'id': marker['id'], 'world_mm': None, 'relative_mm': None,
                                    'distance_xy_mm': None, 'distance_3d_mm': None,
                                    'configured_height_mm': marker.get('height_above_reference_mm'),
                                    'pending': 'marcador no visible'}
    result['configured_grasp_height_mm'] = None
    height, offset = scene.target.get('height_above_reference_mm'), scene.target.get('grasp_offset_marker_mm')
    if _number(height) and isinstance(offset, (list, tuple)) and len(offset) == 3:
        try:
            if np.isfinite(np.asarray(offset, dtype=float)).all():
                result['configured_grasp_height_mm'] = float(height + offset[2])
        except (TypeError, ValueError):
            pass
    if not scene.missing_reference_geometry():
        origin = next(m for m in scene.references if m['id'] == scene.validation_id)
        origin_world = np.array([*origin['center_xy_mm'], 0.0])
        fit = [m for m in scene.references if m['id'] != scene.validation_id]
        center = np.mean([m['center_xy_mm'] for m in fit], axis=0)
        ordered = sorted(fit, key=lambda m: math.atan2(m['center_xy_mm'][1] - center[1],
                                                       m['center_xy_mm'][0] - center[0]))
        for a, b in zip(ordered, ordered[1:] + ordered[:1]):
            result['configured_edges'].append({'ids': [a['id'], b['id']],
                'length_mm': float(np.linalg.norm(np.array(a['center_xy_mm']) - b['center_xy_mm']))})
    else:
        result['reference_problem'] = 'Faltan medidas del marco'
        return result
    counts = Counter(i for i, _ in found)
    wanted = {m['id'] for m in scene.references} | {scene.base['id'], scene.target['id']}
    if any(counts[i] > 1 for i in wanted):
        result['reference_problem'] = 'IDs repetidos: no medir'
        return result
    try:
        points = {i: np.asarray(p, dtype=float).reshape(4, 2) for i, p in found}
        if any(not np.isfinite(p).all() for p in points.values()):
            raise ValueError('Esquinas no finitas')
    except (TypeError, ValueError):
        result['reference_problem'] = 'Esquinas invalidas'
        return result
    required = {m['id'] for m in scene.references}
    if not required.issubset(points):
        result['reference_problem'] = 'Marco incompleto'
    elif pipeline.calibration is None:
        result['reference_problem'] = 'Lente pendiente de calibrar'
    else:
        try:
            pipeline.calibration.check_image_size(*image_size)
            pose, fit_error, validation_error = pipeline._reference_pose(points)
            if (fit_error > scene.quality['max_reference_rms_px'] or
                    validation_error > scene.quality['max_validation_rms_px']):
                raise ValueError('El marco no pasa la validacion geometrica')
            result['reference_valid'] = True
        except (ValueError, cv2.error, np.linalg.LinAlgError) as exc:
            result['reference_problem'] = str(exc)
    for name, marker in (('rescate', scene.target), ('brazo', scene.base)):
        entity = result['entities'][name]
        if not (_number(marker.get('length_mm'), positive=True) and
                _number(marker.get('height_above_reference_mm'))):
            entity['pending'] = 'faltan medidas'
        elif marker['id'] not in points:
            entity['pending'] = 'marcador no visible'
        elif not result['reference_valid']:
            entity['pending'] = 'requiere lente y marco validados'
        else:
            try:
                position, _ = pipeline._marker_on_plane(points[marker['id']], marker, pose)
                relative = position - origin_world
                entity.update(world_mm=position.tolist(), relative_mm=relative.tolist(),
                              distance_xy_mm=float(np.linalg.norm(relative[:2])),
                              distance_3d_mm=float(np.linalg.norm(relative)), pending='')
            except (ValueError, cv2.error, np.linalg.LinAlgError) as exc:
                entity['pending'] = str(exc)
    a, b = result['entities']['brazo']['world_mm'], result['entities']['rescate']['world_mm']
    if a is not None and b is not None:
        delta = np.asarray(b) - a
        result['between_markers_mm'] = {'xy': float(np.linalg.norm(delta[:2])),
                                        'spatial': float(np.linalg.norm(delta))}
    return result


def _label(frame, text, point, color, scale=.45):
    size, baseline = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)
    x = int(np.clip(point[0], 3, max(3, frame.shape[1] - size[0] - 6)))
    y = int(np.clip(point[1], size[1] + 4, max(size[1] + 4, frame.shape[0] - baseline - 4)))
    cv2.rectangle(frame, (x - 2, y - size[1] - 3), (x + size[0] + 3, y + baseline + 2), (30, 30, 30), -1)
    cv2.putText(frame, text, (x, y), cv2.FONT_HERSHEY_SIMPLEX, scale, color, 1, cv2.LINE_AA)


def draw_distances(frame, pipeline, found, observation):
    """Dibuja únicamente sobre la copia anotada, conservando resolución y originales."""
    reading = measure_distances(pipeline, found, (frame.shape[1], frame.shape[0]))
    counts = Counter(i for i, _ in found)
    centers = {i: np.asarray(p).mean(axis=0) for i, p in found if counts[i] == 1}
    cfg_color, metric_color = (80, 220, 255), (120, 255, 160)
    for edge in reading['configured_edges']:
        a, b = edge['ids']
        if a in centers and b in centers:
            start, end = tuple(centers[a].astype(int)), tuple(centers[b].astype(int))
            cv2.line(frame, start, end, cfg_color, 1, cv2.LINE_AA)
            _label(frame, f'{edge["length_mm"]:.0f} mm cfg', (centers[a] + centers[b]) / 2, cfg_color)
    origin_id = reading['origin_id']
    if origin_id in centers:
        center = centers[origin_id]
        cv2.drawMarker(frame, tuple(center.astype(int)), cfg_color, cv2.MARKER_CROSS, 18, 1)
        _label(frame, f'Origen ID{origin_id}: X=0 Y=0 mm', center + [16, -12], cfg_color)
        references = [m for m in pipeline.scene.references if m['id'] != origin_id]
        if reading['configured_edges'] and all(m['id'] in centers for m in references):
            model = np.float32([m['center_xy_mm'] for m in references])
            pixels = np.float32([centers[m['id']] for m in references])
            transform = cv2.getPerspectiveTransform(model, pixels)
            origin = next(m for m in pipeline.scene.references if m['id'] == origin_id)['center_xy_mm']
            axes = np.float32([origin, np.array(origin) + [60, 0], np.array(origin) + [0, 60]])
            projected = cv2.perspectiveTransform(axes.reshape(-1, 1, 2), transform).reshape(-1, 2)
            for label, direction in zip(('+X', '+Y'), projected[1:] - projected[0]):
                norm = np.linalg.norm(direction)
                if np.isfinite(direction).all() and norm > 1e-6:
                    endpoint = center + direction / norm * 45
                    cv2.arrowedLine(frame, tuple(center.astype(int)), tuple(endpoint.astype(int)),
                                    cfg_color, 2, cv2.LINE_AA, tipLength=.2)
                    _label(frame, label, endpoint + [4, -3], cfg_color)
    for name, entity in reading['entities'].items():
        if entity['id'] in centers:
            text = f'{name.upper()} ID{entity["id"]}'
            if _number(entity['configured_height_mm']):
                text += f' H={entity["configured_height_mm"]:.0f} mm cfg'
            _label(frame, text, centers[entity['id']] + [14, 22], cfg_color)
            if entity['relative_mm'] is not None and origin_id in centers:
                cv2.line(frame, tuple(centers[origin_id].astype(int)), tuple(centers[entity['id']].astype(int)),
                         metric_color, 2, cv2.LINE_AA)
                _label(frame, f'dXY={entity["distance_xy_mm"]:.1f} mm',
                       (centers[origin_id] + centers[entity['id']]) / 2 + [0, -8], metric_color)
    between = reading['between_markers_mm']
    if between:
        a, b = (reading['entities'][key]['id'] for key in ('brazo', 'rescate'))
        cv2.line(frame, tuple(centers[a].astype(int)), tuple(centers[b].astype(int)), metric_color, 2, cv2.LINE_AA)
        _label(frame, f'Brazo-rescate XY={between["xy"]:.1f} mm', (centers[a] + centers[b]) / 2 + [0, 16], metric_color)
    reference_status = 'Marco validado' if reading['reference_valid'] else (reading['reference_problem'] or 'Medidas pendientes')
    lines = ['DISTANCIAS [mm] | cfg = medida configurada | XY = sobre el tablero',
             'Origen de distancias: ID' + str(origin_id) + ' | ' + reference_status]
    for name, entity in reading['entities'].items():
        if entity['relative_mm'] is None:
            lines.append(f'{name.upper()} ID{entity["id"]}: {entity["pending"]}')
        else:
            x, y, z = entity['relative_mm']
            lines.append(f'{name.upper()} ID{entity["id"]}: X={x:.1f} Y={y:.1f} Z={z:.1f} '
                         f'| dXY={entity["distance_xy_mm"]:.1f} d3D={entity["distance_3d_mm"]:.1f}')
    if reading['configured_grasp_height_mm'] is not None:
        lines.append(f'Altura de agarre: {reading["configured_grasp_height_mm"]:.0f} mm cfg')
    if between:
        lines.append(f'Entre marcadores brazo-rescate: XY={between["xy"]:.1f} | 3D={between["spatial"]:.1f}')
    if observation.metric_ready and observation.grasp_point_arm_mm is not None:
        x, y, z = observation.grasp_point_arm_mm
        lines.append(f'Agarre respecto al origen del brazo: X={x:.1f} Y={y:.1f} Z={z:.1f}')
    # Colocar el panel donde tape el menor número de marcadores.
    scale = min(.45, max(.28, (frame.shape[1] - 30) / max(len(line) for line in lines) / 11))
    line_height = max(16, int(42 * scale))
    width = min(frame.shape[1] - 16, max(cv2.getTextSize(line, cv2.FONT_HERSHEY_SIMPLEX, scale, 1)[0][0]
                                        for line in lines) + 18)
    height = min(frame.shape[0] - 16, len(lines) * line_height + 14)
    locations = [(8, 8), (frame.shape[1] - width - 8, 8),
                 (8, frame.shape[0] - height - 8), (frame.shape[1] - width - 8, frame.shape[0] - height - 8)]
    boxes = [(np.min(p, axis=0) - 8, np.max(p, axis=0) + 8) for _, p in found]
    def penalty(point):
        lower, upper = np.array(point), np.array(point) + [width, height]
        return sum(float(np.prod(np.maximum(0, np.minimum(upper, hi) - np.maximum(lower, lo)))) for lo, hi in boxes)
    x, y = min(locations, key=penalty)
    region = frame[y:y + height, x:x + width]
    region[:] = cv2.addWeighted(region, .2, np.full_like(region, 25), .8, 0)
    for index, line in enumerate(lines):
        # OpenCV Hershey no incluye todos los acentos; el detalle original permanece en el estado Qt.
        line = line.encode('ascii', 'replace').decode('ascii')
        cv2.putText(frame, line, (x + 8, y + 6 + line_height * (index + 1)), cv2.FONT_HERSHEY_SIMPLEX,
                    scale, metric_color if reading['reference_valid'] else cfg_color, 1, cv2.LINE_AA)
    return frame
