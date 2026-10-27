# Configuración Global del Brazo Robótico

# --- Comunicación Serial ---
# Cambia esto al puerto COM de tu Arduino (ej. 'COM3' en Windows, '/dev/ttyUSB0' en Linux)
SERIAL_PORT = 'COM4'
BAUD_RATE = 115200

# --- Límites Físicos de los Motores (Mínimo, Máximo, Posición Inicial) ---
# Esto previene que el brazo intente moverse más allá de su capacidad física y rompa los engranes.
# Ajusta estos valores conforme vayas probando físicamente el brazo.

JOINT_LIMITS = {
    'B': {'min': -5, 'max': 185, 'init': 90},
    'H': {'min': 15, 'max': 185, 'init': 90},
    'C': {'min': -5, 'max': 185, 'init': 0},
    'P': {'min': -5, 'max': 185, 'init': 90},
    'Y': {'min': -5, 'max': 185, 'init': 90},
    'G': {'min': 0, 'max': 180, 'init': 90}
}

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

# --- Configuración del Carro Móvil (AGV Base Diferencial 2-DOF) ---
ROVER_WHEEL_RADIUS = 32.5       # Radio de la rueda en mm (r = 32.5 mm -> Diametro 65 mm)
ROVER_TRACK_GAUGE = 180.0       # Distancia entre ruedas (L) en mm
ROVER_ENCODER_CPR = 330         # Pulsos por revolucion del eje tras reductora (>= 300 segun rubrica)
ROVER_MAX_LINEAR_SPEED = 300.0  # Velocidad lineal maxima en mm/s
ROVER_MAX_ANGULAR_SPEED = 2.5   # Velocidad angular maxima en rad/s

# --- Sistema de Control Dual (2 Personas / 2 Gamepads) ---
# Operador 1: Carro (Maestro) - Mueve el chasis, habilita/deshabilita el brazo y dispara Pick & Place
# Operador 2: Brazo (Subordinado) - Mueve articulaciones / TCP solo con autorizacion de Op 1
DUAL_OPERATOR_CONFIG = {
    'rover_gamepad_id': 0,      # ID del Gamepad para el Operador del Carro
    'arm_gamepad_id': 1,        # ID del Gamepad para el Operador del Brazo
    'dead_man_switch_required': True
}

# --- Capsula Victima (Search & Rescue Mission Profile) ---
# Capsula cilíndrica: D = 40 mm, H = 60 mm, Masa = 35-45 g
# ArUco Tag: Dictionary 4x4_50, ID = 5
ARUCO_DICTIONARY = 'DICT_4X4_50'
ARUCO_VICTIM_ID = 5
TARGET_COLOR_ORANGE_HSV = {'lower': [5, 150, 150], 'upper': [20, 255, 255]}
TARGET_COLOR_GREEN_HSV  = {'lower': [35, 120, 100], 'upper': [85, 255, 255]}
