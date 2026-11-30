"""Preferencias por computadora y medidas locales explícitas, sin acceso al robot."""
import json
from pathlib import Path

import pytest

from src.vision.aruco_pipeline import SceneConfig
from src.vision.ui_settings import (BASE_FIELDS, DEFAULT_PREFERENCES, base_form_values,
                                    load_preferences, save_base_measurements, save_preferences)


PROFILE = Path(__file__).parents[1] / 'profiles' / 'tablero_490x470_6x6.json'


def test_preferences_restore_camera_video_and_paths_without_creating_on_read(tmp_path):
    path = tmp_path / 'ui_settings.json'
    assert load_preferences(path) == DEFAULT_PREFERENCES and not path.exists()
    settings = {**DEFAULT_PREFERENCES, 'camera_source': '1', 'width': 1920, 'height': 1080,
                'scene_path': 'C:/mi proyecto/scene.json', 'pitch_deg': -60, 'lift_mm': 80}
    save_preferences(path, settings)
    assert load_preferences(path) == settings
    assert not list(tmp_path.glob('*.tmp'))


def test_bad_preferences_fall_back_instead_of_stopping_the_window(tmp_path):
    path = tmp_path / 'ui_settings.json'
    path.write_text('{archivo roto', encoding='utf-8')
    assert load_preferences(path) == DEFAULT_PREFERENCES
    path.write_text(json.dumps({'width': -1, 'height': 1.3, 'pitch_deg': 'nan', 'pattern': 'desconocido'}), encoding='utf-8')
    assert load_preferences(path) == DEFAULT_PREFERENCES


def test_base_unknown_fields_stay_pending_and_source_profile_stays_intact(tmp_path):
    original = PROFILE.read_bytes()
    fields = dict.fromkeys(BASE_FIELDS, '')
    fields['length_mm'] = '25,4'
    scene = save_base_measurements(PROFILE, tmp_path / 'scene.json', fields)
    assert scene.base['length_mm'] == 25.4 and scene.base['height_above_reference_mm'] is None
    assert scene.base['pose_in_arm_base']['xyz_mm'] is None
    assert scene.base['pose_in_arm_base']['yaw_deg'] is None
    assert scene.missing_geometry()
    restored = base_form_values(SceneConfig.load(tmp_path / 'scene.json'))
    assert restored['length_mm'] == '25.4' and restored['height_mm'] == ''
    assert PROFILE.read_bytes() == original


def test_complete_base_supports_explicit_zero_and_partial_mount_roundtrip(tmp_path):
    fields = {'length_mm': '30', 'height_mm': '80', 'x_mm': '0', 'y_mm': '-12.5', 'z_mm': '20', 'yaw_deg': '0'}
    path = tmp_path / 'scene.json'
    scene = save_base_measurements(PROFILE, path, fields)
    assert scene.base['id'] == SceneConfig.load(PROFILE).base['id'] and not scene.missing_geometry()
    assert scene.base['pose_in_arm_base'] == {'xyz_mm': [0, -12.5, 20], 'yaw_deg': 0}
    fields['z_mm'] = ''
    partial = save_base_measurements(path, path, fields)
    assert partial.base['pose_in_arm_base']['xyz_mm'] == [0, -12.5, None]
    assert base_form_values(partial)['z_mm'] == '' and partial.missing_geometry()


@pytest.mark.parametrize('key,value', [('length_mm', '0'), ('height_mm', '-1'), ('x_mm', 'nan'), ('yaw_deg', 'abc')])
def test_invalid_measurements_do_not_write_a_local_profile(tmp_path, key, value):
    fields = dict.fromkeys(BASE_FIELDS, '')
    fields[key] = value
    path = tmp_path / 'scene.json'
    with pytest.raises(ValueError):
        save_base_measurements(PROFILE, path, fields)
    assert not path.exists()
