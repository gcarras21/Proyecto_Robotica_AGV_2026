/*
 * ======================================================================================
 * PROYECTO ROBÓTICA AGV - FIRMWARE PRUEBAS BRAZO CON SENSOR AS5600 (LAZO CERRADO)
 * ======================================================================================
 * Archivo: Pruebas_Brazo.ino
 * Carpeta: codigos esp32 temporales/Pruebas_Brazo/
 * 
 * Actuadores y Sensores:
 *  - 1 Sensor Magnético AS5600 (12-bit I2C) en el HOMBRO:
 *      * Bus: Wire1 (I2C secundario del ESP32)
 *      * SDA: GPIO 19
 *      * SCL: GPIO 23
 *      * VCC: 3.3V (ESP32 3V3)
 *      * GND: GND
 *      * DIR: GND (Modo horario CW por defecto)
 *  - 2 Motores Paso a Paso NEMA 17:
 *      * Hombro: Control de LAZO CERRADO ABSOLUTO (Closed-Loop) con AS5600
 *      * Base: Acumulador de pasos / lazo abierto (hasta conectar su sensor)
 *  - 4 Servomotores:
 *      * Codo: Servo 35kg (Rango físico 270°, mapeo exacto a writeMicroseconds 500-2500 us)
 *      * Muñeca Pitch: Rango 180° (calibrado 0° arriba = 106°, 90° recto = 16°)
 *      * Muñeca Roll: Rango 180° (90° centro)
 *      * Gripper/Pinza: Rango 180° (35° cerrado a 120° abierto)
 * ======================================================================================
 */

#include <Wire.h>
#include <ESP32Servo.h>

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

// --- HABILITADOR DE STEPPERS (A4988 / TMC2208: LOW = Activo/Torque, HIGH = Libre) ---
#define PIN_EN_STEPPERS   14

// --- SENTIDO DE GIRO ---
#define DIR_INVERT_BASE    false
bool dirInvertHombro      = false; // Inversión de dirección del motor del hombro
bool invertSensorHombro   = false; // Inversión de lectura del sensor si gira al revés

// --- SERVOMOTORES ---
#define PIN_SERVO_CODO    18  // Servo 35 kg (270°)
#define PIN_SERVO_PITCH    5  // Servo muñeca pitch (180°)
#define PIN_SERVO_ROLL     4  // Servo muñeca roll (180°)
#define PIN_SERVO_GRIPPER 13  // Servo pinza (180°)

// ==========================================
// BUS I2C Y VARIABLES DEL AS5600
// ==========================================
TwoWire I2C_Hombro = TwoWire(1); // Canal 1 de I2C en ESP32

float hombroRawDeg        = 0.0f;  // Ángulo bruto 0-360° leído del sensor
float hombroCalibratedDeg = 90.0f; // Ángulo calibrado (90° = Home horizontal)
float hombroZeroOffset    = 0.0f;  // Offset de calibración de cero
uint8_t hombroMagStatus   = 0;     // 0=Sin imán/I2C desc, 1=Imán OK, 2=Débil, 3=Fuerte

float targetAngleHombro   = 90.0f; // Ángulo deseado para el hombro (inicia en 90° Home)
float targetAngleBase     = 0.0f;  // Ángulo deseado para la base (inicia en 0°)

// Banda muerta para lazo cerrado (0.5° para estabilidad sin oscilaciones)
const float DEAD_ZONE_DEG = 0.5f;

// ==========================================
// CONFIGURACIÓN DE PASOS Y VELOCIDADES
// ==========================================
float stepsPerDeg = 26.6667f; // 16x micropasos por defecto (600*16/360)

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
// FUNCIONES AUXILIARES AS5600 (I2C)
// ==========================================

// Normaliza un ángulo al rango [0, 360)
float normalizeAngle(float angle) {
  while (angle < 0.0f) angle += 360.0f;
  while (angle >= 360.0f) angle -= 360.0f;
  return angle;
}

// Lee ángulo bruto de 12 bits y estado del imán del AS5600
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
    bool ml = (stat & 0x10) != 0; // Magnet Low (demasiado lejos)
    bool mh = (stat & 0x08) != 0; // Magnet High (demasiado cerca)

    if (!md)      magStatus = 0; // Sin imán detectado
    else if (ml)  magStatus = 2; // Imán débil
    else if (mh)  magStatus = 3; // Imán fuerte
    else          magStatus = 1; // Imán ÓPTIMO (OK)
  }

  // 2. Leer Ángulo Bruto (Registros 0x0C y 0x0D - 12 bits: 0 a 4095)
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

// Actualiza lectura del sensor de hombro y calcula ángulo calibrado
void updateHombroSensor() {
  if (readAS5600(I2C_Hombro, hombroRawDeg, hombroMagStatus)) {
    float angle = hombroRawDeg - hombroZeroOffset;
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
// CONTROL DE LAZO CERRADO (HOMBRO NEMA 17 + AS5600)
// ==========================================

void updateClosedLoopHombro() {
  if (!steppersEnabled) return;

  // Si el sensor no tiene imán o no responde, fallback a lazo abierto seguro
  if (hombroMagStatus == 0) {
    stepOneAxis(stepperHombroOpenLoop);
    return;
  }

  // Leer sensor a 250 Hz (cada 4 ms) para no saturar el bus I2C
  unsigned long now = micros();
  if (now - lastSensorReadMicros >= 4000) {
    lastSensorReadMicros = now;
    updateHombroSensor();
  }

  // Error de posición: Deseado vs Real
  float error = targetAngleHombro - hombroCalibratedDeg;
  if (error > 180.0f) error -= 360.0f;
  if (error < -180.0f) error += 360.0f;

  if (abs(error) > DEAD_ZONE_DEG) {
    // Selección dinámica de velocidad según distancia al objetivo
    unsigned long interval = CRUISE_INTERVAL_US;
    if (abs(error) < 3.0f) {
      interval = SLOW_INTERVAL_US; // Aproximación precisa sin sobreimpulso
    }

    if (now - lastHombroStepMicros >= interval) {
      lastHombroStepMicros = now;

      // Dirección: si error > 0 (bajar), DIR = HIGH; si error < 0 (subir), DIR = LOW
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

  // 3. Fijar Cero / Home (Establece la posición actual física como 90° Home)
  if (cmd == "HOME" || cmd == "SET_HOME" || cmd == "SET_ZERO:1" || cmd == "CALIB_HOME") {
    updateHombroSensor();
    if (hombroMagStatus > 0) {
      // El ángulo actual pasa a ser 90° exactos
      hombroZeroOffset = normalizeAngle(hombroRawDeg - 90.0f);
      targetAngleHombro = 90.0f;
      hombroCalibratedDeg = 90.0f;
      Serial.print("OK:AS5600_HOME_SET:OFFSET=");
      Serial.println(hombroZeroOffset, 2);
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

  // 6. Habilitar Steppers
  if (cmd.startsWith("STEP_EN:")) {
    int val = cmd.substring(8).toInt();
    setSteppersEnabled(val == 1);
    Serial.println(String("OK:STEP_EN:") + val);
    return;
  }

  // 7. Modos de pasos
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

  // 8. Control rápido ('M:<valor>')
  if (cmd.length() >= 3 && cmd.charAt(1) == ':') {
    char motor = cmd.charAt(0);
    float val = cmd.substring(2).toFloat();

    switch (motor) {
      case 'B': // Base NEMA 17
        targetAngleBase = val;
        stepperBase.targetStep = (long)round(val * stepsPerDeg);
        break;

      case 'H': // Hombro NEMA 17 (Objetivo para el lazo cerrado)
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

  // 9. Calibración JOG manual: JOG:<axis>:<steps>:<dir>:<speed_us>
  if (cmd.startsWith("JOG:")) {
    int c1 = cmd.indexOf(':');
    int c2 = cmd.indexOf(':', c1 + 1);
    int c3 = cmd.indexOf(':', c2 + 1);
    int c4 = cmd.indexOf(':', c3 + 1);
    if (c1 > 0 && c2 > 0 && c3 > 0 && c4 > 0) {
      int id = cmd.substring(c1 + 1, c2).toInt();
      long steps = cmd.substring(c2 + 1, c3).toInt();
      int dir = cmd.substring(c3 + 1, c4).toInt();
      if (id == 0) {
        stepperBase.targetStep += (dir > 0 ? steps : -steps);
      } else {
        float deltaDeg = (float)steps / stepsPerDeg;
        targetAngleHombro += (dir > 0 ? deltaDeg : -deltaDeg);
      }
      return;
    }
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

  // Inicializar bus I2C secundario (Wire1) para el sensor AS5600 del Hombro
  I2C_Hombro.begin(PIN_SDA_HOMBRO, PIN_SCL_HOMBRO, 400000);
  delay(50);

  // Intentar primera lectura del AS5600
  if (readAS5600(I2C_Hombro, hombroRawDeg, hombroMagStatus)) {
    // Calibrar por defecto la posición actual como 90° Home si el imán está presente
    hombroZeroOffset = normalizeAngle(hombroRawDeg - 90.0f);
    hombroCalibratedDeg = 90.0f;
    targetAngleHombro = 90.0f;
    Serial.print("[INIT] AS5600 Hombro Detectado! Estado Iman: ");
    if (hombroMagStatus == 1) Serial.println("OPTIMO (OK)");
    else if (hombroMagStatus == 2) Serial.println("DEBIL");
    else if (hombroMagStatus == 3) Serial.println("FUERTE");
  } else {
    Serial.println("[INIT WARN] AS5600 Hombro no detectado o sin iman. Modo lazo abierto activo.");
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
  setServoCodoPwm(0);       // PWM 0 = Arriba vertical (Home escalonado)
  setServoPitchPwm(16);     // PWM 16 = Nivelado horizontal recto (calibrado)
  setServoRollPwm(90);      // PWM 90 = Centro
  setServoGripperPwm(35);   // PWM 35 = Cerrado seguro (calibración 35°-120°)

  Serial.println("ESP32: Pruebas_Brazo Listo con Lazo Cerrado AS5600.");
}

void loop() {
  // 1. Control de motores (Lazo cerrado para hombro + seguimiento base)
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

  // 3. Telemetría periódica hacia la PC a 10 Hz (cada 100 ms)
  unsigned long nowMs = millis();
  if (nowMs - lastTelemetryMillis >= 100) {
    lastTelemetryMillis = nowMs;
    // Envía estado para monitoreo en Serial
    // Formato: TEL:H:<calibDeg>:T:<targetDeg>:M:<magStatus>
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
