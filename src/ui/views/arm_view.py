"""
ArmViewWidget: Vista de control y monitoreo del brazo robótico.
Desacoplada: recibe el ArmController por inyección de dependencias.
No contiene lógica de cinemática ni protocolos seriales.
"""

try:
    from PyQt6.QtWidgets import (
        QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
        QSlider, QPushButton, QFrame, QComboBox
    )
    from PyQt6.QtCore import Qt
    HAS_PYQT = True
except ImportError:
    HAS_PYQT = False

class ArmViewWidget(QWidget if HAS_PYQT else object):
    def __init__(self, controller, parent=None):
        if not HAS_PYQT:
            self.controller = controller
            return

        super().__init__(parent)
        self.controller = controller
        
        # Suscribir la vista a los eventos del controlador
        self.controller.add_observer(self._on_controller_event)
        
        self._init_ui()

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setSpacing(16)
        main_layout.setContentsMargins(20, 20, 20, 20)

        # 1. Panel Superior: Conexión y Estado
        header_card = QFrame()
        header_card.setProperty("class", "card")
        header_layout = QHBoxLayout(header_card)

        title_layout = QVBoxLayout()
        title_label = QLabel("Panel de Control del Brazo Robótico")
        title_label.setProperty("class", "heading")
        subtitle_label = QLabel("Monitoreo en tiempo real y despacho de trayectorias")
        subtitle_label.setProperty("class", "subheading")
        title_layout.addWidget(title_label)
        title_layout.addWidget(subtitle_label)
        header_layout.addLayout(title_layout)

        header_layout.addStretch()

        # Selector de puerto y botón conectar
        self.port_combo = QComboBox()
        self.port_combo.addItems(self.controller.bridge.list_available_ports())
        header_layout.addWidget(self.port_combo)

        self.btn_connect = QPushButton("Conectar Hardware")
        self.btn_connect.setProperty("class", "btn-primary")
        self.btn_connect.clicked.connect(self._handle_connect_toggle)
        header_layout.addWidget(self.btn_connect)

        main_layout.addWidget(header_card)

        # 2. Panel Central: Coordenadas Cartesianas (X, Y, Z)
        coords_card = QFrame()
        coords_card.setProperty("class", "card")
        coords_layout = QHBoxLayout(coords_card)

        self.lbl_x = QLabel("X: 0.00 mm")
        self.lbl_y = QLabel("Y: 150.00 mm")
        self.lbl_z = QLabel("Z: 100.00 mm")
        for lbl in (self.lbl_x, self.lbl_y, self.lbl_z):
            lbl.setStyleSheet("font-size: 15px; font-weight: bold; color: #00d2ff;")
            coords_layout.addWidget(lbl)
        main_layout.addWidget(coords_card)

        # 3. Panel de Articulaciones (Sliders)
        joints_card = QFrame()
        joints_card.setProperty("class", "card")
        joints_layout = QVBoxLayout(joints_card)

        # Slider Base
        self.slider_base, self.lbl_val_base = self._create_joint_slider(
            joints_layout, "Articulación 1: Base", 0, 180, 90
        )
        # Slider Hombro
        self.slider_hombro, self.lbl_val_hombro = self._create_joint_slider(
            joints_layout, "Articulación 2: Hombro", 15, 165, 90
        )
        # Slider Codo
        self.slider_codo, self.lbl_val_codo = self._create_joint_slider(
            joints_layout, "Articulación 3: Codo", 10, 170, 90
        )

        main_layout.addWidget(joints_card)

        # 4. Panel de Acciones y Secuencias (Play, Pause, Stop, Home, E-Stop)
        actions_card = QFrame()
        actions_card.setProperty("class", "card")
        actions_layout = QHBoxLayout(actions_card)

        self.btn_play = QPushButton("▶ Play Secuencia")
        self.btn_play.setProperty("class", "btn-success")
        self.btn_play.clicked.connect(self._handle_play_sequence)
        actions_layout.addWidget(self.btn_play)

        self.btn_pause = QPushButton("⏸ Pause")
        self.btn_pause.clicked.connect(self._handle_pause_sequence)
        actions_layout.addWidget(self.btn_pause)

        self.btn_stop = QPushButton("⏹ Stop")
        self.btn_stop.clicked.connect(self._handle_stop_sequence)
        actions_layout.addWidget(self.btn_stop)

        self.btn_home = QPushButton("🏠 Home")
        self.btn_home.clicked.connect(self.controller.home)
        actions_layout.addWidget(self.btn_home)

        actions_layout.addStretch()

        self.btn_estop = QPushButton("🚨 PARADA DE EMERGENCIA")
        self.btn_estop.setProperty("class", "btn-danger")
        self.btn_estop.clicked.connect(self.controller.emergency_stop)
        actions_layout.addWidget(self.btn_estop)

        main_layout.addWidget(actions_card)
        main_layout.addStretch()

    def _create_joint_slider(self, layout, title, min_val, max_val, default_val):
        row = QHBoxLayout()
        name_lbl = QLabel(title)
        name_lbl.setFixedWidth(160)
        
        slider = QSlider(Qt.Orientation.Horizontal)
        slider.setRange(min_val, max_val)
        slider.setValue(default_val)
        
        val_lbl = QLabel(f"{default_val}°")
        val_lbl.setFixedWidth(50)

        slider.valueChanged.connect(lambda v: self._on_slider_moved(slider, val_lbl))

        row.addWidget(name_lbl)
        row.addWidget(slider)
        row.addWidget(val_lbl)
        layout.addLayout(row)
        return slider, val_lbl

    def _on_slider_moved(self, slider, label):
        val = slider.value()
        label.setText(f"{val}°")
        self.controller.set_joint_angles(
            self.slider_base.value(),
            self.slider_hombro.value(),
            self.slider_codo.value()
        )
        self._update_cartesian_display()

    def _update_cartesian_display(self):
        x, y, z = self.controller.state.cartesian_pos
        self.lbl_x.setText(f"X: {x:.2f} mm")
        self.lbl_y.setText(f"Y: {y:.2f} mm")
        self.lbl_z.setText(f"Z: {z:.2f} mm")

    def _handle_connect_toggle(self):
        if not self.controller.state.is_connected:
            port = self.port_combo.currentText()
            success, msg = self.controller.connect_hardware(port)
            if success:
                self.btn_connect.setText("Desconectar")
                self.btn_connect.setStyleSheet("background-color: #d29922;")
        else:
            self.controller.disconnect_hardware()
            self.btn_connect.setText("Conectar Hardware")
            self.btn_connect.setProperty("class", "btn-primary")

    def _handle_play_sequence(self):
        # Secuencia demo de calibración (Waypoints)
        demo_waypoints = [
            (90, 60, 45),
            (120, 80, 70),
            (60, 80, 70),
            (90, 90, 90)
        ]
        self.controller.play_sequence(demo_waypoints, step_delay=1.0)

    def _handle_pause_sequence(self):
        if not self.controller._is_paused:
            self.controller.pause_sequence()
            self.btn_pause.setText("▶ Reanudar")
        else:
            self.controller.resume_sequence()
            self.btn_pause.setText("⏸ Pause")

    def _handle_stop_sequence(self):
        self.controller.stop_sequence()
        self.btn_pause.setText("⏸ Pause")

    def _on_controller_event(self, event_name, data):
        # Actualizaciones reactivas que llegan del controlador
        if event_name == "angles_updated" and HAS_PYQT:
            b, h, c = data
            self.slider_base.blockSignals(True)
            self.slider_hombro.blockSignals(True)
            self.slider_codo.blockSignals(True)

            self.slider_base.setValue(int(b))
            self.slider_hombro.setValue(int(h))
            self.slider_codo.setValue(int(c))
            self.lbl_val_base.setText(f"{int(b)}°")
            self.lbl_val_hombro.setText(f"{int(h)}°")
            self.lbl_val_codo.setText(f"{int(c)}°")

            self.slider_base.blockSignals(False)
            self.slider_hombro.blockSignals(False)
            self.slider_codo.blockSignals(False)
            self._update_cartesian_display()
        elif event_name == "emergency_stop_triggered":
            if data:
                self.btn_estop.setText("⚠️ SISTEMA BLOQUEADO (E-STOP)")
            else:
                self.btn_estop.setText("🚨 PARADA DE EMERGENCIA")
