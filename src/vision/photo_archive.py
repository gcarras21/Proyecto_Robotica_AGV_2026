"""Fotos originales y publicación aislada de capturas, sin cambiar el código local."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import os
import tempfile
from urllib.parse import urlparse
from uuid import uuid4

import cv2


CAPTURE_PATH = Path('src/vision/capturas_calibracion')


def new_capture_folder(vision_dir):
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d_%H%M%S_UTC')
    return Path(vision_dir) / 'capturas_calibracion' / f'{stamp}_{uuid4().hex[:8]}'


def save_original_photo(frame, folder, metadata=None):
    """PNG sin overlays, recortes ni reescalado, más contexto de la captura."""
    ok, encoded = cv2.imencode('.png', frame)
    if not ok:
        raise ValueError('No se pudo codificar la foto original')
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    now = datetime.now(timezone.utc)
    path = folder / f'telefono_{now.strftime("%Y%m%d_%H%M%S_%f")}_{uuid4().hex[:8]}.png'
    details = dict(metadata or {})
    details.update(schema='agv-vision-photo/1', captured_at_utc=now.isoformat(),
                   image_size_px=[frame.shape[1], frame.shape[0]], original_pixels=True)
    # Preparar el JSON antes de escribir, para no perder el contexto si no es serializable.
    context = json.dumps(details, ensure_ascii=False, indent=2)
    temporary = path.with_suffix('.png.tmp')
    try:
        temporary.write_bytes(encoded.tobytes())
        temporary.replace(path)
        path.with_suffix('.json').write_text(context + '\n', encoding='utf-8')
    finally:
        temporary.unlink(missing_ok=True)
    return path


def _git(repo, args, env, *, input_text=None, timeout=20):
    try:
        result = subprocess.run(['git', '-C', str(repo), *args], env=env, input=input_text,
                                text=True, encoding='utf-8', errors='replace', capture_output=True,
                                timeout=timeout, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    except FileNotFoundError as exc:
        raise ValueError('No se encontró Git instalado en esta computadora.') from exc
    except subprocess.TimeoutExpired as exc:
        raise ValueError('Git tardó demasiado. Las fotos siguen guardadas; puedes reintentar la subida.') from exc
    if result.returncode:
        detail = (result.stderr or result.stdout).strip()
        detail = re.sub(r'(https?://)[^/\s@]+@', r'\1', detail)
        raise ValueError('No se pudieron compartir las fotos. Git: ' + detail[-1500:])
    return result.stdout.strip()


def publish_photos(repo, folder, *, cancel_requested=None):
    """Publicar solo PNG y sus metadatos en una rama nueva de origin.

    Un índice temporal parte del HEAD comprometido. No cambia HEAD, la rama actual,
    el índice real ni los archivos de trabajo, aunque haya código sin guardar en Git.
    """
    repo, folder = Path(repo).resolve(), Path(folder).resolve()
    root = (repo / CAPTURE_PATH).resolve()
    if root not in folder.parents or folder == root:
        raise ValueError('Selecciona una sesión dentro de src/vision/capturas_calibracion/.')
    files = []
    for photo in sorted(folder.glob('*.png')):
        if photo.is_symlink() or not photo.is_file() or folder not in photo.resolve().parents:
            raise ValueError('La carpeta contiene una foto que no es un archivo local normal.')
        files.append(photo)
        context = photo.with_suffix('.json')
        if context.is_file():
            if context.is_symlink():
                raise ValueError('Los metadatos deben estar en la misma carpeta de fotos.')
            files.append(context)
    count = sum(path.suffix == '.png' for path in files)
    if not count:
        raise ValueError('Todavía no hay fotos PNG en esta carpeta.')

    def check_cancelled():
        if cancel_requested and cancel_requested():
            raise ValueError('Subida cancelada. Las fotos siguen guardadas en la computadora.')

    check_cancelled()
    env = dict(os.environ, GIT_TERMINAL_PROMPT='0', GCM_INTERACTIVE='never', GIT_LITERAL_PATHSPECS='1')
    actual_root = Path(_git(repo, ['rev-parse', '--show-toplevel'], env)).resolve()
    if actual_root != repo:
        raise ValueError('La carpeta del proyecto no coincide con la raíz del repositorio.')
    remote = _git(repo, ['remote', 'get-url', 'origin'], env)
    parent = _git(repo, ['rev-parse', 'HEAD'], env)
    branch = 'vision/fotos-calibracion-' + datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-') + uuid4().hex[:8]
    with tempfile.TemporaryDirectory(prefix='agv-vision-git-') as temporary:
        env['GIT_INDEX_FILE'] = str(Path(temporary) / 'index')
        _git(repo, ['read-tree', parent], env)
        paths = '\0'.join(path.relative_to(repo).as_posix() for path in files) + '\0'
        _git(repo, ['add', '--pathspec-from-file=-', '--pathspec-file-nul'], env, input_text=paths)
        check_cancelled()
        tree = _git(repo, ['write-tree'], env)
        commit = _git(repo, ['-c', 'commit.gpgSign=false', 'commit-tree', tree, '-p', parent,
                             '-m', f'docs(vision): compartir {count} fotos originales para calibracion'], env)
        check_cancelled()
        _git(repo, ['push', '--porcelain', 'origin', f'{commit}:refs/heads/{branch}'], env, timeout=60)
    # Quitar posibles credenciales del remoto antes de mostrar/enlazar su URL.
    url = ''
    parsed = urlparse(remote)
    if parsed.hostname == 'github.com':
        slug = parsed.path.strip('/').removesuffix('.git')
        url = f'https://github.com/{slug}/tree/{branch}/{folder.relative_to(repo).as_posix()}'
    elif remote.startswith('git@github.com:'):
        slug = remote.split(':', 1)[1].removesuffix('.git')
        url = f'https://github.com/{slug}/tree/{branch}/{folder.relative_to(repo).as_posix()}'
    return {'branch': branch, 'commit': commit, 'count': count, 'url': url,
            'folder': folder.relative_to(repo).as_posix()}
