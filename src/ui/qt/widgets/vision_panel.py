"""Panel de operación de visión; configuración y capturas en un bloque desplegable."""
from pathlib import Path

from PyQt6.QtWidgets import (QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QLabel,
                             QLineEdit, QPushButton, QSpinBox, QDoubleSpinBox, QComboBox, QGroupBox)

from src.vision.aruco_pipeline import SceneConfig
from src.vision.calibration import CameraCalibration
from src.vision.photo_archive import new_capture_folder
from src.vision.ui_settings import load_preferences, save_preferences, base_form_values, BASE_FIELDS


CONTROL_NAMES = ('vision_source', 'vision_width', 'vision_height', 'vision_scene_path',
    'vision_calibration_path', 'btn_load_scene', 'btn_load_camera_calibration', 'btn_toggle_cam',
    'btn_vision_photo', 'vision_photo_folder', 'btn_vision_photo_folder', 'btn_vision_upload',
    'lbl_vision_photo_status', 'vision_calibration_pattern', 'vision_columns', 'vision_rows',
    'vision_square_mm', 'btn_vision_calib', 'vision_pitch', 'vision_clearance', 'vision_lift',
    'btn_vision_pick', 'btn_vision_cancel', 'lbl_detect_status', 'btn_save_vision_settings', 'btn_save_vision_base')


class VisionPanel(QWidget):
    def __init__(self, vision_dir, settings_path, parent=None):
        super().__init__(parent)
        self.vision_dir, self.settings_path = Path(vision_dir), Path(settings_path)
        self.preferences = load_preferences(settings_path)
        self.scene = None
        self._camera_requested = False
        self.setObjectName('card_frame')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(8)
        title = QLabel('VISIÓN · RESCATE')
        title.setStyleSheet('font-size: 12px; font-weight: bold; color: #C75F41;')
        layout.addWidget(title)
        form = QFormLayout()
        self.vision_source = QLineEdit(self.preferences['camera_source'])
        self.vision_source.setPlaceholderText('0, 1… o URL de video')
        form.addRow('Cámara / video:', self.vision_source)
        layout.addLayout(form)
        self.lbl_resolution = QLabel('Video configurado: 1280 × 720')
        layout.addWidget(self.lbl_resolution)

        self.btn_toggle_cam = QPushButton('▶ Iniciar Cámara'); self.btn_toggle_cam.setObjectName('btn_success')
        self.btn_vision_pick = QPushButton('Capturar y recoger · A del carrito'); self.btn_vision_pick.setObjectName('btn_primary')
        self.btn_vision_cancel = QPushButton('Cancelar secuencia / cerrar cámara')
        for button in (self.btn_toggle_cam, self.btn_vision_pick, self.btn_vision_cancel):
            layout.addWidget(button)
        status_group = QGroupBox('Estado de visión')
        status_layout = QVBoxLayout(status_group)
        self.status_labels = {}
        for key in ('camera', 'calibration', 'reference', 'target', 'base'):
            label = QLabel(); label.setWordWrap(True)
            self.status_labels[key] = label
            status_layout.addWidget(label)
        layout.addWidget(status_group)
        self.profile_summary = QLabel(); self.profile_summary.setWordWrap(True)
        self.profile_summary.setStyleSheet('background: #F5EBE1; padding: 8px; border-radius: 5px;')
        layout.addWidget(self.profile_summary)
        self.lbl_detect_status = QLabel('Cámara apagada. Abre la vista previa para detectar los marcadores.')
        self.lbl_detect_status.setWordWrap(True)
        layout.addWidget(self.lbl_detect_status)

        self.btn_advanced = QPushButton('▸ Configuración avanzada')
        self.btn_advanced.setCheckable(True)
        layout.addWidget(self.btn_advanced)
        self.advanced_body = QWidget()
        advanced = QVBoxLayout(self.advanced_body)
        advanced.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.advanced_body)
        self.btn_advanced.toggled.connect(self._toggle_advanced)
        self.advanced_body.hide()

        video_form = QFormLayout()
        self.vision_width = QSpinBox(); self.vision_width.setRange(160, 8192); self.vision_width.setValue(self.preferences['width'])
        self.vision_height = QSpinBox(); self.vision_height.setRange(120, 8192); self.vision_height.setValue(self.preferences['height'])
        video_form.addRow('Ancho solicitado:', self.vision_width)
        video_form.addRow('Alto solicitado:', self.vision_height)
        local = self.vision_dir / 'local' / 'scene.json'
        known = self.vision_dir / 'profiles' / 'tablero_490x470_6x6.json'
        default_scene = local if local.is_file() else (known if known.is_file() else self.vision_dir / 'scene_template.json')
        preferred = Path(self.preferences['scene_path'])
        self.vision_scene_path = QLineEdit(str(preferred if preferred.is_file() else default_scene))
        self.vision_calibration_path = QLineEdit(self.preferences['calibration_path'] or str(self.vision_dir / 'local' / 'camera.json'))
        video_form.addRow('Escena (medidas):', self.vision_scene_path)
        video_form.addRow('Calibración lente:', self.vision_calibration_path)
        advanced.addLayout(video_form)
        self.btn_load_scene = QPushButton('Cargar medidas del marco / base / pieza')
        self.btn_load_camera_calibration = QPushButton('Cargar calibración de cámara')
        advanced.addWidget(self.btn_load_scene)
        advanced.addWidget(self.btn_load_camera_calibration)
        note = QLabel('Conservar resolución, enfoque, lente y zoom para esta calibración.')
        note.setWordWrap(True); advanced.addWidget(note)

        motion_group = QGroupBox('Recogida · prueba física pendiente')
        motion = QFormLayout(motion_group)
        for name, title, lower, upper, key, suffix in (
            ('vision_pitch', 'Pitch de agarre:', -180, 90, 'pitch_deg', '°'),
            ('vision_clearance', 'Aproximación +Z:', 1, 200, 'clearance_mm', ' mm'),
            ('vision_lift', 'Retirada +Z:', 1, 200, 'lift_mm', ' mm')):
            spin = QDoubleSpinBox(); spin.setRange(lower, upper); spin.setValue(self.preferences[key]); spin.setSuffix(suffix)
            setattr(self, name, spin); motion.addRow(title, spin)
        advanced.addWidget(motion_group)

        base_group = QGroupBox('Montaje de base · ID 6')
        self.base_group = base_group
        base_layout = QVBoxLayout(base_group)
        base_note = QLabel('Marcador en el soporte fijo del brazo. X/Y/Z: centro del marcador respecto al origen físico del brazo; giro respecto a +X con B=0°. Vacío = pendiente.')
        base_note.setWordWrap(True); base_layout.addWidget(base_note)
        base_form = QFormLayout(); self.base_fields = {}
        for name, title in zip(BASE_FIELDS, ('Lado negro (mm):', 'Altura sobre tablero (mm):',
                                             'Desplazamiento X (mm):', 'Desplazamiento Y (mm):',
                                             'Desplazamiento Z (mm):', 'Giro de montaje (°):')):
            field = QLineEdit(); field.setPlaceholderText('Pendiente de medir')
            self.base_fields[name] = field; base_form.addRow(title, field)
        base_layout.addLayout(base_form)
        self.btn_save_vision_base = QPushButton('Guardar medidas de base en perfil local')
        base_layout.addWidget(self.btn_save_vision_base)
        advanced.addWidget(base_group)

        photo_group = QGroupBox('Fotos originales y calibración')
        photos = QVBoxLayout(photo_group)
        self.btn_vision_photo = QPushButton('Guardar foto original para calibrar')
        photos.addWidget(self.btn_vision_photo)
        photo_row = QHBoxLayout()
        self.vision_photo_folder = QLineEdit(str(new_capture_folder(self.vision_dir))); self.vision_photo_folder.setReadOnly(True)
        self.btn_vision_photo_folder = QPushButton('…'); self.btn_vision_photo_folder.setMaximumWidth(36)
        self.btn_vision_photo_folder.setToolTip('Recuperar otra sesión de fotos')
        photo_row.addWidget(self.vision_photo_folder); photo_row.addWidget(self.btn_vision_photo_folder)
        photos.addLayout(photo_row)
        self.btn_vision_upload = QPushButton('Subir fotos a GitHub'); photos.addWidget(self.btn_vision_upload)
        self.lbl_vision_photo_status = QLabel('Al terminar, cierra la cámara y sube las fotos.'); self.lbl_vision_photo_status.setWordWrap(True)
        self.lbl_vision_photo_status.setOpenExternalLinks(True); photos.addWidget(self.lbl_vision_photo_status)
        pattern_form = QFormLayout()
        self.vision_calibration_pattern = QComboBox()
        self.vision_calibration_pattern.addItem('Marco ArUco existente', 'aruco')
        self.vision_calibration_pattern.addItem('Ajedrez (opcional)', 'chessboard')
        self.vision_calibration_pattern.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.vision_calibration_pattern.setMinimumContentsLength(12)
        self.vision_calibration_pattern.setCurrentIndex(1 if self.preferences['pattern'] == 'chessboard' else 0)
        pattern_form.addRow('Calibrar con:', self.vision_calibration_pattern); photos.addLayout(pattern_form)
        self.chessboard_group = QWidget(); chessboard = QFormLayout(self.chessboard_group); chessboard.setContentsMargins(0, 0, 0, 0)
        self.vision_columns = QSpinBox(); self.vision_columns.setRange(3, 30); self.vision_columns.setValue(9)
        self.vision_rows = QSpinBox(); self.vision_rows.setRange(3, 30); self.vision_rows.setValue(6)
        self.vision_square_mm = QDoubleSpinBox(); self.vision_square_mm.setRange(1, 200); self.vision_square_mm.setValue(20); self.vision_square_mm.setSuffix(' mm')
        chessboard.addRow('Esquinas por fila:', self.vision_columns)
        chessboard.addRow('Esquinas por columna:', self.vision_rows)
        chessboard.addRow('Lado del cuadro:', self.vision_square_mm)
        photos.addWidget(self.chessboard_group)
        self.vision_calibration_pattern.currentIndexChanged.connect(self._pattern_changed)
        self._pattern_changed()
        self.btn_vision_calib = QPushButton('Calibrar cámara con fotos'); photos.addWidget(self.btn_vision_calib)
        advanced.addWidget(photo_group)
        self.btn_save_vision_settings = QPushButton('Guardar configuración de esta computadora')
        advanced.addWidget(self.btn_save_vision_settings)
        layout.addStretch()
        self.refresh_profile()
        self.show_camera_state(False)

    def _toggle_advanced(self, checked):
        self.advanced_body.setVisible(checked)
        self.btn_advanced.setText(('▾' if checked else '▸') + ' Configuración avanzada')

    def _pattern_changed(self, *_):
        self.chessboard_group.setVisible(self.vision_calibration_pattern.currentData() == 'chessboard')

    def _status(self, key, text, tone='pending'):
        label = self.status_labels[key]; label.setText(text)
        color = {'ok': '#18764B', 'pending': '#98651C', 'error': '#B53E2B', 'idle': '#8E7569'}[tone]
        label.setStyleSheet(f'color: {color}; font-size: 11px;')

    def refresh_profile(self):
        self.scene = None
        try:
            self.scene = SceneConfig.load(self.vision_scene_path.text())
            scene = self.scene
            centers = [m['center_xy_mm'] for m in scene.references if m['center_xy_mm'] is not None]
            dimensions = ''
            if len(centers) == 5:
                width = max(p[0] for p in centers) - min(p[0] for p in centers)
                height = max(p[1] for p in centers) - min(p[1] for p in centers)
                dimensions = f'Marco: {width:g} × {height:g} mm · origen ID {scene.validation_id}\n'
            target = scene.target; height = target.get('height_above_reference_mm')
            offset = target.get('grasp_offset_marker_mm')
            grasp = height + offset[2] if height is not None and offset is not None and offset[2] is not None else None
            sides = sorted({m.get('length_mm') for m in scene.references if m.get('length_mm') is not None})
            marker_sizes = ', '.join(f'{value:g}' for value in sides) or 'pendiente'
            marker_ids = ','.join(str(m['id']) for m in scene.references)
            self.profile_summary.setText('PERFIL DE LA PRUEBA\n' + dimensions +
                f'ArUco del marco: {marker_sizes} mm · giros del perfil\n' + scene.dictionary_name +
                f' · IDs {marker_ids}\nRescate ID {target["id"]} · lado {target.get("length_mm") or "pendiente"} mm\n' +
                f'Altura pieza: {height if height is not None else "pendiente"} mm · agarre: {grasp if grasp is not None else "pendiente"} mm')
            self.profile_summary.setToolTip('\n'.join(f'ID {m["id"]}: giro {m.get("yaw_deg", 0):g}°' for m in scene.references))
            self.base_group.setTitle(f'Montaje de base · ID {scene.base["id"]}')
            for key, value in base_form_values(scene).items():
                self.base_fields[key].setText(value)
            self.reset_detections()
        except Exception as exc:
            self.profile_summary.setText('Perfil pendiente o inválido: ' + str(exc))
            for field in self.base_fields.values():
                field.clear()
            self._status('reference', 'Marco: cargar un perfil válido', 'error')
            self._status('target', 'Rescate: perfil pendiente')
            self._status('base', 'Base: perfil pendiente')
        self.refresh_calibration()

    def refresh_calibration(self):
        path = Path(self.vision_calibration_path.text())
        if path.is_file():
            try:
                calibration = CameraCalibration.load(path)
                rms = f' · RMS {calibration.rms_px:.2f} px' if calibration.rms_px is not None else ''
                self._status('calibration', 'Lente: archivo cargado' + rms + ' · comprobar físicamente')
                return
            except Exception as exc:
                self._status('calibration', 'Lente: archivo inválido', 'error')
                self.status_labels['calibration'].setToolTip(str(exc))
                return
        diagnostic = self.scene.data.get('setup_notes', {}).get('calibration_diagnostic', {}) if self.scene else {}
        rms = diagnostic.get('rms_px')
        self._status('calibration', f'Lente: provisional · RMS {rms:.2f} px' if isinstance(rms, (int, float)) else 'Lente: pendiente de calibrar')

    def _base_missing(self):
        return bool(self.scene and any(reason.startswith('base:') for reason in self.scene.missing_geometry()))

    def reset_detections(self):
        if self.scene:
            self._status('reference', 'Marco: esperando los cinco IDs', 'idle')
            self._status('target', f'Rescate ID {self.scene.target["id"]}: esperando imagen', 'idle')
            self._status('base', f'Base ID {self.scene.base["id"]}: ' + ('medidas pendientes' if self._base_missing() else 'medidas guardadas · esperando imagen'))

    def show_camera_state(self, active):
        if active and not self._camera_requested:
            self._status('camera', 'Cámara: iniciando captura')
        elif not active:
            self._status('camera', 'Cámara: apagada', 'idle')
        self._camera_requested = active
        if not active:
            self.reset_detections()
            self.lbl_resolution.setText(f'Video configurado: {self.vision_width.value()} × {self.vision_height.value()}')

    def show_resolution(self, width, height):
        self.lbl_resolution.setText(f'Video recibido: {width} × {height}')
        self._status('camera', 'Cámara: recibiendo video', 'ok')

    def show_detection(self, data):
        if not self.scene:
            return
        ids = set(data.get('ids', ()))
        refs = {m['id'] for m in self.scene.references}
        count = len(ids & refs)
        validated = data.get('reference_rms_px') is not None and data.get('validation_rms_px') is not None and (
            data['reference_rms_px'] <= self.scene.quality['max_reference_rms_px'] and
            data['validation_rms_px'] <= self.scene.quality['max_validation_rms_px'])
        self._status('reference', f'Marco: {count}/5 detectados · ' + ('geometría comprobada' if validated else 'validación pendiente'), 'ok' if validated else 'pending')
        target, base = self.scene.target['id'], self.scene.base['id']
        self._status('target', f'Rescate ID {target}: ' + ('detectado' if target in ids else 'sin detectar'), 'ok' if target in ids else 'pending')
        text = f'Base ID {base}: ' + ('detectada' if base in ids else 'sin detectar')
        if self._base_missing():
            text += ' · medidas pendientes'
        self._status('base', text, 'ok' if base in ids and not self._base_missing() else 'pending')

    def save_local_preferences(self):
        save_preferences(self.settings_path, {'camera_source': self.vision_source.text(),
            'width': self.vision_width.value(), 'height': self.vision_height.value(),
            'scene_path': self.vision_scene_path.text(), 'calibration_path': self.vision_calibration_path.text(),
            'pattern': self.vision_calibration_pattern.currentData(), 'pitch_deg': self.vision_pitch.value(),
            'clearance_mm': self.vision_clearance.value(), 'lift_mm': self.vision_lift.value()})
