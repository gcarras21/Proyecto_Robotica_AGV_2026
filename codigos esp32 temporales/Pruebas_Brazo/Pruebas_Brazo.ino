/*
 * ======================================================================================
 * PROYECTO ROBÓTICA AGV - FIRMWARE PRUEBAS BRAZO CON SENSOR AS5600 (LAZO CERRADO Y NVS)
 * ======================================================================================
 * Archivo: Pruebas_Brazo.ino
 * Carpeta: codigos esp32 temporales/Pruebas_Brazo/
 * 
 * Mejoras Clave:
 *  1. TRIPLE FILTRADO ANTIVIBRACIÓN:
 *     - Filtro interno de silicio del AS5600 (Slow Filter 16x + Histéresis 3 LSBs en registro CONF 0x07/0x08).
 *     - Filtro digital exponencial EMA (alpha = 0.18) en el microcontrolador.
 *     - Banda muerta con histéresis (1.2° para arrancar, 0.4° para detenerse).
 *     -> Cero vibraciones parásitas / Cero oscilaciones tipo "hunting".
 *  2. CALIBRACIÓN DE HOME PERSISTENTE (NVS / Preferences):
 *     - Guarda el offset de Home en memoria flash del ESP32.
 *     - NO sobrescribe el Home al encender; recuerda exactamente el 90° calibrado.
 *     - Botón desde la interfaz gráfica para fijar Home en cualquier momento.
 *  3. AJUSTE FINO Y CONTROL DE ENERGÍA:
 *     - Soporte para desenergizar motores (mover con la mano) o pasos finos (+1°, -1°, +10°, -10°).
 * ======================================================================================
 */

#include <Wire.h>
#include <ESP32Servo.h>
#include <Preferences.h>

// ==========================================
// ASIGNACIÓN DE PINES (ESP32)
// ==========================================

// --- SENSOR MAGNÉTICO AS5600 (HOMBRO) ---
#define PIN_SDA_HOMBRO    19
#define PIN_SCL_HOMBRO    23

// --- NEMA 17: BASE ---
#define PIN_STEP_BASE     26
#define PIN_DIR_BASE      27

// --- NEMA 17: HOMBRO ---
#define PIN_STEP_HOMBRO   25
#define PIN_DIR_HOMBRO    33

// --- HABILITADOR DE STEPPERS (LOW = Activo/Torque, HIGH = Libre) ---
#define PIN_EN_STEPPERS   14

// --- SENTIDO DE GIRO ---
#define DIR_INVERT_BASE    false
bool dirInvertHombro      = false; // Inversión motor hombro
bool invertSensorHombro   = false; // Inversión lectura sensor

// --- SERVOMOTORES ---
#define PIN_SERVO_CODO    18  // Servo 35 kg (270°)
#define PIN_SERVO_PITCH    5  // Servo muñeca pitch (180°)
#define PIN_SERVO_ROLL     4  // Servo muñeca roll (180°)
#define PIN_SERVO_GRIPPER 13  // Servo pinza (180°)

// ==========================================
// MEMORIA FLASH NO VOLÁTIL (NVS PREFERENCES)
// ==========================================
Preferences prefs;
bool hombroHomeCalibrated = false;

// ==========================================
// BUS I2C Y VARIABLES DEL AS5600
// ==========================================
TwoWire I2C_Hombro = TwoWire(1); // Canal 1 de I2C en ESP32

float hombroRawDeg        = 0.0f;
float hombroFilteredRaw   = 0.0f;  // Ángulo filtrado por EMA
float hombroCalibratedDeg = 90.0f; // Ángulo final (90° = Home horizontal)
float hombroZeroOffset    = 0.0f;  // Offset guardado en flash
uint8_t hombroMagStatus   = 0;     // 0=Sin imán, 1=OK, 2=Débil, 3=Fuerte

float targetAngleHombro   = 90.0f; // Objetivo hombro
float targetAngleBase     = 0.0f;  // Objetivo base

// Filtro digital y banda muerta con histéresis
const float EMA_ALPHA         = 0.18f; // Suavizado de ruido magnético
const float DEAD_ZONE_START   = 1.2f;  // Error mínimo para que el motor empiece a moverse
const float DEAD_ZONE_STOP    = 0.4f;  // Error al cual el motor se detiene por completo
bool hombroInMotion           = false; // Estado de movimiento

// ==========================================
// CONFIGURACIÓN DE PASOS Y VELOCIDADES
// ==========================================
float stepsPerDeg = 26.6667f; // 16x micropasos por defecto

const unsigned long CRUISE_INTERVAL_US = 600;  // Velocidad de crucero (~60 RPM)
const unsigned long SLOW_INTERVAL_US   = 1400; // Velocidad de aproximación fina
const unsigned long START_INTERVAL_US  = 2000; // Intervalo de arranque suave

// Estructura para eje en lazo abierto (Base)
struct StepperAxis {
  int stepPin;
  int dirPin;
  bool invert;
  long targetStep;
  long currentStep;
  long runStepCount;
  unsigned long lastStepMicros;
};

StepperAxis stepperBase   = {PIN_STEP_BASE,   PIN_DIR_BASE,   DIR_INVERT_BASE,   0, 0, 0, 0};
StepperAxis stepperHombroOpenLoop = {PIN_STEP_HOMBRO, PIN_DIR_HOMBRO, false, 2400, 2400, 0, 0};

unsigned long lastHombroStepMicros = 0;
unsigned long lastSensorReadMicros = 0;
unsigned long lastTelemetryMillis  = 0;

// Servos
Servo servoCodo;
Servo servoPitch;
Servo servoRoll;
Servo servoGripper;

bool steppersEnabled = true;
String serialBuffer = "";

// ==========================================
// GESTIÓN DE MEMORIA PERMANENTE (NVS)
// ==========================================

void loadHomeOffsetFromNVS() {
  prefs.begin("robot_arm", true); // Modo sólo lectura
  hombroZeroOffset = prefs.getFloat("h_offset", 0.0f);
  hombroHomeCalibrated = prefs.getBool("h_calib", false);
  prefs.end();

  if (hombroHomeCalibrated) {
    Serial.print("[NVS] Home cargado de Flash: Offset=");
    Serial.println(hombroZeroOffset, 2);
  } else {
    Serial.println("[NVS] Sin calibracion previa. Usa 'SET_HOME' desde la UI.");
  }
}

void saveHomeOffsetToNVS(float offset) {
  prefs.begin("robot_arm", false); // Modo lectura/escritura
  prefs.putFloat("h_offset", offset);
  prefs.putBool("h_calib", true);
  prefs.end();
  hombroZeroOffset = offset;
  hombroHomeCalibrated = true;
  Serial.print("[NVS] ¡Nuevo Home guardado permanentemente! Offset=");
  Serial.println(offset, 2);
}

// ==========================================
// FUNCIONES AUXILIARES AS5600 (I2C)
// ==========================================

float normalizeAngle(float angle) {
  while (angle < 0.0f) angle += 360.0f;
  while (angle >= 360.0f) angle -= 360.0f;
  return angle;
}

// Configura el registro interno de silicio CONF (0x07 y 0x08) en el AS5600
void configureAS5600SiliconFilter(TwoWire &wirePort) {
  wirePort.beginTransmission(0x36);
  wirePort.write(0x07); // Registro CONF MSB
  wirePort.write(0x00); // MSB
  wirePort.write(0x0C); // LSB: SF=16x (00), HYST=3 LSBs (11), PM=NOM (00) -> 0x0C
  wirePort.endTransmission();
}

uint8_t readAS5600(TwoWire &wirePort, float &angleDeg, uint8_t &magStatus) {
  // 1. Leer estado del imán (Registro 0x0B)
  wirePort.beginTransmission(0x36);
  wirePort.write(0x0B);
  if (wirePort.endTransmission() != 0) {
    magStatus = 0; // Sin comunicación I2C
    return 0;
  }

  wirePort.requestFrom(0x36, (uint8_t)1);
  if (wirePort.available()) {
    uint8_t stat = wirePort.read();
    bool md = (stat & 0x20) != 0; // Magnet Detected
    bool ml = (stat & 0x10) != 0; // Magnet Low
    bool mh = (stat & 0x08) != 0; // Magnet High

    if (!md)      magStatus = 0; // Sin imán
    else if (ml)  magStatus = 2; // Imán débil (muy lejos)
    else if (mh)  magStatus = 3; // Imán fuerte (muy cerca)
    else          magStatus = 1; // Imán ÓPTIMO (OK)
  }

  // 2. Leer Ángulo Bruto (Registros 0x0C y 0x0D - 12 bits)
  wirePort.beginTransmission(0x36);
  wirePort.write(0x0C);
  if (wirePort.endTransmission() != 0) return 0;

  wirePort.requestFrom(0x36, (uint8_t)2);
  if (wirePort.available() >= 2) {
    uint16_t msb = wirePort.read();
    uint16_t lsb = wirePort.read();
    uint16_t raw = ((msb & 0x0F) << 8) | lsb;
    angleDeg = (raw * 360.0f) / 4096.0f;
    return 1;
  }
  return 0;
}

// Actualiza lectura del sensor aplicando el filtro digital EMA
void updateHombroSensor() {
  float raw = 0.0f;
  uint8_t stat = 0;
  if (readAS5600(I2C_Hombro, raw, stat)) {
    hombroRawDeg = raw;
    hombroMagStatus = stat;

    // Filtro digital EMA con cruce limpio por 0/360°
    if (hombroFilteredRaw == 0.0f) {
      hombroFilteredRaw = raw;
    } else {
      float diff = raw - hombroFilteredRaw;
      if (diff > 180.0f) diff -= 360.0f;
      if (diff < -180.0f) diff += 360.0f;
      hombroFilteredRaw = normalizeAngle(hombroFilteredRaw + EMA_ALPHA * diff);
    }

    // Ángulo calibrado respecto al Home guardado
    float angle = hombroFilteredRaw - hombroZeroOffset;
    if (invertSensorHombro) {
      angle = -angle;
    }
    hombroCalibratedDeg = normalizeAngle(angle);
  }
}

// ==========================================
// CONTROL DE MOTORES PASO A PASO
// ==========================================

void setSteppersEnabled(bool enable) {
  steppersEnabled = enable;
  digitalWrite(PIN_EN_STEPPERS, enable ? LOW : HIGH);
  if (!enable) {
    hombroInMotion = false;
  }
}

// Paso para eje en lazo abierto (Base)
inline void stepOneAxis(StepperAxis &st) {
  long diff = st.targetStep - st.currentStep;
  if (diff == 0) {
    st.runStepCount = 0;
    return;
  }

  long absDiff = abs(diff);
  unsigned long currentInterval = CRUISE_INTERVAL_US;
  long rampSteps = (stepsPerDeg > 5.0f) ? 120 : 15;

  if (st.runStepCount < rampSteps) {
    float progress = (float)st.runStepCount / (float)rampSteps;
    currentInterval = START_INTERVAL_US - (unsigned long)(progress * (START_INTERVAL_US - CRUISE_INTERVAL_US));
  } else if (absDiff < rampSteps) {
    float progress = (float)absDiff / (float)rampSteps;
    currentInterval = START_INTERVAL_US - (unsigned long)(progress * (START_INTERVAL_US - CRUISE_INTERVAL_US));
  }

  unsigned long now = micros();
  if (now - st.lastStepMicros >= currentInterval) {
    st.lastStepMicros = now;
    int dir = (diff > 0) ? 1 : -1;
    bool dirState = (dir > 0);
    if (st.invert) dirState = !dirState;
    digitalWrite(st.dirPin, dirState ? HIGH : LOW);

    digitalWrite(st.stepPin, HIGH);
    delayMicroseconds(5);
    digitalWrite(st.stepPin, LOW);

    st.currentStep += dir;
    st.runStepCount++;
  }
}

// ==========================================
// CONTROL DE LAZO CERRADO CON BANDA MUERTA DE HISTÉRESIS (HOMBRO)
// ==========================================

void updateClosedLoopHombro() {
  if (!steppersEnabled) {
    hombroInMotion = false;
    return;
  }

  // Fallback a lazo abierto si no hay imán
  if (hombroMagStatus == 0) {
    stepOneAxis(stepperHombroOpenLoop);
    return;
  }

  // Leer sensor a 250 Hz (cada 4 ms)
  unsigned long now = micros();
  if (now - lastSensorReadMicros >= 4000) {
    lastSensorReadMicros = now;
    updateHombroSensor();
  }

  // Error de posición
  float error = targetAngleHombro - hombroCalibratedDeg;
  if (error > 180.0f) error -= 360.0f;
  if (error < -180.0f) error += 360.0f;

  float absError = abs(error);

  // Histéresis: si está quieto, sólo arranca si el error supera DEAD_ZONE_START (1.2°)
  if (!hombroInMotion) {
    if (absError > DEAD_ZONE_START) {
      hombroInMotion = true;
    }
  } else {
    // Si ya está en movimiento, frena cuando el error baja de DEAD_ZONE_STOP (0.4°)
    if (absError <= DEAD_ZONE_STOP) {
      hombroInMotion = false;
    }
  }

  if (hombroInMotion) {
    unsigned long interval = CRUISE_INTERVAL_US;
    if (absError < 3.0f) {
      interval = SLOW_INTERVAL_US; // Parada suave sin sobreimpulso
    }

    if (now - lastHombroStepMicros >= interval) {
      lastHombroStepMicros = now;

      // Sentido de giro
      int dir = (error > 0) ? 1 : -1;
      bool dirState = (dir > 0);
      if (dirInvertHombro) dirState = !dirState;
      digitalWrite(PIN_DIR_HOMBRO, dirState ? HIGH : LOW);

      // Pulso de paso
      digitalWrite(PIN_STEP_HOMBRO, HIGH);
      delayMicroseconds(5);
      digitalWrite(PIN_STEP_HOMBRO, LOW);
    }
  }
}

inline void updateSteppers() {
  if (!steppersEnabled) return;
  stepOneAxis(stepperBase);
  updateClosedLoopHombro();
}

// ==========================================
// CONTROL DE SERVOMOTORES
// ==========================================

void setServoCodoPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 270);
  int us = map(pwmVal, 0, 270, 500, 2500);
  servoCodo.writeMicroseconds(us);
}

void setServoPitchPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoPitch.writeMicroseconds(us);
}

void setServoRollPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoRoll.writeMicroseconds(us);
}

void setServoGripperPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 35, 120);
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoGripper.writeMicroseconds(us);
}

// ==========================================
// PARSER DE COMANDOS SERIALES
// ==========================================

void processCommand(String &cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  // 1. Diagnóstico PING
  if (cmd == "PING") {
    Serial.println("PONG");
    return;
  }

  // 2. Diagnóstico del Sensor AS5600
  if (cmd == "ENC" || cmd == "STATUS") {
    updateHombroSensor();
    Serial.print("ENC:HOMBRO:RAW:");
    Serial.print(hombroRawDeg, 2);
    Serial.print(":FILT:");
    Serial.print(hombroFilteredRaw, 2);
    Serial.print(":CALIB:");
    Serial.print(hombroCalibratedDeg, 2);
    Serial.print(":TARGET:");
    Serial.print(targetAngleHombro, 2);
    Serial.print(":MAG_STAT:");
    if (hombroMagStatus == 1) Serial.println("OK");
    else if (hombroMagStatus == 2) Serial.println("DEBIL (MUY LEJOS)");
    else if (hombroMagStatus == 3) Serial.println("FUERTE (MUY CERCA)");
    else Serial.println("SIN IMAN / I2C DESC");
    return;
  }

  // 3. Fijar Posición Actual como Home (90°) y Guardar en Flash
  if (cmd == "HOME" || cmd == "SET_HOME" || cmd == "SET_ZERO:1" || cmd == "CALIB_HOME") {
    updateHombroSensor();
    if (hombroMagStatus > 0) {
      // El ángulo filtrado actual se guarda como el 90° de referencia
      float newOffset = normalizeAngle(hombroFilteredRaw - 90.0f);
      saveHomeOffsetToNVS(newOffset);
      targetAngleHombro = 90.0f;
      hombroCalibratedDeg = 90.0f;
      hombroInMotion = false;
      Serial.println("OK:HOME_SAVED_NVS:90.0");
    } else {
      stepperHombroOpenLoop.currentStep = (long)round(90.0f * stepsPerDeg);
      stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
      targetAngleHombro = 90.0f;
      Serial.println("OK:HOME_OPENLOOP_SET");
    }
    stepperBase.currentStep = 0;
    stepperBase.targetStep = 0;
    targetAngleBase = 0.0f;
    return;
  }

  // 4. Inversiones rápidas en caliente
  if (cmd == "INV_ENC:1") {
    invertSensorHombro = !invertSensorHombro;
    Serial.print("OK:INVERT_SENSOR_HOMBRO=");
    Serial.println(invertSensorHombro ? "TRUE" : "FALSE");
    return;
  }
  if (cmd == "INV_DIR:1") {
    dirInvertHombro = !dirInvertHombro;
    Serial.print("OK:INVERT_MOTOR_DIR=");
    Serial.println(dirInvertHombro ? "TRUE" : "FALSE");
    return;
  }

  // 5. Paro de Emergencia
  if (cmd == "STOP") {
    setSteppersEnabled(false);
    targetAngleHombro = hombroCalibratedDeg;
    Serial.println("OK:STOP");
    return;
  }

  // 6. Habilitar / Desenergizar Steppers
  if (cmd.startsWith("STEP_EN:")) {
    int val = cmd.substring(8).toInt();
    setSteppersEnabled(val == 1);
    Serial.println(String("OK:STEP_EN:") + val);
    return;
  }

  // 7. Ajuste Fino en Grados: JOG_DEG:H:<delta>
  if (cmd.startsWith("JOG_DEG:H:")) {
    float delta = cmd.substring(10).toFloat();
    targetAngleHombro = constrain(targetAngleHombro + delta, 0.0f, 180.0f);
    Serial.print("OK:JOG_DEG:H:TARGET=");
    Serial.println(targetAngleHombro, 2);
    return;
  }

  // 8. Modos de pasos
  if (cmd == "STEP_MODE:1X") {
    stepsPerDeg = 1.6667f;
    Serial.println("OK:STEP_MODE:1X");
    return;
  }
  if (cmd == "STEP_MODE:16X") {
    stepsPerDeg = 26.6667f;
    Serial.println("OK:STEP_MODE:16X");
    return;
  }

  // 9. Control Rápido ('M:<valor>')
  if (cmd.length() >= 3 && cmd.charAt(1) == ':') {
    char motor = cmd.charAt(0);
    float val = cmd.substring(2).toFloat();

    switch (motor) {
      case 'B': // Base NEMA 17
        targetAngleBase = val;
        stepperBase.targetStep = (long)round(val * stepsPerDeg);
        break;

      case 'H': // Hombro NEMA 17
        targetAngleHombro = val;
        stepperHombroOpenLoop.targetStep = (long)round(val * stepsPerDeg);
        break;

      case 'C': // Codo Servo 35kg (270°)
        setServoCodoPwm((int)val);
        break;

      case 'P': // Pitch Servo
        setServoPitchPwm((int)val);
        break;

      case 'Y': // Roll Servo
      case 'R':
        setServoRollPwm((int)val);
        break;

      case 'G': // Gripper
        setServoGripperPwm((int)val);
        break;

      default:
        break;
    }
    return;
  }
}

// ==========================================
// SETUP Y LOOP PRINCIPAL
// ==========================================

void setup() {
  Serial.begin(115200);
  delay(300);

  // Configuración de pines de Steppers
  pinMode(PIN_STEP_BASE, OUTPUT);
  pinMode(PIN_DIR_BASE, OUTPUT);
  pinMode(PIN_STEP_HOMBRO, OUTPUT);
  pinMode(PIN_DIR_HOMBRO, OUTPUT);
  pinMode(PIN_EN_STEPPERS, OUTPUT);

  digitalWrite(PIN_STEP_BASE, LOW);
  digitalWrite(PIN_STEP_HOMBRO, LOW);
  setSteppersEnabled(true);

  // Inicializar bus I2C secundario (Wire1)
  I2C_Hombro.begin(PIN_SDA_HOMBRO, PIN_SCL_HOMBRO, 400000);
  delay(50);

  // Configurar filtro de silicio interno en el chip AS5600
  configureAS5600SiliconFilter(I2C_Hombro);

  // Cargar calibración persistente de Home desde la memoria flash
  loadHomeOffsetFromNVS();

  // Primera lectura del sensor
  updateHombroSensor();
  if (hombroMagStatus > 0) {
    targetAngleHombro = hombroCalibratedDeg; // Arranca en el ángulo real medido sin tirones
    Serial.print("[INIT] AS5600 Conectado! Angulo Real: ");
    Serial.print(hombroCalibratedDeg, 1);
    Serial.print("° | Estado Iman: ");
    if (hombroMagStatus == 1) Serial.println("OPTIMO (OK)");
    else if (hombroMagStatus == 2) Serial.println("DEBIL");
    else if (hombroMagStatus == 3) Serial.println("FUERTE");
  } else {
    Serial.println("[INIT WARN] AS5600 no detectado. Modo lazo abierto activo.");
    stepperHombroOpenLoop.currentStep = (long)round(90.0f * stepsPerDeg);
    stepperHombroOpenLoop.targetStep  = stepperHombroOpenLoop.currentStep;
  }

  // Asignar temporizadores y periodos para ESP32Servo
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  ESP32PWM::allocateTimer(2);
  ESP32PWM::allocateTimer(3);

  servoCodo.setPeriodHertz(50);
  servoPitch.setPeriodHertz(50);
  servoRoll.setPeriodHertz(50);
  servoGripper.setPeriodHertz(50);

  servoCodo.attach(PIN_SERVO_CODO, 500, 2500);
  servoPitch.attach(PIN_SERVO_PITCH, 500, 2500);
  servoRoll.attach(PIN_SERVO_ROLL, 500, 2500);
  servoGripper.attach(PIN_SERVO_GRIPPER, 500, 2500);

  // Postura inicial Home
  setServoCodoPwm(0);
  setServoPitchPwm(16);
  setServoRollPwm(90);
  setServoGripperPwm(35);

  Serial.println("ESP32: Pruebas_Brazo Listo con Filtrado Antivibracion y NVS.");
}

void loop() {
  // 1. Control de motores (Lazo cerrado con histéresis + seguimiento base)
  updateSteppers();

  // 2. Procesamiento serial de alta velocidad
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (serialBuffer.length() > 0) {
        processCommand(serialBuffer);
        serialBuffer = "";
      }
    } else {
      if (serialBuffer.length() < 64) {
        serialBuffer += c;
      }
    }
    updateSteppers();
  }

  // 3. Telemetría periódica hacia la PC cada 100 ms (10 Hz)
  unsigned long nowMs = millis();
  if (nowMs - lastTelemetryMillis >= 100) {
    lastTelemetryMillis = nowMs;
    if (hombroMagStatus > 0) {
      Serial.print("TEL:H:");
      Serial.print(hombroCalibratedDeg, 1);
      Serial.print(":T:");
      Serial.print(targetAngleHombro, 1);
      Serial.print(":M:");
      Serial.println(hombroMagStatus);
    }
  }
}
