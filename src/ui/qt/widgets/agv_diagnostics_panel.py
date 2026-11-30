"""Vista de diagnóstico; señales de registro, sin acceso a mandos ni motores."""
import time

from PyQt6.QtCore import pyqtSignal, Qt
from PyQt6.QtWidgets import (QGroupBox, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
                             QLineEdit, QTableWidget, QTableWidgetItem, QHeaderView)

from src.diagnostics.agv_diagnostics import WHEELS


class AGVDiagnosticsPanel(QGroupBox):
    start_requested = pyqtSignal()
    finish_requested = pyqtSignal()
    folder_requested = pyqtSignal()
    marker_requested = pyqtSignal(str)

    def __init__(self):
        super().__init__('DIAGNÓSTICO EN PISTA · SOLO LECTURA')
        layout = QVBoxLayout(self)
        layout.setSpacing(6)
        self.status = QLabel('Registro apagado. No cambia la conducción.')
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.intent = QLabel('Orden del mando: reposo')
        self.received = QLabel('Orden recibida: esperando ESP32')
        for label in (self.intent, self.received):
            label.setWordWrap(True)
            layout.addWidget(label)
        self.table = QTableWidget(4, 7)
        self.table.setHorizontalHeaderLabels(['Rueda', 'Objetivo %', 'PWM real', 'RPM |mag|', 'Pulsos', 'Trim', 'PWM previo'])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.table.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.table.setMaximumHeight(170)
        for i, wheel in enumerate(WHEELS):
            self.table.setItem(i, 0, QTableWidgetItem(wheel))
            for column in range(1, 7):
                self.table.setItem(i, column, QTableWidgetItem('—'))
        layout.addWidget(self.table)
        self.observations = QLabel('Corriente y voltaje: no medidos. Encoders de un canal; sentido real no medido.')
        self.observations.setWordWrap(True)
        layout.addWidget(self.observations)
        controls = QHBoxLayout()
        self.start_button = QPushButton('Iniciar registro')
        self.finish_button = QPushButton('Finalizar registro')
        self.folder_button = QPushButton('Abrir carpeta')
        self.finish_button.setEnabled(False)
        self.folder_button.setEnabled(False)
        self.start_button.clicked.connect(lambda: self.start_requested.emit())
        self.finish_button.clicked.connect(lambda: self.finish_requested.emit())
        self.folder_button.clicked.connect(lambda: self.folder_requested.emit())
        for button in (self.start_button, self.finish_button, self.folder_button):
            controls.addWidget(button)
        layout.addLayout(controls)
        mark = QHBoxLayout()
        self.marker = QLineEdit()
        self.marker.setPlaceholderText('Ej.: aquí le costó arrancar / rueda sin girar')
        self.mark_button = QPushButton('Marcar evento')
        self.mark_button.clicked.connect(self._mark)
        self.marker.returnPressed.connect(self._mark)
        mark.addWidget(self.marker); mark.addWidget(self.mark_button)
        layout.addLayout(mark)
        self.path = QLabel('Los datos se guardarán en diagnosticos_agv/')
        self.path.setWordWrap(True)
        self.path.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self.path)

    def _mark(self):
        self.marker_requested.emit(self.marker.text())
        self.marker.clear()

    def refresh(self, diagnostic, error=''):
        writer = diagnostic.writer
        saving = bool(writer and not writer.finished.is_set() and not diagnostic.recording)
        self.start_button.setEnabled(not diagnostic.recording and not saving)
        self.finish_button.setEnabled(diagnostic.recording)
        self.mark_button.setEnabled(diagnostic.recording)
        self.folder_button.setEnabled(writer is not None)
        if writer:
            self.path.setText(str(writer.folder))
        if error or (writer and writer.error):
            text = f'Error del registro: {error or writer.error}. El diagnóstico no bloquea la conducción.'
        elif diagnostic.recording:
            text = 'GRABANDO · solo observa, sin modificar PWM ni detener el carro.'
        elif saving:
            text = 'Guardando informe y gráfica en segundo plano; pueden seguir conduciendo.'
        elif writer:
            text = 'Registro finalizado. CSV, informe y gráfica en la carpeta.'
        else:
            text = 'Registro apagado. No cambia la conducción.'
        if writer and writer.dropped:
            text += f' Eventos no guardados por saturación/error: {writer.dropped}.'
        self.status.setText(text)
        from src.diagnostics.agv_diagnostics import action_label
        current = diagnostic.intent
        self.intent.setText('Orden del mando: ' + action_label(current['vx'], current['vy'], current['w']).replace('_', ' '))
        latest = diagnostic.latest
        stale = diagnostic.latest_at is None or time.monotonic() - diagnostic.latest_at > 1.0
        if not latest or stale:
            self.received.setText('Sin telemetría fresca. El diagnóstico no limita el mando.')
            for row in range(4):
                for column in range(1, 7):
                    self.table.item(row, column).setText('—')
            self.observations.setText('Sin datos frescos no se infiere falta de fuerza. Corriente y voltaje no medidos.')
            return
        if latest['source'] in ('D2', 'D3'):
            text = ('ESP32: ' + latest['received_action'].replace('_', ' ') +
                    f" · ventana {latest['window_ms']} ms · ID {'confirmado' if latest['matched_host_command'] else 'sin correlación'}")
            if latest['source'] == 'D3':
                text += f" · techo {latest['applied_ceiling']}/255"
                if latest['ramping']:
                    text += " · rampa activa"
            self.received.setText(text)
        else:
            self.received.setText('Telemetría básica: actualizar firmware para recibir ID y pulsos crudos.')
        for row, wheel in enumerate(WHEELS):
            for column, field in enumerate(('target_pct', 'pwm', 'rpm_mag', 'pulses', 'trim', 'requested_pwm'), 1):
                value = latest.get(f'{wheel}_{field}')
                self.table.item(row, column).setText('—' if value in (None, '') else f'{value:.1f}' if field in ('target_pct', 'rpm_mag') else str(value))
        notes = latest.get('notes') or 'Datos recibidos; no identifican por sí solos una causa eléctrica.'
        self.observations.setText(notes + '\nCorriente/voltaje no medidos; RPM es magnitud del giro de rueda.')
