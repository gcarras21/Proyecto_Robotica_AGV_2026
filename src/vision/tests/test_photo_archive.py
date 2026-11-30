"""Conservación de originales y publicación con Git local, sin red ni credenciales."""
import json
from pathlib import Path
import subprocess

import cv2
import numpy as np
import pytest

from src.vision.photo_archive import CAPTURE_PATH, new_capture_folder, publish_photos, save_original_photo


def git(repo, *args):
    return subprocess.run(['git', '-C', str(repo), *args], check=True, capture_output=True,
                          text=True, encoding='utf-8').stdout.strip()


def make_repository(tmp_path):
    repo, remote = tmp_path / 'proyecto', tmp_path / 'remoto.git'
    repo.mkdir()
    git(repo, 'init', '-b', 'main')
    git(repo, 'config', 'user.name', 'Prueba local')
    git(repo, 'config', 'user.email', 'prueba@example.invalid')
    git(repo, 'config', 'commit.gpgSign', 'false')
    (repo / 'codigo.py').write_text('original\n', encoding='utf-8')
    (repo / CAPTURE_PATH).mkdir(parents=True)
    (repo / CAPTURE_PATH / 'README.md').write_text('Capturas\n', encoding='utf-8')
    git(repo, 'add', '.')
    git(repo, 'commit', '-m', 'Estado inicial')
    git(repo, 'init', '--bare', str(remote))
    git(repo, 'remote', 'add', 'origin', str(remote))
    git(repo, 'push', 'origin', 'main')
    return repo, remote


def test_photo_keeps_original_pixels_and_context_with_unique_names(tmp_path):
    frame = np.random.default_rng(7).integers(0, 256, (90, 140, 3), dtype=np.uint8)
    folder = new_capture_folder(tmp_path / 'visión')
    assert not folder.exists()
    first = save_original_photo(frame, folder, {'camera_source': 1, 'scene': {'dictionary': 'DICT_6X6_250'}})
    second = save_original_photo(frame, folder)
    assert first != second
    np.testing.assert_array_equal(cv2.imdecode(np.fromfile(first, np.uint8), cv2.IMREAD_COLOR), frame)
    data = json.loads(first.with_suffix('.json').read_text(encoding='utf-8'))
    assert data['camera_source'] == 1 and data['image_size_px'] == [140, 90]
    assert data['original_pixels'] and data['captured_at_utc'].endswith('+00:00')
    assert not list(folder.glob('*.tmp'))


def test_publish_only_photos_preserves_branch_index_and_uncommitted_code(tmp_path):
    repo, remote = make_repository(tmp_path)
    folder = new_capture_folder(repo / 'src/vision')
    save_original_photo(np.zeros((30, 40, 3), np.uint8), folder, {'camera_source': 1})
    save_original_photo(np.ones((30, 40, 3), np.uint8), folder)
    (folder / 'notas_privadas.txt').write_text('No compartir\n', encoding='utf-8')
    (repo / 'codigo.py').write_text('cambio preparado\n', encoding='utf-8')
    git(repo, 'add', 'codigo.py')
    (repo / 'codigo.py').write_text('otro cambio sin preparar\n', encoding='utf-8')
    (repo / 'otro_archivo.txt').write_text('en desarrollo\n', encoding='utf-8')
    git(repo, 'add', 'otro_archivo.txt')
    head, branch = git(repo, 'rev-parse', 'HEAD'), git(repo, 'branch', '--show-current')
    index, status = git(repo, 'diff', '--cached'), git(repo, 'status', '--porcelain')

    result = publish_photos(repo, folder)

    assert result['count'] == 2 and result['branch'].startswith('vision/fotos-calibracion-')
    assert git(remote, 'rev-parse', result['branch']) == result['commit']
    assert git(remote, 'rev-parse', 'main') == head
    assert git(repo, 'rev-parse', 'HEAD') == head and git(repo, 'branch', '--show-current') == branch
    assert git(repo, 'diff', '--cached') == index and git(repo, 'status', '--porcelain') == status
    assert git(repo, 'show', result['commit'] + ':codigo.py') == 'original'
    changed = git(repo, 'diff', '--name-only', head, result['commit']).splitlines()
    assert len(changed) == 4 and all(name.startswith(CAPTURE_PATH.as_posix() + '/') for name in changed)
    assert all(Path(name).suffix in ('.png', '.json') for name in changed)
    assert (repo / 'codigo.py').read_text(encoding='utf-8') == 'otro cambio sin preparar\n'


@pytest.mark.parametrize('cancelled', [False, True])
def test_failed_or_cancelled_upload_keeps_photos_and_git_state(tmp_path, cancelled):
    repo, remote = make_repository(tmp_path)
    folder = new_capture_folder(repo / 'src/vision')
    photo = save_original_photo(np.zeros((30, 40, 3), np.uint8), folder)
    if not cancelled:
        git(repo, 'remote', 'set-url', 'origin', str(tmp_path / 'no_existe.git'))
    head, status = git(repo, 'rev-parse', 'HEAD'), git(repo, 'status', '--porcelain')
    with pytest.raises(ValueError, match='cancelada|compartir'):
        publish_photos(repo, folder, cancel_requested=lambda: cancelled)
    assert photo.is_file() and git(repo, 'rev-parse', 'HEAD') == head
    assert git(repo, 'status', '--porcelain') == status
    assert git(remote, 'for-each-ref', '--format=%(refname:short)', 'refs/heads') == 'main'


def test_rejects_unrelated_folder_and_empty_session(tmp_path):
    with pytest.raises(ValueError, match='dentro de'):
        publish_photos(tmp_path, tmp_path / 'otra_carpeta')
    with pytest.raises(ValueError, match='no hay fotos'):
        publish_photos(tmp_path, tmp_path / CAPTURE_PATH / 'sesion_vacia')
