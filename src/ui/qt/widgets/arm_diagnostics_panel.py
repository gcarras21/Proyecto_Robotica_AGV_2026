"""Panel de diagnóstico del brazo robótico (NEMA 17 hombro, sensor AS5600 y servomotores).

Interfaz PyQt6 con temática Terracota Tech. No interrumpe la cinemática ni el control manual.
"""

import os
from pathlib import Path
import subprocess
import time

from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton,
    QLineEdit, QSlider, QFrame
)


class ArmDiagnosticsPanel(QGroupBox):
    start_requested = pyqtSignal()
    finish_requested = pyqtSignal()
    folder_requested = pyqtSignal()
    marker_requested = pyqtSignal(str)
    servo_speed_changed = pyqtSignal(float)

    def __init__(self):
        super().__init__('🦾 DIAGNÓSTICO DEL BRAZO · NEMA 17, AS5600 Y SERVOS')
        self.setObjectName('card_frame')
        self.last_folder = None
        self._setup_ui()

    def _setup_ui(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(8)
        layout.setContentsMargins(10, 10, 10, 10)

        # 1. Tarjeta de Métricas en Vivo del Hombro
        metric_card = QFrame()
        metric_card.setStyleSheet("background-color: #FFFDFB; border: 1px solid #EBDCD0; border-radius: 6px; padding: 6px;")
        grid = QGridLayout(metric_card)
        grid.setSpacing(6)

        self.lbl_target = QLabel("Objetivo (T): —°")
        self.lbl_target.setStyleSheet("font-weight: bold; font-family: monospace; color: #C75F41; font-size: 11px;")
        grid.addWidget(self.lbl_target, 0, 0)

        self.lbl_actual = QLabel("Real AS5600 (H): —°")
        self.lbl_actual.setStyleSheet("font-weight: bold; font-family: monospace; color: #5D7B93; font-size: 11px;")
        grid.addWidget(self.lbl_actual, 0, 1)

        self.lbl_error = QLabel("Error |T - H|: —°")
        self.lbl_error.setStyleSheet("font-weight: bold; font-family: monospace; color: #3D2E28; font-size: 11px;")
        grid.addWidget(self.lbl_error, 0, 2)

        self.lbl_mag = QLabel("Imán: Esperando...")
        self.lbl_mag.setStyleSheet("font-weight: bold; font-size: 11px; padding: 2px 6px; border-radius: 4px; background-color: #F5EBE1; color: #8E7569;")
        grid.addWidget(self.lbl_mag, 1, 0)

        self.lbl_fault = QLabel("Estado Lazo: OK")
        self.lbl_fault.setStyleSheet("font-weight: bold; font-size: 11px; padding: 2px 6px; border-radius: 4px; background-color: #F5EBE1; color: #2EAE4E;")
        grid.addWidget(self.lbl_fault, 1, 1)

        self.lbl_brownout = QLabel("Reinicios MCU: 0")
        self.lbl_brownout.setStyleSheet("font-weight: bold; font-size: 11px; color: #8E7569;")
        grid.addWidget(self.lbl_brownout, 1, 2)

        layout.addWidget(metric_card)

        # 2. Control de Rampa de Velocidad de Servos (Slew Rate anti-picos de corriente)
        slew_card = QFrame()
        slew_card.setStyleSheet("background-color: #FDF5EE; border: 1px solid #EBDCD0; border-radius: 6px; padding: 4px 8px;")
        l_slew = QHBoxLayout(slew_card)
        l_slew.setSpacing(8)

        lbl_slew_title = QLabel("⚡ Rampa Servos (Soft Motion):")
        lbl_slew_title.setStyleSheet("font-size: 11px; font-weight: bold; color: #C75F41;")
        l_slew.addWidget(lbl_slew_title)

        self.slider_speed = QSlider(Qt.Orientation.Horizontal)
        self.slider_speed.setRange(20, 200)
        self.slider_speed.setValue(75)
        self.slider_speed.setFixedHeight(18)
        self.slider_speed.valueChanged.connect(self._on_speed_slider)
        l_slew.addWidget(self.slider_speed)

        self.lbl_speed_val = QLabel("75°/s")
        self.lbl_speed_val.setStyleSheet("font-family: monospace; font-weight: bold; font-size: 11px; color: #3D2E28;")
        self.lbl_speed_val.setFixedWidth(45)
        l_slew.addWidget(self.lbl_speed_val)

        btn_send_speed = QPushButton("Aplicar")
        btn_send_speed.setObjectName("btn_chip")
        btn_send_speed.setFixedWidth(60)
        btn_send_speed.clicked.connect(lambda: self.servo_speed_changed.emit(float(self.slider_speed.value())))
        l_slew.addWidget(btn_send_speed)

        layout.addWidget(slew_card)

        # 3. Botones de Control de Registro
        h_ctrl = QHBoxLayout()
        h_ctrl.setSpacing(6)

        self.btn_start = QPushButton("⏺ Iniciar Registro")
        self.btn_start.setObjectName("btn_primary")
        self.btn_start.clicked.connect(lambda: self.start_requested.emit())
        h_ctrl.addWidget(self.btn_start)

        self.btn_finish = QPushButton("⏹ Finalizar")
        self.btn_finish.setEnabled(False)
        self.btn_finish.clicked.connect(lambda: self.finish_requested.emit())
        h_ctrl.addWidget(self.btn_finish)

        self.btn_folder = QPushButton("📁 Abrir Carpeta")
        self.btn_folder.setEnabled(False)
        self.btn_folder.clicked.connect(self._open_folder)
        h_ctrl.addWidget(self.btn_folder)

        layout.addLayout(h_ctrl)

        # 4. Marcador de Eventos en Caliente
        h_mark = QHBoxLayout()
        h_mark.setSpacing(6)
        self.txt_marker = QLineEdit()
        self.txt_marker.setPlaceholderText("Ej.: aquí titubeó el hombro / moví codo y parpadeó...")
        self.txt_marker.returnPressed.connect(self._mark_event)
        h_mark.addWidget(self.txt_marker)

        self.btn_mark = QPushButton("🚩 Marcar")
        self.btn_mark.setEnabled(False)
        self.btn_mark.clicked.connect(self._mark_event)
        h_mark.addWidget(self.btn_mark)
        layout.addLayout(h_mark)

        # 5. Etiqueta Informativa de Estado
        self.lbl_status = QLabel("Diagnóstico listo. Sesión guardará en 'diagnosticos_brazo/'.")
        self.lbl_status.setStyleSheet("font-size: 10px; color: #8E7569;")
        self.lbl_status.setWordWrap(True)
        layout.addWidget(self.lbl_status)

    def _on_speed_slider(self, val):
        self.lbl_speed_val.setText(f"{val}°/s")

    def _mark_event(self):
        txt = self.txt_marker.text().strip()
        if txt:
            self.marker_requested.emit(txt)
            self.txt_marker.clear()

    def _open_folder(self):
        if self.last_folder and os.path.exists(self.last_folder):
            if os.name == 'nt':
                os.startfile(self.last_folder)
            else:
                subprocess.Popen(['xdg-open', str(self.last_folder)])

    def refresh(self, arm_diag):
        """Actualiza la vista con la telemetría más reciente."""
        if not arm_diag:
            return

        is_recording = arm_diag.recording
        self.btn_start.setEnabled(not is_recording)
        self.btn_finish.setEnabled(is_recording)
        self.btn_mark.setEnabled(is_recording)

        if arm_diag.writer:
            self.last_folder = arm_diag.writer.folder
            self.btn_folder.setEnabled(True)

        latest = arm_diag.latest
        if not latest:
            return

        # Actualizar valores
        target_h = latest.get('target_h', '—')
        calib_deg = latest.get('calib_deg', '—')
        error_deg = latest.get('error_deg', '—')
        mag_status = latest.get('mag_status', 0)
        mag_name = latest.get('mag_name', 'DESCONOCIDO')
        fault = latest.get('fault', 'NONE')
        brownouts = arm_diag.brownout_count

        self.lbl_target.setText(f"Objetivo (T): {target_h}°")
        self.lbl_actual.setText(f"Real AS5600: {calib_deg}°")
        self.lbl_error.setText(f"Error: {error_deg}°")

        # Color de imán
        if mag_status == 1:
            self.lbl_mag.setText(f"Imán: OK")
            self.lbl_mag.setStyleSheet("background-color: #EBF8EE; color: #2EAE4E; font-weight: bold; font-size: 11px; padding: 2px 6px; border-radius: 4px;")
        elif mag_status == 2:
            self.lbl_mag.setText(f"Imán: DÉBIL")
            self.lbl_mag.setStyleSheet("background-color: #FDF7E7; color: #D7B465; font-weight: bold; font-size: 11px; padding: 2px 6px; border-radius: 4px;")
        else:
            self.lbl_mag.setText(f"Imán: SIN IMÁN")
            self.lbl_mag.setStyleSheet("background-color: #FDF0ED; color: #C74B32; font-weight: bold; font-size: 11px; padding: 2px 6px; border-radius: 4px;")

        # Color de fallas
        if fault == 'NONE':
            self.lbl_fault.setText("Estado: OK")
            self.lbl_fault.setStyleSheet("background-color: #EBF8EE; color: #2EAE4E; font-weight: bold; font-size: 11px; padding: 2px 6px; border-radius: 4px;")
        elif fault == 'DIVERGENCE':
            self.lbl_fault.setText("⚠️ DIVERGENCIA")
            self.lbl_fault.setStyleSheet("background-color: #FDF0ED; color: #C74B32; font-weight: bold; font-size: 11px; padding: 2px 6px; border-radius: 4px;")
        elif fault == 'STALLED':
            self.lbl_fault.setText("⚠️ ATASCO")
            self.lbl_fault.setStyleSheet("background-color: #FDF0ED; color: #C74B32; font-weight: bold; font-size: 11px; padding: 2px 6px; border-radius: 4px;")
        else:
            self.lbl_fault.setText(f"⚠️ {fault}")
            self.lbl_fault.setStyleSheet("background-color: #FDF7E7; color: #D7B465; font-weight: bold; font-size: 11px; padding: 2px 6px; border-radius: 4px;")

        # Reinicios / Brownout
        if brownouts > 0:
            self.lbl_brownout.setText(f"⚠️ Reinicios MCU: {brownouts}!")
            self.lbl_brownout.setStyleSheet("font-weight: bold; font-size: 11px; color: #C74B32;")
        else:
            self.lbl_brownout.setText("Reinicios MCU: 0")
            self.lbl_brownout.setStyleSheet("font-weight: bold; font-size: 11px; color: #8E7569;")

        if is_recording:
            self.lbl_status.setText(f"🔴 GRABANDO SESIÓN... ({arm_diag.sample_id} muestras). El diagnóstico no bloquea el movimiento.")
        elif self.last_folder:
            self.lbl_status.setText(f"Registro completado en '{Path(self.last_folder).name}'. Haz clic en 'Abrir Carpeta'.")
