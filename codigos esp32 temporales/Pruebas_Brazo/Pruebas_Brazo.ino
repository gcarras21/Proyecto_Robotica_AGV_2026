/*
 * ======================================================================================
 * PROYECTO ROBÓTICA AGV - FIRMWARE PRUEBAS BRAZO CON SENSOR AS5600 (LAZO CERRADO Y NVS)
 * ======================================================================================
 * Archivo: Pruebas_Brazo.ino
 * Carpeta: codigos esp32 temporales/Pruebas_Brazo/
 * 
 * Hardware:
 *  - Sensor Magnético AS5600 (Hombro):
 *      * SDA: GPIO 19
 *      * SCL: GPIO 23
 *      * VCC: 3.3V
 *      * GND: GND
 *      * DIR: GND
 *  - Motores a Pasos NEMA 17:
 *      * Hombro: STEP=GPIO 25, DIR=GPIO 33 (Reducción 1:3 -> 9600 micropasos/vuelta a 1/16)
 *      * Base:   STEP=GPIO 26, DIR=GPIO 27
 *      * Enable: GPIO 14 (LOW = Energizado / Torque activo, HIGH = Flotante / Libre)
 *  - Servomotores:
 *      * Codo:    GPIO 18 (Servo 35kg)
 *      * Pitch:   GPIO 5
 *      * Roll:    GPIO 4
 *      * Gripper: GPIO 13
 * 
 * Compatibilidad Total:
 *  - Compatible con Antigravity Teach Pendant (main_qt.py): Recibe 'H:angle' y envía 'TEL:H:...'
 *  - Compatible con Calibrador de Brazo 6-DOF (interfaz_calibracion_brazo.py): Envía 'TLM:...'
 *  - Persistencia NVS: Offset de Home y Sentido de Giro en memoria Flash no volátil.
 * ======================================================================================
 */

#include <Wire.h>
#include <ESP32Servo.h>
#include <Preferences.h>

// ==========================================
// ASIGNACIÓN DE PINES
// ==========================================

// --- SENSOR AS5600 (HOMBRO) ---
#define PIN_SDA_HOMBRO    19
#define PIN_SCL_HOMBRO    23

// --- NEMA 17: BASE ---
#define PIN_STEP_BASE     26
#define PIN_DIR_BASE      27

// --- NEMA 17: HOMBRO ---
#define PIN_STEP_HOMBRO   25
#define PIN_DIR_HOMBRO    33

// --- HABILITADOR DE STEPPERS (LOW = Activo, HIGH = Libre) ---
#define PIN_EN_STEPPERS   14

// --- SENTIDO DE GIRO ---
#define DIR_INVERT_BASE        false
bool motorDirInverted          = true;  // Sentido del motor físico (DIR en GND: true para que subir vaya a < 90°)
bool invertSensorAngle         = true;  // Inversión cinemática simétrica alrededor de 90°

// --- SERVOMOTORES ---
#define PIN_SERVO_CODO    18
#define PIN_SERVO_PITCH    5
#define PIN_SERVO_ROLL     4
#define PIN_SERVO_GRIPPER 13

// ==========================================
// MEMORIA FLASH NO VOLÁTIL (NVS PREFERENCES)
// ==========================================
Preferences prefs;
bool hombroHomeCalibrated = false;

// ==========================================
// BUS I2C Y VARIABLES DEL AS5600
// ==========================================
TwoWire I2C_Hombro = TwoWire(1); // Bus I2C 1 del ESP32

float hombroRawDeg        = 0.0f;
float hombroFilteredRaw   = 0.0f;  // Filtrado por EMA
float hombroCalibratedDeg = 90.0f; // Ángulo calibrado (90° = Home horizontal)
float hombroZeroOffset    = 0.0f;  // Offset de Home guardado en Flash
uint8_t hombroMagStatus   = 0;     // 0=Sin imán, 1=OK, 2=Débil, 3=Fuerte

float targetAngleHombro   = 90.0f; // Objetivo actual del hombro
float targetAngleBase     = 0.0f;  // Objetivo actual de la base

// Ángulos actuales de los servos para telemetría
int currentAngleCodo      = 0;
int currentAnglePitch     = 16;
int currentAngleRoll      = 90;
int currentAngleGrip      = 35;

// Filtro digital EMA y banda muerta
const float EMA_ALPHA     = 0.15f; // Suavizado de ruido magnético
const float DEAD_ZONE     = 0.5f;  // Error angular mínimo para detener pasos

// ==========================================
// CONFIGURACIÓN DE PASOS Y VELOCIDADES
// ==========================================
// Relación 1:3 en 1/16 microsteps: 200 * 3 * 16 = 9600 micropasos por 360° = 26.6667 pasos/grado
float stepsPerDeg = 26.6667f;

const unsigned long CRUISE_INTERVAL_US = 700;  // Velocidad de crucero (~50 RPM de articulación)
const unsigned long SLOW_INTERVAL_US   = 1400; // Velocidad fina de aproximación

// Eje Base en lazo abierto
struct StepperAxis {
  int stepPin;
  int dirPin;
  bool invert;
  long targetStep;
  long currentStep;
  unsigned long lastStepMicros;
};

StepperAxis stepperBase = {PIN_STEP_BASE, PIN_DIR_BASE, DIR_INVERT_BASE, 0, 0, 0};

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

void loadConfigFromNVS() {
  prefs.begin("robot_arm", true);
  hombroZeroOffset     = prefs.getFloat("h_offset", 0.0f);
  hombroHomeCalibrated = prefs.getBool("h_calib", false);
  motorDirInverted     = prefs.getBool("m_inv", true);   // Sentido motor persistente
  invertSensorAngle    = prefs.getBool("s_inv", true);   // Inversión cinemática persistente
  prefs.end();

  Serial.println("[NVS] --- Configuración cargada de Flash ---");
  Serial.print("[NVS] Offset Home: "); Serial.println(hombroZeroOffset, 2);
  Serial.print("[NVS] Motor Invert: "); Serial.println(motorDirInverted ? "TRUE" : "FALSE");
  Serial.print("[NVS] Sensor Invert: "); Serial.println(invertSensorAngle ? "TRUE" : "FALSE");
  if (hombroHomeCalibrated) {
    Serial.println("[NVS] Calibración Home: ACTIVA (90° = Horizontal)");
  } else {
    Serial.println("[NVS] Sin calibración previa. Pulsa 'Fijar Home (90°)' en la UI.");
  }
}

void saveHomeOffsetToNVS(float offset) {
  prefs.begin("robot_arm", false);
  prefs.putFloat("h_offset", offset);
  prefs.putBool("h_calib", true);
  prefs.end();
  hombroZeroOffset = offset;
  hombroHomeCalibrated = true;
  Serial.print("[NVS] ¡Nuevo Home 90° guardado permanentemente! Offset=");
  Serial.println(offset, 2);
}

void saveMotorDirToNVS(bool inv) {
  prefs.begin("robot_arm", false);
  prefs.putBool("m_inv", inv);
  prefs.end();
  motorDirInverted = inv;
  Serial.print("[NVS] Sentido de motor guardado: ");
  Serial.println(inv ? "INVERTIDO (TRUE)" : "NORMAL (FALSE)");
}

// ==========================================
// FUNCIONES DEL AS5600 (I2C)
// ==========================================

float normalizeAngle(float angle) {
  while (angle < 0.0f) angle += 360.0f;
  while (angle >= 360.0f) angle -= 360.0f;
  return angle;
}

uint8_t readAS5600(TwoWire &wirePort, float &angleDeg, uint8_t &magStatus) {
  // 1. Leer estado del imán (Registro 0x0B)
  wirePort.beginTransmission(0x36);
  wirePort.write(0x0B);
  if (wirePort.endTransmission() != 0) {
    magStatus = 0;
    return 0;
  }

  wirePort.requestFrom(0x36, (uint8_t)1);
  if (wirePort.available()) {
    uint8_t stat = wirePort.read();
    bool md = (stat & 0x20) != 0; // Magnet Detected
    bool ml = (stat & 0x10) != 0; // Magnet Low
    bool mh = (stat & 0x08) != 0; // Magnet High

    if (!md)      magStatus = 0; // Sin imán detectado
    else if (ml)  magStatus = 2; // Débil (un poco lejos)
    else if (mh)  magStatus = 3; // Fuerte (muy cerca)
    else          magStatus = 1; // Óptimo (OK)
  }

  // 2. Leer Ángulo Bruto de 12 bits (Registros 0x0C y 0x0D)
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

void updateHombroSensor() {
  float raw = 0.0f;
  uint8_t stat = 0;
  if (readAS5600(I2C_Hombro, raw, stat)) {
    hombroRawDeg = raw;
    hombroMagStatus = stat;

    // Filtro digital EMA con envolvente circular continua
    if (hombroFilteredRaw == 0.0f) {
      hombroFilteredRaw = raw;
    } else {
      float diff = raw - hombroFilteredRaw;
      if (diff > 180.0f) diff -= 360.0f;
      if (diff < -180.0f) diff += 360.0f;
      hombroFilteredRaw = normalizeAngle(hombroFilteredRaw + EMA_ALPHA * diff);
    }

    // Mapeo angular respecto a Home
    float angle = hombroFilteredRaw - hombroZeroOffset;
    if (invertSensorAngle) {
      // Inversión simétrica respecto a 90°: 90° permanece 90°, subir va a 0° y bajar a 180°
      angle = 180.0f - angle;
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
}

inline void stepBase() {
  long diff = stepperBase.targetStep - stepperBase.currentStep;
  if (diff == 0) return;

  unsigned long now = micros();
  if (now - stepperBase.lastStepMicros >= CRUISE_INTERVAL_US) {
    stepperBase.lastStepMicros = now;
    int dir = (diff > 0) ? 1 : -1;
    bool dirState = (dir > 0);
    if (stepperBase.invert) dirState = !dirState;
    digitalWrite(stepperBase.dirPin, dirState ? HIGH : LOW);

    digitalWrite(stepperBase.stepPin, HIGH);
    delayMicroseconds(4);
    digitalWrite(stepperBase.stepPin, LOW);

    stepperBase.currentStep += dir;
  }
}

// Control del hombro por seguimiento directo al objetivo (Lazo cerrado robusto)
void updateClosedLoopHombro() {
  if (!steppersEnabled) return;

  // Leer sensor periódicamente a 250 Hz (cada 4 ms)
  unsigned long now = micros();
  if (now - lastSensorReadMicros >= 4000) {
    lastSensorReadMicros = now;
    updateHombroSensor();
  }

  // Error angular más corto en círculo
  float error = targetAngleHombro - hombroCalibratedDeg;
  if (error > 180.0f) error -= 360.0f;
  if (error < -180.0f) error += 360.0f;

  float absError = abs(error);

  // Zona muerta: si ya está en la posición deseada, no genera pasos (evita calentamiento y vibración)
  if (absError <= DEAD_ZONE) {
    return;
  }

  // Velocidad adaptativa: suave en aproximación fina, crucero en movimientos grandes
  unsigned long interval = (absError < 3.0f) ? SLOW_INTERVAL_US : CRUISE_INTERVAL_US;

  if (now - lastHombroStepMicros >= interval) {
    lastHombroStepMicros = now;

    // Dirección de pasos:
    // Si error > 0: necesitamos aumentar hombroCalibratedDeg
    // Si error < 0: necesitamos disminuir hombroCalibratedDeg
    int dir = (error > 0) ? 1 : -1;
    bool dirState = (dir > 0);
    if (motorDirInverted) {
      dirState = !dirState;
    }
    digitalWrite(PIN_DIR_HOMBRO, dirState ? HIGH : LOW);

    digitalWrite(PIN_STEP_HOMBRO, HIGH);
    delayMicroseconds(4);
    digitalWrite(PIN_STEP_HOMBRO, LOW);
  }
}

inline void updateSteppers() {
  if (!steppersEnabled) return;
  stepBase();
  updateClosedLoopHombro();
}

// ==========================================
// CONTROL DE SERVOMOTORES
// ==========================================

void setServoCodoPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 270);
  currentAngleCodo = pwmVal;
  int us = map(pwmVal, 0, 270, 500, 2500);
  servoCodo.writeMicroseconds(us);
}

void setServoPitchPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  currentAnglePitch = pwmVal;
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoPitch.writeMicroseconds(us);
}

void setServoRollPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  currentAngleRoll = pwmVal;
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoRoll.writeMicroseconds(us);
}

void setServoGripperPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 35, 120);
  currentAngleGrip = pwmVal;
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
    Serial.print(":CALIB:");
    Serial.print(hombroCalibratedDeg, 2);
    Serial.print(":TARGET:");
    Serial.print(targetAngleHombro, 2);
    Serial.print(":MOTOR_INV:");
    Serial.print(motorDirInverted ? "1" : "0");
    Serial.print(":MAG_STAT:");
    if (hombroMagStatus == 1) Serial.println("OK");
    else if (hombroMagStatus == 2) Serial.println("DEBIL");
    else if (hombroMagStatus == 3) Serial.println("FUERTE");
    else Serial.println("SIN IMAN / I2C DESC");
    return;
  }

  // 3. Fijar Posición Actual como Home (90°) y Guardar en Flash
  if (cmd == "HOME" || cmd == "SET_HOME" || cmd == "SET_ZERO:1" || cmd == "CALIB_HOME") {
    updateHombroSensor();
    if (hombroMagStatus > 0) {
      // Calcular el offset para que la lectura actual equivalga exactamente a 90.0°
      float newOffset = normalizeAngle(hombroFilteredRaw - 90.0f);
      saveHomeOffsetToNVS(newOffset);
      targetAngleHombro = 90.0f;
      hombroCalibratedDeg = 90.0f;
      Serial.println("OK:HOME_SAVED_NVS:90.0");
    } else {
      targetAngleHombro = 90.0f;
      hombroCalibratedDeg = 90.0f;
      Serial.println("OK:HOME_DEFAULT_SET:90.0");
    }
    stepperBase.currentStep = 0;
    stepperBase.targetStep = 0;
    targetAngleBase = 0.0f;
    return;
  }

  // 4. Inversión del Sentido Físico del Motor del Hombro
  if (cmd == "INV_DIR" || cmd == "INV_DIR:1" || cmd == "INV_HOMBRO") {
    saveMotorDirToNVS(!motorDirInverted);
    Serial.print("OK:INV_DIR=");
    Serial.println(motorDirInverted ? "TRUE" : "FALSE");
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
    if (val == 0) {
      targetAngleHombro = hombroCalibratedDeg;
    }
    Serial.println(String("OK:STEP_EN:") + val);
    return;
  }

  // 7. Ajuste Fino en Grados desde la UI: JOG_DEG:H:<delta>
  if (cmd.startsWith("JOG_DEG:H:")) {
    float delta = cmd.substring(10).toFloat();
    targetAngleHombro = constrain(targetAngleHombro + delta, 0.0f, 180.0f);
    Serial.print("OK:JOG_DEG:H:TARGET=");
    Serial.println(targetAngleHombro, 2);
    return;
  }

  // 8. Compatibilidad con Jog de interfaz_calibracion_brazo.py: JOG:<id>:<steps>:<dir>:<us>
  if (cmd.startsWith("JOG:")) {
    int c1 = cmd.indexOf(':');
    int c2 = cmd.indexOf(':', c1 + 1);
    int c3 = cmd.indexOf(':', c2 + 1);
    int c4 = cmd.indexOf(':', c3 + 1);
    if (c1 > 0 && c2 > 0 && c3 > 0 && c4 > 0) {
      int id = cmd.substring(c1 + 1, c2).toInt();
      long steps = cmd.substring(c2 + 1, c3).toInt();
      int dir = cmd.substring(c3 + 1, c4).toInt();
      float degDelta = (float)steps / stepsPerDeg;
      if (dir < 0) degDelta = -degDelta;

      if (id == 1) { // Hombro
        targetAngleHombro = constrain(targetAngleHombro + degDelta, 0.0f, 180.0f);
      } else if (id == 0) { // Base
        targetAngleBase = constrain(targetAngleBase + degDelta, -180.0f, 180.0f);
        stepperBase.targetStep = (long)round(targetAngleBase * stepsPerDeg);
      }
      Serial.println(String("OK:JOG:") + id + ":" + steps);
    }
    return;
  }

  // 9. Compatibilidad con Goto de interfaz_calibracion_brazo.py: GOTO:<id>:<target_deg>
  if (cmd.startsWith("GOTO:")) {
    int c1 = cmd.indexOf(':');
    int c2 = cmd.indexOf(':', c1 + 1);
    if (c1 > 0 && c2 > 0) {
      int id = cmd.substring(c1 + 1, c2).toInt();
      float target = cmd.substring(c2 + 1).toFloat();
      if (id == 1) {
        targetAngleHombro = constrain(target, 0.0f, 180.0f);
      } else if (id == 0) {
        targetAngleBase = constrain(target, -180.0f, 180.0f);
        stepperBase.targetStep = (long)round(targetAngleBase * stepsPerDeg);
      }
      Serial.println(String("OK:GOTO:") + id + ":" + target);
    }
    return;
  }

  // 10. Modos de pasos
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

  // 11. Control Estructurado Rápido ('M:<valor>')
  if (cmd.length() >= 3 && cmd.charAt(1) == ':') {
    char motor = cmd.charAt(0);
    float val = cmd.substring(2).toFloat();

    switch (motor) {
      case 'B': // Base NEMA 17
        targetAngleBase = val;
        stepperBase.targetStep = (long)round(val * stepsPerDeg);
        break;

      case 'H': // Hombro NEMA 17 (Lazo cerrado con AS5600)
        targetAngleHombro = constrain(val, 0.0f, 180.0f);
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

  // 12. Compatibilidad con Servos de la interfaz de calibración: SERVO:<id>:<angle>
  if (cmd.startsWith("SERVO:")) {
    int c1 = cmd.indexOf(':');
    int c2 = cmd.indexOf(':', c1 + 1);
    if (c1 > 0 && c2 > 0) {
      int s_id = cmd.substring(c1 + 1, c2).toInt();
      int s_val = cmd.substring(c2 + 1).toInt();
      switch (s_id) {
        case 0: setServoCodoPwm(s_val); break;
        case 1: setServoPitchPwm(s_val); break;
        case 2: setServoRollPwm(s_val); break;
        case 3: setServoGripperPwm(s_val); break;
      }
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

  // Inicializar bus I2C secundario (Wire1) a 400 kHz para el AS5600 del hombro
  I2C_Hombro.begin(PIN_SDA_HOMBRO, PIN_SCL_HOMBRO, 400000);
  delay(50);

  // Cargar calibración persistente desde NVS Flash
  loadConfigFromNVS();

  // Lectura inicial del sensor AS5600
  updateHombroSensor();
  if (hombroMagStatus > 0) {
    targetAngleHombro = hombroCalibratedDeg;
    Serial.print("[ARRANQUE] AS5600 Detectado OK! Postura actual: ");
    Serial.print(hombroCalibratedDeg, 1);
    Serial.println("°");
  } else {
    Serial.println("[ARRANQUE] AS5600 no detectado. Modo seguro en espera.");
    targetAngleHombro = 90.0f;
  }

  // Configurar ESP32Servo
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

  // Postura inicial calibrada de servos
  setServoCodoPwm(0);
  setServoPitchPwm(16);
  setServoRollPwm(90);
  setServoGripperPwm(35);

  Serial.println("\nESP32: Firmware Brazo Robótico Listo y Conectado.");
}

void loop() {
  // 1. Avance suave de motores a pasos
  updateSteppers();

  // 2. Procesamiento serial de comandos entrantes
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

  // 3. Streaming periódico de telemetría a 20 Hz (cada 50 ms)
  unsigned long nowMs = millis();
  if (nowMs - lastTelemetryMillis >= 50) {
    lastTelemetryMillis = nowMs;

    // Stream 1: Compatible con Teach Pendant (main_window.py)
    Serial.print("TEL:H:");
    Serial.print(hombroCalibratedDeg, 1);
    Serial.print(":T:");
    Serial.print(targetAngleHombro, 1);
    Serial.print(":M:");
    Serial.println(hombroMagStatus);

    // Stream 2: Compatible con Calibrador de Brazo 6-DOF (interfaz_calibracion_brazo.py)
    Serial.print("TLM:");
    Serial.print(targetAngleBase, 2);
    Serial.print(":");
    Serial.print(0); // Base mag
    Serial.print(":");
    Serial.print(hombroCalibratedDeg, 2);
    Serial.print(":");
    Serial.print(hombroMagStatus);
    Serial.print(":");
    Serial.print(currentAngleCodo);
    Serial.print(":");
    Serial.print(currentAnglePitch);
    Serial.print(":");
    Serial.print(currentAngleRoll);
    Serial.print(":");
    Serial.print(currentAngleGrip);
    Serial.print(":");
    Serial.println(steppersEnabled ? 1 : 0);
  }
}
