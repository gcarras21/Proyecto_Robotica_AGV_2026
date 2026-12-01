import os
import json

# Configuración Global del Brazo Robótico

# --- Comunicación Serial ---
# Cambia esto al puerto COM de tu Arduino/ESP32 (ej. 'COM3', 'COM4', 'COM6' en Windows)
SERIAL_PORT = 'COM6'
BAUD_RATE = 115200

# --- Límites Físicos de los Motores (Mínimo, Máximo, Posición Inicial) ---
# Esto previene que el brazo intente moverse más allá de su capacidad física y rompa los engranes.
# Ajusta estos valores conforme vayas probando físicamente el brazo.

# --- Calibración y Límites de la Garra (Gripper) ---
GRIPPER_CLOSED_DEG = 160.0  # Ángulo de pinza cerrada según calibración
GRIPPER_OPEN_DEG = 35.0     # Ángulo de pinza abierta según calibración

JOINT_LIMITS = {
    'B': {'min': -180, 'max': 180, 'init': 0},
    'H': {'min': 0, 'max': 180, 'init': 90},
    'C': {'min': 0, 'max': 180, 'init': 0},   # Codo (0° = vertical arriba según Foto 1 y calibración)
    'P': {'min': 0, 'max': 180, 'init': 90},  # Pitch (90° = horizontal al frente según Foto 4, 0° = arriba según Foto 5)
    'Y': {'min': 0, 'max': 180, 'init': 90},  # Roll axial de muñeca (0° izq, 90° centro, 180° der)
    'G': {'min': 0, 'max': 180, 'init': int(round(GRIPPER_CLOSED_DEG))}  # Gripper (160° cerrado, 35° abierto según calibración)
}

# Conversión de coordenadas del modelo a objetivos angulares del firmware.
# H es un NEMA17 en lazo cerrado: el firmware y su AS5600 conservan su
# convención estable. Se refleja el objetivo Y la telemetría en el PC.
# No invertir además INV_DIR / cableado al usar este perfil.
STEPPER_CALIBRATION = {
    'H': {'points': [(0, 180), (90, 90), (180, 0)], 'min_angle': 0, 'max_angle': 180}
}

# --- Calibración Sim-to-Real de Servomotores ---
# Mapeo por interpolación lineal por tramos: { motor_id: { 'points': [(sim_deg, hw_pwm)], 'min_pwm': int, 'max_pwm': int } }
# Calibrado a partir de la tabla y calibracion_brazo.json (3 puntos 0°, 90°, 180°):
SERVO_CALIBRATION = {
    'C': {  # Codo (Servo 35kg 270°)
        # 0° (Gemelo Arriba) -> PWM 0
        # 90° (Gemelo Recto Horizontal) -> PWM 132
        # 180° (Gemelo Abajo Vertical) -> PWM 270
        'points': [(0, 0), (90, 132), (180, 270)],
        'min_pwm': 0,
        'max_pwm': 270
    },
    'P': {  # Muñeca Pitch (Servo 180°)
        # Sentido físico opuesto al modelo; se mantiene el centro de 90°.
        # 0° (Gemelo Arriba) -> PWM 180
        # 90° (Gemelo Recto al Frente) -> PWM 90
        # 180° (Gemelo Abajo hacia el suelo) -> PWM 0
        'points': [(0, 180), (90, 90), (180, 0)],
        'min_pwm': 0,
        'max_pwm': 180
    },
    'Y': {  # Muñeca Roll (Servo 180°)
        # 0° (Giro Izq) -> PWM 0
        # 90° (Centro) -> PWM 90
        # 180° (Giro Der) -> PWM 160 (Límite mecánico)
        'points': [(0, 11), (90, 98), (180, 180)],
        'min_pwm': 0,
        'max_pwm': 180
    },
    'G': {  # Gripper (Pinza)
        'points': [(0, 0), (180, 180)],
        'min_pwm': 0,
        'max_pwm': 180
    }
}

# Carga automática desde calibracion_brazo.json si existe en el proyecto
_calib_file = os.path.join(os.path.dirname(__file__), 'calibracion_brazo.json')
if os.path.exists(_calib_file):
    try:
        with open(_calib_file, 'r', encoding='utf-8') as _f:
            _data = json.load(_f)
            if "codo_calibration_3pt" in _data:
                _c = _data["codo_calibration_3pt"]
                SERVO_CALIBRATION['C']['points'] = [
                    (0, _c.get("pwm_90", 0)),      # 0° en gemelo = Arriba
                    (90, _c.get("pwm_180", 132)),  # 90° en gemelo = Recto
                    (180, _c.get("pwm_270", 270))  # 180° en gemelo = Abajo
                ]
            if "pitch_calibration_3pt" in _data:
                _p = _data["pitch_calibration_3pt"]
                SERVO_CALIBRATION['P']['points'] = [
                    (0, _p.get("pwm_0", 180)),
                    (90, _p.get("pwm_90", 90)),
                    (180, _p.get("pwm_180", 0))
                ]
            if "roll_calibration_3pt" in _data:
                _y = _data["roll_calibration_3pt"]
                SERVO_CALIBRATION['Y']['points'] = [
                    (0, _y.get("pwm_0", 0)),
                    (90, _y.get("pwm_90", 90)),
                    (180, _y.get("pwm_180", 160))
                ]
            if "gripper_limits" in _data:
                _g = _data["gripper_limits"]
                GRIPPER_CLOSED_DEG = float(_g.get("closed_deg", 160))
                GRIPPER_OPEN_DEG = float(_g.get("open_deg", 35))
                JOINT_LIMITS['G']['init'] = int(round(GRIPPER_CLOSED_DEG))
                SERVO_CALIBRATION['G']['points'] = [
                    (0, 0),
                    (180, 180)
                ]
    except Exception as _e:
        pass

# --- Offsets de Visión Artificial ---
# Si la garra no agarra exactamente en el centro del objeto detectado (se va de lado o muy atrás/adelante),
# ajusta estos valores (en milímetros) para corregir la posición de agarre.
VISION_OFFSET_X = 0.0 # Positivo mueve el agarre más lejos de la base, negativo más cerca.
VISION_OFFSET_Y = 0.0 # Positivo mueve el agarre hacia la derecha (visto desde atrás), negativo a la izquierda.
# --- Compensación de Paralaje (Visión Artificial) ---
# Mide con una regla tu robot real e ingresa estos valores en milímetros (mm)
CAMERA_Z = 180.0          # Altura del lente de la cámara desde la mesa
CAMERA_X_OFFSET = 0.0     # Qué tan adelantado está el lente respecto al centro de rotación (Base)
CAMERA_Y_OFFSET = 15.0     # Qué tan a la izquierda/derecha está el lente respecto al centro
BLOCK_HEIGHT = 20.0       # Altura del cubo a agarrar (0.0 apaga la compensación matemática)

# --- Hardware de la Garra ---
MAX_GRIPPER_WIDTH = 45.0  # Apertura máxima de la garra en milímetros (4.5 cm)

# --- Configuración del Carro Móvil (AGV) & Pista de Pruebas ---
ARENA_SIZE_X = 1000.0       # Ancho de la arena en mm (1.0 metro)
ARENA_SIZE_Y = 1000.0       # Largo de la arena en mm (1.0 metro)
ARENA_LIMIT_X = (-500.0, 500.0) # Límites en X centrados en (0,0)
ARENA_LIMIT_Y = (-500.0, 500.0) # Límites en Y centrados en (0,0)

# Chasis AGV & Ruedas Omnidireccionales 60MM-K
AGV_CHASSIS_LENGTH = 240.0    # Longitud del chasis en mm
AGV_CHASSIS_WIDTH = 180.0     # Ancho del chasis en mm
AGV_GROUND_CLEARANCE = 63.0   # Altura del suelo al inicio/base del chasis AGV en mm
AGV_CHASSIS_HEIGHT = 85.0     # Altura de la base del AGV a la base del brazo en mm
ARM_BASE_Z_OFFSET = AGV_GROUND_CLEARANCE + AGV_CHASSIS_HEIGHT  # 148.0 mm (suelo -> base del brazo)
ARM_MOUNT_OFFSET = (0.0, 0.0, ARM_BASE_Z_OFFSET) # Montaje del brazo sobre la cubierta superior

# Ruedas 60MM-K (4 motores DC controlados por 2x Puentes H TB6612FNG)
ROVER_WHEEL_RADIUS = 30.0   # Radio de la rueda 60MM-K en mm (Diámetro 60 mm)
ROVER_TRACK_GAUGE = 180.0   # Distancia entre centros de rueda en mm
ROVER_WHEELBASE = 160.0     # Distancia longitudinal entre ejes de rueda en mm
ROVER_ENCODER_CPR = 330     # Pulsos por revolución tras reductora
ROVER_MAX_LINEAR_SPEED = 260.0  # Escala nominal de velocidad de rueda, mm/s (no medida)
ROVER_MAX_ANGULAR_SPEED = 2.2   # Velocidad angular máxima en rad/s

# --- Sistema de Control Dual (2 Mandos Xbox por Bluetooth) ---
# Mando 1: AGV (RT avance, LT reversa, Izq X giro, Der X lateral; Der Y sin acción)
# Mando 2: Brazo Robótico / Subordinado (Depende del permiso activado por Mando 1)
DUAL_OPERATOR_CONFIG = {
    'default_agv_slot': 0,      # Ranura XInput por defecto para el Operador del Carro
    'default_arm_slot': 1,      # Ranura XInput por defecto para el Operador del Brazo
    'trigger_deadzone': 0.08,   # Zona muerta para gatillos analógicos L2 / R2
    'stick_deadzone': 0.18,     # Zona muerta para joysticks analógicos
    'dead_man_switch_required': True
}

# --- Arquitectura de Hardware Futura (Referencia de Transición) ---
# AGV: 4 Ruedas Omnidireccionales 60MM-K + 4 Motores DC + 2x Puentes H TB6612FNG
# Brazo:
#   - Base y Hombro: Motores a pasos con sensores de Efecto Hall (posicionamiento absoluto)
#   - Codo, Muñeca Pitch, Muñeca Yaw y Garra: 4 Servomotores PWM estándar
HARDWARE_PROFILE = {
    'agv_motor_drivers': '2x TB6612FNG',
    'agv_wheels': '4x 60MM-K Omnidirectional Wheels',
    'arm_stepper_joints': ['Base', 'Hombro'],  # Con sensores Hall
    'arm_servo_joints': ['Codo', 'Pitch', 'Yaw', 'Gripper']
}

# --- Capsula Victima (Search & Rescue Mission Profile) ---
# Capsula cilíndrica: D = 40 mm, H = 60 mm, Masa = 35-45 g
# ArUco Tag: Dictionary 4x4_50, ID = 5
ARUCO_DICTIONARY = 'DICT_4X4_50'
ARUCO_VICTIM_ID = 5
TARGET_COLOR_ORANGE_HSV = {'lower': [5, 150, 150], 'upper': [20, 255, 255]}
TARGET_COLOR_GREEN_HSV  = {'lower': [35, 120, 100], 'upper': [85, 255, 255]}
