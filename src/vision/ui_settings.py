"""Preferencias locales de visión y edición explícita de medidas del soporte."""
import copy
import json
import math
from pathlib import Path
from uuid import uuid4

from .aruco_pipeline import SceneConfig
from .camera import parse_camera_source


DEFAULT_PREFERENCES = {'camera_source': '0', 'width': 1280, 'height': 720,
                       'scene_path': '', 'calibration_path': '', 'pattern': 'aruco',
                       'pitch_deg': -45.0, 'clearance_mm': 40.0, 'lift_mm': 60.0}
BASE_FIELDS = ('length_mm', 'height_mm', 'x_mm', 'y_mm', 'z_mm', 'yaw_deg')


def _write_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(path.name + '.' + uuid4().hex + '.tmp')
    try:
        temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def _preferences(values):
    result = dict(DEFAULT_PREFERENCES)
    for name in ('scene_path', 'calibration_path'):
        if isinstance(values.get(name), str):
            result[name] = values[name]
    source = str(values.get('camera_source', '0')).strip()
    try:
        parse_camera_source(source)
        result['camera_source'] = source
    except ValueError:
        pass
    for name, lower, upper in (('width', 160, 8192), ('height', 120, 8192),
                                ('pitch_deg', -180, 90), ('clearance_mm', 1, 200), ('lift_mm', 1, 200)):
        value = values.get(name)
        if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) and lower <= value <= upper:
            if name in ('width', 'height'):
                if int(value) == value:
                    result[name] = int(value)
            else:
                result[name] = float(value)
    if values.get('pattern') in ('aruco', 'chessboard'):
        result['pattern'] = values['pattern']
    return result


def load_preferences(path):
    try:
        values = json.loads(Path(path).read_text(encoding='utf-8'))
        return _preferences(values if isinstance(values, dict) else {})
    except (OSError, ValueError):
        return dict(DEFAULT_PREFERENCES)


def save_preferences(path, values):
    _write_json(path, _preferences(values))


def base_form_values(scene):
    base = scene.base
    mount = base.get('pose_in_arm_base') or {}
    xyz = mount.get('xyz_mm') or [None, None, None]
    values = dict(zip(('x_mm', 'y_mm', 'z_mm'), xyz))
    values.update(length_mm=base.get('length_mm'), height_mm=base.get('height_above_reference_mm'),
                  yaw_deg=mount.get('yaw_deg'))
    return {name: '' if values.get(name) is None else str(values[name]) for name in BASE_FIELDS}


def save_base_measurements(source, destination, fields):
    """Guarda una copia local: vacío significa pendiente y cero es un dato explícito."""
    data = copy.deepcopy(SceneConfig.load(source).data)
    values = {}
    for name in BASE_FIELDS:
        text = str(fields.get(name, '')).strip()
        if not text:
            values[name] = None
            continue
        try:
            value = float(text.replace(',', '.'))
        except ValueError as exc:
            raise ValueError(f'{name}: escribir un número o dejarlo pendiente.') from exc
        if not math.isfinite(value):
            raise ValueError(f'{name}: el valor debe ser finito.')
        if name == 'length_mm' and value <= 0:
            raise ValueError('El lado negro debe ser mayor que cero.')
        if name == 'height_mm' and value < 0:
            raise ValueError('La altura sobre el tablero debe ser cero o positiva.')
        values[name] = value
    xyz = [values[key] for key in ('x_mm', 'y_mm', 'z_mm')]
    base = data['base_marker']
    base.update(length_mm=values['length_mm'], height_above_reference_mm=values['height_mm'],
                pose_in_arm_base={'xyz_mm': None if all(v is None for v in xyz) else xyz,
                                  'yaw_deg': values['yaw_deg']})
    scene = SceneConfig(data)
    _write_json(destination, data)
    return scene
