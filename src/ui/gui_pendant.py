import customtkinter as ctk
import tkinter as tk
from tkinter import messagebox
import matplotlib.pyplot as plt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import numpy as np
from src.core.kinematics import Kinematics
from src.core.collision import CollisionEngine
from src.core.path_planner import RRT
import time
import math
from PIL import Image, ImageTk
import cv2
from src.vision.camera import Camera
from src.vision.tracker import VisionTracker
from src.vision.homography import CameraKinematics

try:
    import XInput
except ImportError:
    XInput = None

try:
    import pygame
    pygame.init()
    pygame.joystick.init()
    HAS_PYGAME = True
except Exception:
    HAS_PYGAME = False

from src.hardware.serial_manager import SerialManager
from src.hardware.joint_calibration import joint_to_hardware
from src.rover.differential_drive import DifferentialDriveBase
from config import (
    SERIAL_PORT, BAUD_RATE, JOINT_LIMITS, VISION_OFFSET_X, VISION_OFFSET_Y,
    ARENA_SIZE_X, ARENA_SIZE_Y, AGV_CHASSIS_LENGTH, AGV_CHASSIS_WIDTH, AGV_CHASSIS_HEIGHT,
    ROVER_WHEEL_RADIUS, ROVER_MAX_LINEAR_SPEED, ROVER_MAX_ANGULAR_SPEED, DUAL_OPERATOR_CONFIG,
    SERVO_CALIBRATION, GRIPPER_CLOSED_DEG, GRIPPER_OPEN_DEG
)

# Configuración global de CustomTkinter
ctk.set_appearance_mode("Dark")

# Paleta Tokyo Night
BG_COLOR = "#1A1B26"
SURFACE_COLOR = "#24283B"
SURFACE_LIGHT = "#2F3549"
BORDER_COLOR = "#414868"
TEXT_PRIMARY = "#C0CAF5"
TEXT_SECONDARY = "#A9B1D6"

BLUE = "#7AA2F7"
BLUE_HOVER = "#5D7FD9"
CYAN = "#7DCFFF"
PURPLE = "#BB9AF7"
GREEN = "#9ECE6A"
GREEN_HOVER = "#73D13D"
ORANGE = "#FF9E64"
RED = "#F7768E"
RED_HOVER = "#E05C74"
YELLOW = "#E0AF68"
WHITE = "#FFFFFF"

class RobotPendantApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title("Antigravity Teach Pendant - Tokyo Night Edition")
        self.geometry("1400x800")
        self.configure(fg_color=BG_COLOR)
        self.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        self.kin = Kinematics()
        self.col_engine = CollisionEngine(self.kin)
        self.planner = RRT(self.col_engine)
        self.serial = None
        self.connected = False
        
        self.a_was_pressed = False
        self.x_was_pressed = False

        self.target_x = 0.0
        self.target_y = 200.0
        self.target_z = 200.0
        self.target_pitch = 0.0
        self._servo_targets = {}
        self._servo_send_jobs = {}
        self._risk_alert_active = False
        self._home_sequence_job = None
        self._closing = False
        self._motion_job = None
        self.single_slot_role = 'agv'
        self._pad_binding = None
        self._pad_needs_neutral = True


        self.servos = {key: tk.DoubleVar(value=limit['init']) for key, limit in JOINT_LIMITS.items()}
        self._sync_manual_target()

        # --- VISION ---
        self.camera = Camera(camera_index=1) # 1 usually for external USB webcam
        self.tracker = VisionTracker()
        self.cam_kinematics = CameraKinematics()
        self.vision_active = False
        self.detected_blocks = []
        
        # Estado de calibración
        self.is_calibrating_4pts = False
        self.calib_robot_points = []
        self.calib_image_points = []
        self.calib_click_count = 0
        self.calib_window = None
        self.workspace_polygon = self.cam_kinematics.image_points if self.cam_kinematics.image_points else []

        # --- CARRO MÓVIL AGV & CONTROL DUAL (2 OPERADORES) ---
        self.rover = DifferentialDriveBase(wheel_radius_mm=ROVER_WHEEL_RADIUS, track_gauge_mm=180.0)
        self.agv_trail = []
        self.agv_controller_slot = DUAL_OPERATOR_CONFIG.get('default_agv_slot', 0)
        self.arm_controller_slot = DUAL_OPERATOR_CONFIG.get('default_arm_slot', 1)
        self.arm_authorized = True
        self.m1_x_was_pressed = False
        self.m1_a_was_pressed = False
        self.m2_x_was_pressed = False
        self.m2_a_was_pressed = False

        self.setup_ui()
        self.update_plot()
        
        if XInput:
            self.after(33, self.xbox_loop)

    def setup_ui(self):
        font_title = ctk.CTkFont(family="Segoe UI", size=20, weight="bold")
        font_main = ctk.CTkFont(family="Segoe UI", size=14)
        font_bold = ctk.CTkFont(family="Segoe UI", size=14, weight="bold")

        self.grid_rowconfigure(0, weight=1)
        self.grid_columnconfigure(0, weight=1, minsize=420)
        self.grid_columnconfigure(1, weight=3)

        # ================= PANEL IZQUIERDO (CONTROLES) =================
        ctrl_scroll = ctk.CTkScrollableFrame(self, corner_radius=15, fg_color=SURFACE_COLOR, border_width=1, border_color=BORDER_COLOR)
        ctrl_scroll.grid(row=0, column=0, padx=20, pady=20, sticky="nsew")
        
        ctk.CTkLabel(ctrl_scroll, text="CONTROL DE MANDO", font=font_title, text_color=TEXT_PRIMARY).pack(pady=(15, 10))

        # Hardware & Home
        self.btn_connect = ctk.CTkButton(ctrl_scroll, text="Conectar Brazo Físico", font=font_bold, 
                                         fg_color=GREEN, hover_color=GREEN_HOVER, text_color=BG_COLOR, corner_radius=8,
                                         command=self.toggle_connection)
        self.btn_connect.pack(fill="x", padx=15, pady=(5, 10))

        # PID y Velocidad
        pid_frame = ctk.CTkFrame(ctrl_scroll, fg_color="transparent", border_width=1, border_color=BORDER_COLOR, corner_radius=10)
        pid_frame.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(pid_frame, text="Control PID de Trayectoria", font=font_bold, text_color=TEXT_PRIMARY).pack(pady=(10, 5))
        
        self.speed_var = ctk.StringVar(value="Normal")
        speed_menu = ctk.CTkOptionMenu(pid_frame, variable=self.speed_var, values=["Lenta", "Normal", "Rápida"],
                                       fg_color=BLUE, button_color=BLUE_HOVER, button_hover_color=CYAN, text_color=BG_COLOR)
        speed_menu.pack(pady=5)
        
        # Risk Bar
        ctk.CTkLabel(pid_frame, text="Análisis de Riesgo:", font=font_main, text_color=TEXT_SECONDARY).pack(pady=(10, 0))
        self.risk_bar = ctk.CTkProgressBar(pid_frame, progress_color=GREEN, fg_color=SURFACE_LIGHT)
        self.risk_bar.pack(fill="x", padx=20, pady=(5, 15))
        self.risk_bar.set(0.0)

        # Cinemática Inversa
        ik_frame = ctk.CTkFrame(ctrl_scroll, fg_color="transparent", border_width=1, border_color=BORDER_COLOR, corner_radius=10)
        ik_frame.pack(fill="x", padx=15, pady=10)
        ctk.CTkLabel(ik_frame, text="Cinemática Inversa (X,Y,Z)", font=font_bold, text_color=TEXT_PRIMARY).pack(pady=(10, 5))
        
        self.coords = {'X': tk.StringVar(value="0"), 'Y': tk.StringVar(value="200"), 'Z': tk.StringVar(value="200"), 'Pitch': tk.StringVar(value="0"), 'Yaw': tk.StringVar(value="90")}
        
        grid_frame = ctk.CTkFrame(ik_frame, fg_color="transparent")
        grid_frame.pack(pady=5)
        for i, key in enumerate(['X', 'Y', 'Z', 'Pitch', 'Yaw']):
            ctk.CTkLabel(grid_frame, text=("Roll:" if key == "Yaw" else f"{key}:"), font=font_main, text_color=TEXT_SECONDARY).grid(row=i//2, column=(i%2)*2, padx=5, pady=5, sticky="e")
            entry = ctk.CTkEntry(grid_frame, textvariable=self.coords[key], width=70, font=font_main,
                                 fg_color=SURFACE_LIGHT, border_color=BORDER_COLOR, text_color=TEXT_PRIMARY)
            entry.grid(row=i//2, column=(i%2)*2 + 1, padx=5, pady=5, sticky="w")

        ctk.CTkButton(ik_frame, text="Salto Directo (Peligroso)", font=font_bold,
                      fg_color=BLUE, hover_color=BLUE_HOVER, text_color=BG_COLOR, corner_radius=8,
                      command=self.solve_ik).pack(pady=(10, 5))
        ctk.CTkButton(ik_frame, text="Planear Ruta (RRT Seguro)", font=font_bold,
                      fg_color=PURPLE, hover_color="#9d7bd6", text_color=BG_COLOR, corner_radius=8,
                      command=self.solve_rrt).pack(pady=(0, 15))

        # Obstáculos
        ctk.CTkButton(ctrl_scroll, text="+ Añadir Obstáculo Test", font=font_bold,
                      fg_color=ORANGE, hover_color="#e68a57", text_color=BG_COLOR, corner_radius=8,
                      command=self.add_test_obstacle).pack(fill="x", padx=15, pady=(0, 10))

        # Control Manual (Modo Joint)
        fk_frame = ctk.CTkFrame(ctrl_scroll, fg_color="transparent")
        fk_frame.pack(fill="x", padx=15, pady=5)
        ctk.CTkLabel(fk_frame, text="Control por Articulaciones", font=font_bold, text_color=TEXT_PRIMARY).pack(pady=(5, 10))

        nombres = [('B', 'Base'), ('H', 'Hombro'), ('C', 'Codo'), 
                   ('P', 'Muñeca (Sube/Baja)'), ('Y', 'Muñeca (Giro)')]

        self.slider_labels = {}
        for key, name in nombres:
            row = ctk.CTkFrame(fk_frame, fg_color="transparent")
            row.pack(fill="x", pady=5)
            ctk.CTkLabel(row, text=name, width=90, anchor="w", font=font_main, text_color=TEXT_SECONDARY).pack(side="left")
            
            slider = ctk.CTkSlider(row, from_=JOINT_LIMITS[key]['min'], to=JOINT_LIMITS[key]['max'], variable=self.servos[key],
                                   button_color=BLUE, button_hover_color=PURPLE, progress_color=PURPLE, bg_color="transparent",
                                   command=lambda val, k=key: self.on_slider_change(k, val))
            slider.pack(side="left", fill="x", expand=True, padx=5)
            
            lbl_val = ctk.CTkLabel(row, text=f"{self.servos[key].get()}", width=40, font=font_bold, text_color=TEXT_PRIMARY)
            lbl_val.pack(side="left")
            self.slider_labels[key] = lbl_val

        # Toggle de Garra (Booleano)
        self.garra_state = tk.BooleanVar(value=False) # True = Abierta, False = Cerrada
        self.btn_garra = ctk.CTkSwitch(fk_frame, text="Garra (Cerrada)", font=font_bold, text_color=TEXT_PRIMARY,
                                       variable=self.garra_state, command=self.toggle_gripper,
                                       progress_color=GREEN, button_color=TEXT_PRIMARY, button_hover_color=TEXT_SECONDARY)
        self.btn_garra.pack(pady=15)

        # ================= PANEL DERECHO (TABS) =================
        self.tabview = ctk.CTkTabview(self, corner_radius=15, 
                                      fg_color=SURFACE_COLOR, 
                                      segmented_button_fg_color=SURFACE_LIGHT,
                                      segmented_button_selected_color=BLUE,
                                      segmented_button_selected_hover_color=BLUE_HOVER,
                                      segmented_button_unselected_color=SURFACE_LIGHT,
                                      segmented_button_unselected_hover_color=BORDER_COLOR,
                                      text_color=BG_COLOR,
                                      command=self.on_tab_changed)
        
        self.tabview.grid(row=0, column=1, padx=(0, 20), pady=20, sticky="nsew")
        
        self.tab_sim = self.tabview.add("💻 Gemelo Digital (3D)")
        self.tab_math = self.tabview.add("🧠 Motor Matemático (IK / DH)")
        self.tab_xbox = self.tabview.add("🎮 Control por Mando")
        self.tab_vision = self.tabview.add("👁️ Visión Artificial")
        self.tab_obs = self.tabview.add("🧱 Entorno y Obstáculos")
        self.tab_agv = self.tabview.add("🚜 AGV & Control Dual")

        # ----- CONFIGURAR TAB VISION -----
        self.setup_vision_tab(font_title, font_bold, font_main)
        
        # ----- CONFIGURAR TAB OBSTÁCULOS -----
        self.setup_obs_tab(font_title, font_bold, font_main)

        # ----- CONFIGURAR TAB AGV & CONTROL DUAL -----
        self.setup_agv_tab(font_title, font_bold, font_main)

        # ----- CONFIGURAR TAB SIMULADOR -----
        btn_home = ctk.CTkButton(self.tab_sim, text="⚠️ VOLVER A HOME (POSICIÓN SEGURA)", font=font_bold, 
                                 fg_color=RED, text_color="#1a1a1a", hover_color=RED_HOVER,
                                 command=self.go_home)
        btn_home.pack(fill="x", padx=10, pady=(10, 5))

        self.fig = plt.figure(figsize=(8, 8), facecolor=BG_COLOR)
        self.ax = self.fig.add_subplot(111, projection='3d')
        self.ax.set_facecolor(BG_COLOR)
        
        self.canvas = FigureCanvasTkAgg(self.fig, master=self.tab_sim)
        self.canvas.get_tk_widget().pack(fill="both", expand=True, padx=5, pady=5)

        # ----- CONFIGURAR TAB MATEMÁTICO -----
        math_scroll = ctk.CTkScrollableFrame(self.tab_math, fg_color="transparent")
        math_scroll.pack(fill="both", expand=True, padx=20, pady=20)
        
        ctk.CTkLabel(math_scroll, text="Cálculo Geométrico Paso a Paso (Cinemática Inversa)", font=font_title, text_color=TEXT_PRIMARY).pack(pady=10)
        
        self.txt_ik = ctk.CTkTextbox(math_scroll, height=220, font=ctk.CTkFont(family="Consolas", size=14), 
                                     fg_color=BG_COLOR, text_color=GREEN, border_color=BORDER_COLOR, border_width=1)
        self.txt_ik.pack(fill="x", pady=10)
        
        ctk.CTkLabel(math_scroll, text="Tabla de Parámetros Denavit-Hartenberg", font=font_title, text_color=TEXT_PRIMARY).pack(pady=(20, 10))
        dh_text = f"""
| Eslabón  | a (mm) | Î± (grados) | d (mm) | Î¸ matemático (q) |
|----------|--------|------------|--------|------------------|
| 1 (Base) | 0.0    | 90        | {self.kin.L1:<6.1f} | q1 = s1 - 90    |
| 2 (Homb) | {self.kin.L2:<6.1f} | 0         | 0.0    | q2 = s2          |
| 3 (Codo) | {self.kin.L3:<6.1f} | 0         | 0.0    | q3 = s3 - 90    |
| 4 (MPit) | {self.kin.L4:<6.1f} | 0         | 0.0    | q4 = s4 - 90    |
| 5 (MYaw) | {self.kin.L5:<6.1f} | 0         | 0.0    | q5 = s5 - 90    |
*Nota: La interfaz usa Ángulos de Servo (s) de 0 a 180.
La cinemática usa Ángulos Matemáticos (q).
        """
        txt_dh = ctk.CTkTextbox(math_scroll, height=210, font=ctk.CTkFont(family="Consolas", size=14), 
                                fg_color=SURFACE_LIGHT, text_color=PURPLE, border_color=BORDER_COLOR, border_width=1)
        txt_dh.pack(fill="x", pady=5)
        txt_dh.insert("0.0", dh_text.strip())
        txt_dh.configure(state="disabled")

        ctk.CTkLabel(math_scroll, text="Matrices de Transformación Homogénea", font=font_title, text_color=TEXT_PRIMARY).pack(pady=(25, 10))
        
        self.matrix_labels = {}
        for mat_name in ['T01 (Base a Hombro)', 'T12 (Hombro a Codo)', 'T23 (Codo a Muñeca P.)', 'T34 (Muñeca P. a Yaw)', 'T45 (MYaw a Punta)', 'T05 (GLOBAL - Efector Final)']:
            lbl = ctk.CTkLabel(math_scroll, text=mat_name, font=font_bold, text_color=TEXT_SECONDARY)
            lbl.pack(anchor="w", pady=(10,0))
            
            txt = ctk.CTkTextbox(math_scroll, height=110, font=ctk.CTkFont(family="Consolas", size=14), 
                                 fg_color=BG_COLOR, text_color=CYAN, border_color=BORDER_COLOR, border_width=1)
            txt.pack(fill="x", pady=5)
            self.matrix_labels[mat_name.split(' ')[0]] = txt

        # ----- CONFIGURAR TAB XBOX -----
        self.setup_xbox_tab()

    def setup_xbox_tab(self):
        font_title = ctk.CTkFont(family="Segoe UI", size=18, weight="bold")
        font_bold = ctk.CTkFont(family="Segoe UI", size=13, weight="bold")
        font_main = ctk.CTkFont(family="Segoe UI", size=12)
        font_small = ctk.CTkFont(family="Segoe UI", size=11)
        
        top_frame = ctk.CTkFrame(self.tab_xbox, fg_color="transparent")
        top_frame.pack(fill="both", expand=True, padx=10, pady=5)
        
        # Panel izquierdo scrollable para alojar el centro de control dual
        ctrl_scroll = ctk.CTkScrollableFrame(top_frame, fg_color=SURFACE_COLOR, corner_radius=12, width=380, border_width=1, border_color=BORDER_COLOR)
        ctrl_scroll.pack(side="left", fill="y", padx=10, pady=10)
        
        ctk.CTkLabel(ctrl_scroll, text="CENTRO DE CONTROL DUAL", font=font_title, text_color=TEXT_PRIMARY).pack(pady=(12, 2))
        ctk.CTkLabel(ctrl_scroll, text="2 Operadores Bluetooth Simultáneos (XInput)", font=font_small, text_color=TEXT_SECONDARY).pack(pady=(0, 8))
        
        # Botones de gestión dual y diagnóstico
        btn_action_frame = ctk.CTkFrame(ctrl_scroll, fg_color="transparent")
        btn_action_frame.pack(fill="x", padx=12, pady=(0, 10))
        
        self.btn_swap_roles = ctk.CTkButton(
            btn_action_frame, text="🔁 Intercambiar Mandos", font=font_bold,
            fg_color=BLUE, hover_color=BLUE_HOVER, text_color=BG_COLOR, corner_radius=8,
            command=self.swap_controller_roles
        )
        self.btn_swap_roles.pack(side="left", fill="x", expand=True, padx=(0, 4))
        
        self.btn_diag_gamepads = ctk.CTkButton(
            btn_action_frame, text="🔍 Diagnóstico", font=font_bold,
            fg_color=SURFACE_LIGHT, hover_color=BORDER_COLOR, text_color=CYAN, corner_radius=8,
            command=self.show_controller_diagnostics
        )
        self.btn_diag_gamepads.pack(side="right", fill="x", expand=True, padx=(4, 0))

        # ================= TARJETA MANDO 1: CHASIS AGV =================
        card_m1 = ctk.CTkFrame(ctrl_scroll, fg_color=SURFACE_LIGHT, corner_radius=10, border_width=1, border_color=BORDER_COLOR)
        card_m1.pack(fill="x", padx=8, pady=6)
        
        m1_head = ctk.CTkFrame(card_m1, fg_color="transparent")
        m1_head.pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkLabel(m1_head, text="🚜 MANDO 1: CHASIS AGV", font=font_bold, text_color=TEXT_PRIMARY).pack(side="left")
        self.btn_ping_m1 = ctk.CTkButton(m1_head, text="🔔 Vibrar", width=65, height=24, font=font_small,
                                        fg_color=SURFACE_COLOR, hover_color=BORDER_COLOR, text_color=TEXT_PRIMARY,
                                        command=lambda: self.ping_controller(self.agv_controller_slot))
        self.btn_ping_m1.pack(side="right")
        
        self.lbl_m1_status = ctk.CTkLabel(card_m1, text=f"Slot {self.agv_controller_slot}: Buscando...", font=font_bold, text_color=YELLOW)
        self.lbl_m1_status.pack(anchor="w", padx=12, pady=(0, 4))
        
        # Gatillos R2 / L2
        trig_frame = ctk.CTkFrame(card_m1, fg_color="transparent")
        trig_frame.pack(fill="x", padx=10, pady=4)
        
        self.lbl_r2 = ctk.CTkLabel(trig_frame, text="R2 (Avanzar): 0%", font=font_small, text_color=TEXT_SECONDARY)
        self.lbl_r2.pack(anchor="w")
        self.bar_r2 = ctk.CTkProgressBar(trig_frame, progress_color=GREEN, fg_color=SURFACE_COLOR, height=10)
        self.bar_r2.pack(fill="x", pady=(2, 6))
        self.bar_r2.set(0.0)
        
        self.lbl_l2 = ctk.CTkLabel(trig_frame, text="L2 (Reversa): 0%", font=font_small, text_color=TEXT_SECONDARY)
        self.lbl_l2.pack(anchor="w")
        self.bar_l2 = ctk.CTkProgressBar(trig_frame, progress_color=ORANGE, fg_color=SURFACE_COLOR, height=10)
        self.bar_l2.pack(fill="x", pady=(2, 6))
        self.bar_l2.set(0.0)
        
        self.lbl_m1_steer = ctk.CTkLabel(card_m1, text="Giro (Stick Izq X): 0.00", font=font_small, text_color=CYAN)
        self.lbl_m1_steer.pack(anchor="w", padx=12, pady=2)
        
        self.lbl_m1_btn_a = ctk.CTkLabel(card_m1, text="[ A ] Reservado para visión (sin acción manual)", font=font_small, text_color=TEXT_SECONDARY)
        self.lbl_m1_btn_a.pack(anchor="w", padx=12, pady=2)
        
        # Permiso Maestro de Brazo
        self.lbl_m1_auth = ctk.CTkLabel(
            card_m1, text="[ X ] PERMISO BRAZO: HABILITADO",
            font=font_bold, text_color=GREEN, fg_color=SURFACE_COLOR, corner_radius=6
        )
        self.lbl_m1_auth.pack(fill="x", padx=10, pady=(6, 10))

        # ================= TARJETA MANDO 2: BRAZO ROBÓTICO =================
        card_m2 = ctk.CTkFrame(ctrl_scroll, fg_color=SURFACE_LIGHT, corner_radius=10, border_width=1, border_color=BORDER_COLOR)
        card_m2.pack(fill="x", padx=8, pady=8)
        
        m2_head = ctk.CTkFrame(card_m2, fg_color="transparent")
        m2_head.pack(fill="x", padx=10, pady=(8, 4))
        ctk.CTkLabel(m2_head, text="🦾 MANDO 2: BRAZO ROBÓTICO", font=font_bold, text_color=TEXT_PRIMARY).pack(side="left")
        self.btn_ping_m2 = ctk.CTkButton(m2_head, text="🔔 Vibrar", width=65, height=24, font=font_small,
                                        fg_color=SURFACE_COLOR, hover_color=BORDER_COLOR, text_color=TEXT_PRIMARY,
                                        command=lambda: self.ping_controller(self.arm_controller_slot))
        self.btn_ping_m2.pack(side="right")
        
        self.lbl_m2_status = ctk.CTkLabel(card_m2, text=f"Slot {self.arm_controller_slot}: Buscando...", font=font_bold, text_color=YELLOW)
        self.lbl_m2_status.pack(anchor="w", padx=12, pady=(0, 2))
        
        self.lbl_arm_gate_status = ctk.CTkLabel(card_m2, text="ESTADO: HABILITADO PARA OPERAR", font=font_small, text_color=GREEN)
        self.lbl_arm_gate_status.pack(anchor="w", padx=12, pady=(0, 6))

        # Canvas Virtual para los controles del Mando 2 (Brazo)
        self.xbox_canvas = tk.Canvas(card_m2, width=280, height=180, bg=SURFACE_COLOR, highlightthickness=0)
        self.xbox_canvas.pack(pady=4)
        
        # LStick Base y Knob (Center 65, 75)
        self.xbox_canvas.create_oval(30, 40, 100, 110, fill=SURFACE_LIGHT, outline=BORDER_COLOR)
        self.l_stick_knob = self.xbox_canvas.create_oval(50, 60, 80, 90, fill=BLUE)
        self.xbox_canvas.create_text(65, 125, text="IK (X / Y)", fill=TEXT_SECONDARY, font=("Segoe UI", 9))
        
        # RStick Base y Knob (Center 185, 125)
        self.xbox_canvas.create_oval(150, 90, 220, 160, fill=SURFACE_LIGHT, outline=BORDER_COLOR)
        self.r_stick_knob = self.xbox_canvas.create_oval(170, 110, 200, 140, fill=BLUE)
        self.xbox_canvas.create_text(185, 170, text="IK Z (Altura)", fill=TEXT_SECONDARY, font=("Segoe UI", 9))
        
        # Botón X (Home)
        self.btn_x_ui = self.xbox_canvas.create_oval(155, 35, 185, 65, fill=SURFACE_LIGHT, outline=BLUE, width=2)
        self.btn_x_text = self.xbox_canvas.create_text(170, 50, text="X", fill=BLUE, font=("Segoe UI", 11, "bold"))
        
        # Botón A (Garra)
        self.btn_a_ui = self.xbox_canvas.create_oval(190, 60, 220, 90, fill=SURFACE_LIGHT, outline=GREEN, width=2)
        self.btn_a_text = self.xbox_canvas.create_text(205, 75, text="A", fill=GREEN, font=("Segoe UI", 11, "bold"))

        self.lbl_stick_l = ctk.CTkLabel(card_m2, text="Stick Izq (X, Y): 0.00, 0.00", font=font_small, text_color=TEXT_SECONDARY)
        self.lbl_stick_l.pack(pady=1)
        self.lbl_stick_r = ctk.CTkLabel(card_m2, text="Stick Der (Z): 0.00", font=font_small, text_color=TEXT_SECONDARY)
        self.lbl_stick_r.pack(pady=1)
        self.lbl_dpad = ctk.CTkLabel(card_m2, text="[ D-Pad ] Pitch: 0.00 | Roll: 90", font=font_bold, text_color=ORANGE)
        self.lbl_dpad.pack(pady=2)
        self.lbl_btn_a = ctk.CTkLabel(card_m2, text="[ A ] Garra: Abierta", font=font_small, text_color=GREEN)
        self.lbl_btn_a.pack(pady=1)
        self.lbl_btn_x = ctk.CTkLabel(card_m2, text="[ X ] VOLVER A HOME", font=font_small, text_color=RED)
        self.lbl_btn_x.pack(pady=(1, 8))

        # Botón Hardware
        ctk.CTkButton(ctrl_scroll, text="Conectar Hardware Físico", font=font_bold, 
                      fg_color=GREEN, hover_color=GREEN_HOVER, text_color=BG_COLOR, corner_radius=8,
                      command=self.toggle_connection).pack(fill="x", padx=12, pady=(10, 15))
                      
        plot_frame = ctk.CTkFrame(top_frame, fg_color="transparent")
        plot_frame.pack(side="right", fill="both", expand=True)
        
        self.fig_xbox = plt.figure(figsize=(8, 8), facecolor=BG_COLOR)
        self.ax_xbox = self.fig_xbox.add_subplot(111, projection='3d')
        self.ax_xbox.set_facecolor(BG_COLOR)
        
        self.canvas_xbox = FigureCanvasTkAgg(self.fig_xbox, master=plot_frame)
        self.canvas_xbox.get_tk_widget().pack(fill="both", expand=True, padx=5, pady=5)

    def swap_controller_roles(self):
        """Intercambia los slots asignados a Mando 1 (AGV) y Mando 2 (Brazo)."""
        active = [i for i, value in enumerate(XInput.get_connected() if XInput else ()) if value]
        if len(active) <= 1:
            self.single_slot_role = 'arm' if self.single_slot_role == 'agv' else 'agv'
        self.agv_controller_slot, self.arm_controller_slot = self.arm_controller_slot, self.agv_controller_slot
        self._cancel_manual_motion()
        self._pad_needs_neutral = True
        self.m1_x_was_pressed = self.m1_a_was_pressed = True
        self.m2_x_was_pressed = self.m2_a_was_pressed = True
        if hasattr(self, 'lbl_m1_status'):
            self.lbl_m1_status.configure(text=f"Slot {self.agv_controller_slot}: Actualizado")
        if hasattr(self, 'lbl_m2_status'):
            self.lbl_m2_status.configure(text=f"Slot {self.arm_controller_slot}: Actualizado")
        self.ping_controller(self.agv_controller_slot)

    def show_controller_diagnostics(self):
        """Muestra una ventana modal con el estado detallado de Windows y los mandos XInput."""
        diag_win = ctk.CTkToplevel(self)
        diag_win.title("Diagnóstico de Mandos Xbox - Antigravity")
        diag_win.geometry("540x500")
        diag_win.attributes("-topmost", True)
        diag_win.configure(fg_color=BG_COLOR)
        
        ctk.CTkLabel(diag_win, text="DIAGNÓSTICO DE MANDOS XINPUT", font=("Segoe UI", 16, "bold"), text_color=CYAN).pack(pady=(15, 5))
        
        connected = XInput.get_connected() if XInput else (False, False, False, False)
        active = [i for i, c in enumerate(connected) if c]
        
        status_box = ctk.CTkFrame(diag_win, fg_color=SURFACE_COLOR, corner_radius=10, border_width=1, border_color=BORDER_COLOR)
        status_box.pack(fill="x", padx=15, pady=8)
        
        if active:
            ctk.CTkLabel(status_box, text=f"✅ Mandos Detectados por Windows: {len(active)}", font=("Segoe UI", 13, "bold"), text_color=GREEN).pack(anchor="w", padx=12, pady=(8, 2))
            for slot in range(4):
                is_c = slot in active
                col = GREEN if is_c else TEXT_SECONDARY
                tag = "Conectado" if is_c else "Libre"
                role = " -> MANDO 1 (AGV)" if slot == self.agv_controller_slot else (" -> MANDO 2 (Brazo)" if slot == self.arm_controller_slot else "")
                ctk.CTkLabel(status_box, text=f"• Slot {slot}: {tag}{role}", font=("Segoe UI", 11), text_color=col).pack(anchor="w", padx=20, pady=1)
        else:
            ctk.CTkLabel(status_box, text="❌ Ningún Mando Reconocido por el Driver XInput (4 Slots Vacíos)", font=("Segoe UI", 13, "bold"), text_color=RED).pack(anchor="w", padx=12, pady=(8, 4))
            ctk.CTkLabel(status_box, text="Si en Windows Bluetooth dice 'Conectado', el driver de Windows tiene Error Código 10.", font=("Segoe UI", 11), text_color=YELLOW, wraplength=480, justify="left").pack(anchor="w", padx=12, pady=(0, 8))
            
        guide_box = ctk.CTkFrame(diag_win, fg_color=SURFACE_COLOR, corner_radius=10, border_width=1, border_color=BORDER_COLOR)
        guide_box.pack(fill="both", expand=True, padx=15, pady=8)
        
        ctk.CTkLabel(guide_box, text="CÓMO RESOLVER EL ERROR EN WINDOWS:", font=("Segoe UI", 12, "bold"), text_color=TEXT_PRIMARY).pack(anchor="w", padx=12, pady=(10, 4))
        
        steps = (
            "1. PRUEBA CON CABLE USB (Recomendado para verificar ya):\n"
            "   Conecta uno de los mandos con cable USB-C a la PC. Cambiará al instante a 'Slot 0: Conectado' en verde.\n\n"
            "2. REPARAR VÍNCULO BLUETOOTH:\n"
            "   • Ve a Configuración de Windows > Bluetooth.\n"
            "   • Clic en '...' de ambos mandos y elige 'Quitar dispositivo'.\n"
            "   • Apaga y enciende el interruptor de Bluetooth.\n"
            "   • Mantén presionado el botón superior de sincronización del mando durante 3 seg (parpadeo rápido) y dale a 'Agregar dispositivo'.\n\n"
            "3. ACTUALIZAR FIRMWARE (Causa #1 del Código 10):\n"
            "   Abre la app 'Accesorios de Xbox' en Windows y actualiza el firmware del mando."
        )
        ctk.CTkLabel(guide_box, text=steps, font=("Segoe UI", 10), text_color=TEXT_SECONDARY, justify="left", wraplength=480).pack(anchor="w", padx=12, pady=(0, 10))
        
        ctk.CTkButton(diag_win, text="Entendido", fg_color=BLUE, hover_color=BLUE_HOVER, text_color=BG_COLOR, command=diag_win.destroy).pack(pady=(5, 12))

    def ping_controller(self, slot):
        """Hace vibrar el mando en el slot indicado para identificar físicamente quién es quién."""
        if not XInput:
            return
        try:
            connected = XInput.get_connected()
            if 0 <= slot < len(connected) and connected[slot]:
                XInput.set_vibration(slot, 0.85, 0.85)
                self.after(500, lambda s=slot: self._stop_vibration(s))
        except Exception as e:
            print(f"Error al enviar vibración a slot {slot}: {e}")

    def _stop_vibration(self, slot):
        if not XInput:
            return
        try:
            XInput.set_vibration(slot, 0.0, 0.0)
        except Exception:
            pass

    def trigger_vision_pick(self):
        """Acción disparada por el botón A de Mando 1 para Pick & Place autónomo."""
        print("[MANDO 1] Disparando rutina de agarre con visión...")
        if hasattr(self, 'lbl_m1_btn_a'):
            self.lbl_m1_btn_a.configure(text="[ A ] Pick con Visión: ¡EJECUTANDO!", text_color=GREEN)
            self.after(1500, lambda: self.lbl_m1_btn_a.configure(text="[ A ] Reservado para visión (sin acción manual)", text_color=TEXT_SECONDARY))
        self.simulate_and_pick()

    def update_arm_auth_ui(self):
        """Actualiza indicadores visuales de permiso del brazo en la UI."""
        if hasattr(self, 'lbl_m1_auth'):
            if self.arm_authorized:
                self.lbl_m1_auth.configure(text="[ X ] PERMISO BRAZO: HABILITADO", text_color=GREEN)
            else:
                self.lbl_m1_auth.configure(text="[ X ] PERMISO BRAZO: BLOQUEADO", text_color=RED)
                
        if hasattr(self, 'lbl_arm_gate_status'):
            if self.arm_authorized:
                self.lbl_arm_gate_status.configure(text="ESTADO: HABILITADO PARA OPERAR", text_color=GREEN)
            else:
                self.lbl_arm_gate_status.configure(text="ESTADO: BLOQUEADO POR MANDO 1", text_color=RED)
                
        if hasattr(self, 'switch_arm_auth'):
            if self.arm_authorized:
                self.switch_arm_auth.select()
                self.switch_arm_auth.configure(text="Autorización Maestra: Brazo Habilitado", progress_color=GREEN)
            else:
                self.switch_arm_auth.deselect()
                self.switch_arm_auth.configure(text="Autorización Maestra: Brazo Bloqueado", progress_color=RED)

    def xbox_loop(self):
        try:
            self._poll_xbox_once()
        except Exception:
            self._cancel_manual_motion()
            self._pad_needs_neutral = True
            self.drive_agv(0.0, 0.0)
        finally:
            if not self._closing:
                self.after(33, self.xbox_loop)

    def _poll_xbox_once(self):
        if not XInput:
            return
            
        current_tab = self.tabview.get()
        if "Control por Mando" not in current_tab and "AGV" not in current_tab and "Gemelo Digital" not in current_tab:
            return

        connected = XInput.get_connected()
        active_slots = [i for i, c in enumerate(connected) if c]
        if len(active_slots) == 1:
            self.agv_controller_slot = active_slots[0] if self.single_slot_role == 'agv' else -1
            self.arm_controller_slot = active_slots[0] if self.single_slot_role == 'arm' else -1
            if not self.arm_authorized:
                self.arm_authorized = True
                self.update_arm_auth_ui()
        elif len(active_slots) >= 2:
            if self.agv_controller_slot not in active_slots:
                self.agv_controller_slot = active_slots[0]
            if self.arm_controller_slot not in active_slots or self.arm_controller_slot == self.agv_controller_slot:
                rem = [s for s in active_slots if s != self.agv_controller_slot]
                if rem:
                    self.arm_controller_slot = rem[0]
        else:
            self.agv_controller_slot = self.arm_controller_slot = -1

        slot_agv = self.agv_controller_slot
        slot_arm = self.arm_controller_slot
        
        m1_conn = 0 <= slot_agv < len(connected) and connected[slot_agv]
        m2_conn = 0 <= slot_arm < len(connected) and connected[slot_arm]
        binding = (slot_agv, slot_arm)
        if binding != self._pad_binding:
            self._pad_binding = binding
            self._pad_needs_neutral = True
        if self._pad_needs_neutral:
            for slot in active_slots:
                state = XInput.get_state(slot)
                triggers = XInput.get_trigger_values(state)
                thumbs = XInput.get_thumb_values(state)
                buttons = XInput.get_button_values(state)
                if (any(value > 0.08 for value in triggers) or
                        any(abs(value) > 0.18 for pair in thumbs for value in pair) or any(buttons.values())):
                    self.drive_agv(0.0, 0.0)
                    return
            self._pad_needs_neutral = False

        # ==============================================================
        # PROCESAMIENTO MANDO 1: CHASIS AGV (OPERADOR 1 / MAESTRO)
        # ==============================================================
        if m1_conn:
            self.lbl_m1_status.configure(text=f"Slot {slot_agv}: Conectado", text_color=GREEN)
            state_m1 = XInput.get_state(slot_agv)
            lt, rt = XInput.get_trigger_values(state_m1)
            (lx_m1, ly_m1), _ = XInput.get_thumb_values(state_m1)
            btns_m1 = XInput.get_button_values(state_m1)
            
            # Deadzones
            trig_dz = 0.08
            stick_dz = 0.18
            rt_val = rt if rt > trig_dz else 0.0
            lt_val = lt if lt > trig_dz else 0.0
            steer_val = lx_m1 if abs(lx_m1) > stick_dz else 0.0
            
            # Actualizar barras de UI
            self.bar_r2.set(rt_val)
            self.bar_l2.set(lt_val)
            self.lbl_r2.configure(text=f"R2 (Avanzar): {int(rt_val * 100)}%")
            self.lbl_l2.configure(text=f"L2 (Reversa): {int(lt_val * 100)}%")
            self.lbl_m1_steer.configure(text=f"Giro (Stick Izq X): {steer_val:.2f}")
            
            # Movimiento del AGV
            v_cmd = (rt_val - lt_val) * 260.0 # mm/s
            w_cmd = -steer_val * 2.2         # rad/s
            self.drive_agv(v_cmd, w_cmd)
                
            # Botón X de Mando 1: Toggle de Permiso Maestro de Brazo
            x_m1 = btns_m1.get('X', False)
            if len(active_slots) >= 2 and x_m1 and not self.m1_x_was_pressed:
                self.arm_authorized = not self.arm_authorized
                if not self.arm_authorized:
                    self._cancel_manual_motion()
                self.update_arm_auth_ui()
                self.ping_controller(slot_arm) # Vibrar el mando del brazo para avisarle del cambio
            self.m1_x_was_pressed = x_m1
            
            # A del AGV queda reservado; no iniciar visión desde control manual.
            a_m1 = btns_m1.get('A', False)
            self.m1_a_was_pressed = a_m1
        else:
            self.lbl_m1_status.configure(text=f"Slot {slot_agv}: Desconectado", text_color=RED)
            self.bar_r2.set(0.0)
            self.bar_l2.set(0.0)
            self.drive_agv(0.0, 0.0)

        # ==============================================================
        # PROCESAMIENTO MANDO 2: BRAZO ROBÓTICO (OPERADOR 2 / SUBORDINADO)
        # ==============================================================
        if m2_conn:
            self.lbl_m2_status.configure(text=f"Slot {slot_arm}: Conectado", text_color=GREEN)
            state_m2 = XInput.get_state(slot_arm)
            (lx_m2, ly_m2), (rx_m2, ry_m2) = XInput.get_thumb_values(state_m2)
            btns_m2 = XInput.get_button_values(state_m2)
            
            # Deadzones
            if abs(lx_m2) < 0.2: lx_m2 = 0
            if abs(ly_m2) < 0.2: ly_m2 = 0
            if abs(rx_m2) < 0.2: rx_m2 = 0
            if abs(ry_m2) < 0.2: ry_m2 = 0
            
            self.lbl_stick_l.configure(text=f"Stick Izq (X, Y): {lx_m2:.2f}, {ly_m2:.2f}")
            self.lbl_stick_r.configure(text=f"Stick Der (Z): {ry_m2:.2f}")
            
            # Animar joystick virtual
            self.xbox_canvas.coords(self.l_stick_knob, 65 - 15 + lx_m2*22, 75 - 15 - ly_m2*22, 65 + 15 + lx_m2*22, 75 + 15 - ly_m2*22)
            self.xbox_canvas.coords(self.r_stick_knob, 185 - 15 + rx_m2*22, 125 - 15 - ry_m2*22, 185 + 15 + rx_m2*22, 125 + 15 - ry_m2*22)
            
            # Botón A visual
            a_m2 = btns_m2.get('A', False)
            if a_m2:
                self.xbox_canvas.itemconfig(self.btn_a_ui, fill=GREEN)
                self.xbox_canvas.itemconfig(self.btn_a_text, fill=BG_COLOR)
            else:
                self.xbox_canvas.itemconfig(self.btn_a_ui, fill=SURFACE_LIGHT)
                self.xbox_canvas.itemconfig(self.btn_a_text, fill=GREEN)

            # Botón X visual
            x_m2 = btns_m2.get('X', False)
            if x_m2:
                self.xbox_canvas.itemconfig(self.btn_x_ui, fill=BLUE)
                self.xbox_canvas.itemconfig(self.btn_x_text, fill=BG_COLOR)
            else:
                self.xbox_canvas.itemconfig(self.btn_x_ui, fill=SURFACE_LIGHT)
                self.xbox_canvas.itemconfig(self.btn_x_text, fill=BLUE)

            # --- VERIFICACIÓN DE PERMISO MAESTRO ---
            if not self.arm_authorized:
                self.lbl_arm_gate_status.configure(text="ESTADO: BLOQUEADO POR MANDO 1", text_color=RED)
                self.m2_a_was_pressed = a_m2
                self.m2_x_was_pressed = x_m2
                return
            else:
                self.lbl_arm_gate_status.configure(text="ESTADO: HABILITADO PARA OPERAR", text_color=GREEN)

            # Botón A (Garra Abrir / Cerrar)
            if a_m2 and not self.m2_a_was_pressed:
                self.garra_state.set(not self.garra_state.get())
                self.toggle_gripper()
                if self.garra_state.get():
                    self.lbl_btn_a.configure(text="[ A ] Garra: Abierta", text_color=GREEN)
                else:
                    self.lbl_btn_a.configure(text="[ A ] Garra: Cerrada", text_color=RED)
            self.m2_a_was_pressed = a_m2

            # Botón X (Volver a Home)
            if x_m2 and not self.m2_x_was_pressed:
                self.lbl_btn_x.configure(text_color=WHITE)
                self.go_home()
            elif not x_m2:
                self.lbl_btn_x.configure(text_color=RED)
            self.m2_x_was_pressed = x_m2

            # D-Pad (Yaw/Roll y Pitch)
            dpad_left = btns_m2.get('DPAD_LEFT', False)
            dpad_right = btns_m2.get('DPAD_RIGHT', False)
            dpad_up = btns_m2.get('DPAD_UP', False)
            dpad_down = btns_m2.get('DPAD_DOWN', False)
            
            if dpad_left or dpad_right or dpad_up or dpad_down:
                self._cancel_manual_motion()

            if dpad_left or dpad_right:
                y_val = self.servos['Y'].get()
                step = 3
                # D-Pad: Izquierda baja a 0° (Giro Izq), Derecha sube a 180° (Giro Der)
                if dpad_left: y_val = max(0, y_val - step)
                if dpad_right: y_val = min(180, y_val + step)
                if y_val != self.servos['Y'].get():
                    self.servos['Y'].set(y_val)
                    if 'Y' in self.slider_labels:
                        self.slider_labels['Y'].configure(text=f"{y_val}")
                    self.send_to_arduino('Y', y_val)
                    self.update_plot()
                self.lbl_dpad.configure(text=f"[ D-Pad ] Pitch: {getattr(self, 'target_pitch', 0):.1f} | Roll: {y_val}")
                
            if dpad_up or dpad_down:
                p_val = self.servos['P'].get()
                step = 2
                if dpad_up: p_val = max(0, p_val - step)
                if dpad_down: p_val = min(180, p_val + step)
                if p_val != self.servos['P'].get():
                    self.servos['P'].set(p_val)
                    if 'P' in self.slider_labels:
                        self.slider_labels['P'].configure(text=f"{p_val}")
                    self.send_to_arduino('P', p_val)
                    self.update_plot()
                    
                s1, s2, s3 = self.servos['B'].get(), self.servos['H'].get(), self.servos['C'].get()
                curr_x, curr_y, curr_z, curr_pitch = self.kin.get_ee_pose(s1, s2, s3, p_val, 90)
                self.target_x, self.target_y, self.target_z = curr_x, curr_y, curr_z
                self.target_pitch = curr_pitch
                self.lbl_dpad.configure(text=f"[ D-Pad ] Pitch: {self.target_pitch:.1f} | Roll: {self.servos['Y'].get()}")

            # Sincronización de posición cartesiana
            s1, s2, s3, s4 = self.servos['B'].get(), self.servos['H'].get(), self.servos['C'].get(), self.servos['P'].get()
            curr_x, curr_y, curr_z, curr_pitch = self.kin.get_ee_pose(s1, s2, s3, s4, 90)
            if not hasattr(self, "target_x"):
                self.target_x, self.target_y, self.target_z = curr_x, curr_y, curr_z
                self.target_pitch = curr_pitch
                
            dist = math.sqrt((self.target_x - curr_x)**2 + (self.target_y - curr_y)**2 + (self.target_z - curr_z)**2)
            if dist > 15.0:
                self.target_x, self.target_y, self.target_z = curr_x, curr_y, curr_z
                self.target_pitch = curr_pitch

            # Movimiento Cartesiano por Joysticks
            if lx_m2 != 0 or ly_m2 != 0 or ry_m2 != 0:
                speed = self.get_step_size() * 1.5
                if abs(lx_m2) > abs(ly_m2):
                    ly_m2 = 0
                else:
                    lx_m2 = 0
                    
                try:
                    self._cancel_manual_motion()
                    target_angles = self.kin.inverse_kinematics_jog_local((s1, s2, s3, s4), ly_m2 * speed, -lx_m2 * speed / 3.0, ry_m2 * speed)
                    if target_angles:
                        self.servos['B'].set(target_angles[0])
                        self.servos['H'].set(target_angles[1])
                        self.servos['C'].set(target_angles[2])
                        self.servos['P'].set(target_angles[3])
                        
                        for k in ['B','H','C','P']:
                            self.slider_labels[k].configure(text=f"{self.servos[k].get()}")
                            self.send_to_arduino(k, self.servos[k].get())
                        self._sync_manual_target()
                        self.update_plot()
                except Exception as e:
                    print(f"Error IK Mando 2: {e}")
        else:
            self.lbl_m2_status.configure(text=f"Slot {slot_arm}: Desconectado", text_color=RED)

    def setup_obs_tab(self, font_title, font_bold, font_main):
        self.tab_obs.grid_columnconfigure(0, weight=2)
        self.tab_obs.grid_columnconfigure(1, weight=1)
        
        # Panel Izquierdo: Plot 3D
        plot_frame = ctk.CTkFrame(self.tab_obs, fg_color="transparent")
        plot_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        
        self.fig_obs = plt.figure(figsize=(8, 8), facecolor=BG_COLOR)
        self.ax_obs = self.fig_obs.add_subplot(111, projection='3d')
        self.ax_obs.set_facecolor(BG_COLOR)
        
        self.canvas_obs = FigureCanvasTkAgg(self.fig_obs, master=plot_frame)
        self.canvas_obs.get_tk_widget().pack(fill="both", expand=True)
        
        # Panel Derecho: Controles
        ctrl_frame = ctk.CTkFrame(self.tab_obs, fg_color=SURFACE_COLOR, corner_radius=10)
        ctrl_frame.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        
        ctk.CTkLabel(ctrl_frame, text="Gestión de Obstáculos", font=font_title, text_color=TEXT_PRIMARY).pack(pady=(20, 10))
        
        input_frame = ctk.CTkFrame(ctrl_frame, fg_color="transparent")
        input_frame.pack(pady=10)
        
        # Inputs X, Y, Z, R
        self.entry_obs_x = self._create_obs_input(input_frame, "X:", "150")
        self.entry_obs_y = self._create_obs_input(input_frame, "Y:", "150")
        self.entry_obs_z = self._create_obs_input(input_frame, "Z:", "50")
        self.entry_obs_r = self._create_obs_input(input_frame, "Radio:", "40")
            
        ctk.CTkButton(ctrl_frame, text="Añadir Obstáculo", fg_color=GREEN, hover_color=GREEN_HOVER, text_color=BG_COLOR, font=font_bold, command=self.add_obstacle_ui).pack(pady=10)
        
        ctk.CTkLabel(ctrl_frame, text="Obstáculos Activos:", font=font_bold).pack(pady=(20, 5))
        
        self.lst_obstacles = tk.Listbox(ctrl_frame, bg=SURFACE_LIGHT, fg=TEXT_PRIMARY, font=("Consolas", 12), height=10)
        self.lst_obstacles.pack(fill="x", padx=10, pady=5)
        
        ctk.CTkButton(ctrl_frame, text="Eliminar Seleccionado", fg_color=ORANGE, hover_color="#e68a57", command=self.delete_obstacle_ui).pack(pady=5)
        ctk.CTkButton(ctrl_frame, text="Limpiar Todos", fg_color=RED, hover_color=RED_HOVER, command=self.clear_obstacles_ui).pack(pady=5)
        
        self.update_obs_list()

    def _create_obs_input(self, parent, text, default):
        row = ctk.CTkFrame(parent, fg_color="transparent")
        row.pack(fill="x", pady=2)
        ctk.CTkLabel(row, text=text, width=50, anchor="e").pack(side="left", padx=5)
        entry = ctk.CTkEntry(row, width=80)
        entry.insert(0, default)
        entry.pack(side="left")
        return entry
        
    def add_obstacle_ui(self):
        try:
            if not getattr(self, 'entry_obs_x', None): return
            x = float(self.entry_obs_x.get())
            y = float(self.entry_obs_y.get())
            z = float(self.entry_obs_z.get())
            r = float(self.entry_obs_r.get())
            self.col_engine.add_obstacle([x, y, z], r)
            self.update_obs_list()
            self.update_plot(force=True)
        except ValueError:
            messagebox.showerror("Error", "Valores numéricos inválidos")
            
    def delete_obstacle_ui(self):
        selection = self.lst_obstacles.curselection()
        if not selection:
            return
        idx = selection[0]
        del self.col_engine.obstacles[idx]
        self.update_obs_list()
        self.update_plot(force=True)
        
    def clear_obstacles_ui(self):
        self.col_engine.clear_obstacles()
        self.update_obs_list()
        self.update_plot(force=True)
        
    def update_obs_list(self):
        self.lst_obstacles.delete(0, tk.END)
        for i, obs in enumerate(self.col_engine.obstacles):
            c = obs['center']
            r = obs['radius']
            self.lst_obstacles.insert(tk.END, f"[{i}] Pos:({c[0]:.0f},{c[1]:.0f},{c[2]:.0f}) R:{r:.0f}")

    # ================= FUNCIONES AGV Y CONTROL DUAL =================
    def setup_agv_tab(self, font_title, font_bold, font_main):
        self.tab_agv.grid_columnconfigure(0, weight=1, minsize=420)
        self.tab_agv.grid_columnconfigure(1, weight=1, minsize=420)
        
        # Panel Izquierdo: Controles del Chasis Diferencial y Misión Dual
        left_scroll = ctk.CTkScrollableFrame(self.tab_agv, fg_color="transparent")
        left_scroll.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        
        # 1. Tarjeta de Control de Movimiento AGV
        card_drive = ctk.CTkFrame(left_scroll, fg_color=SURFACE_COLOR, corner_radius=12, border_width=1, border_color=BORDER_COLOR)
        card_drive.pack(fill="x", pady=(0, 10))
        
        ctk.CTkLabel(card_drive, text="Control Base Móvil Diferencial (AGV)", font=font_title, text_color=TEXT_PRIMARY).pack(pady=(12, 4))
        ctk.CTkLabel(card_drive, text="Cinemática de tracción 2-DOF según Ecuación 3.1", font=font_main, text_color=TEXT_SECONDARY).pack(pady=(0, 10))
        
        # Botones de navegación direccional
        btn_grid = ctk.CTkFrame(card_drive, fg_color="transparent")
        btn_grid.pack(pady=5)
        
        ctk.CTkButton(btn_grid, text="▲ AVANZAR", width=110, height=36, font=font_bold, fg_color=BLUE, hover_color=BLUE_HOVER,
                      command=lambda: self.drive_agv(v=self.slider_agv_v.get(), w=0.0)).grid(row=0, column=1, padx=4, pady=4)
        ctk.CTkButton(btn_grid, text="◄ GIRO IZQ", width=110, height=36, font=font_bold, fg_color=PURPLE, hover_color="#9d7bd6",
                      command=lambda: self.drive_agv(v=0.0, w=self.slider_agv_w.get())).grid(row=1, column=0, padx=4, pady=4)
        ctk.CTkButton(btn_grid, text="■ PARAR", width=110, height=36, font=font_bold, fg_color=RED, hover_color=RED_HOVER,
                      command=lambda: self.drive_agv(v=0.0, w=0.0)).grid(row=1, column=1, padx=4, pady=4)
        ctk.CTkButton(btn_grid, text="GIRO DER ►", width=110, height=36, font=font_bold, fg_color=PURPLE, hover_color="#9d7bd6",
                      command=lambda: self.drive_agv(v=0.0, w=-self.slider_agv_w.get())).grid(row=1, column=2, padx=4, pady=4)
        ctk.CTkButton(btn_grid, text="▼ REVERSA", width=110, height=36, font=font_bold, fg_color=BLUE, hover_color=BLUE_HOVER,
                      command=lambda: self.drive_agv(v=-self.slider_agv_v.get(), w=0.0)).grid(row=2, column=1, padx=4, pady=4)

        # Sliders de velocidad lineal y angular
        speed_frame = ctk.CTkFrame(card_drive, fg_color="transparent")
        speed_frame.pack(fill="x", padx=15, pady=10)
        
        ctk.CTkLabel(speed_frame, text="Velocidad Lineal v (mm/s):", font=font_main, text_color=TEXT_SECONDARY).pack(anchor="w")
        self.slider_agv_v = ctk.CTkSlider(speed_frame, from_=50, to=300, number_of_steps=25, progress_color=BLUE, button_color=CYAN)
        self.slider_agv_v.set(150)
        self.slider_agv_v.pack(fill="x", pady=(2, 8))
        
        ctk.CTkLabel(speed_frame, text="Velocidad Angular ω (rad/s):", font=font_main, text_color=TEXT_SECONDARY).pack(anchor="w")
        self.slider_agv_w = ctk.CTkSlider(speed_frame, from_=0.5, to=2.5, number_of_steps=20, progress_color=PURPLE, button_color=TEXT_PRIMARY)
        self.slider_agv_w.set(1.2)
        self.slider_agv_w.pack(fill="x", pady=(2, 8))

        # 2. Tarjeta de Control Dual (Operador 1 y 2)
        card_dual = ctk.CTkFrame(left_scroll, fg_color=SURFACE_COLOR, corner_radius=12, border_width=1, border_color=BORDER_COLOR)
        card_dual.pack(fill="x", pady=10)
        
        ctk.CTkLabel(card_dual, text="Control Colaborativo Dual (2 Operadores)", font=font_title, text_color=TEXT_PRIMARY).pack(pady=(12, 6))
        
        self.switch_arm_auth = ctk.CTkSwitch(card_dual, text="Autorización Maestra: Brazo Habilitado", font=font_bold,
                                             progress_color=GREEN, command=self.on_arm_auth_toggle)
        self.switch_arm_auth.pack(pady=10)
        self.switch_arm_auth.select()
        
        # Selector de Fase de Misión SAR
        ctk.CTkLabel(card_dual, text="Fase de Misión SAR (Búsqueda y Rescate):", font=font_main, text_color=TEXT_SECONDARY).pack(pady=(8, 2))
        self.mission_phases = [
            "Fase 1: Navegación y Tránsito en Arena",
            "Fase 2: Adquisición Visual de Víctima (ArUco)",
            "Fase 3: Agarre y Elevación Autónoma (IK)",
            "Fase 4: Extracción y Depósito Seguro",
            "Teleoperación Manual Standby"
        ]
        self.combo_mission = ctk.CTkOptionMenu(card_dual, values=self.mission_phases,
                                               fg_color=BLUE, button_color=BLUE_HOVER, text_color=BG_COLOR,
                                               command=self.on_mission_phase_change)
        self.combo_mission.set(self.mission_phases[0])
        self.combo_mission.pack(fill="x", padx=15, pady=(4, 12))

        # Panel Derecho: Visualizador de Odometría 2D y Telemetría
        right_frame = ctk.CTkFrame(self.tab_agv, fg_color=SURFACE_COLOR, corner_radius=12, border_width=1, border_color=BORDER_COLOR)
        right_frame.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        
        ctk.CTkLabel(right_frame, text="Telemetría y Odometría Discreta", font=font_title, text_color=TEXT_PRIMARY).pack(pady=(12, 4))
        
        # Canvas de Odometría (Mini Radar 2D)
        self.canvas_agv_map = tk.Canvas(right_frame, width=380, height=320, bg=BG_COLOR, highlightthickness=1, highlightbackground=BORDER_COLOR)
        self.canvas_agv_map.pack(pady=10)
        
        # Telemetría en texto
        telemetry_grid = ctk.CTkFrame(right_frame, fg_color="transparent")
        telemetry_grid.pack(fill="x", padx=20, pady=5)
        
        self.lbl_agv_pose = ctk.CTkLabel(telemetry_grid, text="Posición: X=0.0 mm | Y=0.0 mm | θ=0.0°", font=font_bold, text_color=GREEN)
        self.lbl_agv_pose.pack(pady=2)
        
        self.lbl_agv_wheels = ctk.CTkLabel(telemetry_grid, text="Ruedas: ωL=0.0 rad/s | ωR=0.0 rad/s", font=font_main, text_color=TEXT_SECONDARY)
        self.lbl_agv_wheels.pack(pady=2)
        
        btn_reset_odom = ctk.CTkButton(right_frame, text="Resetear Odometría a Origen (0,0)", font=font_bold,
                                       fg_color=ORANGE, hover_color="#e68a57", text_color=BG_COLOR,
                                       command=self.reset_agv_odometry)
        btn_reset_odom.pack(pady=10)
        
        self.draw_agv_map()

    def drive_agv(self, v, w, dt=0.033):
        if not hasattr(self, 'rover') or self.rover is None:
            from src.rover.differential_drive import DifferentialDriveBase
            self.rover = DifferentialDriveBase(wheel_radius_mm=ROVER_WHEEL_RADIUS, track_gauge_mm=180.0)
            
        phi_l, phi_r = self.rover.inverse_kinematics(v, w)
        pose = self.rover.update_odometry(phi_l, phi_r, dt=dt)
        self.agv_trail.append((pose.x, pose.y))
        if len(self.agv_trail) > 150:
            self.agv_trail.pop(0)
            
        if hasattr(self, 'lbl_agv_pose'):
            self.lbl_agv_pose.configure(text=f"Posición: X={pose.x:.1f} mm | Y={pose.y:.1f} mm | θ={pose.theta_deg:.1f}°")
        if hasattr(self, 'lbl_agv_wheels'):
            self.lbl_agv_wheels.configure(text=f"Ruedas: ωL={phi_l:.2f} rad/s | ωR={phi_r:.2f} rad/s")
        if hasattr(self, 'canvas_agv_map'):
            self.draw_agv_map()
        self.update_plot(force=False)
        
    def reset_agv_odometry(self):
        if hasattr(self, 'rover') and self.rover:
            self.rover.pose.x = 0.0
            self.rover.pose.y = 0.0
            self.rover.pose.theta = 0.0
        self.agv_trail.clear()
        if hasattr(self, 'lbl_agv_pose'):
            self.lbl_agv_pose.configure(text="Posición: X=0.0 mm | Y=0.0 mm | θ=0.0°")
        if hasattr(self, 'lbl_agv_wheels'):
            self.lbl_agv_wheels.configure(text="Ruedas: ωL=0.0 rad/s | ωR=0.0 rad/s")
        self.draw_agv_map()
        self.update_plot(force=True)

    def draw_agv_map(self):
        if not hasattr(self, 'canvas_agv_map'): return
        c = self.canvas_agv_map
        c.delete("all")
        
        w, h = 380, 320
        cx, cy = w // 2, h // 2
        scale = 0.35
        
        for x in range(0, w, 40):
            c.create_line(x, 0, x, h, fill="#2F3549", width=1)
        for y in range(0, h, 40):
            c.create_line(0, y, w, y, fill="#2F3549", width=1)
            
        c.create_line(0, cy, w, cy, fill="#414868", width=2)
        c.create_line(cx, 0, cx, h, fill="#414868", width=2)
        c.create_text(cx + 12, 15, text="+X", fill="#7AA2F7", font=("Segoe UI", 9, "bold"))
        c.create_text(w - 20, cy - 10, text="+Y", fill="#9ECE6A", font=("Segoe UI", 9, "bold"))

        if len(self.agv_trail) > 1:
            points = []
            for tx, ty in self.agv_trail:
                px = cx + ty * scale
                py = cy - tx * scale
                points.extend([px, py])
            c.create_line(*points, fill="#7DCFFF", width=2, smooth=True)

        rx = self.rover.pose.x if hasattr(self, 'rover') else 0.0
        ry = self.rover.pose.y if hasattr(self, 'rover') else 0.0
        th = self.rover.pose.theta if hasattr(self, 'rover') else 0.0
        
        center_px = cx + ry * scale
        center_py = cy - rx * scale
        
        r_size = 18
        c.create_oval(center_px - r_size, center_py - r_size, center_px + r_size, center_py + r_size, fill="#BB9AF7", outline="#FFFFFF", width=2)
        
        heading_len = 28
        hx = center_px + heading_len * math.sin(th)
        hy = center_py - heading_len * math.cos(th)
        c.create_line(center_px, center_py, hx, hy, fill="#FF9E64", width=3, arrow=tk.LAST)

    def on_arm_auth_toggle(self):
        self.arm_authorized = bool(self.switch_arm_auth.get())
        if not self.arm_authorized:
            self._cancel_manual_motion()
        self.update_arm_auth_ui()

    def on_mission_phase_change(self, phase_name):
        print(f"[*] Fase de misión seleccionada: {phase_name}")

    def format_matrix(self, matrix):
        res = ""
        for row in matrix:
            res += "  ".join([f"{val:8.2f}" for val in row]) + "\n"
        return res

    def update_math_tab(self):
        if not hasattr(self, 'tabview') or "Motor Matemático" not in self.tabview.get():
            return
        s1, s2, s3, s4 = self.servos['B'].get(), self.servos['H'].get(), self.servos['C'].get(), self.servos['P'].get()
        s5 = self.servos['Y'].get()
        matrices = self.kin.get_dh_matrices(s1, s2, s3, s4, s5)
        
        for key in ['T01', 'T12', 'T23', 'T34', 'T45', 'T05']:
            txt_widget = self.matrix_labels[key]
            txt_widget.configure(state="normal")
            txt_widget.delete("0.0", "end")
            txt_widget.insert("0.0", self.format_matrix(matrices[key]))
            txt_widget.configure(state="disabled")

    def update_ik_math(self, x, y, z, pitch):
        if not hasattr(self, 'tabview') or "Motor Matemático" not in self.tabview.get():
            return
        seed = tuple(self.servos[k].get() for k in ('B', 'H', 'C', 'P'))
        solution = self.kin.inverse_kinematics(x, y, z, pitch, seed=seed)
        text = (f"Objetivo: X={x:.2f}, Y={y:.2f}, Z={z:.2f} mm; Pitch={pitch:.2f}°\n"
                "Base por atan2; muñeca descontada del TCP; hombro/codo por ley de cosenos.\n"
                "Se consideran ambas ramas y se conserva la más cercana a la postura actual.\n")
        if solution is None:
            text += "Sin solución analítica dentro de los límites para esta posición y orientación."
        else:
            text += "\n".join(f"{key}: {angle:.3f}°" for key, angle in zip(('B','H','C','P'), solution))
        self.txt_ik.configure(state="normal")
        self.txt_ik.delete("0.0", "end")
        self.txt_ik.insert("0.0", text)
        self.txt_ik.configure(state="disabled")

    def evaluate_risk(self):
        s1, s2, s3, s4 = self.servos['B'].get(), self.servos['H'].get(), self.servos['C'].get(), self.servos['P'].get()
        s5 = self.servos['Y'].get()
        risk = self.calculate_posture_risk(s1, s2, s3, s4, s5)
        self.risk_bar.set(risk)
        if risk > 0.8: self.risk_bar.configure(progress_color=RED)
        elif risk > 0.4: self.risk_bar.configure(progress_color=YELLOW)
        else: self.risk_bar.configure(progress_color=GREEN)

    def _sync_manual_target(self):
        angles = [self.servos[k].get() for k in ('B', 'H', 'C', 'P', 'Y')]
        self.target_x, self.target_y, self.target_z, self.target_pitch = self.kin.get_ee_pose(*angles)

    def _cancel_manual_motion(self):
        self.is_moving = False
        self.on_complete = None
        job = getattr(self, '_motion_job', None)
        if job is not None:
            self.after_cancel(job)
            self._motion_job = None

    def _read_manual_pose(self):
        try:
            values = tuple(float(self.coords[k].get()) for k in ('X', 'Y', 'Z', 'Pitch', 'Yaw'))
            if not all(math.isfinite(v) for v in values) or not JOINT_LIMITS['Y']['min'] <= values[4] <= JOINT_LIMITS['Y']['max']:
                raise ValueError
            return values
        except ValueError:
            messagebox.showerror("Coordenadas inválidas", "Ingresa valores finitos y un Roll entre 0° y 180°.")
            return None

    def on_slider_change(self, key, val):
        self._cancel_manual_motion()
        v = max(JOINT_LIMITS[key]['min'], min(JOINT_LIMITS[key]['max'], float(val)))
        self.servos[key].set(v)
        self.slider_labels[key].configure(text=f"{v:.1f}")
        self._sync_manual_target()
        self.update_plot()
        self.send_to_arduino(key, v)

    def toggle_gripper(self):
        if self.garra_state.get():
            self.btn_garra.configure(text=f"Garra (Abierta {int(GRIPPER_OPEN_DEG)}°)", progress_color=GREEN)
            val = GRIPPER_OPEN_DEG
        else:
            self.btn_garra.configure(text=f"Garra (Cerrada {int(GRIPPER_CLOSED_DEG)}°)", progress_color=RED)
            val = GRIPPER_CLOSED_DEG
            
        self.servos['G'].set(val)
        self.update_plot()
        self.send_to_arduino('G', val)

    def add_test_obstacle(self):
        self.col_engine.add_obstacle([200, 0, 150], 45)
        if hasattr(self, 'update_obs_list'):
            self.update_obs_list()
        self.update_plot(force=True)
        
    def get_step_size(self):
        speed = self.speed_var.get()
        if speed == "Lenta": return 1.5
        if speed == "Rápida": return 8.0
        return 3.0

    def solve_rrt(self):
        request = self._read_manual_pose()
        if request is None:
            return
        x, y, z, pitch, roll = request
        current = tuple(self.servos[k].get() for k in ('B', 'H', 'C', 'P', 'Y'))
        angles = self.kin.inverse_kinematics_iterative(x, y, z, pitch, *current[:4])
        if angles is None:
            messagebox.showwarning("Inalcanzable", "La posición y orientación solicitadas no son alcanzables.")
            return
        path = self.planner.plan(current[:4], angles)
        if path:
            full_path = [(*q, current[4] + (roll - current[4]) * i / max(1, len(path)-1))
                         for i, q in enumerate(path)]
            self.start_path_execution(full_path)
        else:
            messagebox.showerror("Camino bloqueado", "No se encontró una ruta libre de colisiones.")

    def solve_ik(self):
        request = self._read_manual_pose()
        if request is None:
            return
        x, y, z, pitch, roll = request
        current = tuple(self.servos[k].get() for k in ('B', 'H', 'C', 'P', 'Y'))
        angles = self.kin.inverse_kinematics_iterative(x, y, z, pitch, *current[:4])
        if angles is None:
            messagebox.showwarning("Inalcanzable", "No se puede alcanzar la posición con la orientación y los límites solicitados.")
            return
        self.start_path_execution([current, (*angles, roll)])

    def animate_path_simulation(self, path):
        for q in path:
            s1, s2, s3, s4 = q
            self.servos['B'].set(int(s1))
            self.servos['H'].set(int(s2))
            self.servos['C'].set(int(s3))
            self.servos['P'].set(int(s4))
            for k in ['B','H','C','P']:
                self.slider_labels[k].configure(text=f"{self.servos[k].get()}")
            self.update_plot()
            self.update()
            time.sleep(0.08)

    def start_path_execution(self, path, send_to_hw=True, on_complete=None, keys=None):
        if not path: return
        self._cancel_manual_motion()
        self.current_path = path
        self.current_waypoint_idx = 0
        self.is_moving = True
        self.send_to_hw = send_to_hw
        self.on_complete = on_complete
        
        num_joints = len(path[0])
        if keys is None:
            self.path_keys = ['B', 'H', 'C', 'P', 'Y'][:num_joints]
        else:
            self.path_keys = keys
        if any(len(q) != len(self.path_keys) or any(not math.isfinite(v) or not JOINT_LIMITS[k]['min'] <= v <= JOINT_LIMITS[k]['max']
                   for k, v in zip(self.path_keys, q)) for q in path):
            self.is_moving = False
            return
            
        self.move_step()

    def move_step(self):
        self._motion_job = None
        if not hasattr(self, 'is_moving') or not self.is_moving or self.current_waypoint_idx >= len(self.current_path):
            self.is_moving = False
            if hasattr(self, 'on_complete') and self.on_complete:
                self.on_complete()
            return
            
        target_q = np.array(self.current_path[self.current_waypoint_idx], dtype=float)
        keys = self.path_keys
        
        current_q = np.array([self.servos[k].get() for k in keys], dtype=float)
        
        dist = np.linalg.norm(target_q - current_q)
        step_size = self.get_step_size()
        
        if dist <= step_size:
            current_q = target_q
            self.current_waypoint_idx += 1
        else:
            direction = (target_q - current_q) / max(dist, 0.001)
            current_q += direction * step_size
            
        for idx, k in enumerate(keys):
            val = float(current_q[idx])
            if val != self.servos[k].get():
                self.servos[k].set(val)
                if k in self.slider_labels:
                    self.slider_labels[k].configure(text=f"{val}")
                if self.send_to_hw:
                    self.send_to_arduino(k, val)
                if k == 'G':
                    is_open = abs(val - GRIPPER_OPEN_DEG) < abs(val - GRIPPER_CLOSED_DEG)
                    if is_open:
                        self.garra_state.set(True)
                        self.btn_garra.configure(text=f"Garra (Abierta {int(GRIPPER_OPEN_DEG)}°)", progress_color=GREEN)
                    else:
                        self.garra_state.set(False)
                        self.btn_garra.configure(text=f"Garra (Cerrada {int(GRIPPER_CLOSED_DEG)}°)", progress_color=RED)
                
        self._sync_manual_target()
        self.update_plot()
        
        if self.is_moving:
            self._motion_job = self.after(40, self.move_step)

    def go_home(self):
        self.start_home_sequence()

    def plot_3d_prism(self, ax, p0, p1, R=12, sides=8, color='#aaaaaa'):
        v = np.array(p1) - np.array(p0)
        mag = np.linalg.norm(v)
        if mag < 1e-3: return
        v = v / mag
        
        not_v = np.array([1, 0, 0])
        if abs(np.dot(v, not_v)) > 0.99:
            not_v = np.array([0, 1, 0])
            
        n1 = np.cross(v, not_v)
        n1 /= np.linalg.norm(n1)
        n2 = np.cross(v, n1)
        
        t = np.linspace(0, mag, 2) 
        offset = np.pi/4 if sides == 4 else 0
        theta = np.linspace(offset, 2 * np.pi + offset, sides + 1) 
        t, theta = np.meshgrid(t, theta)
        
        X = p0[0] + v[0] * t + R * np.sin(theta) * n1[0] + R * np.cos(theta) * n2[0]
        Y = p0[1] + v[1] * t + R * np.sin(theta) * n1[1] + R * np.cos(theta) * n2[1]
        Z = p0[2] + v[2] * t + R * np.sin(theta) * n1[2] + R * np.cos(theta) * n2[2]
        
        ax.plot_surface(X, Y, Z, color=color, shade=True, linewidth=0)

    def draw_joint_cylinder(self, ax, p, z_axis, length=40, R=18, color='red'):
        p0 = np.array(p) - np.array(z_axis) * (length/2)
        p1 = np.array(p) + np.array(z_axis) * (length/2)
        self.plot_3d_prism(ax, p0, p1, R=R, sides=8, color=color)

    def draw_gripper(self, ax, p, T_matrix, gripper_angle, rot_z=0.0):
        if abs(GRIPPER_OPEN_DEG - GRIPPER_CLOSED_DEG) > 1e-3:
            norm_aperture = np.clip((gripper_angle - GRIPPER_CLOSED_DEG) /
                                    (GRIPPER_OPEN_DEG - GRIPPER_CLOSED_DEG), 0, 1)
        else:
            norm_aperture = 0.0
        aperture = 5 + norm_aperture * 25.0
        
        x_ee = T_matrix[0:3, 0]
        y_ee = T_matrix[0:3, 1]
        
        if rot_z != 0.0:
            c, s = math.cos(rot_z), math.sin(rot_z)
            x_ee = np.array([x_ee[0]*c - x_ee[1]*s, x_ee[0]*s + x_ee[1]*c, x_ee[2]])
            y_ee = np.array([y_ee[0]*c - y_ee[1]*s, y_ee[0]*s + y_ee[1]*c, y_ee[2]])
            
        p_base0 = np.array(p)
        p_base1 = np.array(p) + x_ee * 30
        self.plot_3d_prism(ax, p_base0, p_base1, R=18, sides=8, color="#333333")
        
        cross_p0 = p_base1 - y_ee * (aperture + 5)
        cross_p1 = p_base1 + y_ee * (aperture + 5)
        self.plot_3d_prism(ax, cross_p0, cross_p1, R=6, sides=4, color="#555555")
        
        d1_p0 = p_base1 + y_ee * aperture
        d1_p1 = d1_p0 + x_ee * 89
        self.plot_3d_prism(ax, d1_p0, d1_p1, R=4, sides=4, color=TEXT_PRIMARY)
        
        d2_p0 = p_base1 - y_ee * aperture
        d2_p1 = d2_p0 + x_ee * 89
        self.plot_3d_prism(ax, d2_p0, d2_p1, R=4, sides=4, color=TEXT_PRIMARY)

    def draw_agv_3d(self, ax, center_x, center_y, theta):
        """Dibuja el chasis móvil AGV y las 4 ruedas omnidireccionales 60MM-K."""
        l, w, h = 240.0, 180.0, 45.0
        z_bot = 15.0
        z_top = z_bot + h
        cos_th = math.cos(theta)
        sin_th = math.sin(theta)
        
        def tf(lx, ly, lz):
            return (center_x + lx * cos_th - ly * sin_th,
                    center_y + lx * sin_th + ly * cos_th,
                    lz)

        # 1. Chasis Box (Vértices perimetrales)
        corners = [(-l/2, -w/2), (l/2, -w/2), (l/2, w/2), (-l/2, w/2), (-l/2, -w/2)]
        top_pts = [tf(cx, cy, z_top) for cx, cy in corners]
        bot_pts = [tf(cx, cy, z_bot) for cx, cy in corners]
        
        tx, ty, tz = zip(*top_pts)
        bx, by, bz = zip(*bot_pts)
        
        # Estructura del chasis
        ax.plot(tx, ty, tz, color="#7AA2F7", linewidth=2.0)
        ax.plot(bx, by, bz, color="#414868", linewidth=1.5)
        for i in range(4):
            ax.plot([tx[i], bx[i]], [ty[i], by[i]], [tz[i], bz[i]], color="#7AA2F7", linewidth=1.5)

        # Cubierta superior del chasis
        xs = np.array([[tx[0], tx[1]], [tx[3], tx[2]]])
        ys = np.array([[ty[0], ty[1]], [ty[3], ty[2]]])
        zs = np.array([[tz[0], tz[1]], [tz[3], tz[2]]])
        ax.plot_surface(xs, ys, zs, color="#24283B", alpha=0.9, shade=True)

        # Flecha de orientación frontal (+X local)
        p_front = tf(l/2 + 35, 0, z_top - 10)
        p_mid = tf(0, 0, z_top)
        ax.quiver(p_mid[0], p_mid[1], p_mid[2], 
                  p_front[0] - p_mid[0], p_front[1] - p_mid[1], 0,
                  color="#FF9E64", linewidth=2.5, arrow_length_ratio=0.25)

        # 2. Ruedas Omnidireccionales 60MM-K (Amarillas con rodillos oscuros)
        wheel_r = 30.0  # Radio 30 mm (diámetro 60 mm)
        wheel_w = 24.0  # Ancho de rueda
        wheel_locs = [
            (l/2 - 38,  w/2 + 10),  # Delantera Izquierda
            (l/2 - 38, -w/2 - 10),  # Delantera Derecha
            (-l/2 + 38, w/2 + 10),  # Trasera Izquierda
            (-l/2 + 38, -w/2 - 10)  # Trasera Derecha
        ]
        for wx, wy in wheel_locs:
            # Cuerpo principal amarillo (8 lados para render rápido)
            p_in = tf(wx, wy - wheel_w/2, wheel_r)
            p_out = tf(wx, wy + wheel_w/2, wheel_r)
            self.plot_3d_prism(ax, p_in, p_out, R=wheel_r, sides=8, color="#FFCC00")
            # Núcleo y rodillos oscuros
            p_hub_in = tf(wx, wy - wheel_w/2 - 1, wheel_r)
            p_hub_out = tf(wx, wy + wheel_w/2 + 1, wheel_r)
            self.plot_3d_prism(ax, p_hub_in, p_hub_out, R=wheel_r * 0.45, sides=6, color="#1A1B26")

    def _draw_scene(self, ax, canvas, points, matrices, s6):
        """Renderiza la simulación 3D conjunta del AGV y Brazo en la pista de 1m x 1m."""
        ax.clear()
        ax.set_facecolor(BG_COLOR)
        
        # 1. Pista / Arena 1.0 m x 1.0 m (1000 x 1000 mm) con Rejilla optimizada cada 200 mm
        xx, yy = np.meshgrid(np.linspace(-500, 500, 6), np.linspace(-500, 500, 6))
        ax.plot_wireframe(xx, yy, np.zeros_like(xx), color="#2F3549", linewidth=1.0, alpha=0.7)

        # Muros delimitadores de la arena (Pista cerrada)
        border_x = [-500, 500, 500, -500, -500]
        border_y = [-500, -500, 500, 500, -500]
        ax.plot(border_x, border_y, [0]*5, color="#7AA2F7", linewidth=2.5)
        ax.plot(border_x, border_y, [45]*5, color="#414868", linewidth=1.5)
        for i in range(4):
            ax.plot([border_x[i], border_x[i]], [border_y[i], border_y[i]], [0, 45], color="#7AA2F7", linewidth=2.0)

        # 2. Trayectoria / Trail de Odometría del AGV en el piso
        if len(self.agv_trail) > 1:
            tx = [p[0] for p in self.agv_trail]
            ty = [p[1] for p in self.agv_trail]
            tz = [2.0] * len(self.agv_trail)
            ax.plot(tx, ty, tz, color="#7DCFFF", linewidth=2.0, linestyle="--", alpha=0.9)

        # 3. Obstáculos en el Entorno
        for obs in self.col_engine.obstacles:
            c = obs['center']
            r = obs['radius']
            u = np.linspace(0, 2 * np.pi, 15)
            v = np.linspace(0, np.pi, 10)
            ox = c[0] + r * np.outer(np.cos(u), np.sin(v))
            oy = c[1] + r * np.outer(np.sin(u), np.sin(v))
            oz = c[2] + r * np.outer(np.ones(np.size(u)), np.cos(v))
            ax.plot_surface(ox, oy, oz, color=RED, alpha=0.5, shade=True, linewidth=0)
            
        # 4. Objetivo de Visión (Cubo/Esfera de agarre)
        if hasattr(self, 'vision_target') and self.vision_target:
            tx, ty, tz = self.vision_target
            u = np.linspace(0, 2 * np.pi, 10)
            v = np.linspace(0, np.pi, 10)
            bx = tx + 12 * np.outer(np.cos(u), np.sin(v))
            by = ty + 12 * np.outer(np.sin(u), np.sin(v))
            bz = tz + 12 * np.outer(np.ones(np.size(u)), np.cos(v))
            ax.plot_surface(bx, by, bz, color="#FF9E64", alpha=0.85, shade=True)

        # 5. Obtener Posición Global del AGV
        rx = self.rover.pose.x if hasattr(self, 'rover') else 0.0
        ry = self.rover.pose.y if hasattr(self, 'rover') else 0.0
        th = self.rover.pose.theta if hasattr(self, 'rover') else 0.0
        cos_th = math.cos(th)
        sin_th = math.sin(th)
        z_mount = 60.0 # Altura de la cubierta superior del chasis AGV

        # Dibujar Chasis AGV con Ruedas 60MM-K
        self.draw_agv_3d(ax, rx, ry, th)

        # 6. Transformación Cinemática del Brazo al Marco Global (Montado sobre el Carro)
        def tf_point(p):
            return np.array([
                rx + p[0]*cos_th - p[1]*sin_th,
                ry + p[0]*sin_th + p[1]*cos_th,
                z_mount + p[2]
            ])
            
        def tf_vec(v):
            return np.array([
                v[0]*cos_th - v[1]*sin_th,
                v[0]*sin_th + v[1]*cos_th,
                v[2]
            ])

        tf_pts = [tf_point(p) for p in points]

        # Base del brazo sobre el chasis
        self.plot_3d_prism(ax, tf_point([0,0,0]), tf_point([0,0,self.kin.L1 * 0.8]), R=38, sides=8, color=SURFACE_LIGHT)

        # Eslabones del Brazo
        for i in range(len(points)-1):
            if i == 0 or i == 4:
                continue
            self.plot_3d_prism(ax, tf_pts[i], tf_pts[i+1], R=15, sides=12, color=TEXT_PRIMARY)

        # Articulaciones Cilíndricas
        joint_color = PURPLE
        z0 = tf_vec([0, 0, 1])
        self.draw_joint_cylinder(ax, tf_pts[0], z0, length=42, R=20, color=joint_color)
        
        z1 = tf_vec(matrices['T01'][0:3, 2])
        self.draw_joint_cylinder(ax, tf_pts[1], z1, length=52, R=20, color=joint_color)
        
        z2 = tf_vec(matrices['T02'][0:3, 2])
        self.draw_joint_cylinder(ax, tf_pts[2], z2, length=42, R=18, color=joint_color)
        
        z3 = tf_vec(matrices['T03'][0:3, 2])
        self.draw_joint_cylinder(ax, tf_pts[3], z3, length=32, R=16, color=joint_color)
        
        z4 = tf_vec(matrices['T04'][0:3, 2])
        self.draw_joint_cylinder(ax, tf_pts[4], z4, length=32, R=16, color=joint_color)
        
        # Garra orientada con la rotación del carro
        self.draw_gripper(ax, tf_pts[4], matrices['T05'], s6, rot_z=th)

        # Ejes de Coordenadas de la Arena en la esquina (-480, -480, 0)
        ax.quiver(-480, -480, 0, 100, 0, 0, color=RED, arrow_length_ratio=0.15, linewidth=2)
        ax.quiver(-480, -480, 0, 0, 100, 0, color=GREEN, arrow_length_ratio=0.15, linewidth=2)
        ax.quiver(-480, -480, 0, 0, 0, 100, color=BLUE, arrow_length_ratio=0.15, linewidth=2)

        # Límites de la pista escalada (1000 mm x 1000 mm)
        limit = 520
        ax.set_xlim([-limit, limit])
        ax.set_ylim([-limit, limit])
        ax.set_zlim([0, limit])
        ax.view_init(elev=30, azim=-60)
        ax.set_axis_off()

        canvas.draw_idle()

    def on_tab_changed(self):
        self.update_plot(force=True)

    def _delayed_update_plot(self):
        self._plot_pending = False
        self.update_plot(force=True)

    def update_plot(self, force=False):
        now = time.time()
        # Throttle inteligente a 20 FPS (0.05s) para mantener la GUI a 60 FPS
        if not force and hasattr(self, 'last_plot_time') and (now - self.last_plot_time) < 0.05:
            if not getattr(self, '_plot_pending', False):
                self._plot_pending = True
                self.after(50, self._delayed_update_plot)
            return
        self.last_plot_time = now
        self._plot_pending = False

        s1 = self.servos['B'].get()
        s2 = self.servos['H'].get()
        s3 = self.servos['C'].get()
        s4 = self.servos['P'].get()
        s5 = self.servos['Y'].get()
        s6 = self.servos['G'].get()

        points = self.kin.forward_kinematics(s1, s2, s3, s4, s5)
        matrices = self.kin.get_dh_matrices(s1, s2, s3, s4, s5)
        
        active_tab = self.tabview.get() if hasattr(self, 'tabview') else ""
        if "Gemelo Digital" in active_tab:
            self.fig.patch.set_facecolor(BG_COLOR)
            self._draw_scene(self.ax, self.canvas, points, matrices, s6)
        elif "Control por Mando" in active_tab and hasattr(self, 'ax_xbox') and hasattr(self, 'canvas_xbox'):
            self.fig_xbox.patch.set_facecolor(BG_COLOR)
            self._draw_scene(self.ax_xbox, self.canvas_xbox, points, matrices, s6)
        elif "Obstáculos" in active_tab and hasattr(self, 'ax_obs') and hasattr(self, 'canvas_obs'):
            self.fig_obs.patch.set_facecolor(BG_COLOR)
            self._draw_scene(self.ax_obs, self.canvas_obs, points, matrices, s6)
        
        self.sync_cartesian_ui()
        self.update_math_tab()
        self.evaluate_risk()

    def sync_cartesian_ui(self):
        s1 = self.servos['B'].get()
        s2 = self.servos['H'].get()
        s3 = self.servos['C'].get()
        s4 = self.servos['P'].get()
        s5 = self.servos['Y'].get()
        x, y, z, pitch = self.kin.get_ee_pose(s1, s2, s3, s4, s5)
        
        self.coords['X'].set(f"{x:.1f}")
        self.coords['Y'].set(f"{y:.1f}")
        self.coords['Z'].set(f"{z:.1f}")
        self.coords['Pitch'].set(f"{pitch:.1f}")
        self.coords['Yaw'].set(f"{s5:.1f}")
        
        self.update_ik_math(x, y, z, pitch)

    def toggle_connection(self):
        if not self.connected:
            self.serial = SerialManager(SERIAL_PORT, BAUD_RATE)
            if self.serial.arduino:
                self.connected = True
                self.btn_connect.configure(text="Desconectar Hardware", fg_color=RED, hover_color=RED_HOVER)
                
                for k in ['B', 'H', 'C', 'P', 'Y', 'G']:
                    self.send_to_arduino(k, self.servos[k].get())
            else:
                messagebox.showerror("Error Serial", "Arduino desconectado o COM incorrecto.")
        else:
            if self.serial:
                self.serial.close()
            self.connected = False
            self.btn_connect.configure(text="Conectar Brazo Físico", fg_color=GREEN, hover_color=GREEN_HOVER)

    def send_to_arduino(self, motor_id, angle):
        if motor_id not in JOINT_LIMITS or not math.isfinite(angle):
            return False
        if not JOINT_LIMITS[motor_id]['min'] <= angle <= JOINT_LIMITS[motor_id]['max']:
            return False
        angle = joint_to_hardware(motor_id, angle)
        if self.connected and self.serial:
            return self.serial.send_command(motor_id, angle)

    def on_closing(self):
        if self.connected and self.serial:
            self.serial.close()
        plt.close('all')
        self.quit()
        self.destroy()


    def calculate_posture_risk(self, s1, s2, s3, s4, s5=90):
        risk = 0.0
        keys = ['B', 'H', 'C', 'P', 'Y']
        for s, k in zip([s1, s2, s3, s4, s5], keys):
            limit_min = JOINT_LIMITS[k]['min']
            limit_max = JOINT_LIMITS[k]['max']
            margin = 5.0 # Margen de seguridad en grados
            
            if s < limit_min + margin: 
                risk = max(risk, (limit_min + margin - s) / margin)
            if s > limit_max - margin: 
                risk = max(risk, (s - (limit_max - margin)) / margin)
        q1, q2, q3, q4, q5 = self.kin.servo_to_math_angles(s1, s2, s3, s4, s5)
        abs_q3 = q2 + q3
        abs_q4 = abs_q3 + q4
        r_wrist = self.kin.L2 * math.cos(q2) + self.kin.L3 * math.cos(abs_q3)
        z_wrist = self.kin.L1 + self.kin.L2 * math.sin(q2) + self.kin.L3 * math.sin(abs_q3)
        D = math.sqrt(r_wrist**2 + (z_wrist - self.kin.L1)**2)
        max_reach = self.kin.L2 + self.kin.L3
        min_reach = abs(self.kin.L2 - self.kin.L3)
        r_ee = r_wrist + self.kin.L4 * math.cos(abs_q4)
        load_ratio = abs(r_ee) / (self.kin.L2 + self.kin.L3 + self.kin.L4)
        if D > max_reach * 0.88 and load_ratio > 0.45:
            stretch_risk = (D - max_reach * 0.88) / (max_reach * 0.12)
            risk = max(risk, stretch_risk * ((load_ratio - 0.45) / 0.55))
        if D < min_reach + 25:
            risk = max(risk, (min_reach + 25 - D) / 25.0)
        elbow_authority = abs(math.sin(q3))
        if elbow_authority < 0.35 and load_ratio > 0.45:
            elbow_risk = (0.35 - elbow_authority) / 0.35
            risk = max(risk, elbow_risk * ((load_ratio - 0.45) / 0.55))
        if load_ratio > 0.70:
            risk = max(risk, (load_ratio - 0.70) / 0.30)
        return min(1.0, max(0.0, risk))

    def queue_servo_command(self, motor_id, angle, delay_ms=25):
        angle = max(0, min(180, int(angle)))
        self._servo_targets[motor_id] = angle
        if motor_id in self._servo_send_jobs:
            return
        self._servo_send_jobs[motor_id] = self.after(delay_ms, lambda m=motor_id: self._send_queued_servo_command(m))

    def _send_queued_servo_command(self, motor_id):
        if motor_id in self._servo_send_jobs:
            del self._servo_send_jobs[motor_id]
        if motor_id in self._servo_targets:
            target = self._servo_targets[motor_id]
            self.send_to_arduino(motor_id, target)

    def is_posture_blocked(self, values):
        risk = self.calculate_posture_risk(values['B'], values['H'], values['C'], values['P'], values['Y'])
        current = self.calculate_posture_risk(
            self.servos['B'].get(),
            self.servos['H'].get(),
            self.servos['C'].get(),
            self.servos['P'].get(),
            self.servos['Y'].get()
        )
        return risk > 0.8 and risk >= current - 0.03, risk

    def show_risk_alert(self, risk):
        if self._risk_alert_active: return
        self._risk_alert_active = True
        messagebox.showwarning(
            "Movimiento bloqueado",
            f"Riesgo alto detectado ({risk:.2f}).\n"
            "El movimiento no se envio al robot para evitar forzar los servos.\n"
            "Mueve primero hombro/codo a una postura mas segura o usa HOME."
        )
        self._risk_alert_active = False

    def start_home_sequence(self, on_complete=None, fast=False):
        self._cancel_manual_motion()
        if self._home_sequence_job is not None:
            self.after_cancel(self._home_sequence_job)
            self._home_sequence_job = None
            
        target_b = JOINT_LIMITS['B']['init']
        target_h = JOINT_LIMITS['H']['init']
        target_c = JOINT_LIMITS['C']['init']
        target_p = JOINT_LIMITS['P']['init']
        
        target_y = JOINT_LIMITS['Y']['init']
        self.servos['Y'].set(target_y)
        if 'Y' in self.slider_labels:
            self.slider_labels['Y'].configure(text=f"{target_y}")
        self.send_to_arduino('Y', target_y)
        
        target_g = JOINT_LIMITS['G']['init']
        self.servos['G'].set(target_g)
        self.send_to_arduino('G', target_g)
        if target_g == GRIPPER_OPEN_DEG:
            self.garra_state.set(True)
            self.btn_garra.configure(text=f"Garra (Abierta {int(GRIPPER_OPEN_DEG)}°)", progress_color=GREEN)
        else:
            self.garra_state.set(False)
            self.btn_garra.configure(text=f"Garra (Cerrada {int(GRIPPER_CLOSED_DEG)}°)", progress_color=RED)

        if fast:
            self.servos['B'].set(target_b)
            self.servos['H'].set(target_h)
            self.servos['C'].set(target_c)
            self.servos['P'].set(target_p)
            for k in ['B','H','C','P']:
                self.slider_labels[k].configure(text=f"{self.servos[k].get()}")
                self.send_to_arduino(k, self.servos[k].get())
            self.update_plot()
            if on_complete:
                on_complete()
        else:
            current_q = (self.servos['B'].get(), self.servos['H'].get(), self.servos['C'].get(), self.servos['P'].get())
            target_q = (target_b, target_h, target_c, target_p)
            
            # --- RUTINA ANTI-BACKLASH (Unidirectional Approach) ---
            # Vamos a un punto de overshoot (+10 grados en la Base) antes de ir a Home
            overshoot_b = min(target_b + 10, JOINT_LIMITS['B']['max'])
            intermediate_q = (overshoot_b, target_h, target_c, target_p)
            
            # Repetimos el punto de overshoot varias veces para forzar una pausa física de ~1 segundo.
            # Así aseguramos que el servo llega realmente a 100° antes de regresar a 90°.
            path = [current_q] + [intermediate_q]*50 + [target_q]
            
            self.start_path_execution(path)
            if on_complete:
                # We can't wait synchronously, so we just run it after an estimated time or instantly for now.
                # Usually on_complete is only for window close, which we made fast=True below.
                pass

    def close_with_home(self, event=None):
        if self._closing: return "break"
        self._closing = True
        self.start_home_sequence(on_complete=self.on_closing_final)
        return "break"
        
    # ================= FUNCIONES DE VISION =================
    
    def setup_vision_tab(self, font_title, font_bold, font_main):
        self.tab_vision.grid_columnconfigure(0, weight=2, minsize=400)
        self.tab_vision.grid_columnconfigure(1, weight=1, minsize=350)
        
        # Panel Izquierdo: Video
        video_frame = ctk.CTkFrame(self.tab_vision, fg_color="transparent")
        video_frame.grid(row=0, column=0, sticky="nsew", padx=10, pady=10)
        
        self.lbl_video = tk.Label(video_frame, bg=BG_COLOR)
        self.lbl_video.pack(fill="both", expand=True)
        self.lbl_video.bind("<Button-1>", self.on_video_click)
        
        cam_controls = ctk.CTkFrame(video_frame, fg_color="transparent")
        cam_controls.pack(pady=10)
        
        self.cam_index_var = ctk.StringVar(value="1")
        ctk.CTkLabel(cam_controls, text="Índice de Cámara:").pack(side="left", padx=5)
        cam_selector = ctk.CTkOptionMenu(cam_controls, variable=self.cam_index_var, values=["0", "1", "2", "3", "4"], width=60)
        cam_selector.pack(side="left", padx=5)
        
        self.btn_cam = ctk.CTkButton(cam_controls, text="Iniciar Cámara", font=font_bold, 
                                fg_color=GREEN, hover_color=GREEN_HOVER, text_color=BG_COLOR,
                                command=self.toggle_camera)
        self.btn_cam.pack(side="left", padx=10)
        
        # Panel Derecho: Controles
        ctrl_frame = ctk.CTkFrame(self.tab_vision, fg_color="transparent")
        ctrl_frame.grid(row=0, column=1, sticky="nsew", padx=10, pady=10)
        
        self.vision_subtabs = ctk.CTkTabview(ctrl_frame, fg_color=SURFACE_COLOR, segmented_button_selected_color=BLUE, segmented_button_selected_hover_color=BLUE_HOVER)
        self.vision_subtabs.pack(fill="both", expand=True)
        
        tab_track = self.vision_subtabs.add("Seguimiento")
        tab_hsv = self.vision_subtabs.add("Calibración HSV")
        tab_virtual = self.vision_subtabs.add("Tablero Virtual")
        self.setup_virtual_board_tab(tab_virtual)
        

        # --- TAB SEGUIMIENTO ---
        tab_track_scroll = ctk.CTkScrollableFrame(tab_track, fg_color="transparent")
        tab_track_scroll.pack(fill="both", expand=True)
        
        calib_frame = ctk.CTkFrame(tab_track_scroll, fg_color=SURFACE_LIGHT, corner_radius=10)
        calib_frame.pack(fill="x", pady=10, padx=5)
        ctk.CTkLabel(calib_frame, text="Mapeo 2D", font=font_bold).pack(pady=5)
        ctk.CTkButton(calib_frame, text="Calibrar 4 Puntos", command=self.start_calibration).pack(pady=5)
        
        ctk.CTkLabel(tab_track_scroll, text="Objetos Detectados", font=font_bold, text_color=TEXT_PRIMARY).pack(pady=(15, 5))
        self.lst_objects = ctk.CTkTextbox(tab_track_scroll, height=150, font=ctk.CTkFont(family="Consolas", size=12))
        self.lst_objects.pack(fill="x", padx=5)
        
        frame_color = ctk.CTkFrame(tab_track_scroll, fg_color="transparent")
        frame_color.pack(pady=(5, 5))
        ctk.CTkLabel(frame_color, text="Objetivo:", text_color=TEXT_PRIMARY).pack(side="left", padx=5)
        self.combo_target_color = ctk.CTkComboBox(frame_color, values=list(self.tracker.colors.keys()), width=100)
        self.combo_target_color.pack(side="left")
        
        frame_z = ctk.CTkFrame(tab_track_scroll, fg_color="transparent")
        frame_z.pack(pady=5)
        ctk.CTkLabel(frame_z, text="Z de Agarre (mm):", text_color=TEXT_PRIMARY).pack(side="left", padx=5)
        self.entry_z = ctk.CTkEntry(frame_z, width=60)
        self.entry_z.insert(0, "-30.2")
        self.entry_z.pack(side="left")
        
        frame_offset = ctk.CTkFrame(tab_track_scroll, fg_color="transparent")
        frame_offset.pack(pady=5)
        ctk.CTkLabel(frame_offset, text="Offset (X, Y):", text_color=TEXT_PRIMARY).pack(side="left", padx=5)
        self.entry_offset_x = ctk.CTkEntry(frame_offset, width=45)
        self.entry_offset_x.insert(0, str(VISION_OFFSET_X))
        self.entry_offset_x.pack(side="left", padx=2)
        self.entry_offset_y = ctk.CTkEntry(frame_offset, width=45)
        self.entry_offset_y.insert(0, str(VISION_OFFSET_Y))
        self.entry_offset_y.pack(side="left", padx=2)
        
        frame_dest = ctk.CTkFrame(tab_track_scroll, fg_color="transparent")
        frame_dest.pack(pady=5)
        
        self.btn_select_dest = ctk.CTkButton(frame_dest, text="📍 Fijar Destino (Click en Video)", fg_color=SURFACE_LIGHT, text_color=TEXT_PRIMARY, command=self.toggle_dest_mode)
        self.btn_select_dest.pack(pady=5)
        
        dest_coords_frame = ctk.CTkFrame(frame_dest, fg_color="transparent")
        dest_coords_frame.pack()
        
        ctk.CTkLabel(dest_coords_frame, text="X:", text_color=TEXT_PRIMARY).pack(side="left")
        self.entry_dest_x = ctk.CTkEntry(dest_coords_frame, width=50)
        self.entry_dest_x.insert(0, "200")
        self.entry_dest_x.pack(side="left", padx=2)
        
        ctk.CTkLabel(dest_coords_frame, text="Y:", text_color=TEXT_PRIMARY).pack(side="left")
        self.entry_dest_y = ctk.CTkEntry(dest_coords_frame, width=50)
        self.entry_dest_y.insert(0, "150")
        self.entry_dest_y.pack(side="left", padx=2)
        
        ctk.CTkLabel(dest_coords_frame, text="Z:", text_color=TEXT_PRIMARY).pack(side="left")
        self.entry_dest_z = ctk.CTkEntry(dest_coords_frame, width=50)
        self.entry_dest_z.insert(0, "-30.2")
        self.entry_dest_z.pack(side="left", padx=2)
        
        self.is_selecting_dest = False
        
        ctk.CTkButton(tab_track_scroll, text="Simular Pick & Place", fg_color=BLUE, hover_color=BLUE_HOVER, command=self.simulate_and_pick).pack(pady=10)
        
        self.btn_repeat = ctk.CTkButton(tab_track_scroll, text="Repetir Último Movimiento", fg_color="#d63384", hover_color="#b02a6c", command=self.repeat_last_movement)
        self.btn_repeat.pack(pady=5)
        
        # --- SECUENCIA AUTOMÁTICA ---
        frame_secuencia = ctk.CTkFrame(tab_track_scroll, fg_color=SURFACE_LIGHT, corner_radius=10)
        frame_secuencia.pack(fill="x", pady=15, padx=5)
        ctk.CTkLabel(frame_secuencia, text="Secuencia Automática", font=font_bold).pack(pady=5)
        
        self.listbox_secuencia = ctk.CTkTextbox(frame_secuencia, height=80, font=ctk.CTkFont(family="Consolas", size=12))
        self.listbox_secuencia.pack(fill="x", padx=5, pady=5)
        
        btns_sec_frame = ctk.CTkFrame(frame_secuencia, fg_color="transparent")
        btns_sec_frame.pack(pady=5)
        
        ctk.CTkButton(btns_sec_frame, text="+ Añadir Obj. Actual", width=120, command=self.add_to_sequence).pack(side="left", padx=5)
        ctk.CTkButton(btns_sec_frame, text="Limpiar", width=80, fg_color=RED, hover_color=RED_HOVER, command=self.clear_sequence).pack(side="left", padx=5)
        
        self.btn_exec_sec = ctk.CTkButton(frame_secuencia, text="▶ Ejecutar Secuencia", font=font_bold, fg_color=GREEN, hover_color=GREEN_HOVER, command=self.start_auto_sequence)
        self.btn_exec_sec.pack(pady=10)
        
        self.is_auto_sequence = False
        self.sequence_queue = []
        self.sequence_index = 0
        
        # --- TAB CALIBRACION HSV ---
        color_frame = ctk.CTkScrollableFrame(tab_hsv, fg_color="transparent")
        color_frame.pack(fill="both", expand=True)
        
        ctk.CTkLabel(color_frame, text="Calibración de Colores (Fondo Negro)", font=font_bold).pack(pady=5)
        
        self.calib_color_var = ctk.StringVar(value="Rojo")
        color_menu = ctk.CTkOptionMenu(color_frame, variable=self.calib_color_var, values=["Rojo", "Azul", "Amarillo", "Negro"], command=self.on_calib_color_change)
        color_menu.pack(pady=10)
        
        self.hsv_sliders = {}
        for name in ["H_min", "S_min", "V_min", "H_max", "S_max", "V_max"]:
            row = ctk.CTkFrame(color_frame, fg_color="transparent")
            row.pack(fill="x", padx=5, pady=2)
            ctk.CTkLabel(row, text=name, width=50, anchor="w").pack(side="left")
            max_val = 180 if "H" in name else 255
            slider = ctk.CTkSlider(row, from_=0, to=max_val, command=lambda v, n=name: self.on_hsv_slider_change(n, v))
            slider.pack(side="left", fill="x", expand=True, padx=5)
            lbl = ctk.CTkLabel(row, text="0", width=30)
            lbl.pack(side="left")
            self.hsv_sliders[name] = {'slider': slider, 'label': lbl}
            
        ctk.CTkButton(color_frame, text="Guardar Config", command=self.tracker.save_config).pack(pady=15)
        
        # Iniciar sliders con el color Rojo
        self.on_calib_color_change("Rojo")
        
    def setup_virtual_board_tab(self, parent_frame):
        import tkinter as tk
        self.virtual_board_canvas = tk.Canvas(parent_frame, width=350, height=300, bg="white", highlightthickness=2, highlightbackground="#00FF00")
        self.virtual_board_canvas.pack(pady=10, anchor="center")
        
        self.lbl_virtual_target = ctk.CTkLabel(parent_frame, text="Objetivo: Ninguno", font=("Segoe UI", 14, "bold"))
        self.lbl_virtual_target.pack(pady=5)
        
        self.draw_virtual_board_grid()
        
    def draw_virtual_board_grid(self, target_row=None, target_col=None):
        self.virtual_board_canvas.delete("all")
        
        col_width = 350 / 7
        row_height = 300 / 6
        
        for i in range(1, 7):
            x = i * col_width
            self.virtual_board_canvas.create_line(x, 0, x, 300, fill="#CCCCCC", width=1)
            
        for i in range(1, 6):
            y = i * row_height
            self.virtual_board_canvas.create_line(0, y, 350, y, fill="#CCCCCC", width=1)
            
        self.virtual_board_canvas.create_text(col_width/2, row_height/2, text="(C7, F6)", fill="#AAAAAA", font=("Arial", 8))
        self.virtual_board_canvas.create_text(350 - col_width/2, 300 - row_height/2, text="(C1, F1)", fill="#AAAAAA", font=("Arial", 8))
        
        if target_row is not None and target_col is not None:
            y_canvas = (6 - target_row) * row_height + row_height/2
            x_canvas = (7 - target_col) * col_width + col_width/2
            
            r = 15
            self.virtual_board_canvas.create_oval(x_canvas-r, y_canvas-r, x_canvas+r, y_canvas+r, fill="#FF0000")
            self.virtual_board_canvas.create_text(x_canvas, y_canvas, text="X", fill="white", font=("Arial", 12, "bold"))
            self.lbl_virtual_target.configure(text=f"Objetivo: Fila {int(target_row)}, Columna {int(target_col)}")
            
    def update_virtual_board_from_coords(self, x_final, y_final):
        # Fila 1 = 120, Fila 6 = 320
        row = int((x_final - 100) // 40) + 1
        # Col 1 = 120, Col 7 = -120
        col = int((140 - y_final) // 40) + 1
        
        if 1 <= row <= 6 and 1 <= col <= 7:
            self.draw_virtual_board_grid(target_row=row, target_col=col)
        else:
            self.draw_virtual_board_grid(target_row=None, target_col=None)
            self.lbl_virtual_target.configure(text=f"Fuera de rango: F{row}, C{col}")        
    def on_calib_color_change(self, color_name):
        thresholds = self.tracker.colors.get(color_name)
        if thresholds:
            b = thresholds["bajos"]
            a = thresholds["altos"]
            self.set_slider_val("H_min", b[0])
            self.set_slider_val("S_min", b[1])
            self.set_slider_val("V_min", b[2])
            self.set_slider_val("H_max", a[0])
            self.set_slider_val("S_max", a[1])
            self.set_slider_val("V_max", a[2])
            
    def set_slider_val(self, name, val):
        self.hsv_sliders[name]['slider'].set(val)
        self.hsv_sliders[name]['label'].configure(text=str(int(val)))
        
    def on_hsv_slider_change(self, name, val):
        self.hsv_sliders[name]['label'].configure(text=str(int(val)))
        color_name = self.calib_color_var.get()
        if color_name in self.tracker.colors:
            bajos = [
                int(self.hsv_sliders["H_min"]['slider'].get()),
                int(self.hsv_sliders["S_min"]['slider'].get()),
                int(self.hsv_sliders["V_min"]['slider'].get())
            ]
            altos = [
                int(self.hsv_sliders["H_max"]['slider'].get()),
                int(self.hsv_sliders["S_max"]['slider'].get()),
                int(self.hsv_sliders["V_max"]['slider'].get())
            ]
            self.tracker.colors[color_name]["bajos"] = bajos
            self.tracker.colors[color_name]["altos"] = altos
        
    def toggle_camera(self):
        if not self.vision_active:
            # Actualizar el índice de la cámara según el selector
            self.camera.camera_index = int(self.cam_index_var.get())
            if self.camera.start():
                self.vision_active = True
                self.btn_cam.configure(text="Detener Cámara", fg_color=RED, hover_color=RED_HOVER)
                self.after(30, self.update_vision_loop)
        else:
            self.vision_active = False
            self.camera.stop()
            self.btn_cam.configure(text="Iniciar Cámara", fg_color=GREEN, hover_color=GREEN_HOVER)
            self.lbl_video.configure(image='')
    def draw_workspace_overlay(self, rgb):
        if not self.is_calibrating_4pts and self.workspace_polygon and len(self.workspace_polygon) == 4:
            pts = self.workspace_polygon
            cv2.line(rgb, pts[0], pts[1], (0, 255, 0), 2) # Top
            cv2.line(rgb, pts[1], pts[3], (0, 255, 0), 2) # Right
            cv2.line(rgb, pts[3], pts[2], (0, 255, 0), 2) # Bottom
            cv2.line(rgb, pts[2], pts[0], (0, 255, 0), 2) # Left
            cv2.putText(rgb, "Area de Trabajo", (pts[0][0], pts[0][1]-10), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)
            
            # Dibujar cuadricula interna (40x40mm)
            if self.cam_kinematics.H is not None:
                try:
                    H_inv = np.linalg.inv(self.cam_kinematics.H)
                    cal_dims = self.cam_kinematics.calib_dims
                    c_x = float(cal_dims.get("cx", 200))
                    c_y = float(cal_dims.get("cy", 0))
                    l_x = float(cal_dims.get("lx", 100))
                    l_y = float(cal_dims.get("ly", 200))
                    
                    x_min = c_x - (l_x / 2.0)
                    x_max = c_x + (l_x / 2.0)
                    y_min = c_y - (l_y / 2.0)
                    y_max = c_y + (l_y / 2.0)
                    
                    grid_size = 40.0
                    
                    # Generar lineas horizontales (varían en X)
                    for curr_x in np.arange(x_min + grid_size, x_max, grid_size):
                        pt_src = np.array([[[curr_x, y_min], [curr_x, y_max]]], dtype=np.float32)
                        pt_dst = cv2.perspectiveTransform(pt_src, H_inv)
                        p1 = (int(pt_dst[0][0][0]), int(pt_dst[0][0][1]))
                        p2 = (int(pt_dst[0][1][0]), int(pt_dst[0][1][1]))
                        cv2.line(rgb, p1, p2, (0, 200, 0), 1)
                        
                    # Generar lineas verticales (varían en Y)
                    for curr_y in np.arange(y_min + grid_size, y_max, grid_size):
                        pt_src = np.array([[[x_min, curr_y], [x_max, curr_y]]], dtype=np.float32)
                        pt_dst = cv2.perspectiveTransform(pt_src, H_inv)
                        p1 = (int(pt_dst[0][0][0]), int(pt_dst[0][0][1]))
                        p2 = (int(pt_dst[0][1][0]), int(pt_dst[0][1][1]))
                        cv2.line(rgb, p1, p2, (0, 200, 0), 1)
                except Exception:
                    pass

    def update_vision_loop(self):
        if not self.vision_active:
            return
            
        frame = self.camera.get_frame()
        if frame is not None:
            # Enmascarar el frame para ignorar todo lo que esté fuera del Área de Trabajo
            if not self.is_calibrating_4pts and self.workspace_polygon and len(self.workspace_polygon) == 4:
                mask = np.zeros(frame.shape[:2], dtype=np.uint8)
                pts = self.workspace_polygon
                poly_pts = np.array([[pts[0], pts[1], pts[3], pts[2]]], dtype=np.int32)
                cv2.fillPoly(mask, [poly_pts], (255,))
                frame = cv2.bitwise_and(frame, frame, mask=mask)
                
            if self.vision_subtabs.get() == "Calibración HSV":
                color_name = self.calib_color_var.get()
                img_result = self.tracker.get_calibration_result(frame, color_name)
                rgb = cv2.cvtColor(img_result, cv2.COLOR_BGR2RGB)
            elif getattr(self, 'is_moving', False):
                # Pausar detección de objetos mientras se mueve
                self.detected_blocks = []
                self.lst_objects.delete("0.0", "end")
                self.lst_objects.insert("end", "Detección pausada (En movimiento)...\n")
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                
                # Dibujar polígono guardado y cuadrícula
                self.draw_workspace_overlay(rgb)
            else:
                # Procesar frame normal
                self.detected_blocks, annotated = self.tracker.process_frame(frame)
                
                # Actualizar lista UI
                self.lst_objects.delete("0.0", "end")
                current_base = self.servos['B'].get()
                
                for block in self.detected_blocks:
                    cx, cy = block['cx'], block['cy']
                    x_real, y_real = self.cam_kinematics.pixel_to_robot(cx, cy, current_base)
                    if x_real is not None and y_real is not None:
                        # Leer offsets de la UI para mostrar la posición final
                        try:
                            off_x = float(self.entry_offset_x.get())
                            off_y = float(self.entry_offset_y.get())
                        except:
                            off_x = VISION_OFFSET_X
                            off_y = VISION_OFFSET_Y
                        snap_x, snap_y = self.snap_to_quadrant(x_real, y_real)
                        x_final = snap_x + off_x
                        y_final = snap_y + off_y
                        self.lst_objects.insert("end", f"{block['color']} -> Raw({x_real:.1f}, {y_real:.1f}) | Pick({x_final:.1f}, {y_final:.1f})\n")
                    else:
                        self.lst_objects.insert("end", f"{block['color']} -> px({cx},{cy}) [Sin Calibrar]\n")
                        
                if self.detected_blocks:
                    # Actualizar tablero virtual con el primer bloque detectado
                    first_block = self.detected_blocks[0]
                    cx, cy = first_block['cx'], first_block['cy']
                    x_real, y_real = self.cam_kinematics.pixel_to_robot(cx, cy, current_base)
                    if x_real is not None and y_real is not None:
                        try:
                            off_x = float(self.entry_offset_x.get())
                            off_y = float(self.entry_offset_y.get())
                        except:
                            off_x = VISION_OFFSET_X
                            off_y = VISION_OFFSET_Y
                        snap_x, snap_y = self.snap_to_quadrant(x_real, y_real)
                        x_final = snap_x + off_x
                        y_final = snap_y + off_y
                        self.update_virtual_board_from_coords(x_final, y_final)
                else:
                    self.update_virtual_board_from_coords(-999, -999) # Borrar marcador

                rgb = cv2.cvtColor(annotated, cv2.COLOR_BGR2RGB)
                
                # Dibujar polígono guardado y cuadrícula
                self.draw_workspace_overlay(rgb)
                
                # Dibujar clics temporales de calibración si está activo
                if self.is_calibrating_4pts:
                    pts = self.calib_image_points
                    for pt in pts:
                        cv2.circle(rgb, (pt[0], pt[1]), 5, (255, 0, 0), -1) # Rojo en RGB
                        
                    if len(pts) >= 2:
                        cv2.line(rgb, pts[0], pts[1], (255, 0, 0), 2) # Top Edge
                    if len(pts) == 4:
                        cv2.line(rgb, pts[1], pts[3], (255, 0, 0), 2) # Right Edge
                        cv2.line(rgb, pts[3], pts[2], (255, 0, 0), 2) # Bottom Edge
                        cv2.line(rgb, pts[2], pts[0], (255, 0, 0), 2) # Left Edge
                    
            # Convertir a PhotoImage para Tkinter
            img = Image.fromarray(rgb)
            imgtk = ImageTk.PhotoImage(image=img)
            self._current_imgtk = imgtk
            self.lbl_video.configure(image=imgtk)
            
        self.after(30, self.update_vision_loop)
        
    def start_calibration(self):
        if self.is_calibrating_4pts:
            return
            
        self.calib_window = ctk.CTkToplevel(self)
        self.calib_window.title("Mapeo 2D - Dimensiones")
        self.calib_window.geometry("350x350")
        self.calib_window.attributes("-topmost", True)
        
        ctk.CTkLabel(self.calib_window, text="Ingresa las medidas del rectángulo (mm):", font=("Segoe UI", 12, "bold")).pack(pady=10)
        
        frame_cx = ctk.CTkFrame(self.calib_window, fg_color="transparent")
        frame_cx.pack(pady=5)
        ctk.CTkLabel(frame_cx, text="Centro X (Adelante):", width=130, anchor="w").pack(side="left")
        self.e_cx = ctk.CTkEntry(frame_cx, width=80)
        self.e_cx.insert(0, str(self.cam_kinematics.calib_dims.get("cx", 200)))
        self.e_cx.pack(side="left", padx=5)
        
        frame_cy = ctk.CTkFrame(self.calib_window, fg_color="transparent")
        frame_cy.pack(pady=5)
        ctk.CTkLabel(frame_cy, text="Centro Y (Lados):", width=130, anchor="w").pack(side="left")
        self.e_cy = ctk.CTkEntry(frame_cy, width=80)
        self.e_cy.insert(0, str(self.cam_kinematics.calib_dims.get("cy", 0)))
        self.e_cy.pack(side="left", padx=5)
        
        frame_lx = ctk.CTkFrame(self.calib_window, fg_color="transparent")
        frame_lx.pack(pady=5)
        ctk.CTkLabel(frame_lx, text="Largo X (Profundidad):", width=130, anchor="w").pack(side="left")
        self.e_lx = ctk.CTkEntry(frame_lx, width=80)
        self.e_lx.insert(0, str(self.cam_kinematics.calib_dims.get("lx", 100)))
        self.e_lx.pack(side="left", padx=5)
        
        frame_ly = ctk.CTkFrame(self.calib_window, fg_color="transparent")
        frame_ly.pack(pady=5)
        ctk.CTkLabel(frame_ly, text="Ancho Y (Lateral):", width=130, anchor="w").pack(side="left")
        self.e_ly = ctk.CTkEntry(frame_ly, width=80)
        self.e_ly.insert(0, str(self.cam_kinematics.calib_dims.get("ly", 200)))
        self.e_ly.pack(side="left", padx=5)
        
        btn_start = ctk.CTkButton(self.calib_window, text="Iniciar Clics", fg_color=GREEN, hover_color=GREEN_HOVER, text_color="black", command=self.begin_calibration_clicks)
        btn_start.pack(pady=20)
        
    def begin_calibration_clicks(self):
        try:
            cx = float(self.e_cx.get())
            cy = float(self.e_cy.get())
            lx = float(self.e_lx.get())
            ly = float(self.e_ly.get())
            
            # Guardamos las medidas en memoria para la próxima vez
            self.cam_kinematics.calib_dims = {"cx": cx, "cy": cy, "lx": lx, "ly": ly}
            
            x_min = cx - (lx / 2.0)
            x_max = cx + (lx / 2.0)
            y_min = cy - (ly / 2.0)
            y_max = cy + (ly / 2.0)
            
            # Orden de clics requerido en la cámara:
            # 1. Superior Izquierda (Lejos, a la Izquierda) -> X max, Y max
            # 2. Superior Derecha (Lejos, a la Derecha) -> X max, Y min
            # 3. Inferior Izquierda (Cerca, a la Izquierda) -> X min, Y max
            # 4. Inferior Derecha (Cerca, a la Derecha) -> X min, Y min
            self.calib_robot_points = [
                (x_max, y_max),
                (x_max, y_min),
                (x_min, y_max),
                (x_min, y_min)
            ]
        except ValueError:
            messagebox.showerror("Error", "Por favor ingresa números válidos.")
            return
            
        cal_win = getattr(self, 'calib_window', None)
        if cal_win is not None:
            cal_win.destroy()
        self.is_calibrating_4pts = True
        self.calib_image_points = []
        self.calib_click_count = 0
        
        msg = "Haz clic en las 4 esquinas del rectángulo en este orden:\n\n"
        msg += "1. Esquina Superior Izquierda\n"
        msg += "2. Esquina Superior Derecha\n"
        msg += "3. Esquina Inferior Izquierda\n"
        msg += "4. Esquina Inferior Derecha"
        messagebox.showinfo("Calibrando", msg)
        
    def toggle_dest_mode(self):
        self.is_selecting_dest = not self.is_selecting_dest
        if self.is_selecting_dest:
            self.btn_select_dest.configure(fg_color=BLUE, text_color="white", text="ð📍 Haz click en el Destino")
        else:
            self.btn_select_dest.configure(fg_color=SURFACE_LIGHT, text_color=TEXT_PRIMARY, text="ð📍 Fijar Destino (Click en Video)")
            
    def on_video_click(self, event):
        if not self.is_calibrating_4pts and not self.is_selecting_dest:
            return
            
        frame = self.camera.get_frame()
        if frame is None:
            return
            
        img_h, img_w = frame.shape[:2]
        label_w = self.lbl_video.winfo_width()
        label_h = self.lbl_video.winfo_height()
        
        # Tkinter Label centra la imagen si el label es más grande
        offset_x = (label_w - img_w) // 2 if label_w > img_w else 0
        offset_y = (label_h - img_h) // 2 if label_h > img_h else 0
        
        cx = event.x - offset_x
        cy = event.y - offset_y
        
        # Ignorar clics fuera de la imagen real
        if cx < 0 or cx >= img_w or cy < 0 or cy >= img_h:
            return
            
        if self.is_selecting_dest:
            current_base = self.servos['B'].get()
            dest_x, dest_y = self.cam_kinematics.pixel_to_robot(cx, cy, current_base)
            if dest_x is not None:
                self.entry_dest_x.delete(0, 'end')
                self.entry_dest_x.insert(0, f"{dest_x:.1f}")
                self.entry_dest_y.delete(0, 'end')
                self.entry_dest_y.insert(0, f"{dest_y:.1f}")
                self.toggle_dest_mode() # Desactivar modo selección
            return
            
        self.calib_image_points.append((cx, cy))
        self.calib_click_count += 1
        
        if self.calib_click_count == 4:
            self.is_calibrating_4pts = False
            self.workspace_polygon = self.calib_image_points.copy()
            success = self.cam_kinematics.calibrate(self.calib_image_points, self.calib_robot_points)
            if success:
                messagebox.showinfo("Éxito", "¡Matriz de Homografía calculada y guardada!")
            else:
                messagebox.showerror("Error", "No se pudo calcular la matriz.")
                
    def repeat_last_movement(self):
        if not hasattr(self, 'last_simulated_traj') or not self.last_simulated_traj:
            messagebox.showwarning("Aviso", "No hay ningún movimiento anterior guardado en memoria.")
            return
            
        resp = messagebox.askyesno("Repetir Simulación", "¿Quieres repetir la simulación anterior?")
        if resp:
            self._ask_execution(self.last_simulated_traj)
            
    def snap_to_quadrant(self, x_real, y_real):
        try:
            cal_dims = self.cam_kinematics.calib_dims
            c_x = float(cal_dims.get("cx", 200))
            c_y = float(cal_dims.get("cy", 0))
            l_x = float(cal_dims.get("lx", 100))
            l_y = float(cal_dims.get("ly", 200))
            
            x_min = c_x - (l_x / 2.0)
            y_min = c_y - (l_y / 2.0)
            grid_size = 40.0
            
            import math
            col = int(math.floor((x_real - x_min) / grid_size))
            row = int(math.floor((y_real - y_min) / grid_size))
            
            max_col = max(0, int(math.ceil(l_x / grid_size)) - 1)
            max_row = max(0, int(math.ceil(l_y / grid_size)) - 1)
            
            col = max(0, min(col, max_col))
            row = max(0, min(row, max_row))
            
            snap_x = x_min + col * grid_size + (grid_size / 2.0)
            snap_y = y_min + row * grid_size + (grid_size / 2.0)
            return snap_x, snap_y
        except Exception:
            return x_real, y_real
            
    def simulate_and_pick(self):
        if not self.detected_blocks:
            messagebox.showwarning("Aviso", "No hay bloques detectados.")
            return
            
        target_color = self.combo_target_color.get()
        target_block = next((b for b in self.detected_blocks if b['color'] == target_color), None)
        
        if not target_block:
            messagebox.showwarning("Aviso", f"No se encontró ningún bloque de color {target_color}.")
            return
            
        current_base = self.servos['B'].get()
        target_x, target_y = self.cam_kinematics.pixel_to_robot(target_block['cx'], target_block['cy'], current_base)
        
        if target_x is None or target_y is None:
            messagebox.showwarning("Aviso", "El sistema no está calibrado (Mapeo 2D).")
            return
        
        try:
            off_x = float(self.entry_offset_x.get())
            off_y = float(self.entry_offset_y.get())
        except ValueError:
            off_x = VISION_OFFSET_X
            off_y = VISION_OFFSET_Y
            
        target_x, target_y = self.snap_to_quadrant(target_x, target_y)
        target_x += off_x
        target_y += off_y
        
        try:
            target_z = float(self.entry_z.get())
            dest_x = float(self.entry_dest_x.get())
            dest_y = float(self.entry_dest_y.get())
            dest_z = float(self.entry_dest_z.get())
        except ValueError:
            messagebox.showerror("Error", "Z de Agarre o coordenadas de Destino inválidas.")
            return
            
        self.vision_target = (target_x, target_y, target_z)
        self.vision_dest = (dest_x, dest_y, dest_z)
        print(f"Simulando Pick & Place desde X:{target_x:.1f}, Y:{target_y:.1f} hacia X:{dest_x:.1f}, Y:{dest_y:.1f}")
        
        # Cambiar automáticamente a la pestaña de simulación para que el usuario vea la animación
        self.tabview.set("💻 Gemelo Digital (3D)")
        
        self.is_moving = True
        
        import threading
        threading.Thread(target=self._sim_pick_thread, args=(target_x, target_y, target_z, dest_x, dest_y, dest_z), daemon=True).start()
        
    def add_to_sequence(self):
        color = self.combo_target_color.get()
        z_val = self.entry_z.get()
        self.sequence_queue.append({'color': color, 'z': z_val})
        self.update_sequence_ui()
        
    def clear_sequence(self):
        self.sequence_queue.clear()
        self.update_sequence_ui()
        
    def update_sequence_ui(self):
        self.listbox_secuencia.delete("0.0", "end")
        for i, item in enumerate(self.sequence_queue):
            self.listbox_secuencia.insert("end", f"{i+1}. {item['color']} (Z: {item['z']})\n")
            
    def start_auto_sequence(self):
        if not self.sequence_queue:
            messagebox.showwarning("Aviso", "La secuencia está vacía.")
            return
        
        if not self.vision_active:
            messagebox.showwarning("Aviso", "Debes encender la cámara primero.")
            return
            
        self.is_auto_sequence = True
        self.sequence_index = 0
        self.run_sequence_step()
        
    def run_sequence_step(self):
        if not self.is_auto_sequence:
            return
            
        if self.sequence_index >= len(self.sequence_queue):
            self.is_auto_sequence = False
            print("=== SECUENCIA COMPLETA ===")
            self.sequence_queue.clear()
            self.update_sequence_ui()
            # Quitamos el messagebox para evitar que la interfaz y la cámara colapsen al detener el Main Thread
            return
            
        item = self.sequence_queue[self.sequence_index]
        
        # 1. Asegurar visión actualizada (1 frame extra)
        self.update_vision_loop()
        
        # 2. Inyectar valores en UI
        self.combo_target_color.set(item['color'])
        self.entry_z.delete(0, 'end')
        self.entry_z.insert(0, str(item['z']))
        
        # 3. Lanzar Pick & Place de manera desatendida
        self.auto_exec_pending = True
        self.simulate_and_pick()
        
    def _sim_pick_thread(self, tx, ty, tz, dx, dy, dz):
        # --- FASE 1: PICK ---
        # 1. Calcular IK de Origen
        print(f"Calculando cinemática inversa Pick (Z={tz})...")
        pick_hover_ik = self.kin.inverse_kinematics_auto_pitch(tx, ty, tz + 40.0)
        pick_ik = self.kin.inverse_kinematics_auto_pitch(tx, ty, tz)
        
        # 2. Calcular IK de Destino
        print(f"Calculando cinemática inversa Place (Z={dz})...")
        dest_hover_ik = self.kin.inverse_kinematics_auto_pitch(dx, dy, dz + 40.0)
        dest_ik = self.kin.inverse_kinematics_auto_pitch(dx, dy, dz)
        
        if not pick_hover_ik or not pick_ik:
            self.after(0, lambda: messagebox.showwarning("Error Cinemático", "La Posición de Origen (Pick) es inalcanzable para el robot. Revisa que el Z de Agarre no sea muy profundo, o que el bloque no esté demasiado cerca de la base o fuera del alcance."))
            self.after(0, lambda: self.tabview.set("👁️ Visión Artificial"))
            self.is_moving = False
            return
            
        if not dest_hover_ik or not dest_ik:
            self.after(0, lambda: messagebox.showwarning("Error Cinemático", "La Posición de Destino es inalcanzable para el robot. Ajusta las coordenadas destino y su Z."))
            self.after(0, lambda: self.tabview.set("👁️ Visión Artificial"))
            self.is_moving = False
            return
            
        # 3. Planear Ruta segura a Pick Hover
        start_joints = (self.servos['B'].get(), self.servos['H'].get(), self.servos['C'].get(), self.servos['P'].get())
        print("Planeando ruta RRT hacia Pick Hover...")
        path_to_pick = self.planner.plan(start_joints, pick_hover_ik[:4])
        
        if not path_to_pick:
            self.after(0, lambda: messagebox.showwarning("Error de Trayectoria", "No se encontró una ruta segura hacia el objeto (bloqueada por colisión). Intenta mover el brazo manualmente y probar de nuevo."))
            self.after(0, lambda: self.tabview.set("👁️ Visión Artificial"))
            self.is_moving = False
            return
            
        # 4. Planear Ruta segura desde Pick Hover a Destino Hover
        print("Planeando ruta RRT hacia Destino Hover...")
        path_to_dest = self.planner.plan(pick_hover_ik[:4], dest_hover_ik[:4])
        
        if not path_to_dest:
            self.after(0, lambda: messagebox.showwarning("Error de Trayectoria", "No se encontró una ruta segura hacia el destino (bloqueada por colisión)."))
            self.after(0, lambda: self.tabview.set("👁️ Visión Artificial"))
            self.is_moving = False
            return
            
        # 5. Construir trayectoria completa (s1, s2, s3, s4, s5, G)
        s5 = 90
        traj = []
        
        # 5a. Ir a Pick Hover (Garra abierta)
        for p in path_to_pick: traj.append((*p, 90, 0))
        
        # 5b. Bajar linealmente a Pick (Cartesiano)
        steps = 5
        for i in range(1, steps+1):
            curr_z = (tz + 40.0) + (tz - (tz + 40.0)) * (i/steps)
            curr_ik = self.kin.inverse_kinematics_auto_pitch(tx, ty, curr_z)
            if curr_ik:
                traj.append((*curr_ik[:4], s5, 0))
            else:
                s1 = pick_hover_ik[0] + (pick_ik[0] - pick_hover_ik[0]) * (i/steps)
                s2 = pick_hover_ik[1] + (pick_ik[1] - pick_hover_ik[1]) * (i/steps)
                s3 = pick_hover_ik[2] + (pick_ik[2] - pick_hover_ik[2]) * (i/steps)
                s4 = pick_hover_ik[3] + (pick_ik[3] - pick_hover_ik[3]) * (i/steps)
                traj.append((s1, s2, s3, s4, s5, 0))
            
        # 5c. Agarrar (Asegurar que asiente y luego dar tiempo de cierre)
        for _ in range(15):
            traj.append((*pick_ik[:4], s5, 0))
        traj.append((*pick_ik[:4], s5, 180))
        for _ in range(20): # Pausa DESPUÉS de mandar a cerrar
            traj.append((*pick_ik[:4], s5, 180))
        
        # 5d. Subir linealmente a Pick Hover (Garra cerrada) (Cartesiano)
        for i in range(1, steps+1):
            curr_z = tz + ((tz + 40.0) - tz) * (i/steps)
            curr_ik = self.kin.inverse_kinematics_auto_pitch(tx, ty, curr_z)
            if curr_ik:
                traj.append((*curr_ik[:4], s5, 180))
            else:
                s1 = pick_ik[0] + (pick_hover_ik[0] - pick_ik[0]) * (i/steps)
                s2 = pick_ik[1] + (pick_hover_ik[1] - pick_ik[1]) * (i/steps)
                s3 = pick_ik[2] + (pick_hover_ik[2] - pick_ik[2]) * (i/steps)
                s4 = pick_ik[3] + (pick_hover_ik[3] - pick_ik[3]) * (i/steps)
                traj.append((s1, s2, s3, s4, s5, 180))
            
        # --- FASE 2: PLACE ---
        # Regresar a Yaw = 90 para dejarlo derecho
        s5_place = 90
        
        # 5e. Ir a Destino Hover (Garra cerrada)
        for p in path_to_dest: traj.append((*p, s5_place, 180))
        
        # 5f. Bajar linealmente a Place (Cartesiano)
        for i in range(1, steps+1):
            curr_z = (dz + 40.0) + (dz - (dz + 40.0)) * (i/steps)
            curr_ik = self.kin.inverse_kinematics_auto_pitch(dx, dy, curr_z)
            if curr_ik:
                traj.append((*curr_ik[:4], s5_place, 180))
            else:
                s1 = dest_hover_ik[0] + (dest_ik[0] - dest_hover_ik[0]) * (i/steps)
                s2 = dest_hover_ik[1] + (dest_ik[1] - dest_hover_ik[1]) * (i/steps)
                s3 = dest_hover_ik[2] + (dest_ik[2] - dest_hover_ik[2]) * (i/steps)
                s4 = dest_hover_ik[3] + (dest_ik[3] - dest_hover_ik[3]) * (i/steps)
                traj.append((s1, s2, s3, s4, s5_place, 180))
            
        # 5g. Soltar (Asegurar que asiente y luego dar tiempo de apertura)
        for _ in range(10):
            traj.append((*dest_ik[:4], s5_place, 180))
        traj.append((*dest_ik[:4], s5_place, 0))
        for _ in range(15): # Pausa DESPUÉS de mandar a abrir
            traj.append((*dest_ik[:4], s5_place, 0))
        
        # 5h. Subir linealmente a Destino Hover (Garra abierta) (Cartesiano)
        for i in range(1, steps+1):
            curr_z = dz + ((dz + 40.0) - dz) * (i/steps)
            curr_ik = self.kin.inverse_kinematics_auto_pitch(dx, dy, curr_z)
            if curr_ik:
                traj.append((*curr_ik[:4], s5_place, 0))
            else:
                s1 = dest_ik[0] + (dest_hover_ik[0] - dest_ik[0]) * (i/steps)
                s2 = dest_ik[1] + (dest_hover_ik[1] - dest_ik[1]) * (i/steps)
                s3 = dest_ik[2] + (dest_hover_ik[2] - dest_ik[2]) * (i/steps)
                s4 = dest_ik[3] + (dest_hover_ik[3] - dest_ik[3]) * (i/steps)
                traj.append((s1, s2, s3, s4, s5_place, 0))
                
        # --- FASE 3: VOLVER A HOME ---
        # --- RUTINA ANTI-BACKLASH (Unidirectional Approach) ---
        overshoot_b = min(start_joints[0] + 10, JOINT_LIMITS['B']['max'])
        overshoot_joints = (overshoot_b, start_joints[1], start_joints[2], start_joints[3])
        
        print("Planeando ruta RRT de regreso a Home (Anti-Backlash Overshoot)...")
        path_to_home = self.planner.plan(dest_hover_ik[:4], overshoot_joints)
        
        if path_to_home:
            for p in path_to_home: 
                traj.append((*p, 90, 0)) # Garra abierta
            
            # Pausa mecánica de 1 segundo en el Overshoot para que el servo alcance a llegar físicamente
            for _ in range(50):
                traj.append((*overshoot_joints, 90, 0))
                
            # Asentamiento final: Del overshoot al punto Home exacto
            traj.append((*start_joints, 90, 0))
        else:
            print("Error: No se pudo planear el regreso a Home (ruta bloqueada).")
            
        # Guardamos la posición inicial para volver a ella antes de ejecutar físicamente
        self.initial_q = (self.servos['B'].get(), self.servos['H'].get(), self.servos['C'].get(), self.servos['P'].get(), self.servos['Y'].get(), self.servos['G'].get())
        
        # 4. Animar en Gemelo Digital CON LA VELOCIDAD SELECCIONADA
        print("Animando ruta en Gemelo Digital...")
        self.start_path_execution(traj, send_to_hw=False, keys=['B','H','C','P','Y','G'], on_complete=lambda: self._ask_execution(traj))
        
    def _on_hw_execution_complete(self):
        print("Pick & Place completado.")
        self.is_moving = False
        
        if getattr(self, 'is_auto_sequence', False):
            self.sequence_index += 1
            # Pausa de 1.5 segundos para que la cámara estabilice y luego vamos por el siguiente
            self.after(1500, self.run_sequence_step)

    def _ask_execution(self, traj):
        # Guardar en memoria para el botón de Repetir
        self.last_simulated_traj = traj
        
        if getattr(self, 'is_auto_sequence', False) and getattr(self, 'auto_exec_pending', False):
            self.auto_exec_pending = False
            resp = True # Autoconsentir la ejecución sin messagebox
        else:
            resp = messagebox.askyesno("Simulación Finalizada", "La ruta ha sido simulada en el Gemelo Digital.\n¿Deseas ejecutar este movimiento en el brazo físico real?")
            
        if resp:
            print("Enviando trayectoria al hardware...")
            # Devolvemos la simulación (UI) al punto de inicio AL INSTANTE
            for idx, k in enumerate(['B','H','C','P','Y','G']):
                if idx < len(self.initial_q):
                    self.servos[k].set(self.initial_q[idx])
                if k in self.slider_labels:
                    self.slider_labels[k].configure(text=f"{self.servos[k].get()}")
            self.update_plot(force=True)
            
            # Ahora sí, ejecutamos en HW Y en Simulación al mismo tiempo!
            keys = ['B','H','C','P','Y','G'] if len(traj[0]) == 6 else ['B','H','C','P','G']
            self.start_path_execution(traj, send_to_hw=True, keys=keys, on_complete=self._on_hw_execution_complete)
        else:
            print("Ejecución cancelada por el usuario.")
            self.is_moving = False
            

    def on_closing_final(self):
        if hasattr(self, 'camera') and self.vision_active:
            self.camera.stop()
        if self.serial:
            self.serial.close()
        self.destroy()

if __name__ == "__main__":
    app = RobotPendantApp()
    app.mainloop()

