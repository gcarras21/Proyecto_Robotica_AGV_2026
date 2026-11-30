"""Herramientas independientes. Ejecutar desde la raíz: python -m src.vision --help."""
import argparse
import glob
import json
from pathlib import Path
import time

import cv2

from .aruco_pipeline import ArucoVision, SceneConfig
from .calibration import CameraCalibration, CalibrationError, calibrate_photos
from .aruco_calibration import calibrate_aruco_photos
from .camera import Camera, parse_camera_source
from .patterns import generate_patterns
from .session import VisionSession


VISION_DIR = Path(__file__).resolve().parent
LOCAL_DIR = VISION_DIR / 'local'


def save_json(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


def save_image(path, image):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ok, encoded = cv2.imencode(path.suffix or '.png', image)
    if not ok:
        raise ValueError(f'No se pudo codificar {path}')
    encoded.tofile(str(path))


def photo_paths(entries):
    extensions = {'.png', '.jpg', '.jpeg', '.bmp', '.tif', '.tiff'}
    paths = set()
    for entry in entries:
        path = Path(entry)
        if path.is_dir():
            paths.update(p.resolve() for p in path.iterdir() if p.suffix.lower() in extensions and p.is_file())
        elif path.is_file():
            paths.add(path.resolve())
        else:
            paths.update(Path(p).resolve() for p in glob.glob(entry) if Path(p).is_file())
    if not paths:
        raise CalibrationError('No se encontraron fotos; indicar carpeta, archivos o un patrón entre comillas')
    return sorted(paths)


def build_parser():
    parser = argparse.ArgumentParser(description='Visión ArUco independiente; no mueve el AGV ni el brazo.')
    sub = parser.add_subparsers(dest='command', required=True)
    patterns = sub.add_parser('patterns', help='Crear tablero y ArUco SVG imprimibles')
    patterns.add_argument('--output', type=Path, default=LOCAL_DIR / 'patrones')
    patterns.add_argument('--dictionary', default='DICT_4X4_50', help='Por ejemplo DICT_6X6_250 para el tablero de la práctica')
    patterns.add_argument('--marker-mm', type=float, default=40, help='Lado negro exterior del ArUco (10–50 mm)')
    patterns.add_argument('--ids', nargs='+', type=int, help='IDs a imprimir; por defecto 0–6')
    init = sub.add_parser('init-scene', help='Copiar plantilla de medidas (sin inventar valores)')
    init.add_argument('--output', type=Path, default=LOCAL_DIR / 'scene.json')
    calibration = sub.add_parser('calibrate', help='Calibrar intrínsecos con fotos originales')
    calibration.add_argument('--images', nargs='+', required=True)
    calibration.add_argument('--pattern', choices=('chessboard', 'aruco'), default='chessboard')
    calibration.add_argument('--scene', type=Path, help='Perfil del marco conocido para --pattern aruco')
    calibration.add_argument('--columns', type=int, default=9, help='Esquinas interiores por fila')
    calibration.add_argument('--rows', type=int, default=6, help='Esquinas interiores por columna')
    calibration.add_argument('--square-mm', type=float, default=20)
    calibration.add_argument('--min-views', type=int, help='Mínimo: 12 con ArUco; 8 por defecto con ajedrez')
    calibration.add_argument('--max-rms-px', type=float, default=2)
    calibration.add_argument('--output', type=Path, default=LOCAL_DIR / 'camera.json')
    for name, description in [('analyze', 'Analizar una foto sin abrir cámara'),
                               ('scan', 'Abrir cámara, medir una vez y cerrarla'),
                               ('preview', 'Vista de diagnóstico hasta pulsar Q o Esc')]:
        command = sub.add_parser(name, help=description)
        command.add_argument('--scene', type=Path, default=VISION_DIR / 'scene_template.json')
        command.add_argument('--calibration', type=Path, help='Intrínsecos de la cámara y resolución utilizadas')
        if name == 'analyze':
            command.add_argument('--image', type=Path, required=True)
            command.add_argument('--output', type=Path, default=LOCAL_DIR / 'observacion.json')
            command.add_argument('--annotated', type=Path, default=LOCAL_DIR / 'observacion.png')
        else:
            command.add_argument('--camera', type=parse_camera_source, default=0)
            command.add_argument('--width', type=int)
            command.add_argument('--height', type=int)
        if name == 'scan':
            command.add_argument('--timeout', type=float, default=5)
            command.add_argument('--output', type=Path, default=LOCAL_DIR / 'scan.json')
    return parser


def run(args):
    if args.command == 'patterns':
        files = generate_patterns(args.output, args.dictionary, args.marker_mm, args.ids)
        print(f'{len(files)} SVG creados en {args.output}. Imprimir al 100% y medir.')
        return 0
    if args.command == 'init-scene':
        if args.output.exists():
            raise ValueError(f'La escena ya existe: {args.output}; se conservó sin sobrescribir')
        save_json(args.output, json.loads((VISION_DIR / 'scene_template.json').read_text(encoding='utf-8')))
        print(f'Completar medidas reales en {args.output}')
        return 0
    if args.command == 'calibrate':
        if args.pattern == 'aruco':
            if args.scene is None:
                raise CalibrationError('Indicar --scene con las medidas del marco de cinco ArUco')
            calibration = calibrate_aruco_photos(photo_paths(args.images), SceneConfig.load(args.scene),
                                                args.min_views if args.min_views is not None else 12, args.max_rms_px)
        else:
            calibration = calibrate_photos(photo_paths(args.images), args.columns, args.rows, args.square_mm,
                                           args.min_views if args.min_views is not None else 8, args.max_rms_px)
        calibration.save(args.output)
        print(f'Calibración guardada: {args.output}; RMS {calibration.rms_px:.3f} px; '
              f'{calibration.details["views"]} fotos aceptadas. Falta verificar medidas en la pista.')
        return 0
    calibration = CameraCalibration.load(args.calibration) if args.calibration else None
    pipeline = ArucoVision(SceneConfig.load(args.scene), calibration)
    if args.command == 'analyze':
        import numpy as np
        frame = cv2.imdecode(np.fromfile(str(args.image), dtype=np.uint8), cv2.IMREAD_COLOR)
        if frame is None:
            raise ValueError('Foto no legible')
        observation, annotated = pipeline.analyze(frame)
        save_json(args.output, observation.as_dict())
        save_image(args.annotated, annotated)
        print(json.dumps(observation.as_dict(), ensure_ascii=False, indent=2))
        return 0
    width, height = calibration.image_size if calibration else (1280, 720)
    camera = Camera(args.camera, args.width or width, args.height or height)
    session = VisionSession(pipeline, camera)
    if args.command == 'scan':
        result = session.scan_once(args.timeout)
        save_json(args.output, result.as_dict())
        print(json.dumps(result.as_dict(), ensure_ascii=False, indent=2))
        return 0 if result.stable else 2
    try:
        if not session.activate():
            raise ValueError('No se pudo abrir la cámara')
        last_status = None
        while True:
            result = session.sample()
            if result.status != last_status and result.status != 'waiting_for_new_frame':
                print(result.status)
                last_status = result.status
            if session.last_annotation is not None:
                cv2.imshow('Vision AGV - Q para cerrar - NO mueve motores', session.last_annotation)
            if cv2.waitKey(10) & 0xFF in (ord('q'), 27):
                break
            time.sleep(.01)
    finally:
        session.deactivate()
        cv2.destroyAllWindows()
    return 0


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return run(args)
    except (ValueError, OSError, KeyError, TypeError, cv2.error) as exc:
        print(f'Error de visión: {exc}')
        return 2
    except KeyboardInterrupt:
        return 130


if __name__ == '__main__':
    raise SystemExit(main())
