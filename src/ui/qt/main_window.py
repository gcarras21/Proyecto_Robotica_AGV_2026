"""
Ventana Principal Industrial (MainWindow) - PyQt6.
Sistema de Control: Chasis Móvil AGV + Brazo Robótico de 5 GDL y gripper.
Renderizado por GPU a 60+ FPS, arquitectura multihilo y tema visual Tokyo Night.
"""

import sys
import os
import math
import time
from pathlib import Path
from html import escape

from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QVBoxLayout, QHBoxLayout, QGridLayout,
    QTabWidget, QGroupBox, QPushButton, QLabel, QSlider, QProgressBar,
    QDoubleSpinBox, QComboBox, QSplitter, QTableWidget, QTableWidgetItem,
    QHeaderView, QMessageBox, QFrame, QScrollArea, QCheckBox,
    QLineEdit, QSpinBox, QFormLayout, QFileDialog
)
from PyQt6.QtCore import Qt, QTimer, pyqtSlot, QUrl
from PyQt6.QtGui import QColor, QFont, QPixmap, QImage, QPainter, QPen, QDesktopServices

# Importar estilos y componentes Qt
from src.ui.qt.styles.tokyo_night import TOKYO_NIGHT_QSS, PALETTE
from src.ui.qt.widgets.gl_viewport import GLRobotViewport
from src.ui.qt.widgets.arena_2d_widget import AGVArena2DWidget
from src.ui.qt.widgets.agv_diagnostics_panel import AGVDiagnosticsPanel
from src.ui.qt.widgets.arm_diagnostics_panel import ArmDiagnosticsPanel
from src.ui.qt.widgets.vision_panel import VisionPanel, CONTROL_NAMES as VISION_CONTROL_NAMES
from src.ui.qt.workers.gamepad_worker import GamepadWorker
from src.ui.qt.workers.vision_worker import VisionWorker, VISION_DIR
from src.ui.qt.workers.photo_upload_worker import PhotoUploadWorker
from src.controllers.vision_pick_controller import VisionPickController, ShoulderFeedback

# Importar motores del proyecto existente (100% reutilizados)
from src.core.kinematics import Kinematics, JOINT_LIMITS
from src.core.collision import CollisionEngine
from src.core.path_planner import RRT
from src.rover.differential_drive import AGVPwmEstimate, DifferentialDriveBase
from src.hardware.serial_manager import SerialManager
from src.hardware.agv_link import AGVCommandSender, AGVConfigLink, AGVDriveConfig, parse_config_ack
from src.diagnostics.agv_diagnostics import AGVDiagnostics
from src.diagnostics.arm_diagnostics import ArmDiagnostics
from src.hardware.joint_calibration import joint_to_hardware, joint_from_hardware
import serial.tools.list_ports
from src.vision.camera import parse_camera_source
from src.vision.calibration import CameraCalibration
from src.vision.aruco_pipeline import SceneConfig
from src.vision.ui_settings import save_base_measurements
from config import *

VISION_SETTINGS_PATH = VISION_DIR / 'local' / 'ui_settings.json'


class IndustrialPendantWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("ANTIGRAVITY TEACH PENDANT - INDUSTRIAL EDITION (PyQt6 GPU)")
        self.resize(1500, 920)
        self.setMinimumSize(1200, 780)

        # Aplicar Hoja de Estilos Tokyo Night
        self.setStyleSheet(TOKYO_NIGHT_QSS)

        # =====================================================================
        # 1. INSTANCIAS DE MOTORES DEL ROBOT (REUTILIZADOS)
        # =====================================================================
        self.kin = Kinematics()
        self.col = CollisionEngine(self.kin)
        self.rrt = RRT(self.col)
        self.rover = DifferentialDriveBase(
            wheel_radius_mm=ROVER_WHEEL_RADIUS,
            track_gauge_mm=ROVER_TRACK_GAUGE,
            wheelbase_mm=ROVER_WHEELBASE,
            init_x=250.0,
            init_y=250.0,
            init_theta=math.pi / 2.0,
        )
        
        self.serial_manager = None
        self.camera = None
        self._vision_worker = None
        self._photo_upload_worker = None
        self._vision_mode = None
        self._vision_pending_scan = False
        self._vision_generation = 0
        self._vision_gamepad_binding = None
        self._vision_pick = VisionPickController()
        self._vision_timer = QTimer(self)
        self._vision_timer.setInterval(40)
        self._vision_timer.timeout.connect(self._advance_vision_pick)
        self._shoulder_feedback = None
        self._last_agv_motion_at = float('-inf')
        self._closing = False

        # Ángulos articulares actuales calibrados
        self.gripper_closed_deg = float(GRIPPER_CLOSED_DEG)
        self.gripper_open_deg = float(GRIPPER_OPEN_DEG)
        self.servos = {
            'B': float(JOINT_LIMITS['B']['init']),
            'H': float(JOINT_LIMITS['H']['init']),
            'C': float(JOINT_LIMITS['C']['init']),
            'P': float(JOINT_LIMITS['P']['init']),
            'Y': float(JOINT_LIMITS['Y']['init']),
            'G': self.gripper_closed_deg
        }

        # Posición cartesiana objetivo (sincronizada inicialmente con la pose física de servos)
        s1, s2, s3, s4, s5 = [self.servos[k] for k in ['B', 'H', 'C', 'P', 'Y']]
        self.target_x, self.target_y, self.target_z, self.target_pitch = self.kin.get_ee_pose(s1, s2, s3, s4, s5)
        self.target_roll = float(s5)
        self.target_yaw = self.target_roll

        # Estados de conexión y seguridad
        self.is_hardware_connected = False
        self.arm_authorized = True
        self.steppers_energized = True
        self._emergency_stopped = False
        self._shoulder_sensor_fault = False
        self._last_valid_shoulder_angle = None
        self._home_calibration_pending = False
        self._agv_sender = AGVCommandSender()
        self._agv_config = AGVConfigLink()
        self._agv_estimate = AGVPwmEstimate()
        self._agv_direction = None
        self.agv_diagnostics = AGVDiagnostics(settings={
            'wheel_radius_mm': ROVER_WHEEL_RADIUS, 'track_gauge_mm': ROVER_TRACK_GAUGE,
            'wheelbase_mm': ROVER_WHEELBASE, 'nominal_wheel_speed_mm_s': ROVER_MAX_LINEAR_SPEED})
        self._agv_diag_error = ''
        self._last_agv_diag_request = float('-inf')
        self._last_agv_update_ts = None
        self.arm_diagnostics = ArmDiagnostics()
        self._trajectory_path = []
        self._trajectory_timer = QTimer(self)
        self._trajectory_timer.setInterval(40)
        self._trajectory_timer.timeout.connect(self._advance_trajectory)

        # Timer para lectura periódica de telemetría serial (10 Hz)
        self.telemetry_timer = QTimer(self)
        self.telemetry_timer.timeout.connect(self.poll_serial_telemetry)
        self.telemetry_timer.start(100)

        # =====================================================================
        # 2. WORKER MULTIHILO DE MANDOS XBOX (60 HZ DEDICADO)
        # =====================================================================
        self.gamepad_worker = GamepadWorker(self)
        self.gamepad_worker.telemetry_updated.connect(self.on_gamepad_telemetry)
        self.gamepad_worker.agv_omni_cmd.connect(self.on_agv_omni_cmd)
        self.gamepad_worker.arm_cartesian_cmd.connect(self.on_arm_cartesian_cmd)
        self.gamepad_worker.arm_jog_cmd.connect(self.on_arm_jog_cmd)
        self.gamepad_worker.arm_wrist_cmd.connect(self.on_arm_wrist_cmd)
        self.gamepad_worker.gripper_toggle_cmd.connect(self.on_arm_gripper_cmd)
        self.gamepad_worker.gripper_jog_cmd.connect(self.on_arm_gripper_jog)
        self.gamepad_worker.go_home_cmd.connect(self.on_arm_home_cmd)
        self.gamepad_worker.arm_auth_changed.connect(self.on_arm_auth_changed)
        self.gamepad_worker.vision_pick_requested.connect(self.on_vision_pick_requested)

        # =====================================================================
        # 3. CONSTRUCCIÓN DE LA INTERFAZ
        # =====================================================================
        self._init_ui()
        self.agv_diag_timer = QTimer(self)
        self.agv_diag_timer.timeout.connect(self._refresh_agv_diagnostics)
        self.agv_diag_timer.start(250)
        self.arm_diag_timer = QTimer(self)
        self.arm_diag_timer.timeout.connect(self._refresh_arm_diagnostics)
        self.arm_diag_timer.start(250)
        self.agv_config_timer = QTimer(self)
        self.agv_config_timer.timeout.connect(self._send_due_agv_config)
        self.agv_config_timer.start(25)
        self._update_agv_config_request()

        # Actualizar cinemática inicial en el visor 3D y posicionar AGV en DEPLOY (250, 250, 90°)
        self.update_robot_state()
        self.reset_agv_odometry()
        self.gamepad_worker.start()

    def _init_ui(self):
        """Construye el layout principal con barra superior compacta, panel lateral y pestañas."""
        central_widget = QWidget(self)
        self.setCentralWidget(central_widget)
        main_layout = QVBoxLayout(central_widget)
        main_layout.setContentsMargins(8, 8, 8, 8)
        main_layout.setSpacing(6)

        # 1. Barra Superior Compacta de Navegación y Estado (<= 50px)
        main_layout.addWidget(self._create_header_bar())

        # 2. Área Central Dividida (Panel Lateral Izquierdo + Pestañas)
        splitter = QSplitter(Qt.Orientation.Horizontal)
        splitter.setHandleWidth(4)

        # Panel Izquierdo: Controles de Articulaciones y Cinemática Inversa
        left_panel = self._create_left_control_panel()
        left_panel.setMinimumWidth(365)
        left_panel.setMaximumWidth(520)
        splitter.addWidget(left_panel)

        # Panel Derecho: Pestañas Principales (3D GPU, Mandos, Matemáticas, Visión, AGV)
        self.tab_widget = self._create_central_tabs()
        splitter.addWidget(self.tab_widget)

        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([385, 920])
        main_layout.addWidget(splitter)

    # =========================================================================
    # 1. HEADER Y BARRA DE ESTADO COMPACTA (GLOBAL <= 50px)
    # =========================================================================
    def _create_header_bar(self):
        bar = QFrame()
        bar.setFixedHeight(50)
        bar.setStyleSheet("background-color: #F5EBE1; border: 1px solid #EBDCD0; border-radius: 8px;")
        layout = QHBoxLayout(bar)
        layout.setContentsMargins(12, 6, 12, 6)
        layout.setSpacing(10)

        # Título y Subtítulo en una sola línea a la izquierda
        title_box = QVBoxLayout()
        title_box.setSpacing(0)
        lbl_title = QLabel("ANTIGRAVITY TEACH PENDANT")
        lbl_title.setObjectName("title_main")
        lbl_sub = QLabel("Base Móvil AGV + Brazo de 5 GDL + Gripper | Terracota Tech 60 FPS")
        lbl_sub.setObjectName("subtitle_main")
        title_box.addWidget(lbl_title)
        title_box.addWidget(lbl_sub)
        layout.addLayout(title_box)

        layout.addStretch()

        # Selector de Puerto COM y botón de refresco
        self.combo_ports = QComboBox()
        self.combo_ports.setFixedHeight(30)
        self.combo_ports.setMinimumWidth(85)
        self.combo_ports.setToolTip("Puerto COM del microcontrolador (ESP32 / Arduino)")
        self.combo_ports.setStyleSheet("""
            QComboBox {
                background-color: #FFFFFF;
                color: #3D2E28;
                border: 1px solid #E0CFC2;
                border-radius: 8px;
                padding: 2px 8px;
                font-weight: bold;
                font-size: 11px;
            }
            QComboBox::drop-down {
                border: none;
                width: 16px;
            }
            QComboBox QAbstractItemView {
                background-color: #FFFFFF;
                color: #3D2E28;
                selection-background-color: #C75F41;
                selection-color: #FFFFFF;
                border: 1px solid #E0CFC2;
            }
        """)
        layout.addWidget(self.combo_ports)

        self.btn_refresh_ports = QPushButton("🔄")
        self.btn_refresh_ports.setFixedSize(30, 30)
        self.btn_refresh_ports.setToolTip("Escanear puertos COM disponibles en Windows")
        self.btn_refresh_ports.setStyleSheet("background-color: #F3E9E0; color: #3D2E28; border: 1px solid #E0CFC2; border-radius: 8px; font-size: 11px;")
        self.btn_refresh_ports.clicked.connect(self.refresh_com_ports)
        layout.addWidget(self.btn_refresh_ports)

        # Botón Chip: Conectar Hardware Físico
        self.btn_hw_connect = QPushButton("🔌 Conectar Hardware")
        self.btn_hw_connect.setFixedHeight(30)
        self.btn_hw_connect.setStyleSheet("background-color: #F3E9E0; color: #3D2E28; border: 1px solid #E0CFC2; border-radius: 14px; padding: 4px 14px; font-weight: bold; font-size: 11px;")
        self.btn_hw_connect.clicked.connect(self.toggle_hardware_connection)
        layout.addWidget(self.btn_hw_connect)

        self.refresh_com_ports()

        # Chips de Estado Compactos con Indicador LED
        self.badge_m1 = QLabel("○ Mando 1: Inactivo")
        self.badge_m1.setStyleSheet("border-radius: 12px; padding: 4px 10px; background-color: #FDF5EE; border: 1px solid #C74B32; color: #C74B32; font-weight: bold; font-size: 11px;")
        layout.addWidget(self.badge_m1)

        self.badge_m2 = QLabel("○ Mando 2: Inactivo")
        self.badge_m2.setStyleSheet("border-radius: 12px; padding: 4px 10px; background-color: #FDF5EE; border: 1px solid #C74B32; color: #C74B32; font-weight: bold; font-size: 11px;")
        layout.addWidget(self.badge_m2)

        # Botón E-STOP alineado a la derecha
        btn_e_stop = QPushButton("🛑 E-STOP")
        btn_e_stop.setObjectName("btn_danger")
        btn_e_stop.setFixedHeight(30)
        btn_e_stop.setStyleSheet("background-color: #C74B32; color: #FFFFFF; font-weight: 800; font-size: 12px; border-radius: 6px; padding: 4px 14px;")
        btn_e_stop.clicked.connect(self.emergency_stop)
        layout.addWidget(btn_e_stop)
        self.btn_resume_control = QPushButton("Rearmar control")
        self.btn_resume_control.setEnabled(False)
        self.btn_resume_control.clicked.connect(self.resume_manual_control)
        layout.addWidget(self.btn_resume_control)

        return bar

    # =========================================================================
    # 2. PANEL LATERAL IZQUIERDO: CINEMÁTICA Y ARTICULACIONES
    # =========================================================================
    def _create_left_control_panel(self):
        panel = QFrame()
        panel.setObjectName("card_frame")
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Pestañas compactas del panel lateral
        side_tabs = QTabWidget()
        side_tabs.setObjectName("sidebar_tabs")

        # -------------------------------------------------------------
        # Sub-Tab 1: Cinemática Inversa Cartesiana (IK)
        # -------------------------------------------------------------
        tab_ik = QWidget()
        l_ik = QVBoxLayout(tab_ik)
        l_ik.setContentsMargins(6, 8, 6, 6)
        l_ik.setSpacing(8)

        lbl_ik_title = QLabel("OBJETIVO CARTESIANO (EFECTOR FINAL)")
        lbl_ik_title.setStyleSheet("font-size: 11px; font-weight: bold; color: #C75F41;")
        l_ik.addWidget(lbl_ik_title)

        grid_coords = QGridLayout()
        grid_coords.setSpacing(6)
        reach = math.ceil(self.kin.L2 + self.kin.L3 + self.kin.L5)
        self.spin_x = self._create_coord_spinbox(-reach, reach, self.target_x, "X:")
        self.spin_y = self._create_coord_spinbox(-reach, reach, self.target_y, "Y:")
        self.spin_z = self._create_coord_spinbox(-float(ARM_BASE_Z_OFFSET), 450.0, self.target_z, "Z:")
        self.spin_pitch = self._create_coord_spinbox(-270.0, 90.0, self.target_pitch, "Pitch:")
        self.spin_yaw = self._create_coord_spinbox(0.0, 180.0, self.target_yaw, "Roll:")

        grid_coords.addWidget(QLabel("X (mm):"), 0, 0); grid_coords.addWidget(self.spin_x, 0, 1)
        grid_coords.addWidget(QLabel("Y (mm):"), 0, 2); grid_coords.addWidget(self.spin_y, 0, 3)
        grid_coords.addWidget(QLabel("Z (mm):"), 1, 0); grid_coords.addWidget(self.spin_z, 1, 1)
        grid_coords.addWidget(QLabel("Pitch (°):"), 1, 2); grid_coords.addWidget(self.spin_pitch, 1, 3)
        grid_coords.addWidget(QLabel("Roll (°):"), 2, 0); grid_coords.addWidget(self.spin_yaw, 2, 1)
        l_ik.addLayout(grid_coords)

        self.chk_z_from_floor = QCheckBox(
            f"Medir Z desde el suelo (+{int(round(ARM_BASE_Z_OFFSET))} mm: "
            f"{int(round(AGV_GROUND_CLEARANCE))} AGV + {int(round(AGV_CHASSIS_HEIGHT))} base)"
        )
        self.chk_z_from_floor.setToolTip(
            "Activado: Z (mm) mide altura desde el suelo (Z=0 en el piso).\n"
            "Desactivado: Z (mm) mide altura desde la base del brazo robótico."
        )
        self.chk_z_from_floor.setStyleSheet("font-size: 11px; font-weight: 600; color: #3D2E28;")
        self.chk_z_from_floor.toggled.connect(self._on_z_reference_toggled)
        l_ik.addWidget(self.chk_z_from_floor)

        # Botones de acción agrupados horizontalmente
        btn_box = QHBoxLayout()
        btn_box.setSpacing(4)
        btn_jump = QPushButton("🚀 Salto Directo")
        btn_jump.setObjectName("btn_primary")
        btn_jump.clicked.connect(self.execute_direct_ik)
        btn_box.addWidget(btn_jump)

        btn_rrt = QPushButton("📐 RRT Plan")
        btn_rrt.setObjectName("btn_accent")
        btn_rrt.clicked.connect(self.execute_rrt_plan)
        btn_box.addWidget(btn_rrt)

        btn_home = QPushButton("🏠 Home")
        btn_home.clicked.connect(self.go_home)
        btn_box.addWidget(btn_home)
        l_ik.addLayout(btn_box)

        # Hero Metric Display de Pose Actual (FK en ambos marcos: Base y Suelo)
        l_ik.addWidget(QLabel("POSE ACTUAL DEL EFECTOR FINAL (FK):"))
        z_floor_init = self.target_z + float(ARM_BASE_Z_OFFSET)
        self.lbl_math_ee = QLabel(
            f"X={self.target_x:.1f} | Y={self.target_y:.1f} mm\n"
            f"Z_base={self.target_z:.1f} | Z_suelo={z_floor_init:.1f} mm\n"
            f"Pitch={self.target_pitch:.1f}° | Roll={self.target_yaw:.1f}°"
        )
        self.lbl_math_ee.setObjectName("hero_metric")
        self.lbl_math_ee.setAlignment(Qt.AlignmentFlag.AlignCenter)
        l_ik.addWidget(self.lbl_math_ee)

        self.lbl_ik_joints = QLabel(
            f"Ángulos (IK/FK): B={self.servos['B']:.1f}° | H={self.servos['H']:.1f}° | "
            f"C={self.servos['C']:.1f}° | P={self.servos['P']:.1f}° | Y={self.servos['Y']:.1f}°"
        )
        self.lbl_ik_joints.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_ik_joints.setWordWrap(True)
        self.lbl_ik_joints.setStyleSheet(
            "font-size: 11px; font-weight: 600; color: #3D2E28; background-color: #F5EBE1; "
            "border: 1px solid #EBDCD0; border-radius: 6px; padding: 5px;"
        )
        l_ik.addWidget(self.lbl_ik_joints)

        l_ik.addStretch()
        side_tabs.addTab(tab_ik, "🎯 Cinemática")

        # -------------------------------------------------------------
        # Sub-Tab 2: Control Directo por Articulaciones
        # -------------------------------------------------------------
        tab_joints = QWidget()
        l_joints = QVBoxLayout(tab_joints)
        l_joints.setContentsMargins(6, 8, 6, 6)
        l_joints.setSpacing(6)

        self.lbl_joints_fk = QLabel(
            f"FK: X={self.target_x:.1f} | Y={self.target_y:.1f} mm\n"
            f"Z_base={self.target_z:.1f} | Z_suelo={z_floor_init:.1f} mm | Pitch={self.target_pitch:.1f}°"
        )
        self.lbl_joints_fk.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_joints_fk.setWordWrap(True)
        self.lbl_joints_fk.setStyleSheet(
            "font-size: 11px; font-weight: bold; color: #C75F41; background-color: #F5EBE1; "
            "border: 1px solid #EBDCD0; border-radius: 6px; padding: 5px;"
        )
        l_joints.addWidget(self.lbl_joints_fk)

        self.joint_sliders = {}
        self.joint_labels = {}
        joint_configs = [
            ('B', 'Base', -180, 180, 0),
            ('H', 'Hombro', 0, 180, 90),
            ('C', 'Codo', 0, 180, 0),
            ('P', 'Pitch', 0, 180, int(JOINT_LIMITS['P']['init'])),
            ('Y', 'Roll', 0, 180, 90),
            ('G', 'Garra', 0, 180, int(self.gripper_closed_deg))
        ]

        for k, name, min_val, max_val, default_val in joint_configs:
            h_row = QHBoxLayout()
            h_row.setSpacing(4)
            lbl = QLabel(f"{name}:")
            lbl.setFixedWidth(52)
            lbl.setStyleSheet("font-weight: 600; color: #3D2E28;")

            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setRange(min_val, max_val)
            slider.setValue(default_val)
            slider.setMinimumWidth(110)

            if k == 'Y':
                lbl.setToolTip("Muñeca Roll: 0° Izquierda | 90° Centro | 180° Derecha")
                slider.setToolTip("Muñeca Roll: 0° Izquierda | 90° Centro Nivelado | 180° Derecha")

            val_lbl = QLabel(f"{default_val}°")
            val_lbl.setFixedWidth(44)
            val_lbl.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            val_lbl.setObjectName("joint_val_badge")

            slider.valueChanged.connect(lambda val, key=k, lbl_ref=val_lbl: self.on_slider_changed(key, val, lbl_ref))

            h_row.addWidget(lbl)
            h_row.addWidget(slider)
            h_row.addWidget(val_lbl)
            l_joints.addLayout(h_row)

            self.joint_sliders[k] = slider
            self.joint_labels[k] = val_lbl

        # Acciones rápidas de articulación
        h_j_actions = QHBoxLayout()
        h_j_actions.setSpacing(4)
        btn_j_home = QPushButton("🏠 Home")
        btn_j_home.setStyleSheet("font-size: 11px; padding: 5px 6px;")
        btn_j_home.clicked.connect(self.go_home)
        h_j_actions.addWidget(btn_j_home)

        btn_j_gripper = QPushButton("✊ Alternar Garra")
        btn_j_gripper.setObjectName("btn_accent")
        btn_j_gripper.setStyleSheet("font-size: 11px; padding: 5px 6px;")
        btn_j_gripper.clicked.connect(self.toggle_gripper)
        h_j_actions.addWidget(btn_j_gripper)
        l_joints.addLayout(h_j_actions)

        # Posturas Rápidas Predefinidas para Verificación Sim-to-Real
        h_presets = QHBoxLayout()
        h_presets.setSpacing(4)
        btn_pose_ext = QPushButton("📏 Recto Extendido")
        btn_pose_ext.setToolTip("H:90°, C:90°, P:0° (Garra alineada con el antebrazo)")
        btn_pose_ext.setStyleSheet("font-size: 10px; padding: 4px 6px;")
        btn_pose_ext.clicked.connect(lambda: self.set_preset_pose(90, 90, 0))
        h_presets.addWidget(btn_pose_ext)

        btn_pose_down = QPushButton("📐 Escuadra Abajo")
        btn_pose_down.setToolTip("H:90°, C:180° (Abajo a la mesa), P:90°")
        btn_pose_down.setStyleSheet("font-size: 10px; padding: 4px 6px;")
        btn_pose_down.clicked.connect(lambda: self.set_preset_pose(90, 180, 90))
        h_presets.addWidget(btn_pose_down)
        l_joints.addLayout(h_presets)

        # -------------------------------------------------------------
        # Tarjeta: Configuración de Home y Sensor AS5600
        # -------------------------------------------------------------
        card_calib = QGroupBox("⚙️ CALIBRACIÓN HOME (AS5600)")
        l_calib = QVBoxLayout(card_calib)
        l_calib.setSpacing(6)

        # Telemetría del Sensor en Vivo
        self.lbl_as5600_status = QLabel("Sensor Hombro: --.-° | Imán: Buscando...")
        self.lbl_as5600_status.setWordWrap(True)
        self.lbl_as5600_status.setStyleSheet("font-family: monospace; font-size: 11px; color: #C75F41; font-weight: bold;")
        l_calib.addWidget(self.lbl_as5600_status)

        # Botón para Energizar / Desenergizar Steppers (mover con la mano)
        self.btn_stepper_power = QPushButton("⚡ Desenergizar (Mover a mano)")
        self.btn_stepper_power.setObjectName("btn_chip")
        self.btn_stepper_power.setStyleSheet("font-size: 11px; padding: 5px 6px;")
        self.btn_stepper_power.clicked.connect(self.toggle_steppers_power)
        l_calib.addWidget(self.btn_stepper_power)

        # Botones de Ajuste Fino (+1°, -1°, +10°, -10°)
        lbl_jog = QLabel("Ajuste de precisión de Hombro:")
        lbl_jog.setStyleSheet("font-size: 10px; color: #8E7569;")
        l_calib.addWidget(lbl_jog)

        h_jog = QHBoxLayout()
        h_jog.setSpacing(4)
        btn_m10 = QPushButton("-10°"); btn_m10.clicked.connect(lambda: self.jog_hombro_deg(-10.0))
        btn_m1  = QPushButton("-1°");  btn_m1.clicked.connect(lambda: self.jog_hombro_deg(-1.0))
        btn_p1  = QPushButton("+1°");  btn_p1.clicked.connect(lambda: self.jog_hombro_deg(1.0))
        btn_p10 = QPushButton("+10°"); btn_p10.clicked.connect(lambda: self.jog_hombro_deg(10.0))
        for b in [btn_m10, btn_m1, btn_p1, btn_p10]:
            b.setStyleSheet("padding: 4px 4px; font-size: 10px; font-weight: bold;")
            h_jog.addWidget(b)
        l_calib.addLayout(h_jog)

        # Botón Principal: Fijar Posición Actual como Home (90°)
        btn_set_home = QPushButton("🎯 Fijar Home actual (90°)")
        btn_set_home.setStyleSheet("background-color: #C75F41; color: #FFFFFF; font-weight: bold; padding: 6px; border-radius: 4px; font-size: 11px;")
        btn_set_home.clicked.connect(self.set_current_as_home)
        l_calib.addWidget(btn_set_home)

        # Botón para Invertir Dirección del Motor en Caliente
        btn_inv_dir = QPushButton("🔄 Invertir lazo H (avanzado)")
        btn_inv_dir.setToolTip("Cambia motor y sensor en NVS. No usar para el perfil de inversión del PC; exige steppers desenergizados.")
        btn_inv_dir.setStyleSheet("font-size: 10px; padding: 4px;")
        btn_inv_dir.clicked.connect(self.invert_hombro_dir)
        l_calib.addWidget(btn_inv_dir)

        l_joints.addWidget(card_calib)

        # -------------------------------------------------------------
        # Tarjeta: Articulación 6: GRIPPER / PINZA (Calibración Rango)
        # -------------------------------------------------------------
        card_gripper = QGroupBox("GRIPPER / PINZA (Calibración)")
        l_gripper_calib = QVBoxLayout(card_gripper)
        l_gripper_calib.setSpacing(6)

        # Cuadrícula 2x2 para que nunca se recorten los botones ni sus etiquetas
        grid_calib_btns = QGridLayout()
        grid_calib_btns.setSpacing(4)

        btn_fix_closed = QPushButton("📍 Fijar CERRADO")
        btn_fix_closed.setStyleSheet("background-color: #E88374; color: #FFFFFF; font-weight: bold; padding: 5px 6px; border-radius: 4px; font-size: 11px;")
        btn_fix_closed.clicked.connect(self.save_current_as_gripper_closed)

        self.lbl_calib_closed = QLabel(f"Cerrado: {int(self.gripper_closed_deg)}°")
        self.lbl_calib_closed.setStyleSheet("color: #C74B32; font-weight: bold; font-size: 11px;")
        self.lbl_calib_closed.setAlignment(Qt.AlignmentFlag.AlignCenter)

        btn_fix_open = QPushButton("📍 Fijar ABIERTO")
        btn_fix_open.setStyleSheet("background-color: #7BB88E; color: #FFFFFF; font-weight: bold; padding: 5px 6px; border-radius: 4px; font-size: 11px;")
        btn_fix_open.clicked.connect(self.save_current_as_gripper_open)

        self.lbl_calib_open = QLabel(f"Abierto: {int(self.gripper_open_deg)}°")
        self.lbl_calib_open.setStyleSheet("color: #2EAE4E; font-weight: bold; font-size: 11px;")
        self.lbl_calib_open.setAlignment(Qt.AlignmentFlag.AlignCenter)

        grid_calib_btns.addWidget(btn_fix_closed, 0, 0)
        grid_calib_btns.addWidget(self.lbl_calib_closed, 0, 1)
        grid_calib_btns.addWidget(btn_fix_open, 1, 0)
        grid_calib_btns.addWidget(self.lbl_calib_open, 1, 1)
        l_gripper_calib.addLayout(grid_calib_btns)

        # Fila 2: Acciones Rápidas Probar Cerrar / Abrir Pinza
        h_grip_actions = QHBoxLayout()
        h_grip_actions.setSpacing(6)
        btn_grip_close = QPushButton("🤏 Cerrar Pinza")
        btn_grip_close.setStyleSheet("background-color: #F0E8E1; border: 1px solid #C74B32; color: #C74B32; font-weight: bold; padding: 5px; border-radius: 4px; font-size: 11px;")
        btn_grip_close.clicked.connect(lambda: self.set_gripper_deg(self.gripper_closed_deg))

        btn_grip_open = QPushButton("👐 Abrir Pinza")
        btn_grip_open.setStyleSheet("background-color: #F0E8E1; border: 1px solid #2EAE4E; color: #2EAE4E; font-weight: bold; padding: 5px; border-radius: 4px; font-size: 11px;")
        btn_grip_open.clicked.connect(lambda: self.set_gripper_deg(self.gripper_open_deg))

        h_grip_actions.addWidget(btn_grip_close)
        h_grip_actions.addWidget(btn_grip_open)
        l_gripper_calib.addLayout(h_grip_actions)

        l_joints.addWidget(card_gripper)

        l_joints.addStretch()
        joint_scroll = QScrollArea()
        joint_scroll.setWidgetResizable(True)
        joint_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        joint_scroll.setWidget(tab_joints)
        side_tabs.addTab(joint_scroll, "🎛️ Articulaciones")

        layout.addWidget(side_tabs)

        # -------------------------------------------------------------
        # Pie del Panel Lateral: Análisis de Riesgo Postural (Fijo)
        # -------------------------------------------------------------
        card_risk = QFrame()
        card_risk.setStyleSheet("background-color: #F5EBE1; border: 1px solid #EBDCD0; border-radius: 6px; padding: 6px;")
        l_risk = QVBoxLayout(card_risk)
        l_risk.setContentsMargins(6, 4, 6, 4)
        l_risk.setSpacing(4)

        h_risk_lbl = QHBoxLayout()
        h_risk_lbl.addWidget(QLabel("Riesgo Postural / Singularidad:"))
        self.lbl_risk_val = QLabel("0%")
        self.lbl_risk_val.setStyleSheet("font-weight: bold; color: #C75F41; font-family: monospace;")
        self.lbl_risk_val.setAlignment(Qt.AlignmentFlag.AlignRight)
        l_risk.addLayout(h_risk_lbl)

        self.bar_risk = QProgressBar()
        self.bar_risk.setRange(0, 100)
        self.bar_risk.setValue(0)
        self.bar_risk.setFixedHeight(8)
        self.bar_risk.setTextVisible(False)
        l_risk.addWidget(self.bar_risk)

        layout.addWidget(card_risk)
        return panel

    def _create_coord_spinbox(self, v_min, v_max, default_val, prefix=""):
        spin = QDoubleSpinBox()
        spin.setRange(v_min, v_max)
        spin.setValue(default_val)
        spin.setSingleStep(2.0)
        spin.setDecimals(1)
        spin.setAlignment(Qt.AlignmentFlag.AlignRight)
        return spin

    # =========================================================================
    # 3. PESTAÑAS PRINCIPALES DEL ÁREA DE TRABAJO
    # =========================================================================
    def _create_central_tabs(self):
        tabs = QTabWidget()
        tabs.setUsesScrollButtons(True)

        # Tab 1: Gemelo Digital 3D (GPU) con Floating Toolbar
        tab_3d = self._create_3d_viewport_tab()
        tabs.addTab(tab_3d, "🌐 Gemelo 3D")

        # Tab 2: Centro de Control Dual por Mando Xbox
        tab_dual = self._create_dual_controller_tab()
        tabs.addTab(tab_dual, "🎮 Mando Dual")

        # Tab 3: Motor Matemático (DH / Matrices)
        tab_math = self._create_math_tab()
        tabs.addTab(tab_math, "📐 Motor DH/IK")

        # Tab 4: Visión Artificial
        tab_vision = self._create_vision_tab()
        tabs.addTab(tab_vision, "👁️ Visión")

        # Tab 5: AGV & Odometría
        tab_agv = self._create_agv_tab()
        tabs.addTab(tab_agv, "🚜 AGV")

        # Tab 6: Diagnóstico Brazo (NEMA + AS5600 + Servos)
        tab_arm_diag = self._create_arm_diag_tab()
        tabs.addTab(tab_arm_diag, "🦾 Diag. Brazo")

        return tabs

    def _create_3d_viewport_tab(self):
        """Pestaña 3D con Viewport expandido al 100% y Floating Toolbar flotante."""
        tab_3d = QWidget()
        layout_3d = QGridLayout(tab_3d)
        layout_3d.setContentsMargins(0, 0, 0, 0)

        # Viewport 3D en GPU
        self.viewport_main = GLRobotViewport()
        layout_3d.addWidget(self.viewport_main, 0, 0)

        # Floating Camera Toolbar semi-transparente centrada superior
        float_bar = QFrame()
        float_bar.setStyleSheet("""
            QFrame {
                background-color: rgba(251, 244, 238, 0.92);
                border: 1px solid #EBDCD0;
                border-radius: 8px;
                padding: 2px 6px;
            }
            QPushButton {
                background-color: transparent;
                border: 1px solid transparent;
                padding: 4px 10px;
                font-size: 11px;
                font-weight: 600;
                border-radius: 4px;
                color: #3D2E28;
            }
            QPushButton:hover {
                background-color: #F5EBE1;
                border-color: #C75F41;
                color: #C75F41;
            }
        """)
        l_float = QHBoxLayout(float_bar)
        l_float.setContentsMargins(4, 2, 4, 2)
        l_float.setSpacing(4)

        btn_iso = QPushButton("📐 Isométrica"); btn_iso.clicked.connect(lambda: self.viewport_main.set_camera_preset('isometric'))
        btn_top = QPushButton("🔝 Planta"); btn_top.clicked.connect(lambda: self.viewport_main.set_camera_preset('top'))
        btn_front = QPushButton("👁️ Frontal"); btn_front.clicked.connect(lambda: self.viewport_main.set_camera_preset('front'))
        btn_side = QPushButton("➡️ Lateral"); btn_side.clicked.connect(lambda: self.viewport_main.set_camera_preset('side'))
        btn_reset = QPushButton("🔄 Reset"); btn_reset.clicked.connect(self.viewport_main.reset_camera)

        l_float.addWidget(btn_iso); l_float.addWidget(btn_top); l_float.addWidget(btn_front); l_float.addWidget(btn_side); l_float.addWidget(btn_reset)
        layout_3d.addWidget(float_bar, 0, 0, Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignHCenter)

        return tab_3d

    # =========================================================================
    # TAB 2: CONTROL DUAL POR MANDO XBOX
    # =========================================================================
    def _create_dual_controller_tab(self):
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)

        splitter = QSplitter(Qt.Orientation.Horizontal)

        # Panel Izquierdo: Tarjetas Dashboard
        ctrl_container = QWidget()
        ctrl_layout = QVBoxLayout(ctrl_container)
        ctrl_layout.setContentsMargins(4, 4, 4, 4)
        ctrl_layout.setSpacing(8)

        # Barra de acciones de gestión
        h_actions = QHBoxLayout()
        h_actions.setSpacing(6)
        btn_swap = QPushButton("🔁 Intercambiar Mandos (Swap Roles)")
        btn_swap.setObjectName("btn_primary")
        btn_swap.clicked.connect(self.gamepad_worker.swap_slots)
        h_actions.addWidget(btn_swap)

        btn_diag = QPushButton("🔍 Diagnóstico")
        btn_diag.clicked.connect(self.show_controller_diagnostics)
        h_actions.addWidget(btn_diag)
        ctrl_layout.addLayout(h_actions)

        # Tarjeta Mando 1: Chasis AGV (Maestro)
        grp_m1 = QGroupBox("🚜 MANDO 1: CHASIS AGV (MAESTRO)")
        l_m1 = QVBoxLayout(grp_m1)
        l_m1.setSpacing(6)

        h_m1_top = QHBoxLayout()
        self.lbl_m1_conn = QLabel("○ Slot 0: Buscando...")
        self.lbl_m1_conn.setStyleSheet("color: #C75F41; font-weight: bold; font-size: 11px;")
        h_m1_top.addWidget(self.lbl_m1_conn)
        btn_ping_m1 = QPushButton("🔔 Vibrar")
        btn_ping_m1.setObjectName("btn_chip")
        btn_ping_m1.setFixedWidth(70)
        btn_ping_m1.clicked.connect(lambda: self.gamepad_worker.trigger_vibration(self.gamepad_worker.agv_slot, 0.85, 0.85, 400))
        h_m1_top.addWidget(btn_ping_m1)
        l_m1.addLayout(h_m1_top)

        # Gatillos R2 / L2 con barras delgadas
        h_r2 = QHBoxLayout()
        self.lbl_r2 = QLabel("R2 (Avanzar): 0%")
        self.lbl_r2.setStyleSheet("font-size: 11px;")
        h_r2.addWidget(self.lbl_r2)
        self.bar_r2 = QProgressBar(); self.bar_r2.setRange(0, 100); self.bar_r2.setValue(0); self.bar_r2.setFixedHeight(8); self.bar_r2.setTextVisible(False)
        h_r2.addWidget(self.bar_r2)
        l_m1.addLayout(h_r2)

        h_l2 = QHBoxLayout()
        self.lbl_l2 = QLabel("L2 (Reversa): 0%")
        self.lbl_l2.setStyleSheet("font-size: 11px;")
        h_l2.addWidget(self.lbl_l2)
        self.bar_l2 = QProgressBar(); self.bar_l2.setRange(0, 100); self.bar_l2.setValue(0); self.bar_l2.setFixedHeight(8); self.bar_l2.setTextVisible(False)
        h_l2.addWidget(self.bar_l2)
        l_m1.addLayout(h_l2)

        self.lbl_steer = QLabel("Giro (Stick Izq X): 0.00")
        self.lbl_steer.setStyleSheet("font-family: monospace; font-size: 11px; color: #C75F41;")
        l_m1.addWidget(self.lbl_steer)

        self.lbl_m1_omni = QLabel("Lateral (Stick Der X): 0.00")
        self.lbl_m1_omni.setStyleSheet("font-family: monospace; font-size: 11px; color: #8E7569;")
        l_m1.addWidget(self.lbl_m1_omni)

        self.lbl_m1_auth = QLabel("[ X ] PERMISO BRAZO: HABILITADO")
        self.lbl_m1_auth.setStyleSheet("background-color: #FDF5EE; border: 1px solid #2EAE4E; padding: 5px; border-radius: 6px; color: #2EAE4E; font-weight: bold; font-size: 11px;")
        l_m1.addWidget(self.lbl_m1_auth)

        self.lbl_m1_pick = QLabel('[ A ] Capturar y recoger con visión')
        self.lbl_m1_pick.setStyleSheet("color: #8E7569; font-size: 11px;")
        l_m1.addWidget(self.lbl_m1_pick)

        ctrl_layout.addWidget(grp_m1)

        # Tarjeta Mando 2: Brazo Robótico (Subordinado)
        grp_m2 = QGroupBox("🦾 MANDO 2: BRAZO ROBÓTICO (SUBORDINADO)")
        l_m2 = QVBoxLayout(grp_m2)
        l_m2.setSpacing(6)

        h_m2_top = QHBoxLayout()
        self.lbl_m2_conn = QLabel("○ Slot 1: Buscando...")
        self.lbl_m2_conn.setStyleSheet("color: #C75F41; font-weight: bold; font-size: 11px;")
        h_m2_top.addWidget(self.lbl_m2_conn)
        btn_ping_m2 = QPushButton("🔔 Vibrar")
        btn_ping_m2.setObjectName("btn_chip")
        btn_ping_m2.setFixedWidth(70)
        btn_ping_m2.clicked.connect(lambda: self.gamepad_worker.trigger_vibration(self.gamepad_worker.arm_slot, 0.85, 0.85, 400))
        h_m2_top.addWidget(btn_ping_m2)
        l_m2.addLayout(h_m2_top)

        self.lbl_m2_gate = QLabel("ESTADO: HABILITADO PARA OPERAR")
        self.lbl_m2_gate.setStyleSheet("color: #2EAE4E; font-weight: bold; font-size: 11px;")
        l_m2.addWidget(self.lbl_m2_gate)

        self.lbl_m2_sticks = QLabel("Stick Izq: giro base / avance | Der: altura")
        self.lbl_m2_sticks.setStyleSheet("font-family: monospace; font-size: 11px; color: #C75F41;")
        l_m2.addWidget(self.lbl_m2_sticks)

        self.lbl_m2_dpad = QLabel("[ D-Pad ] Pitch: 0.0° | Roll: 90.0°")
        self.lbl_m2_dpad.setStyleSheet("color: #8E7569; font-weight: bold; font-size: 11px;")
        l_m2.addWidget(self.lbl_m2_dpad)

        h_m2_btns = QHBoxLayout()
        self.lbl_m2_gripper = QLabel(f"[ L1/R1 | A ] Garra: Cerrada ({int(self.gripper_closed_deg)}°)")
        self.lbl_m2_gripper.setToolTip("L1 (LB): Abrir continuo | R1 (RB): Cerrar continuo | A: Alternar rápido")
        self.lbl_m2_gripper.setStyleSheet("color: #C74B32; font-size: 11px; font-weight: bold;")
        h_m2_btns.addWidget(self.lbl_m2_gripper)

        self.lbl_m2_home = QLabel("[ X ] Volver a Home")
        self.lbl_m2_home.setStyleSheet("color: #C74B32; font-size: 11px;")
        h_m2_btns.addWidget(self.lbl_m2_home)
        l_m2.addLayout(h_m2_btns)

        ctrl_layout.addWidget(grp_m2)
        ctrl_layout.addStretch()

        splitter.addWidget(ctrl_container)

        # Viewport 3D en vivo del control dual
        self.viewport_dual = GLRobotViewport()
        splitter.addWidget(self.viewport_dual)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)
        layout.addWidget(splitter)
        return tab

    # =========================================================================
    # TAB 3: MOTOR MATEMÁTICO (DH / IK)
    # =========================================================================
    def _create_math_tab(self):
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Hero Metric Banner de Pose Cartesiana
        z_floor_init = self.target_z + float(ARM_BASE_Z_OFFSET)
        self.hero_math_banner = QLabel(
            f"POSE DEL EFECTOR FINAL: X={self.target_x:.1f} mm | Y={self.target_y:.1f} mm | "
            f"Z_base={self.target_z:.1f} mm | Z_suelo={z_floor_init:.1f} mm | "
            f"Pitch={self.target_pitch:.1f}° | Roll={self.target_yaw:.1f}°"
        )
        self.hero_math_banner.setObjectName("hero_metric")
        self.hero_math_banner.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.hero_math_banner)

        lbl_height_ref = QLabel(
            f"ALTURA FÍSICA AGV + BRAZO: Suelo → Inicio AGV = {AGV_GROUND_CLEARANCE:.1f} mm | "
            f"Base AGV → Base Brazo = {AGV_CHASSIS_HEIGHT:.1f} mm | "
            f"Base Brazo sobre Suelo = {ARM_BASE_Z_OFFSET:.1f} mm | "
            f"Eje Hombro sobre Suelo = {ARM_BASE_Z_OFFSET + self.kin.L1:.1f} mm"
        )
        lbl_height_ref.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_height_ref.setStyleSheet(
            "font-size: 11px; font-weight: 600; color: #3D2E28; background-color: #F5EBE1; "
            "border: 1px solid #EBDCD0; border-radius: 6px; padding: 6px;"
        )
        layout.addWidget(lbl_height_ref)

        # Título de tabla
        lbl_tbl = QLabel("PARÁMETROS DENAVIT-HARTENBERG (DH) - ESTÁNDAR INDUSTRIAL")
        lbl_tbl.setStyleSheet("font-size: 12px; font-weight: bold; color: #C75F41;")
        layout.addWidget(lbl_tbl)

        # Tabla de Parámetros DH
        table = QTableWidget(5, 5)
        table.setAlternatingRowColors(True)
        table.setHorizontalHeaderLabels(["Articulación i", "θi (Grados)", "di (mm)", "ai (mm)", "αi (Grados)"])
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)

        dh_data = [
            ("1 (Base NEMA17)", "θ1", str(round(self.kin.L1, 1)), "0.0", "90.0"),
            ("2 (Hombro L 90°)", "θ2", "0.0", f"{self.kin.L2:.1f}", "0.0"),
            ("3 (Codo 35kg)", "θ3", "0.0", str(round(self.kin.L3, 1)), "0.0"),
            ("4 (Muñeca Pitch)", "θ4", "0.0", "0.0", "-90.0"),
            ("5 (Muñeca Roll)", "θ5", str(round(self.kin.L5, 1)), "0.0", "0.0"),
        ]
        for row, data in enumerate(dh_data):
            for col, text in enumerate(data):
                item = QTableWidgetItem(text)
                item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                table.setItem(row, col, item)
        layout.addWidget(table)
        layout.addStretch()
        return tab

    # =========================================================================
    # TAB 4: VISIÓN ARTIFICIAL (OPENCV)
    # =========================================================================
    def _create_vision_tab(self):
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)
        self.lbl_cam_view = QLabel("TELÉFONO / CÁMARA APAGADA\nAbre la cámara para ver el marco y las distancias.")
        self.lbl_cam_view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.lbl_cam_view.setStyleSheet("background-color: #F5EBE1; border: 1px dashed #D9C9BC; border-radius: 8px; font-size: 13px; color: #8E7569;")
        self.lbl_cam_view.setMinimumSize(640, 360)
        layout.addWidget(self.lbl_cam_view, stretch=3)
        panel = VisionPanel(VISION_DIR, VISION_SETTINGS_PATH)
        self._vision_panel = panel
        for name in VISION_CONTROL_NAMES:
            setattr(self, name, getattr(panel, name))
        self.btn_load_scene.clicked.connect(self.load_vision_scene)
        self.btn_load_camera_calibration.clicked.connect(self.load_camera_calibration)
        self.btn_toggle_cam.clicked.connect(self.toggle_camera)
        self.btn_vision_photo.clicked.connect(self.save_vision_photo)
        self.btn_vision_photo_folder.clicked.connect(self.select_vision_photo_folder)
        self.btn_vision_upload.clicked.connect(self.upload_vision_photos)
        self.btn_vision_calib.clicked.connect(self.start_vision_calibration)
        self.btn_vision_pick.clicked.connect(self.execute_autonomous_pick)
        self.btn_vision_cancel.clicked.connect(lambda: self.cancel_vision_operation('Cancelado por el operador', all_tasks=True))
        self.btn_save_vision_settings.clicked.connect(lambda: self._save_vision_preferences(report=True))
        self.btn_save_vision_base.clicked.connect(self.save_vision_base_measurements)
        self.vision_scene_path.editingFinished.connect(panel.refresh_profile)
        self.vision_calibration_path.editingFinished.connect(panel.refresh_calibration)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(panel)
        scroll.setMinimumWidth(310)
        layout.addWidget(scroll, stretch=1)
        self.vision_calibration_pattern.currentIndexChanged.connect(self._refresh_vision_controls)
        self._refresh_vision_controls()
        return tab

    # =========================================================================
    # TAB 5: AGV & ODOMETRÍA
    # =========================================================================
    def _create_agv_tab(self):
        tab = QWidget()
        layout = QHBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        # Visualizador 2D de Odometría Interactivo
        self.arena_2d = AGVArena2DWidget()
        layout.addWidget(self.arena_2d, stretch=2)

        # Telemetría de Ruedas y Velocidades
        panel = QFrame()
        panel.setObjectName("card_frame")
        p_layout = QVBoxLayout(panel)
        p_layout.setContentsMargins(10, 10, 10, 10)
        p_layout.setSpacing(10)

        grp_odom = QGroupBox("TELEMETRÍA Y CINEMÁTICA AGV")
        l_odom = QVBoxLayout(grp_odom)
        l_odom.setSpacing(6)

        self.lbl_agv_pos = QLabel("Posición: X=250.0 mm | Y=250.0 mm | θ=90.0°")
        self.lbl_agv_pos.setStyleSheet("font-size: 12px; font-weight: bold; color: #C75F41; font-family: monospace;")
        l_odom.addWidget(self.lbl_agv_pos)

        self.lbl_agv_vels = QLabel("Mecanum: FL=0.0 FR=0.0 RL=0.0 RR=0.0 rad/s")
        self.lbl_agv_vels.setStyleSheet("font-family: monospace; font-size: 11px; color: #3D2E28;")
        l_odom.addWidget(self.lbl_agv_vels)

        self.lbl_agv_hw_tel = QLabel("Hardware AGV: esperando telemetría...")
        self.lbl_agv_hw_tel.setStyleSheet("font-family: monospace; font-size: 11px; color: #5D7B93;")
        self.lbl_agv_hw_tel.setWordWrap(True)
        l_odom.addWidget(self.lbl_agv_hw_tel)

        btn_reset_odom = QPushButton("🔄 Resetear a Zona DEPLOY (250, 250, 90°)")
        btn_reset_odom.clicked.connect(self.reset_agv_odometry)
        l_odom.addWidget(btn_reset_odom)

        p_layout.addWidget(grp_odom)
        p_layout.addWidget(self._create_agv_config_card())

        # Cruceta Industrial D-Pad (Grid 3x3 simétrico + lateral Mecanum)
        grp_drive = QGroupBox("CONTROL MANUAL DIRECCIONAL")
        grid = QGridLayout(grp_drive)
        grid.setSpacing(6)

        btn_strafe_l = self._agv_direction_button("↖ LAT IZQ", 0.0, 150.0, 0.0)
        btn_fwd = self._agv_direction_button("▲ AVANZAR", 150.0, 0.0, 0.0)
        btn_strafe_r = self._agv_direction_button("LAT DER ↗", 0.0, -150.0, 0.0)
        btn_bwd = self._agv_direction_button("▼ REVERSA", -150.0, 0.0, 0.0)
        btn_left = self._agv_direction_button("◄ GIRO IZQ", 0.0, 0.0, 1.5)
        btn_right = self._agv_direction_button("GIRO DER ►", 0.0, 0.0, -1.5)
        btn_stop = QPushButton("■ PARAR")
        btn_stop.setObjectName("btn_danger")
        btn_stop.pressed.connect(self._stop_agv_direction)

        # Altura consistente para la cruceta
        for b in [btn_strafe_l, btn_fwd, btn_strafe_r, btn_bwd, btn_left, btn_right, btn_stop]:
            b.setMinimumHeight(32)

        grid.addWidget(btn_strafe_l, 0, 0)
        grid.addWidget(btn_fwd, 0, 1)
        grid.addWidget(btn_strafe_r, 0, 2)
        grid.addWidget(btn_left, 1, 0)
        grid.addWidget(btn_stop, 1, 1)
        grid.addWidget(btn_right, 1, 2)
        grid.addWidget(btn_bwd, 2, 1)

        p_layout.addWidget(grp_drive)
        self.agv_diag_panel = AGVDiagnosticsPanel()
        self.agv_diag_panel.start_requested.connect(self.start_agv_diagnostics)
        self.agv_diag_panel.finish_requested.connect(self.finish_agv_diagnostics)
        self.agv_diag_panel.marker_requested.connect(lambda text: self._observe_agv('mark', text))
        self.agv_diag_panel.folder_requested.connect(self.open_agv_diagnostic_folder)
        p_layout.addWidget(self.agv_diag_panel)
        p_layout.addStretch()

        panel_scroll = QScrollArea()
        panel_scroll.setWidgetResizable(True)
        panel_scroll.setMinimumWidth(440)
        panel_scroll.setWidget(panel)
        layout.addWidget(panel_scroll, stretch=1)
        return tab

    def _create_arm_diag_tab(self):
        """Pestaña dedicada al diagnóstico del hombro NEMA 17, sensor AS5600 y rampas de servos."""
        tab = QWidget()
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(10, 10, 10, 10)

        self.arm_diag_panel = ArmDiagnosticsPanel()
        self.arm_diag_panel.start_requested.connect(self.start_arm_diagnostics)
        self.arm_diag_panel.finish_requested.connect(self.finish_arm_diagnostics)
        self.arm_diag_panel.marker_requested.connect(self.mark_arm_diagnostic)
        self.arm_diag_panel.folder_requested.connect(self.open_arm_diagnostic_folder)
        self.arm_diag_panel.servo_speed_changed.connect(self.set_servo_speed)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(self.arm_diag_panel)
        layout.addWidget(scroll)
        return tab

    def _create_agv_config_card(self):
        card = QGroupBox("PWM máximo del carrito")
        layout = QVBoxLayout(card)
        config = self._agv_config.requested
        self.lbl_agv_pwm_requested = QLabel()
        layout.addWidget(self.lbl_agv_pwm_requested)
        self.agv_pwm_slider = QSlider(Qt.Orientation.Horizontal)
        self.agv_pwm_slider.setAccessibleName("PWM máximo del carrito en porcentaje")
        self.agv_pwm_slider.setRange(0, 100)
        self.agv_pwm_slider.setSingleStep(1)
        self.agv_pwm_slider.setValue(config.percent)
        self.agv_pwm_slider.valueChanged.connect(self._update_agv_config_request)
        self.agv_pwm_slider.sliderReleased.connect(lambda: self._update_agv_config_request(resend=True))
        layout.addWidget(self.agv_pwm_slider)
        self.lbl_agv_pwm_confirmed = QLabel()
        self.lbl_agv_pwm_confirmed.setWordWrap(True)
        layout.addWidget(self.lbl_agv_pwm_confirmed)
        layout.addWidget(QLabel(f"Arranque progresivo: {config.ramp_ms} ms"))
        self.agv_correction_checkbox = QCheckBox("Aplicar corrección por encoders")
        self.agv_correction_checkbox.setChecked(config.correction)
        self.agv_correction_checkbox.toggled.connect(self._update_agv_config_request)
        layout.addWidget(self.agv_correction_checkbox)
        return card

    def _agv_direction_button(self, text, vx, vy, w):
        button = QPushButton(text)
        button.pressed.connect(lambda: self._start_agv_direction(button, vx, vy, w))
        button.released.connect(lambda: self._stop_agv_direction(button))
        return button

    def _start_agv_direction(self, button, vx, vy, w):
        if self._emergency_stopped:
            return
        self._agv_direction = button, vx, vy, w
        self.drive_agv(vx, w, vy=vy)

    def _stop_agv_direction(self, button=None):
        if button is not None and (self._agv_direction is None or button is not self._agv_direction[0]):
            return
        self._agv_direction = None
        self.drive_agv(0.0, 0.0)

    # =========================================================================
    # LÓGICA DE ACTUALIZACIÓN DEL ROBOT Y CINEMÁTICA
    # =========================================================================
    def _cancel_trajectory(self):
        self._trajectory_timer.stop()
        self._trajectory_path = []

    def _sync_cartesian_target(self):
        angles = [self.servos[k] for k in ('B', 'H', 'C', 'P', 'Y')]
        self.target_x, self.target_y, self.target_z, self.target_pitch = self.kin.get_ee_pose(*angles)
        self.target_roll = self.target_yaw = float(self.servos['Y'])

    def _apply_joint_values(self, values, cancel_trajectory=True, vision_command=False):
        """Valida el comando completo antes de actualizar estado, visor y hardware.

        El modelo conserva decimales; solo los sliders y el protocolo físico
        se cuantizan. Así los pequeños pasos del joystick sí se acumulan.
        """
        if self._emergency_stopped:
            return False
        if any(k not in JOINT_LIMITS or not math.isfinite(v) or
               not JOINT_LIMITS[k]['min'] <= v <= JOINT_LIMITS[k]['max']
               for k, v in values.items()):
            return False
        if not vision_command:
            self.cancel_vision_operation('Secuencia cancelada por control manual')
        elif self.is_hardware_connected:
            if not self.serial_manager or any(self.send_servo_command(k, v) is False for k, v in values.items()):
                return False
        if cancel_trajectory:
            self._cancel_trajectory()
        self.servos.update({k: float(v) for k, v in values.items()})
        for k, value in values.items():
            slider = self.joint_sliders[k]
            slider.blockSignals(True)
            slider.setValue(int(round(value)))
            slider.blockSignals(False)
            self.joint_labels[k].setText(f"{value:.1f}°")
            if not vision_command or not self.is_hardware_connected:
                self.send_servo_command(k, value)
        self._sync_cartesian_target()
        self.update_robot_state()
        if hasattr(self, 'arm_diagnostics'):
            self.arm_diagnostics.observe_intent(
                target_h=self.servos.get('H'),
                source='UI/IK',
                target_c=self.servos.get('C'),
                target_p=self.servos.get('P'),
                target_y=self.servos.get('Y'),
                target_g=self.servos.get('G')
            )
        return True

    def on_slider_changed(self, key, val, lbl_ref):
        """Actualiza el ángulo del servo y sincroniza el gemelo 3D."""
        if not self._apply_joint_values({key: val}):
            self.joint_sliders[key].blockSignals(True)
            self.joint_sliders[key].setValue(int(round(self.servos[key])))
            self.joint_sliders[key].blockSignals(False)

    def _z_reference_offset(self):
        """Retorna +ARM_BASE_Z_OFFSET (148 mm) si Z se mide desde el suelo, o 0.0 desde la base del brazo."""
        if hasattr(self, 'chk_z_from_floor') and self.chk_z_from_floor.isChecked():
            return float(ARM_BASE_Z_OFFSET)
        return 0.0

    def _on_z_reference_toggled(self, from_floor):
        """Actualiza rango y valor mostrado de Z al alternar entre Base del Brazo y Suelo."""
        z_offset = float(ARM_BASE_Z_OFFSET) if from_floor else 0.0
        self.spin_z.blockSignals(True)
        if from_floor:
            self.spin_z.setRange(0.0, 450.0 + float(ARM_BASE_Z_OFFSET))
        else:
            self.spin_z.setRange(-float(ARM_BASE_Z_OFFSET), 450.0)
        _, _, z_base, _ = self.kin.get_ee_pose(*(self.servos[k] for k in ('B', 'H', 'C', 'P', 'Y')))
        self.spin_z.setValue(z_base + z_offset)
        self.spin_z.blockSignals(False)

    def update_robot_state(self):
        """Calcula cinemática directa y actualiza los viewports 3D."""
        s1, s2, s3, s4, s5, s6 = [self.servos[k] for k in ['B', 'H', 'C', 'P', 'Y', 'G']]
        points = self.kin.forward_kinematics(s1, s2, s3, s4, s5)
        matrices = self.kin.get_dh_matrices(s1, s2, s3, s4, s5)
        x, y, z, pitch = self.kin.get_ee_pose(s1, s2, s3, s4, s5)
        z_suelo = z + float(ARM_BASE_Z_OFFSET)

        # Actualizar visores 3D en GPU con apertura calibrada (160° Cerrado, 35° Abierto)
        c_deg = getattr(self, 'gripper_closed_deg', GRIPPER_CLOSED_DEG)
        o_deg = getattr(self, 'gripper_open_deg', GRIPPER_OPEN_DEG)
        if abs(o_deg - c_deg) > 1e-3:
            norm_g = max(0.0, min(1.0, (s6 - c_deg) / (o_deg - c_deg)))
        else:
            norm_g = 0.0
        self.viewport_main.set_arm_state(points, matrices, norm_g)
        self.viewport_dual.set_arm_state(points, matrices, norm_g)

        # NOTA CLAVE: NO sobreescribir self.target_x, y, z aquí para evitar
        # que el redondeo de los servos destruya la acumulación continua del mando.
        # Solo actualizamos los SpinBoxes informativos y la etiqueta matemática:
        self.spin_x.blockSignals(True); self.spin_x.setValue(x); self.spin_x.blockSignals(False)
        self.spin_y.blockSignals(True); self.spin_y.setValue(y); self.spin_y.blockSignals(False)
        self.spin_z.blockSignals(True); self.spin_z.setValue(z + self._z_reference_offset()); self.spin_z.blockSignals(False)
        self.spin_pitch.blockSignals(True); self.spin_pitch.setValue(pitch); self.spin_pitch.blockSignals(False)
        self.spin_yaw.blockSignals(True); self.spin_yaw.setValue(s5); self.spin_yaw.blockSignals(False)

        ee_text = (
            f"X={x:.1f} | Y={y:.1f} mm\n"
            f"Z_base={z:.1f} | Z_suelo={z_suelo:.1f} mm\n"
            f"Pitch={pitch:.1f}° | Roll={s5:.1f}°"
        )
        if hasattr(self, 'lbl_math_ee'):
            self.lbl_math_ee.setText(ee_text)
        if hasattr(self, 'lbl_ik_joints'):
            self.lbl_ik_joints.setText(
                f"Ángulos (IK/FK): B={s1:.1f}° | H={s2:.1f}° | C={s3:.1f}° | P={s4:.1f}° | Y={s5:.1f}°"
            )
        if hasattr(self, 'lbl_joints_fk'):
            self.lbl_joints_fk.setText(
                f"FK: X={x:.1f} | Y={y:.1f} mm\nZ_base={z:.1f} | Z_suelo={z_suelo:.1f} mm | Pitch={pitch:.1f}°"
            )
        if hasattr(self, 'hero_math_banner'):
            self.hero_math_banner.setText(
                f"POSE DEL EFECTOR FINAL: X={x:.1f} mm | Y={y:.1f} mm | "
                f"Z_base={z:.1f} mm | Z_suelo={z_suelo:.1f} mm | Pitch={pitch:.1f}° | Roll={s5:.1f}°"
            )

        # Evaluar riesgo postural
        self.evaluate_posture_risk(s1, s2, s3, s4, s5)

    def evaluate_posture_risk(self, s1, s2, s3, s4, s5):
        """Calcula el riesgo de singularidad o proximidad a límites físicos."""
        risk = 0.0
        # Límites de articulación
        for s, k in zip([s1, s2, s3, s4, s5], ['B', 'H', 'C', 'P', 'Y']):
            l_min, l_max = JOINT_LIMITS[k]['min'], JOINT_LIMITS[k]['max']
            if s < l_min + 5: risk = max(risk, (l_min + 5 - s) / 5.0)
            if s > l_max - 5: risk = max(risk, (s - (l_max - 5)) / 5.0)

        risk_val = int(min(1.0, risk) * 100)
        self.bar_risk.setValue(risk_val)
        if hasattr(self, 'lbl_risk_val'):
            self.lbl_risk_val.setText(f"{risk_val}%")

        if risk_val > 70:
            self.bar_risk.setStyleSheet("QProgressBar::chunk { background-color: #C74B32; border-radius: 4px; }")
            if hasattr(self, 'lbl_risk_val'):
                self.lbl_risk_val.setStyleSheet("font-weight: bold; color: #C74B32; font-family: monospace;")
        elif risk_val > 35:
            self.bar_risk.setStyleSheet("QProgressBar::chunk { background-color: #D7B465; border-radius: 4px; }")
            if hasattr(self, 'lbl_risk_val'):
                self.lbl_risk_val.setStyleSheet("font-weight: bold; color: #D7B465; font-family: monospace;")
        else:
            self.bar_risk.setStyleSheet("QProgressBar::chunk { background-color: #2EAE4E; border-radius: 4px; }")
            if hasattr(self, 'lbl_risk_val'):
                self.lbl_risk_val.setStyleSheet("font-weight: bold; color: #2EAE4E; font-family: monospace;")

    def execute_direct_ik(self):
        """Calcula cinemática inversa iterativa para la pose deseada."""
        if self._emergency_stopped:
            return
        tx, ty = self.spin_x.value(), self.spin_y.value()
        tz = self.spin_z.value() - self._z_reference_offset()
        tp = self.spin_pitch.value()
        s1, s2, s3, s4 = [self.servos[k] for k in ['B', 'H', 'C', 'P']]

        angles = self.kin.inverse_kinematics_iterative(tx, ty, tz, tp, s1, s2, s3, s4)
        if angles:
            values = dict(zip(('B', 'H', 'C', 'P'), angles))
            values['Y'] = self.spin_yaw.value()
            self._apply_joint_values(values)
        else:
            QMessageBox.warning(self, "Inalcanzable", "No se puede alcanzar la posición con la orientación y los límites solicitados.")

    def execute_rrt_plan(self):
        """Planea y ejecuta una trayectoria sin colisiones con RRT."""
        if self._emergency_stopped:
            return
        tx, ty = self.spin_x.value(), self.spin_y.value()
        tz = self.spin_z.value() - self._z_reference_offset()
        tp = self.spin_pitch.value()
        s1, s2, s3, s4 = [self.servos[k] for k in ['B', 'H', 'C', 'P']]

        angles = self.kin.inverse_kinematics_iterative(tx, ty, tz, tp, s1, s2, s3, s4)
        if not angles:
            QMessageBox.warning(self, "Error RRT", "Pose objetivo fuera de alcance.")
            return

        start_conf = (s1, s2, s3, s4)
        goal_conf = tuple(angles)
        path = self.rrt.plan(start_conf, goal_conf)
        if path:
            self.animate_trajectory(path, roll=self.spin_yaw.value())
        else:
            QMessageBox.warning(self, "RRT Bloqueado", "No se encontró ruta libre de colisión.")

    def animate_trajectory(self, path, roll=None):
        """Reproduce suavemente la trayectoria planificada."""
        self.cancel_vision_operation('Secuencia cancelada por trayectoria manual')
        self._cancel_trajectory()
        if self._emergency_stopped:
            return
        if not path:
            return
        start_roll = self.servos['Y']
        goal_roll = start_roll if roll is None else roll
        if len(path) == 1:
            path = [path[0], path[0]]
        full_path = [(*conf, start_roll + (goal_roll - start_roll) * i / (len(path)-1))
                     for i, conf in enumerate(path)]
        self._trajectory_path = self.rrt.interpolate_path(full_path, joint_keys=('B', 'H', 'C', 'P', 'Y'))
        if self._trajectory_path:
            self._trajectory_timer.start()

    def _advance_trajectory(self):
        if self._emergency_stopped or not self._trajectory_path:
            self._cancel_trajectory()
            return
        conf = self._trajectory_path.pop(0)
        values = dict(zip(('B', 'H', 'C', 'P', 'Y'), conf))
        if not self._apply_joint_values(values, cancel_trajectory=False):
            self._cancel_trajectory()
        elif not self._trajectory_path:
            self._cancel_trajectory()

    def _apply_conf(self, conf):
        return self._apply_joint_values(dict(zip(('B', 'H', 'C', 'P'), conf)), cancel_trajectory=False)

    def go_home(self):
        """Regresa el brazo a la postura de inicio segura."""
        self._apply_joint_values({k: limit['init'] for k, limit in JOINT_LIMITS.items()})

    def toggle_gripper(self):
        """Alterna la garra entre los ángulos calibrados: Cerrado (160°) y Abierto (120°)."""
        closed_deg = float(getattr(self, 'gripper_closed_deg', GRIPPER_CLOSED_DEG))
        open_deg = float(getattr(self, 'gripper_open_deg', GRIPPER_OPEN_DEG))
        curr = float(self.servos.get('G', closed_deg))

        dist_closed = abs(curr - closed_deg)
        dist_open = abs(curr - open_deg)
        # Si está más cerca de cerrado, abrir; si está más cerca de abierto, cerrar
        new_val = open_deg if dist_closed <= dist_open else closed_deg
        if not self._apply_joint_values({'G': new_val}, cancel_trajectory=False):
            return

        is_open = (abs(new_val - open_deg) < abs(new_val - closed_deg))
        estado = "Abierta" if is_open else "Cerrada"
        col = "#22C55E" if is_open else "#C74B32"
        if hasattr(self, 'lbl_m2_gripper'):
            self.lbl_m2_gripper.setText(f"[ A ] Garra: {estado} ({int(round(new_val))}°)")
            self.lbl_m2_gripper.setStyleSheet(f"color: {col}; font-weight: bold;")
        self.update_robot_state()

    def set_gripper_deg(self, angle):
        """Mueve la garra a un ángulo angular específico (ej. 160° cerrado o 120° abierto)."""
        new_val = float(angle)
        if not self._apply_joint_values({'G': new_val}, cancel_trajectory=False):
            return
        closed_deg = float(getattr(self, 'gripper_closed_deg', GRIPPER_CLOSED_DEG))
        open_deg = float(getattr(self, 'gripper_open_deg', GRIPPER_OPEN_DEG))
        is_open = (abs(new_val - open_deg) < abs(new_val - closed_deg))
        estado = "Abierta" if is_open else "Cerrada"
        col = "#22C55E" if is_open else "#C74B32"
        if hasattr(self, 'lbl_m2_gripper'):
            self.lbl_m2_gripper.setText(f"[ A ] Garra: {estado} ({int(round(new_val))}°)")
            self.lbl_m2_gripper.setStyleSheet(f"color: {col}; font-weight: bold;")
        self.update_robot_state()

    def save_current_as_gripper_closed(self):
        """Fija la posición actual del slider de Garra como ángulo CERRADO y guarda en JSON."""
        val = float(self.servos.get('G', GRIPPER_CLOSED_DEG))
        self.gripper_closed_deg = val
        if hasattr(self, 'lbl_calib_closed'):
            self.lbl_calib_closed.setText(f"Cerrado: {int(round(val))}°")
        self._save_gripper_calibration_json()
        self.statusBar().showMessage(f"Garra: Ángulo Cerrado calibrado y guardado en {int(round(val))}°")

    def save_current_as_gripper_open(self):
        """Fija la posición actual del slider de Garra como ángulo ABIERTO y guarda en JSON."""
        val = float(self.servos.get('G', GRIPPER_OPEN_DEG))
        self.gripper_open_deg = val
        if hasattr(self, 'lbl_calib_open'):
            self.lbl_calib_open.setText(f"Abierto: {int(round(val))}°")
        self._save_gripper_calibration_json()
        self.statusBar().showMessage(f"Garra: Ángulo Abierto calibrado y guardado en {int(round(val))}°")

    def _save_gripper_calibration_json(self):
        """Persiste los límites de apertura/cierre de la garra en calibracion_brazo.json."""
        try:
            from pathlib import Path
            json_path = Path(__file__).resolve().parents[3] / 'calibracion_brazo.json'
            data = {}
            if json_path.exists():
                with open(json_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            data['gripper_limits'] = {
                'closed_deg': int(round(self.gripper_closed_deg)),
                'open_deg': int(round(self.gripper_open_deg))
            }
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4)
        except Exception as e:
            print(f"Error al guardar limites de garra en calibracion_brazo.json: {e}")

    # =========================================================================
    # SLOTS DE LOS MANDOS XBOX (RECIBIDOS DEL GAMEPAD WORKER)
    # =========================================================================
    @pyqtSlot(dict)
    def on_gamepad_telemetry(self, t):
        """Actualiza los indicadores de telemetría sin bloquear el render."""
        binding = (t.get('agv_slot', -1), t.get('arm_slot', -1))
        if self._vision_gamepad_binding is not None and binding != self._vision_gamepad_binding:
            self.cancel_vision_operation('Secuencia cancelada por cambio o desconexión de mandos')
        self._vision_gamepad_binding = binding
        self._observe_agv('observe_inputs', t)
        m1_conn = t.get("m1_connected", False)
        m2_conn = t.get("m2_connected", False)
        slot1 = t.get("agv_slot", -1)
        slot2 = t.get("arm_slot", -1)

        # Header Badges e Indicadores de Tarjetas
        if m1_conn and slot1 >= 0:
            self.badge_m1.setText(f"● Mando 1: Slot {slot1}")
            self.badge_m1.setStyleSheet("background-color: #FFFDFB; border: 1px solid #2EAE4E; border-radius: 12px; padding: 4px 10px; color: #2EAE4E; font-weight: bold; font-size: 11px;")
            self.lbl_m1_conn.setText(f"Slot {slot1}: Asignado a AGV")
            self.lbl_m1_conn.setStyleSheet("color: #2EAE4E; font-weight: bold;")
        else:
            self.badge_m1.setText("○ Mando 1: Inactivo")
            self.badge_m1.setStyleSheet("background-color: #FFFDFB; border: 1px solid #C74B32; border-radius: 12px; padding: 4px 10px; color: #C74B32; font-weight: bold; font-size: 11px;")
            self.lbl_m1_conn.setText("Sin mando asignado / Inactivo")
            self.lbl_m1_conn.setStyleSheet("color: #C74B32; font-weight: bold;")

        if m2_conn and slot2 >= 0:
            self.badge_m2.setText(f"● Mando 2: Slot {slot2}")
            self.badge_m2.setStyleSheet("background-color: #FFFDFB; border: 1px solid #2EAE4E; border-radius: 12px; padding: 4px 10px; color: #2EAE4E; font-weight: bold; font-size: 11px;")
            self.lbl_m2_conn.setText(f"Slot {slot2}: Asignado a Brazo")
            self.lbl_m2_conn.setStyleSheet("color: #2EAE4E; font-weight: bold;")
        else:
            self.badge_m2.setText("○ Mando 2: Inactivo")
            self.badge_m2.setStyleSheet("background-color: #FFFDFB; border: 1px solid #C74B32; border-radius: 12px; padding: 4px 10px; color: #C74B32; font-weight: bold; font-size: 11px;")
            self.lbl_m2_conn.setText("Sin mando asignado / Inactivo")
            self.lbl_m2_conn.setStyleSheet("color: #C74B32; font-weight: bold;")

        # Actualizar barras Mando 1
        rt, lt, steer = t.get("rt", 0.0), t.get("lt", 0.0), t.get("steer", 0.0)
        m1_rx = t.get("m1_rx", 0.0)
        self.bar_r2.setValue(int(rt * 100))
        self.bar_l2.setValue(int(lt * 100))
        self.lbl_r2.setText(f"R2 (Avanzar): {int(rt * 100)}%")
        self.lbl_l2.setText(f"L2 (Reversa): {int(lt * 100)}%")
        self.lbl_steer.setText(f"Giro (Stick Izq X): {steer:.2f}")
        if hasattr(self, 'lbl_m1_omni'):
            self.lbl_m1_omni.setText(f"Lateral (Stick Der X): {m1_rx:.2f}")

        # Sticks Mando 2
        lx, ly = t.get("m2_lx", 0.0), t.get("m2_ly", 0.0)
        rx, ry = t.get("m2_rx", 0.0), t.get("m2_ry", 0.0)
        self.lbl_m2_sticks.setText(f"Giro base: {lx:.2f} | Avance radial: {ly:.2f} | Altura: {ry:.2f}")

    @pyqtSlot(float, float, float, float, float)
    def on_agv_drive_cmd(self, v, w, rt, lt, steer):
        """Mueve el chasis móvil AGV según los comandos clásicos del Mando 1."""
        if self.gamepad_worker._needs_neutral or not self.gamepad_worker.inputs_enabled:
            v, w = 0.0, 0.0
        self.drive_agv(v, w)

    @pyqtSlot(float, float, float)
    def on_agv_omni_cmd(self, vx, vy, w):
        """RT/LT avance, stick izquierdo giro, stick derecho lateral."""
        if self.gamepad_worker._needs_neutral or not self.gamepad_worker.inputs_enabled:
            self._agv_direction = None
            vx, vy, w = 0.0, 0.0, 0.0
        if self._agv_direction:
            button, gui_vx, gui_vy, gui_w = self._agv_direction
            if any((vx, vy, w)) or not button.isDown() or not button.isVisible() or not self.isActiveWindow():
                self._agv_direction = None
            else:
                vx, vy, w = gui_vx, gui_vy, gui_w
        self.drive_agv(vx, w, vy=vy)

    def _arm_gamepad_ready(self):
        return (self.arm_authorized and not self._emergency_stopped and
                self.gamepad_worker.inputs_enabled and not self.gamepad_worker._needs_neutral)

    @pyqtSlot()
    def on_arm_gripper_cmd(self):
        if self._arm_gamepad_ready():
            self.toggle_gripper()

    @pyqtSlot(float)
    def on_arm_gripper_jog(self, delta):
        """Apertura (L1/LB) y cierre (R1/RB) continuo de la garra."""
        if not self._arm_gamepad_ready():
            return
        curr = float(self.servos.get('G', GRIPPER_CLOSED_DEG))
        limits = JOINT_LIMITS.get('G', {'min': 0, 'max': 180})
        new_val = max(float(limits['min']), min(float(limits['max']), curr + delta))
        if abs(new_val - curr) < 0.1:
            return
        if not self._apply_joint_values({'G': new_val}, cancel_trajectory=False):
            return
        if hasattr(self, 'lbl_m2_gripper'):
            estado = "Cerrando" if delta > 0 else "Abriendo"
            col = "#C74B32" if delta > 0 else "#2EAE4E"
            self.lbl_m2_gripper.setText(f"[ L1/R1 ] Garra: {estado} ({int(round(new_val))}°)")
            self.lbl_m2_gripper.setStyleSheet(f"color: {col}; font-weight: bold;")
        self.update_robot_state()

    @pyqtSlot()
    def on_arm_home_cmd(self):
        if self._arm_gamepad_ready():
            self.go_home()

    @pyqtSlot(float, float, float)
    def on_arm_cartesian_cmd(self, dx, dy, dz):
        """API de desplazamiento XYZ global; el stick usa on_arm_jog_cmd."""
        if not self._arm_gamepad_ready():
            return
        self.cancel_vision_operation('Secuencia cancelada por mando del brazo')
        self._cancel_trajectory()
        current = tuple(self.servos[k] for k in ('B', 'H', 'C', 'P'))
        angles = self.kin.inverse_kinematics_jog(current, dx, dy, dz)
        if angles:
            self._apply_joint_values(dict(zip(('B', 'H', 'C', 'P'), angles)))

    @pyqtSlot(float, float, float)
    def on_arm_jog_cmd(self, radial_mm, base_deg, dz_mm):
        if not self._arm_gamepad_ready():
            return
        self.cancel_vision_operation('Secuencia cancelada por mando del brazo')
        self._cancel_trajectory()
        current = tuple(self.servos[k] for k in ('B', 'H', 'C', 'P'))
        angles = self.kin.inverse_kinematics_jog_local(current, radial_mm, base_deg, dz_mm)
        if angles is not None:
            self._apply_joint_values(dict(zip(('B', 'H', 'C', 'P'), angles)))

    @pyqtSlot(int, int)
    def on_arm_wrist_cmd(self, d_pitch, d_yaw):
        """D-Pad: servo P relativo al antebrazo y Roll Y, sin resolver otra IK."""
        if not self._arm_gamepad_ready():
            return
        values = {k: max(JOINT_LIMITS[k]['min'], min(JOINT_LIMITS[k]['max'], self.servos[k] + delta))
                  for k, delta in (('P', d_pitch), ('Y', d_yaw)) if delta}
        if values:
            self._apply_joint_values(values)

        self.lbl_m2_dpad.setText(f"[ D-Pad ] Pitch: {self.target_pitch:.1f}° | Roll: {self.servos['Y']}° (Izq 0° / Der 180°)")

    @pyqtSlot(bool)
    def on_arm_auth_changed(self, authorized):
        """Actualiza indicadores de autorización maestra."""
        self.arm_authorized = authorized
        if not authorized:
            self.cancel_vision_operation('Secuencia cancelada: permiso del brazo retirado', all_tasks=True)
            self._cancel_trajectory()
        if authorized:
            self.lbl_m1_auth.setText("[ X ] PERMISO BRAZO: HABILITADO")
            self.lbl_m1_auth.setStyleSheet("background-color: #FDF5EE; border: 1px solid #2EAE4E; padding: 6px; border-radius: 6px; color: #2EAE4E; font-weight: bold;")
            self.lbl_m2_gate.setText("ESTADO: HABILITADO PARA OPERAR")
            self.lbl_m2_gate.setStyleSheet("color: #2EAE4E; font-weight: bold;")
        else:
            self.lbl_m1_auth.setText("[ X ] PERMISO BRAZO: BLOQUEADO")
            self.lbl_m1_auth.setStyleSheet("background-color: #FDF5EE; border: 1px solid #C74B32; padding: 6px; border-radius: 6px; color: #C74B32; font-weight: bold;")
            self.lbl_m2_gate.setText("ESTADO: BLOQUEADO POR MANDO 1")
            self.lbl_m2_gate.setStyleSheet("color: #C74B32; font-weight: bold;")

    @pyqtSlot()
    def on_vision_pick_requested(self):
        """Ruta disparada por botón A de Mando 1."""
        self.execute_autonomous_pick()

    # =========================================================================
    # NAVEGACIÓN Y ODOMETRÍA DEL AGV
    # =========================================================================
    def _update_agv_config_request(self, *_signal_value, resend=False):
        config = AGVDriveConfig(self.agv_pwm_slider.value(), self._agv_config.requested.ramp_ms,
                                self.agv_correction_checkbox.isChecked())
        self._agv_config.request(config, resend=resend)
        self._observe_agv('observe_config_request', config.percent, config.ramp_ms, config.correction)
        self.lbl_agv_pwm_requested.setText(f"PWM máximo: {config.percent}% — {config.ceiling}/255 solicitado")
        self._refresh_agv_config_status()
        self._send_due_agv_config()

    def _refresh_agv_config_status(self):
        reported = self._agv_config.reported()
        if not self.is_hardware_connected:
            text = "Simulación · velocidad estimada"
        elif reported is None:
            text = "Sin confirmación del ESP32 · revisa el enlace o la versión del receptor"
        else:
            correction = "encoders activos" if reported.correction else "corrección desactivada"
            text = f"Confirmado por ESP32: {reported.percent}% — {reported.ceiling}/255 · {reported.ramp_ms} ms · {correction}"
            if reported != self._agv_config.requested:
                text += " · cambio pendiente"
        if self.lbl_agv_pwm_confirmed.text() != text:
            self.lbl_agv_pwm_confirmed.setText(text)

    def _send_due_agv_config(self):
        if self.is_hardware_connected and self.serial_manager:
            attempt = self._agv_config.send_due(self.serial_manager)
            if attempt is not None:
                self._observe_agv('event', 'envio_config_pwm', attempt)

    def _send_agv_hardware(self, percentages):
        """Delega el envío de la orden ya calculada al enlace del carrito."""
        if not self.is_hardware_connected or not self.serial_manager:
            return
        if self._emergency_stopped and percentages != (0, 0, 0):
            return
        self._agv_sender.send(self.serial_manager, percentages, diagnostics=self.agv_diagnostics.recording)
        self._observe_agv('observe_send', self._agv_sender.last_attempt)

    def drive_agv(self, v, w, dt=None, vy=0.0, send_hardware=True):
        """Calcula cinemática inversa Mecanum y actualiza odometría, visores y ESP32."""
        if any((v, vy, w)):
            self._last_agv_motion_at = time.monotonic()
            self.cancel_vision_operation('Secuencia cancelada por movimiento del carrito')
        if self._emergency_stopped and (v != 0 or vy != 0 or w != 0):
            return
        now = time.monotonic()
        if dt is None:
            dt = (1.0 / 60.0 if self._last_agv_update_ts is None else
                  max(0.0, min(0.05, now - self._last_agv_update_ts)))
        self._last_agv_update_ts = now
        command = self.rover.command_holonomic(v, vy, w, ROVER_MAX_LINEAR_SPEED)
        self._observe_agv('observe_intent', v, vy, w, command.percentages)
        limit = self._agv_config.requested
        wheels = self._agv_estimate.step(command.wheel_speeds, ROVER_MAX_LINEAR_SPEED / self.rover.r,
                                         limit.percent, limit.ramp_ms, dt)
        pose = self.rover.update_odometry_holonomic(
            wheels['FL'], wheels['FR'], wheels['RL'], wheels['RR'], dt=dt
        )

        # Enviar pose a los viewports 3D y mapa 2D
        self.viewport_main.set_agv_pose(pose.x, pose.y, pose.theta)
        self.viewport_dual.set_agv_pose(pose.x, pose.y, pose.theta)
        if hasattr(self, 'arena_2d'):
            self.arena_2d.set_pose(
                pose.x, pose.y, pose.theta,
                wheels['FL'], wheels['FR'], wheels['RL'], wheels['RR']
            )

        # Actualizar etiquetas
        self.lbl_agv_pos.setText(f"Posición: X={pose.x:.1f} mm | Y={pose.y:.1f} mm | θ={pose.theta_deg:.1f}°")
        self.lbl_agv_vels.setText(
            f"Estimación Mecanum: FL={wheels['FL']:.1f} FR={wheels['FR']:.1f} "
            f"RL={wheels['RL']:.1f} RR={wheels['RR']:.1f} rad/s"
        )
        if send_hardware:
            self._send_agv_hardware(command.percentages)

    def reset_agv_odometry(self):
        """Reinicia la pose a la Zona de Despliegue oficial IMEC4410 (250, 250, 90°)."""
        self.rover.reset_odometry(250.0, 250.0, math.pi / 2.0)
        if hasattr(self, 'viewport_main'):
            self.viewport_main.agv_trail.clear()
            self.viewport_main.set_agv_pose(250.0, 250.0, math.pi / 2.0)
        if hasattr(self, 'viewport_dual'):
            self.viewport_dual.agv_trail.clear()
            self.viewport_dual.set_agv_pose(250.0, 250.0, math.pi / 2.0)
        if hasattr(self, 'arena_2d'):
            self.arena_2d.reset_trail()
            self.arena_2d.set_pose(250.0, 250.0, math.pi / 2.0, 0.0, 0.0, 0.0, 0.0)
        if hasattr(self, 'lbl_agv_pos'):
            self.lbl_agv_pos.setText("Posición: X=250.0 mm | Y=250.0 mm | θ=90.0°")
        self.drive_agv(0.0, 0.0, dt=0.0, send_hardware=False)
        self._last_agv_update_ts = None

    def _observe_agv(self, method, *args):
        """Un error del observador no debe interrumpir ninguna orden del control."""
        try:
            return getattr(self.agv_diagnostics, method)(*args)
        except Exception as exc:
            self._agv_diag_error = f'{type(exc).__name__}: {exc}'
            return None

    def start_agv_diagnostics(self):
        try:
            config = self._agv_config.requested
            self._observe_agv('observe_config_request', config.percent, config.ramp_ms, config.correction)
            self.agv_diagnostics.start()
            self._agv_diag_error = ''
            self._last_agv_diag_request = float('-inf')
        except Exception as exc:
            self._agv_diag_error = str(exc)
        self._refresh_agv_diagnostics()

    def finish_agv_diagnostics(self):
        self._observe_agv('stop')
        if self.is_hardware_connected and self.serial_manager:
            self._agv_sender.configure_diagnostics(self.serial_manager, False)
        self.agv_diag_panel.refresh(self.agv_diagnostics, self._agv_diag_error)

    def _refresh_agv_diagnostics(self):
        self._refresh_agv_config_status()
        now = time.monotonic()
        last = self.agv_diagnostics.last_extended_at
        # Reintentar la petición de telemetría perdida; jamás condiciona el mando.
        if (self.agv_diagnostics.recording and self.is_hardware_connected and self.serial_manager and
                (last is None or now - last > 1.0) and now - self._last_agv_diag_request >= 2.0):
            self._last_agv_diag_request = now
            self._agv_sender.configure_diagnostics(self.serial_manager, True)
        self.agv_diag_panel.refresh(self.agv_diagnostics, self._agv_diag_error)

    def open_agv_diagnostic_folder(self):
        if self.agv_diagnostics.writer:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.agv_diagnostics.writer.folder)))

    def start_arm_diagnostics(self):
        folder = self.arm_diagnostics.start_session()
        self.statusBar().showMessage(f"Diagnóstico de brazo iniciado: {folder.name}")
        self._refresh_arm_diagnostics()

    def finish_arm_diagnostics(self):
        folder = self.arm_diagnostics.stop_session()
        if folder:
            self.statusBar().showMessage(f"Diagnóstico de brazo guardado con informe y gráficas: {folder.name}")
        self._refresh_arm_diagnostics()

    def mark_arm_diagnostic(self, label: str):
        self.arm_diagnostics.mark_event(label)
        self.statusBar().showMessage(f"Marca registrada en diagnóstico de brazo: {label}")

    def open_arm_diagnostic_folder(self):
        if self.arm_diagnostics.writer and self.arm_diagnostics.writer.folder.exists():
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.arm_diagnostics.writer.folder)))

    def set_servo_speed(self, speed_deg_s: float):
        if self.is_hardware_connected and self.serial_manager:
            cmd = f"SERVO_SPEED:{speed_deg_s:.1f}\n"
            self.serial_manager.send_raw(cmd)
            self.statusBar().showMessage(f"Velocidad de rampa enviada al firmware: {speed_deg_s:.1f} °/s")

    def _refresh_arm_diagnostics(self):
        if hasattr(self, 'arm_diag_panel') and hasattr(self, 'arm_diagnostics'):
            self.arm_diag_panel.refresh(self.arm_diagnostics)

    # =========================================================================
    # COMUNICACIÓN SERIAL HARDWARE (ESP32 / ARDUINO)
    # =========================================================================
    def refresh_com_ports(self):
        """Escanea y actualiza los puertos COM disponibles en Windows."""
        try:
            ports = [p.device for p in serial.tools.list_ports.comports()]
        except Exception:
            ports = []

        curr = self.combo_ports.currentText().strip() if hasattr(self, 'combo_ports') else ""
        self.combo_ports.blockSignals(True)
        self.combo_ports.clear()

        if not ports:
            self.combo_ports.addItem(SERIAL_PORT)
        else:
            for p in ports:
                self.combo_ports.addItem(p)

        # Preseleccionar el puerto activo anterior, o el configurado, o el primero
        idx = self.combo_ports.findText(curr)
        if idx >= 0:
            self.combo_ports.setCurrentIndex(idx)
        else:
            idx_cfg = self.combo_ports.findText(SERIAL_PORT)
            if idx_cfg >= 0:
                self.combo_ports.setCurrentIndex(idx_cfg)
            else:
                self.combo_ports.setCurrentIndex(0)
        self.combo_ports.blockSignals(False)

    def toggle_hardware_connection(self):
        """Abre o cierra el puerto serie usando el puerto seleccionado en el combo."""
        self.cancel_vision_operation('Secuencia cancelada por cambio de conexión', all_tasks=True)
        self._shoulder_feedback = None
        if not self.is_hardware_connected:
            port = self.combo_ports.currentText().strip() if hasattr(self, 'combo_ports') and self.combo_ports.currentText().strip() else SERIAL_PORT
            try:
                self.serial_manager = SerialManager(port, BAUD_RATE)
                if self.serial_manager.arduino:
                    self.is_hardware_connected = True
                    self._agv_sender.stop(self.serial_manager)
                    self._agv_config.reset_connection()
                    self._send_due_agv_config()
                    self._refresh_agv_config_status()
                    self.gamepad_worker._needs_neutral = True
                    self.combo_ports.setEnabled(False)
                    self.btn_refresh_ports.setEnabled(False)
                    self.btn_hw_connect.setText("🔌 Desconectar HW")
                    self.btn_hw_connect.setStyleSheet("background-color: #2EAE4E; color: #FFFFFF; border: 1px solid #2EAE4E; border-radius: 14px; padding: 4px 14px; font-weight: bold; font-size: 11px;")
                    for k, val in self.servos.items():
                        if k != 'H':  # El hombro mantiene su postura actual segura hasta comando explícito
                            self.send_servo_command(k, val)
                else:
                    QMessageBox.critical(self, "Error Serial", f"No se pudo conectar a {port}.\n\nVerifica que esté enchufado y que el Monitor Serial de Arduino IDE esté cerrado.")
            except Exception as e:
                QMessageBox.critical(self, "Error de Conexión", str(e))
        else:
            if self.serial_manager:
                self._agv_sender.stop(self.serial_manager)
                self.serial_manager.close()
            self.is_hardware_connected = False
            self._agv_config.reset_connection()
            self._refresh_agv_config_status()
            self.combo_ports.setEnabled(True)
            self.btn_refresh_ports.setEnabled(True)
            self.btn_hw_connect.setText("🔌 Conectar Hardware")
            self.btn_hw_connect.setStyleSheet("background-color: #F5EBE1; color: #3D2E28; border: 1px solid #EBDCD0; border-radius: 14px; padding: 4px 14px; font-weight: bold; font-size: 11px;")

    def set_preset_pose(self, h, c, p, y=90):
        """Mueve de forma coordinada Hombro, Codo, Pitch y Roll a una postura clave de calibración (Roll centrado en 90°)."""
        self._apply_joint_values({'H': h, 'C': c, 'P': p, 'Y': y})

    def angle_to_hardware_pwm(self, motor_id, angle):
        """Compatibilidad: servos a PWM; steppers a objetivo angular del firmware."""
        return joint_to_hardware(motor_id, angle)

    def send_servo_command(self, motor_id, angle):
        """Envía el comando por el puerto serie si está conectado con mapeo de calibración."""
        if self._emergency_stopped or motor_id not in JOINT_LIMITS or not math.isfinite(angle):
            return False
        if not JOINT_LIMITS[motor_id]['min'] <= angle <= JOINT_LIMITS[motor_id]['max']:
            return False
        hw_val = self.angle_to_hardware_pwm(motor_id, angle)
        if self.is_hardware_connected and self.serial_manager:
            return self.serial_manager.send_command(motor_id, hw_val)
        return True  # Simulación: no implica confirmación de llegada física.

    def toggle_steppers_power(self):
        """Alterna la energización de los motores a pasos para mover el brazo con la mano."""
        if self._emergency_stopped:
            return
        self.cancel_vision_operation('Secuencia cancelada por cambio de potencia de motores', all_tasks=True)
        self.steppers_energized = not self.steppers_energized
        if self.steppers_energized and self.is_hardware_connected:
            self._sync_shoulder_feedback(self._last_valid_shoulder_angle)
        if self.is_hardware_connected and self.serial_manager:
            cmd = "STEP_EN:1\n" if self.steppers_energized else "STEP_EN:0\n"
            self.serial_manager.send_raw(cmd)
        if self.steppers_energized:
            self.btn_stepper_power.setText("⚡ Desenergizar (Mover con la mano)")
            self.btn_stepper_power.setStyleSheet("")
        else:
            self.btn_stepper_power.setText("⚡ Energizar Motores (Fijar)")
            self.btn_stepper_power.setStyleSheet("background-color: #C75F41; color: #FFFFFF; font-weight: bold;")

    def jog_hombro_deg(self, delta):
        """Ajuste de precisión en grados para el Hombro."""
        new_val = max(0, min(180, self.servos['H'] + int(delta)))
        self._apply_joint_values({'H': new_val})

    def set_current_as_home(self):
        """Fija la postura física actual del Hombro (90.0°) y Base (0.0°) como Home en NVS y JSON."""
        self.cancel_vision_operation('Secuencia cancelada por calibración Home', all_tasks=True)
        if self._emergency_stopped:
            return
        self._cancel_trajectory()
        if not self.is_hardware_connected or not self.serial_manager:
            self.statusBar().showMessage("Conecta el ESP32 para calibrar el sensor del hombro y base.")
            return
        self.gamepad_worker.set_inputs_enabled(False)
        self._home_calibration_pending = bool(self.serial_manager.send_raw("SET_HOME\n"))
        self.gamepad_worker.set_inputs_enabled(True)
        self.statusBar().showMessage("Esperando confirmación del ESP32 para guardar Home de Base y Hombro en NVS y JSON.")

    def save_home_calibration_to_json(self, h_offset=None, b_offset=None):
        """Persiste los offsets de Home del Hombro y de la Base en calibracion_brazo.json."""
        try:
            from pathlib import Path
            json_path = Path(__file__).resolve().parents[3] / 'calibracion_brazo.json'
            data = {}
            if json_path.exists():
                with open(json_path, 'r', encoding='utf-8') as f:
                    data = json.load(f)
            if 'home_calibration' not in data:
                data['home_calibration'] = {
                    'base_zero_deg': 0.0,
                    'hombro_zero_deg': 90.0,
                    'base_offset_raw': 0.0,
                    'hombro_offset_raw': 0.0,
                    'is_calibrated': False
                }
            if h_offset is not None:
                data['home_calibration']['hombro_offset_raw'] = round(float(h_offset), 2)
            if b_offset is not None:
                data['home_calibration']['base_offset_raw'] = round(float(b_offset), 2)
            data['home_calibration']['is_calibrated'] = True
            with open(json_path, 'w', encoding='utf-8') as f:
                json.dump(data, f, indent=4)
            return True
        except Exception as e:
            print(f"Error al guardar calibracion_brazo.json: {e}")
            return False

    def _sync_shoulder_feedback(self, angle):
        limits = JOINT_LIMITS['H']
        if angle is None or not limits['min'] - 2 <= angle <= limits['max'] + 2:
            return False
        self.servos['H'] = max(limits['min'], min(limits['max'], angle))
        self.joint_sliders['H'].blockSignals(True)
        self.joint_sliders['H'].setValue(int(round(self.servos['H'])))
        self.joint_sliders['H'].blockSignals(False)
        self.joint_labels['H'].setText(f"{self.servos['H']:.1f}°")
        self._sync_cartesian_target()
        self.update_robot_state()
        if hasattr(self, 'arm_diagnostics'):
            self.arm_diagnostics.observe_intent(
                target_h=self.servos.get('H'),
                source='UI/IK',
                target_c=self.servos.get('C'),
                target_p=self.servos.get('P'),
                target_y=self.servos.get('Y'),
                target_g=self.servos.get('G')
            )
        return True

    def invert_hombro_dir(self):
        """Invierte la dirección del motor del hombro en el firmware ESP32."""
        if self._emergency_stopped or self.steppers_energized:
            self.statusBar().showMessage("Operación avanzada: requiere steppers desenergizados; el perfil del PC ya corrige el sentido.")
            return
        if self.is_hardware_connected and self.serial_manager:
            self.serial_manager.send_raw("INV_DIR\n")
            self.statusBar().showMessage("Inversión de lazo solicitada al firmware; esperar confirmación.")

    def poll_serial_telemetry(self):
        """Lee líneas de telemetría periódicas del ESP32 sin bloquear."""
        if self.is_hardware_connected and self.serial_manager:
            lines = self.serial_manager.read_incoming_lines()
            for line in lines:
                sample = self._observe_agv('feed_line', line)
                config_ack = parse_config_ack(line)
                if config_ack:
                    self._agv_config.receive(*config_ack)
                    self._refresh_agv_config_status()
                    continue
                if sample and sample['source'] == 'D3':
                    self._agv_config.receive(AGVDriveConfig(sample['applied_limit_pct'], sample['ramp_ms'],
                                                           bool(sample['encoder_correction'])), sample['boot_id'])
                    self._refresh_agv_config_status()
                if (line.startswith('OK:HOME_SAVED_NVS:') or line.startswith('OK:HOME_BASE_SAVED_NVS:') or line.startswith('OK:HOME_HOMBRO_SAVED_NVS:')) and self._home_calibration_pending:
                    self._home_calibration_pending = False
                    self._last_valid_shoulder_angle = 90.0
                    self._shoulder_sensor_fault = False
                    self._sync_shoulder_feedback(90.0)

                    # Parsear offsets para guardar en calibracion_brazo.json
                    h_off, b_off = None, None
                    for token in line.split(':'):
                        if token.startswith('H_OFF='):
                            try: h_off = float(token.split('=')[1])
                            except Exception: pass
                        elif token.startswith('B_OFF='):
                            try: b_off = float(token.split('=')[1])
                            except Exception: pass
                        elif line.startswith('OK:HOME_BASE_SAVED_NVS:') and token.startswith('OFFSET='):
                            try: b_off = float(token.split('=')[1])
                            except Exception: pass
                        elif line.startswith('OK:HOME_HOMBRO_SAVED_NVS:') and token.startswith('OFFSET='):
                            try: h_off = float(token.split('=')[1])
                            except Exception: pass
                    self.save_home_calibration_to_json(h_offset=h_off, b_offset=b_off)
                    self.statusBar().showMessage("Home de Hombro (90°) y Base (0°) confirmado y guardado en calibracion_brazo.json.")
                    continue
                if line.startswith('OK:INVERT_DIR='):
                    self.statusBar().showMessage(f"ESP32 confirmó inversión de motor/encoder: {line.split('=',1)[1]}")
                    continue
                if line.startswith('TEL:AGV:'):
                    if hasattr(self, 'lbl_agv_hw_tel') and not line.startswith(('TEL:AGV:D2:', 'TEL:AGV:D3:')):
                        self.lbl_agv_hw_tel.setText(f"HW AGV: {line[8:]}")
                    continue
                if line.startswith('ERR:'):
                    if line.startswith('ERR:HOME:'):
                        self._home_calibration_pending = False
                    self.statusBar().showMessage(f"ESP32: {line}")
                    continue
                if line.startswith('TEL:ARM:'):
                    if hasattr(self, 'arm_diagnostics'):
                        arm_sample = self.arm_diagnostics.observe_line(line)
                        if arm_sample:
                            calib_deg = arm_sample.get('actual_h')
                            target_deg = float(arm_sample.get('target_h', 0.0))
                            mag_status = arm_sample.get('mag_status', 0)
                            fault_str = arm_sample.get('fault', 'None')
                            valid = (mag_status == 1)
                            if valid and calib_deg is not None and -2 <= calib_deg <= 182:
                                self._last_valid_shoulder_angle = calib_deg
                            if hasattr(self, 'lbl_as5600_status') and calib_deg is not None:
                                mag_str = {0: 'SIN IMÁN', 1: 'OK', 2: 'DÉBIL', 3: 'FUERTE'}.get(mag_status, 'DESCONOCIDO')
                                color = '#2EAE4E' if valid and mag_status == 1 else ('#D7B465' if valid else '#C74B32')
                                txt = f"Hombro Real: {calib_deg:.1f}° | Objetivo: {target_deg:.1f}° | Imán: {mag_str}"
                                if fault_str != 'None':
                                    txt += f" | FALLA: {fault_str}"
                                self.lbl_as5600_status.setText(txt)
                                self.lbl_as5600_status.setStyleSheet(f"font-family: monospace; font-size: 11px; color: {color}; font-weight: bold;")
                    continue
                if line.startswith("TEL:H:"):
                    if hasattr(self, 'arm_diagnostics'):
                        self.arm_diagnostics.observe_line(line)
                    # Formato: TEL:H:<calibDeg>:T:<targetDeg>:M:<magStatus>:...:B:<baseDeg>:...
                    try:
                        parts = line.split(":")
                        fields = dict(zip(parts[1::2], parts[2::2]))
                        calib_deg = joint_from_hardware('H', float(fields['H']))
                        target_deg = joint_from_hardware('H', float(fields['T']))
                        mag_status = int(fields['M'])
                        valid = fields.get('VALID', '1' if mag_status else '0') == '1'
                        calibrated = fields.get('CALIB', '1') == '1'
                        self._shoulder_feedback = ShoulderFeedback(calib_deg, target_deg,
                            valid and -2 <= calib_deg <= 182, calibrated, time.monotonic())
                        self._shoulder_sensor_fault = False
                        if valid and -2 <= calib_deg <= 182:
                            self._last_valid_shoulder_angle = calib_deg
                        mag_str = {0: 'SIN IMÁN', 1: 'OK', 2: 'DÉBIL', 3: 'FUERTE'}.get(mag_status, 'DESCONOCIDO')
                        color = '#2EAE4E' if valid and mag_status == 1 else ('#D7B465' if valid else '#C74B32')

                        base_info = ""
                        if 'B' in fields:
                            try:
                                base_deg = float(fields['B'])
                                mag_b = int(fields.get('MB', '0'))
                                mag_str_b = {0: 'SIN IMÁN', 1: 'OK', 2: 'DÉBIL', 3: 'FUERTE'}.get(mag_b, 'DESCONOCIDO')
                                base_info = f" | Base: {base_deg:.1f}° [{mag_str_b}]"
                            except Exception:
                                pass

                        if valid:
                            text = f"Hombro Real: {calib_deg:.1f}° | Objetivo: {target_deg:.1f}° | Imán: {mag_str}{base_info}"
                            if not calibrated:
                                text += "\nFalta calibrar Home (90°)."
                        else:
                            text = f"Hombro Real: {calib_deg:.1f}° | Respaldo abierto | Imán: {mag_str}{base_info}"
                        if hasattr(self, 'lbl_as5600_status'):
                            self.lbl_as5600_status.setText(text)
                            self.lbl_as5600_status.setStyleSheet(f"font-family: monospace; font-size: 11px; color: {color}; font-weight: bold;")
                    except Exception:
                        pass

    # =========================================================================
    # VISIÓN ARTIFICIAL Y PICK & PLACE
    # =========================================================================
    def toggle_camera(self):
        """La captura y OpenCV viven en VisionWorker, no en el hilo de widgets."""
        if self._vision_worker is not None:
            self.cancel_vision_operation('Cámara cerrada por el operador', all_tasks=True)
            return
        self._start_vision_task('preview')

    @pyqtSlot(QImage)
    def update_camera_frame(self, image):
        if image.isNull():
            self.lbl_cam_view.setText('Sin imagen reciente de la cámara')
            self._vision_panel.reset_detections()
            return
        self._vision_panel.show_resolution(image.width(), image.height())
        self.lbl_cam_view.setPixmap(QPixmap.fromImage(image).scaled(
            self.lbl_cam_view.size(), Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation))

    def _vision_report(self, text):
        self.lbl_detect_status.setText(text)
        self.lbl_m1_pick.setText('[ A ] Visión: ' + text.split('\n')[0][:100])
        self.statusBar().showMessage(text, 8000)

    def _refresh_vision_controls(self):
        vision_busy = self._vision_worker is not None or self._vision_pick.active
        busy = vision_busy or self._photo_upload_worker is not None
        for widget in (self.vision_source, self.vision_width, self.vision_height, self.vision_scene_path,
                       self.vision_calibration_path, self.vision_calibration_pattern,
                       self.vision_pitch, self.vision_clearance, self.vision_lift, self.btn_load_scene,
                       self.btn_load_camera_calibration, self.btn_vision_calib, self.btn_vision_pick,
                       self.btn_save_vision_settings, self.btn_save_vision_base):
            widget.setEnabled(not busy)
        for field in self._vision_panel.base_fields.values():
            field.setEnabled(not busy)
        chessboard = self.vision_calibration_pattern.currentData() == 'chessboard'
        for widget in (self.vision_columns, self.vision_rows, self.vision_square_mm):
            widget.setEnabled(not busy and chessboard)
        self.btn_toggle_cam.setEnabled(not busy or self._vision_mode == 'preview')
        self.btn_toggle_cam.setText('⏹️ Cerrar cámara' if self._vision_mode == 'preview' else '▶️ Iniciar Cámara')
        self.btn_vision_photo.setEnabled(self._vision_mode == 'preview' and self._vision_worker is not None)
        self.btn_vision_photo_folder.setEnabled(not busy)
        self.btn_vision_upload.setEnabled(not busy and any(Path(self.vision_photo_folder.text()).glob('*.png')))
        self.btn_vision_cancel.setEnabled(vision_busy)
        self._vision_panel.show_camera_state(self._vision_worker is not None and self._vision_mode in ('preview', 'scan'))

    def _vision_settings(self):
        return {'camera_source': parse_camera_source(self.vision_source.text()),
                'width': self.vision_width.value(), 'height': self.vision_height.value(),
                'scene_path': self.vision_scene_path.text(),
                'calibration_path': self.vision_calibration_path.text(),
                'photo_folder': self.vision_photo_folder.text(),
                'initial_joints': dict(self.servos), 'hardware': self.is_hardware_connected,
                'pitch_deg': self.vision_pitch.value(), 'clearance_mm': self.vision_clearance.value(),
                'lift_mm': self.vision_lift.value(),
                'obstacles': [{'center': list(o['center']), 'radius': o['radius']} for o in self.col.obstacles]}

    def _start_vision_task(self, mode, settings=None):
        if self._closing or self._vision_worker is not None or self._vision_pick.active or self._photo_upload_worker is not None:
            return False
        try:
            settings = self._vision_settings() if settings is None else settings
            self._vision_generation += 1
            token = self._vision_generation
            worker = VisionWorker(mode, settings, self)
            self._vision_worker, self._vision_mode = worker, mode
            def current(callback):
                return lambda value: callback(value) if token == self._vision_generation and not self._closing else None
            worker.image_ready.connect(current(self.update_camera_frame))
            worker.detection_changed.connect(current(self._vision_panel.show_detection))
            worker.status_changed.connect(current(self._vision_report))
            worker.scan_completed.connect(current(self._accept_vision_pick))
            worker.calibration_completed.connect(current(self._accept_camera_calibration))
            worker.photo_saved.connect(current(self._vision_photo_saved))
            worker.failed.connect(current(lambda message: self._vision_report('Visión: ' + message)))
            worker.finished.connect(lambda: self._vision_worker_finished(worker))
            self._refresh_vision_controls()
            worker.start()
            return True
        except Exception as exc:
            self._vision_worker, self._vision_mode = None, None
            self._vision_report('Visión: ' + str(exc))
            self._refresh_vision_controls()
            return False

    def _vision_worker_finished(self, worker):
        if self._vision_worker is worker:
            self._vision_worker, self._vision_mode = None, None
            self._refresh_vision_controls()
        worker.deleteLater()
        if self._closing:
            QTimer.singleShot(0, self.close)
        elif self._vision_pending_scan:
            def resume_if_requested():
                if self._vision_pending_scan:
                    self._vision_pending_scan = False
                    self.execute_autonomous_pick()
            QTimer.singleShot(0, resume_if_requested)

    def cancel_vision_operation(self, reason='Secuencia cancelada', all_tasks=False):
        self._vision_pending_scan = False
        cancelled = self._vision_pick.active
        if cancelled:
            self._vision_pick.cancel(reason)
            self._vision_timer.stop()
        if self._vision_worker is not None and (all_tasks or self._vision_mode == 'scan'):
            self._vision_generation += 1  # Resultados ya encolados dejan de ser utilizables.
            self._vision_worker.requestInterruption()
            self._vision_mode = 'cancelled'
            cancelled = True
        if cancelled:
            self._vision_report(reason)
            self._refresh_vision_controls()

    def save_vision_photo(self):
        if self._vision_worker is not None and self._vision_mode == 'preview':
            self._vision_worker.request_photo()

    def _vision_photo_saved(self, path):
        count = len(list(Path(path).parent.glob('*.png')))
        description = 'foto original guardada' if count == 1 else 'fotos originales guardadas'
        self.lbl_vision_photo_status.setText(f'{count} {description}. Cierra la cámara para subirlas a GitHub.')
        self._vision_report('Foto original guardada: ' + path)
        self._refresh_vision_controls()

    def select_vision_photo_folder(self):
        folder = QFileDialog.getExistingDirectory(self, 'Sesión de fotos para revisar o compartir',
                                                  str(VISION_DIR / 'capturas_calibracion'))
        if folder:
            root = (VISION_DIR / 'capturas_calibracion').resolve()
            if root not in Path(folder).resolve().parents:
                self._vision_report('Selecciona una sesión dentro de src/vision/capturas_calibracion/.')
                return
            self.vision_photo_folder.setText(folder)
            self.lbl_vision_photo_status.setText('Carpeta seleccionada. Puedes calibrar con sus fotos o subirlas a GitHub.')
            self._refresh_vision_controls()

    def upload_vision_photos(self):
        if self._closing or self._vision_worker is not None or self._vision_pick.active or self._photo_upload_worker is not None:
            self._vision_report('Cierra la cámara y termina la tarea de visión antes de compartir las fotos.')
            return
        worker = PhotoUploadWorker(VISION_DIR.parents[1], self.vision_photo_folder.text(), self)
        self._photo_upload_worker = worker
        worker.completed.connect(self._accept_photo_upload)
        worker.failed.connect(lambda message: self.lbl_vision_photo_status.setText(escape(message)))
        worker.finished.connect(lambda: self._photo_upload_finished(worker))
        self.lbl_vision_photo_status.setText('Subiendo fotos a GitHub… Las originales se conservan en esta computadora.')
        self._refresh_vision_controls()
        worker.start()

    def _accept_photo_upload(self, result):
        link = f'<br><a href="{escape(result["url"], quote=True)}">Ver fotos en GitHub</a>' if result['url'] else ''
        description = 'foto compartida' if result['count'] == 1 else 'fotos compartidas'
        self.lbl_vision_photo_status.setText(f'{result["count"]} {description} en la rama '
                                           f'{escape(result["branch"])}.{link}')

    def _photo_upload_finished(self, worker):
        if self._photo_upload_worker is worker:
            self._photo_upload_worker = None
            self._refresh_vision_controls()
        worker.deleteLater()
        if self._closing:
            QTimer.singleShot(0, self.close)

    def load_vision_scene(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Medidas del marco, base y pieza', str(VISION_DIR), 'Escena JSON (*.json)')
        if path:
            try:
                scene = SceneConfig.load(path)
                self.vision_scene_path.setText(path)
                self._vision_panel.refresh_profile()
                missing = scene.missing_geometry()
                self._vision_report('Escena cargada. ' + ('Falta: ' + '; '.join(missing) if missing else 'Medidas completas.'))
            except Exception as exc:
                self._vision_report('Escena inválida: ' + str(exc))

    def load_camera_calibration(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Calibración de la cámara del teléfono', str(VISION_DIR), 'Calibración JSON (*.json)')
        if path:
            try:
                calibration = CameraCalibration.load(path)
                self.vision_calibration_path.setText(path)
                self._accept_camera_calibration(calibration)
            except Exception as exc:
                self._vision_report('Calibración inválida: ' + str(exc))

    def _accept_camera_calibration(self, calibration):
        self.vision_width.setValue(calibration.image_size[0])
        self.vision_height.setValue(calibration.image_size[1])
        self._vision_panel.refresh_calibration()
        self._vision_report(f'Calibración cargada: {calibration.image_size[0]}×{calibration.image_size[1]}. '
                            'Usar la misma cámara, enfoque y orientación del video.')

    def _save_vision_preferences(self, report=False):
        try:
            self._vision_panel.save_local_preferences()
            if report:
                self._vision_report('Configuración de visión guardada en esta computadora.')
        except Exception as exc:
            if report:
                self._vision_report('No se pudo guardar la configuración: ' + str(exc))

    def save_vision_base_measurements(self):
        if self._vision_worker is not None or self._vision_pick.active or self._photo_upload_worker is not None:
            self._vision_report('Cierra la cámara y termina la tarea antes de guardar las medidas.')
            return
        try:
            destination = self._vision_panel.settings_path.parent / 'scene.json'
            fields = {key: field.text() for key, field in self._vision_panel.base_fields.items()}
            scene = save_base_measurements(self.vision_scene_path.text(), destination, fields)
            self.vision_scene_path.setText(str(destination))
            self._vision_panel.refresh_profile()
            self._save_vision_preferences()
            missing = scene.missing_geometry()
            self._vision_report('Perfil local guardado. ' + ('Pendiente: ' + '; '.join(missing) if missing else 'Medidas de montaje completas.'))
        except Exception as exc:
            self._vision_report('No se guardaron las medidas: ' + str(exc))

    def start_vision_calibration(self):
        if self._vision_worker is not None or self._vision_pick.active:
            self._vision_report('Cierra la vista previa antes de calibrar con fotos.')
            return
        pattern = self.vision_calibration_pattern.currentData()
        if pattern == 'aruco':
            try:
                scene = SceneConfig.load(self.vision_scene_path.text())
                missing = scene.missing_reference_geometry()
                if missing:
                    raise ValueError('; '.join(missing))
            except Exception as exc:
                self._vision_report('Cargar medidas del marco antes de calibrar: ' + str(exc))
                return
        photos, _ = QFileDialog.getOpenFileNames(self, 'Seleccionar fotos originales del tablero',
                                               self.vision_photo_folder.text(), 'Fotos (*.png *.jpg *.jpeg *.bmp *.tif)')
        if not photos:
            return
        path, _ = QFileDialog.getSaveFileName(self, 'Guardar calibración del teléfono',
                                            self.vision_calibration_path.text(), 'Calibración JSON (*.json)')
        if not path:
            return
        self.vision_calibration_path.setText(path)
        settings = {'photos': photos, 'columns': self.vision_columns.value(), 'rows': self.vision_rows.value(),
                    'square_mm': self.vision_square_mm.value(), 'calibration_path': path,
                    'pattern': pattern, 'scene_path': self.vision_scene_path.text()}
        self._start_vision_task('calibrate', settings)

    def _vision_ready_to_pick(self, require_settled=True):
        if self._closing or self._emergency_stopped or not self.arm_authorized:
            return 'Se requiere control habilitado y permiso del brazo.'
        if not self.gamepad_worker.inputs_enabled or self.gamepad_worker._needs_neutral:
            return 'Suelta botones y centra sticks antes de recoger.'
        idle_s = max(1.0, self._agv_config.requested.ramp_ms / 1000.0 + .3)
        if time.monotonic() - self._last_agv_motion_at < idle_s:
            return 'Deja quieto el carrito al menos un segundo después de la rampa.'
        if self.is_hardware_connected:
            if not self.steppers_energized or self._home_calibration_pending:
                return 'Energiza los motores y termina la calibración Home antes de recoger.'
            if not self._vision_pick.feedback_fresh(self._shoulder_feedback, time.monotonic()):
                return 'Falta lectura reciente, válida y calibrada del hombro; el mando manual sigue disponible.'
            feedback = self._shoulder_feedback
            if require_settled and (abs(feedback.angle - self.servos['H']) > self._vision_pick.shoulder_tolerance_deg or
                                    abs(feedback.target - self.servos['H']) > 1.1):
                return 'Espera a que el hombro alcance la postura actual antes de medir y recoger.'
        return None

    def execute_autonomous_pick(self):
        """A: adquirir una observación nueva y planear; nunca usar un destino fijo."""
        reason = self._vision_ready_to_pick()
        if reason:
            self._vision_report(reason)
            return
        if self._vision_mode == 'preview':
            self.cancel_vision_operation('Cerrando vista previa para medir…', all_tasks=True)
            self._vision_pending_scan = True
            return
        self._cancel_trajectory()
        if self._start_vision_task('scan'):
            self._vision_report('Adquiriendo cinco frames estables del marco, base y pieza…')

    def _accept_vision_pick(self, payload):
        if self._vision_mode != 'scan':
            return
        reason = self._vision_ready_to_pick()
        observation, plan = payload['observation'], payload['plan']
        age = time.monotonic() - observation.captured_monotonic_s if observation.captured_monotonic_s is not None else float('inf')
        if reason or payload['hardware'] != self.is_hardware_connected:
            self._vision_report(reason or 'La conexión cambió durante la medición. Vuelve a pulsar A.')
            return
        if (not observation.metric_ready or observation.source != 'camera_frame' or
                not 0 <= age <= payload['max_age_s'] or
                any(abs(self.servos[k] - v) > 1e-6 for k, v in plan.initial_joints.items())):
            self._vision_report('Medición caducada o postura modificada. Vuelve a pulsar A.')
            return
        self.viewport_main.vision_target = observation.grasp_point_arm_mm
        self.viewport_dual.vision_target = observation.grasp_point_arm_mm
        self._vision_pick.start(plan, time.monotonic(), hardware=self.is_hardware_connected)
        self._vision_timer.start()
        self._refresh_vision_controls()
        self._vision_report(('HARDWARE' if self.is_hardware_connected else 'SIMULACIÓN') +
                            f': recogida de {tuple(round(v, 1) for v in observation.grasp_point_arm_mm)} mm.')

    def _advance_vision_pick(self):
        if not self._vision_pick.active:
            self._vision_timer.stop()
            return
        reason = self._vision_ready_to_pick(require_settled=False)
        if reason or self.is_hardware_connected != self._vision_pick.hardware:
            self.cancel_vision_operation(reason or 'La conexión cambió durante la recogida.')
            return
        self._vision_pick.tick(time.monotonic(),
                              lambda values: self._apply_joint_values(values, cancel_trajectory=False, vision_command=True),
                              self._shoulder_feedback)
        self._vision_report(self._vision_pick.status)
        if not self._vision_pick.active:
            self._vision_timer.stop()
            self._refresh_vision_controls()

    def show_controller_diagnostics(self):
        """Muestra el estado detallado de Windows y los mandos XInput."""
        import XInput
        connected = XInput.get_connected() if XInput else (False, False, False, False)
        active = [i for i, c in enumerate(connected) if c]

        if active:
            msg = f"✅ Mandos Detectados por Windows: {len(active)}\n\n"
            agv_s = self.gamepad_worker.agv_slot
            arm_s = self.gamepad_worker.arm_slot
            for slot in range(4):
                tag = "Conectado" if slot in active else "Libre"
                role_parts = []
                if slot == agv_s:
                    role_parts.append("MANDO 1: AGV")
                if slot == arm_s:
                    role_parts.append("MANDO 2: BRAZO")
                role = f" -> [{', '.join(role_parts)}]" if role_parts else ""
                msg += f"• Slot {slot}: {tag}{role}\n"

            if len(active) == 1:
                curr_role = "MANDO 1 (AGV)" if agv_s == active[0] else "MANDO 2 (Brazo)"
                msg += f"\n💡 Modo 1 Control Activo: El mando físico opera exclusivamente como {curr_role}.\nPresiona 'Intercambiar Mandos' para alternar de rol sin interferencias."
            elif len(active) >= 2:
                msg += f"\n💡 Modo Dual Activo: 2 mandos operando simultáneamente sin interferencia."

            QMessageBox.information(self, "Diagnóstico de Mandos", msg)
        else:
            msg = (
                "❌ Ningún mando reconocido por el driver XInput de Windows.\n\n"
                "Si en Windows Settings aparecen como 'Connected', el driver Bluetooth de Windows tiene el Error Código 10.\n\n"
                "Solución recomendada:\n"
                "1. Conecta con cable USB para jugar de inmediato.\n"
                "2. O desempareja ambos mandos, apaga Bluetooth, y vuelve a emparejar manteniendo el botón de sincronización 3 segundos.\n"
                "3. Actualiza el firmware en la app 'Accesorios de Xbox'."
            )
            QMessageBox.warning(self, "Diagnóstico de Mandos", msg)

    def emergency_stop(self):
        """Bloquea el control manual, cancela la ruta y envía STOP al firmware."""
        self.cancel_vision_operation('E-STOP: visión y recogida canceladas', all_tasks=True)
        self._emergency_stopped = True
        self._agv_direction = None
        self.gamepad_worker.set_inputs_enabled(False)
        self._cancel_trajectory()
        self._agv_sender.reset()
        self.drive_agv(0.0, 0.0, send_hardware=False)
        if self.is_hardware_connected and self.serial_manager:
            self.serial_manager.send_raw("STOP\n")
        self.steppers_energized = False
        self.btn_stepper_power.setText("⚡ Energizar Motores (Fijar)")
        self.btn_resume_control.setEnabled(True)
        self.statusBar().showMessage("E-STOP: movimientos bloqueados y trayectoria cancelada.")

    def resume_manual_control(self):
        """Rearma las entradas sin repetir trayectorias ni energizar los motores."""
        self._emergency_stopped = False
        self._sync_cartesian_target()
        self.gamepad_worker.set_inputs_enabled(True)
        self.btn_resume_control.setEnabled(False)
        self.statusBar().showMessage("Control rearmado. Suelta los botones y centra los sticks; energiza los motores cuando corresponda.")

    def closeEvent(self, event):
        """Cierre ordenado y seguro de hilos y conexiones."""
        if self._closing:
            if ((self._vision_worker is not None and self._vision_worker.isRunning()) or
                    (self._photo_upload_worker is not None and self._photo_upload_worker.isRunning())):
                event.ignore()
            else:
                event.accept()
            return
        self._save_vision_preferences()
        self._closing = True
        if self._photo_upload_worker is not None:
            self._photo_upload_worker.requestInterruption()
        self.cancel_vision_operation('Cerrando cámara y tareas de visión…', all_tasks=True)
        self._cancel_trajectory()
        was_recording = self.agv_diagnostics.recording
        self._observe_agv('stop')
        self.agv_diag_timer.stop()
        self.arm_diag_timer.stop()
        self.agv_config_timer.stop()
        self.telemetry_timer.stop()
        if hasattr(self, 'arm_diagnostics') and self.arm_diagnostics.is_recording:
            self.arm_diagnostics.stop_session()
        if self.gamepad_worker:
            self.gamepad_worker.stop()
        if self.camera:
            self.camera.stop()
        if self.serial_manager:
            if self.is_hardware_connected:
                if was_recording:
                    self._agv_sender.configure_diagnostics(self.serial_manager, False)
                self._agv_sender.stop(self.serial_manager)
            self.serial_manager.close()
        if ((self._vision_worker is not None and self._vision_worker.isRunning()) or
                (self._photo_upload_worker is not None and self._photo_upload_worker.isRunning())):
            # Movimiento y conexiones ya cerrados; no destruir un QThread activo.
            event.ignore()
        else:
            event.accept()
