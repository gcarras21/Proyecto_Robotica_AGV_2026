/*
 * Brazo de 5 GDL + gripper, ESP32 + AS5600 en hombro NEMA17.
 * Filtro circular mediana(5) + EMA adaptativa, lectura continua independiente
 * de STEP_EN y recuperación I2C. Una señal perdida bloquea el hombro; cuando
 * vuelve una lectura estable, REARM_H permite continuar sin reiniciar.
 * DIR y polaridad AS5600 existentes se conservan. La inversión del montaje
 * de H y del servo Pitch se realiza en la calibración del PC.
 */

#include "espnow_protocol.h"
#include "shoulder_feedback.h"
#include <ESP32Servo.h>
#include <Preferences.h>
#include <Wire.h>
#include <esp_system.h>


// ==========================================
// TRANSPORTE INALÁMBRICO Y PUENTE UART PCB
// ==========================================
#define ENABLE_DIRECT_ESPNOW                                                   \
  1 // 1 = Enlace inalámbrico ESP-NOW directo con Maestro_ESPNow
#define ENABLE_UART_BRIDGE 0 // 0 = Sin puente UART2 (ESP32_A del AGV retirado)
#define USE_UNICAST_MAC                                                        \
  0 // 0 = Broadcast FF:FF:FF:FF:FF:FF (sin MACs), 1 = MAC fija del Maestro
#define PIN_UART_RX2 16
#define PIN_UART_TX2 17
#define UART_BRIDGE_BAUD 115200

// ==========================================
// ASIGNACIÓN DE PINES (ESP32_B - BRAZO ROBÓTICO)
// ==========================================

// --- STEPPERS NEMA 17 (DRV8825) ---
#define PIN_STEP_BASE 18
#define PIN_DIR_BASE 19

#define PIN_STEP_HOMBRO 32
#define PIN_DIR_HOMBRO 33

#define PIN_ENABLE_STEPPERS 23 // LOW = Motores activos, HIGH = Deshabilitados
#define PIN_EN_STEPPERS PIN_ENABLE_STEPPERS

// --- SERVOMOTORES ---
#define PIN_SERVO_ELBOW 13 // Codo (Servo 35 kg / 270°)
#define PIN_SERVO_CODO PIN_SERVO_ELBOW
#define PIN_SERVO_PITCH 14 // Muñeca Pitch (180°)
#define PIN_SERVO_ROLL 27  // Muñeca Roll (Bono 7-DOF / 180°)
#define PIN_SERVO_GRIPPER                                                      \
  4 // Pinza autocentrante (180°) - Reasignado a GPIO 4 (GPIO 2 clisaba voltaje
    // por LED integrado)

// --- ENCODERS AS5600 (I2C DUAL) ---
#define PIN_SDA_ENC_BASE 21 // I2C 0 (Wire)
#define PIN_SCL_ENC_BASE 22
#define PIN_SDA_BASE PIN_SDA_ENC_BASE
#define PIN_SCL_BASE PIN_SCL_ENC_BASE

#define PIN_SDA_ENC_HOMBRO 25 // I2C 1 (Wire1)
#define PIN_SCL_ENC_HOMBRO 26
#define PIN_SDA_HOMBRO PIN_SDA_ENC_HOMBRO
#define PIN_SCL_HOMBRO PIN_SCL_ENC_HOMBRO

// --- COMUNICACIÓN UART2 CON ESP32_A (CHASIS) ---
#define PIN_RX2_CHASSIS 16 // Conectado al TX (GPIO 17) del chasis
#define PIN_TX2_CHASSIS 17 // Conectado al RX (GPIO 16) del chasis
#undef PIN_UART_RX2
#undef PIN_UART_TX2
#define PIN_UART_RX2 PIN_RX2_CHASSIS
#define PIN_UART_TX2 PIN_TX2_CHASSIS

// --- SENTIDO DE GIRO Y CALIBRACIÓN NVS ---
bool dirInvertBase = false;
bool invertSensorBase = false;
bool dirInvertHombro = false;
bool invertSensorHombro = false;

// ==========================================
// MEMORIA FLASH NO VOLÁTIL (NVS PREFERENCES)
// ==========================================
Preferences prefs;
bool hombroHomeCalibrated = false;
bool baseHomeCalibrated = false;

// ==========================================
// BUSES I2C DUAL Y VARIABLES AS5600
// ==========================================
TwoWire I2C_Base = TwoWire(0);   // Bus I2C #0 (Wire) para Base en GPIO 21/22
TwoWire I2C_Hombro = TwoWire(1); // Bus I2C #1 (Wire1) para Hombro en GPIO 25/26

// --- HOMBRO ---
float hombroRawDeg = 0.0f;
float hombroFilteredRaw = 0.0f;    // Ángulo filtrado por EMA
float hombroCalibratedDeg = 90.0f; // Ángulo final (90° = Home horizontal)
float hombroZeroOffset = 0.0f;     // Offset guardado en flash
uint8_t hombroMagStatus = 0;       // 0=Sin imán, 1=OK, 2=Débil, 3=Fuerte

// --- BASE ---
float baseRawDeg = 0.0f;
float baseFilteredRaw = 0.0f;   // Ángulo filtrado por EMA
float baseCalibratedDeg = 0.0f; // Ángulo final (0° = Home centrado al frente)
float baseZeroOffset = 0.0f;    // Offset guardado en flash
uint8_t baseMagStatus = 0;      // 0=Sin imán, 1=OK, 2=Débil, 3=Fuerte

float targetAngleHombro = 90.0f; // Objetivo hombro (90° = Home horizontal)
float targetAngleBase = 0.0f;    // Objetivo base (0° = Frente)

// Filtro digital reforzado y banda muerta con histéresis (evita
// oscilación/temblor)
const float DEAD_ZONE_START = 2.5f; // Error mínimo para iniciar movimiento
const float DEAD_ZONE_STOP = 1.0f;  // Error para parada completa y retención
const unsigned long SETTLE_COOLDOWN_MS =
    350; // Espera anti-rebote tras detenerse para que asiente el filtro

// Estado dinámico del Hombro
bool hombroInMotion = false; // Bandera de movimiento activo
bool hombroNewTargetPending =
    false; // Permite respuesta inmediata ante nuevo comando manual
long hombroRunStepCount =
    0; // Contador para rampa suave de aceleración en hombro
unsigned long lastHombroStopMillis = 0;
unsigned long lastMotionFaultMillis = 0;
int closedLoopStepsSinceCheck = 0;
float lastCheckError = 0.0f;
float lastCheckAngle = 0.0f;
int stallDetectionCount = 0;

// Estado dinámico de la Base
bool baseInMotion = false; // Bandera de movimiento activo
bool baseNewTargetPending =
    false; // Permite respuesta inmediata ante nuevo comando manual
long baseRunStepCount = 0; // Contador para rampa suave de aceleración en base
unsigned long lastBaseStopMillis = 0;
unsigned long lastBaseStepMicros = 0;
int closedLoopStepsSinceCheckBase = 0;
float lastCheckErrorBase = 0.0f;
float lastCheckAngleBase = 0.0f;
int stallDetectionCountBase = 0;

// ==========================================
// CONFIGURACIÓN DE PASOS Y VELOCIDADES
// ==========================================
float stepsPerDeg = 13.3333f; // 1/8 micropasos por defecto (DRV8825 con M2 a
                              // GND / 3:1 relación de reducción)

const unsigned long CRUISE_INTERVAL_US =
    1600; // Velocidad de crucero suave en 1/8 paso
const unsigned long MID_INTERVAL_US = 2700; // Desaceleración intermedia (< 6°)
const unsigned long SLOW_INTERVAL_US =
    4400; // Aproximación fina sin sobreimpulso (< 3°)
const unsigned long START_INTERVAL_US =
    4400; // Intervalo de arranque suave (alto torque)

// Estructura para eje paso a paso (Base y Hombro en lazo abierto / respaldo)
struct StepperAxis {
  int stepPin;
  int dirPin;
  bool invert;
  long targetStep;
  long currentStep;
  long runStepCount;
  unsigned long lastStepMicros;
};

StepperAxis stepperBase = {PIN_STEP_BASE, PIN_DIR_BASE, false, 0, 0, 0, 0};
StepperAxis stepperHombroOpenLoop = {
    PIN_STEP_HOMBRO, PIN_DIR_HOMBRO, false, 1200, 1200, 0, 0};

unsigned long lastHombroStepMicros = 0;
unsigned long lastSensorReadMicros = 0;
unsigned long lastTelemetryMillis = 0;

shoulder::Feedback hombroFeedback;
shoulder::Feedback baseFeedback;

// Servos
Servo servoCodo;
Servo servoPitch;
Servo servoRoll;
Servo servoGripper;

// Rampa suave de velocidad (Slew Rate anti-picos de corriente)
float servoSpeedDegPerSec = 75.0f; // Velocidad angular máxima por defecto (°/s)
int targetCodoUs = 500;
float currentCodoUs = 500.0f;
int targetPitchUs = 1500;
float currentPitchUs = 1500.0f;
int targetRollUs = 1500;
float currentRollUs = 1500.0f;
int targetGripperUs = 2277;
float currentGripperUs = 2277.0f;
unsigned long lastServoSlewMicros = 0;

// Diagnóstico de arranque y detección de brownout
uint32_t armBootId = 0;
uint8_t armResetReason = 0;

bool steppersEnabled = false;
String serialBuffer = "";

// ==========================================
// ESTADO Y ENLACE UART2 CON ESP32_A (CHASIS AGV)
// ==========================================
bool agvConnected = false;
bool agvIsStopped = true;
unsigned long lastAgvHeardMs = 0;

void tellAgv(const String &cmd) {
#if ENABLE_UART_BRIDGE
  Serial2.println(cmd);
#endif
}

void askAgvStatus() { tellAgv("AGV:STATUS?"); }

void requestAgvStop() { tellAgv("AGV:STOP"); }

// ==========================================
// GESTIÓN DE MEMORIA PERMANENTE (NVS)
// ==========================================

void loadHomeOffsetFromNVS() {
  prefs.begin("robot_arm", true);
  // Hombro
  hombroZeroOffset = prefs.getFloat("h_offset", 0.0f);
  hombroHomeCalibrated = prefs.getBool("h_calib", false);
  bool savedInvH = prefs.getBool("h_inv", false);
  dirInvertHombro = savedInvH;
  invertSensorHombro = savedInvH;

  // Base
  baseZeroOffset = prefs.getFloat("b_offset", 0.0f);
  baseHomeCalibrated = prefs.getBool("b_calib", false);
  bool savedInvB = prefs.getBool("b_inv", false);
  dirInvertBase = savedInvB;
  invertSensorBase = savedInvB;
  prefs.end();

  Serial.println("[NVS] Calibración cargada:");
  if (hombroHomeCalibrated) {
    Serial.print("  Hombro: Offset=");
    Serial.print(hombroZeroOffset, 2);
    Serial.print(" | Invertido=");
    Serial.println(dirInvertHombro ? "SI" : "NO");
  } else {
    Serial.println(
        "  Hombro: Sin calibración previa. Usa 'SET_HOME' o 'SET_HOME:H'.");
  }
  if (baseHomeCalibrated) {
    Serial.print("  Base:   Offset=");
    Serial.print(baseZeroOffset, 2);
    Serial.print(" | Invertido=");
    Serial.println(dirInvertBase ? "SI" : "NO");
  } else {
    Serial.println(
        "  Base:   Sin calibración previa. Usa 'SET_HOME' o 'SET_HOME:B'.");
  }
}

void saveHombroHomeOffsetToNVS(float offset) {
  prefs.begin("robot_arm", false);
  prefs.putFloat("h_offset", offset);
  prefs.putBool("h_calib", true);
  prefs.putBool("h_inv", dirInvertHombro);
  prefs.end();
  hombroZeroOffset = offset;
  hombroHomeCalibrated = true;
  Serial.print("[NVS] ¡Nuevo Home Hombro guardado! Offset=");
  Serial.println(offset, 2);
}

void saveBaseHomeOffsetToNVS(float offset) {
  prefs.begin("robot_arm", false);
  prefs.putFloat("b_offset", offset);
  prefs.putBool("b_calib", true);
  prefs.putBool("b_inv", dirInvertBase);
  prefs.end();
  baseZeroOffset = offset;
  baseHomeCalibrated = true;
  Serial.print("[NVS] ¡Nuevo Home Base guardado! Offset=");
  Serial.println(offset, 2);
}

void saveHomeOffsetToNVS(float offset) { saveHombroHomeOffsetToNVS(offset); }

// ==========================================
// FUNCIONES AUXILIARES AS5600 (I2C)
// ==========================================

float normalizeAngle(float angle) {
  while (angle < 0.0f)
    angle += 360.0f;
  while (angle >= 360.0f)
    angle -= 360.0f;
  return angle;
}

void configureAS5600SiliconFilter(TwoWire &wirePort) {
  // Configuración de filtro interno en el silicio del AS5600:
  // Slow Filter 16x (SF=00) + Histéresis 3 LSBs (HYST=11) + Power Mode Normal
  // (PM=00) -> 0x0C en registro 0x08
  wirePort.beginTransmission(0x36);
  wirePort.write(0x07); // Registro CONF MSB
  wirePort.write(0x00); // MSB
  wirePort.write(0x0C); // LSB
  wirePort.endTransmission();
}

uint8_t readAS5600(TwoWire &wirePort, float &angleDeg, uint8_t &magStatus) {
  magStatus = 0;
  // 1. Leer estado del imán (Registro 0x0B) con transacción I2C estándar
  // estable
  wirePort.beginTransmission(0x36);
  wirePort.write(0x0B);
  if (wirePort.endTransmission() != 0) {
    return 0;
  }

  wirePort.requestFrom((uint8_t)0x36, (uint8_t)1);
  if (wirePort.available() < 1) {
    return 0;
  }
  uint8_t stat = wirePort.read();
  bool md = (stat & 0x20) != 0; // Magnet Detected
  bool ml = (stat & 0x10) != 0; // Magnet Low
  bool mh = (stat & 0x08) != 0; // Magnet High

  if (!md)
    magStatus = 0;
  else if (ml)
    magStatus = 2; // Débil
  else if (mh)
    magStatus = 3; // Fuerte
  else
    magStatus = 1; // Óptimo (OK)

  // 2. Leer Ángulo Filtrado en Silicio (Registros 0x0E y 0x0F - Slow Filter 16x
  // + Histéresis 3 LSB)
  wirePort.beginTransmission(0x36);
  wirePort.write(0x0E);
  if (wirePort.endTransmission() != 0)
    return 0;

  wirePort.requestFrom((uint8_t)0x36, (uint8_t)2);
  if (wirePort.available() >= 2) {
    uint16_t msb = wirePort.read();
    uint16_t lsb = wirePort.read();
    uint16_t raw = ((msb & 0x0F) << 8) | lsb;
    angleDeg = (raw * 360.0f) / 4096.0f;
    return 1;
  }
  return 0;
}

void updateBaseSensor() {
  float raw = 0.0f;
  uint8_t magnet = 0;
  const bool linkOK = readAS5600(I2C_Base, raw, magnet) != 0;
  if (linkOK) {
    baseMagStatus = magnet;
    if (magnet > 0) {
      baseRawDeg = raw;
    }
  }

  const bool accepted = baseFeedback.sample(raw, linkOK, magnet, millis(),
                                            baseInMotion || !steppersEnabled);
  if (baseFeedback.initialized()) {
    baseFilteredRaw = baseFeedback.angle();
    float angle = baseFilteredRaw - baseZeroOffset;
    if (invertSensorBase)
      angle = -angle;
    // Normalizar a [-180, 180] para base centrada en 0°
    while (angle > 180.0f)
      angle -= 360.0f;
    while (angle < -180.0f)
      angle += 360.0f;
    baseCalibratedDeg = angle;
    if (accepted && baseHomeCalibrated) {
      stepperBase.currentStep = (long)round(baseCalibratedDeg * stepsPerDeg);
    }
  }
}

void updateHombroSensor() {
  float raw = 0.0f;
  uint8_t magnet = 0;
  const bool linkOK = readAS5600(I2C_Hombro, raw, magnet) != 0;
  if (linkOK) {
    hombroMagStatus = magnet;
    if (magnet > 0) {
      hombroRawDeg = raw;
    }
  }

  const bool accepted = hombroFeedback.sample(
      raw, linkOK, magnet, millis(), hombroInMotion || !steppersEnabled);
  if (hombroFeedback.initialized()) {
    hombroFilteredRaw = hombroFeedback.angle();
    float angle = hombroFilteredRaw - hombroZeroOffset;
    if (invertSensorHombro)
      angle = -angle;
    hombroCalibratedDeg = normalizeAngle(angle);
    if (accepted && hombroHomeCalibrated) {
      stepperHombroOpenLoop.currentStep =
          (long)round(hombroCalibratedDeg * stepsPerDeg);
    }
  }
}

void pollEncoders() {
  const unsigned long now = micros();
  if (now - lastSensorReadMicros >=
      10000UL) { // 10 ms (100 Hz) para mayor inmunidad a ruido en el bus I2C
    lastSensorReadMicros = now;
    updateBaseSensor();
    updateHombroSensor();
  }
}

void pollHombroSensor() { pollEncoders(); }

void holdBaseOnFault(shoulder::Fault fault) {
  baseInMotion = false;
  baseNewTargetPending = false;
  baseRunStepCount = 0;
  closedLoopStepsSinceCheckBase = 0;
  lastBaseStopMillis = millis();
  if (fault == shoulder::Fault::Divergence) {
    baseFeedback.trip(fault);
  }
#if ENABLE_UART_BRIDGE
  Serial2.println("AGV:STOP");
#endif
}

void holdHombroOnFault(shoulder::Fault fault) {
  hombroInMotion = false;
  hombroNewTargetPending = false;
  hombroRunStepCount = 0;
  closedLoopStepsSinceCheck = 0;
  lastHombroStopMillis = millis();
  if (fault == shoulder::Fault::Divergence) {
    hombroFeedback.trip(fault);
  }
#if ENABLE_UART_BRIDGE
  Serial2.println("AGV:STOP");
#endif
}

// ==========================================
// CONTROL DE MOTORES PASO A PASO
// ==========================================

void setSteppersEnabled(bool enable) {
  bool wasEnabled = steppersEnabled;
  steppersEnabled = enable;
  digitalWrite(PIN_EN_STEPPERS, enable ? LOW : HIGH);
  if (!enable) {
    hombroInMotion = false;
    hombroNewTargetPending = false;
    hombroRunStepCount = 0;
    baseInMotion = false;
    baseNewTargetPending = false;
    baseRunStepCount = 0;
  } else if (!wasEnabled) {
    targetAngleHombro = hombroCalibratedDeg;
    stepperHombroOpenLoop.currentStep =
        (long)round(hombroCalibratedDeg * stepsPerDeg);
    stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
    targetAngleBase = baseCalibratedDeg;
    stepperBase.currentStep = (long)round(baseCalibratedDeg * stepsPerDeg);
    stepperBase.targetStep = stepperBase.currentStep;
  }
}

inline void stepOneAxis(StepperAxis &st) {
  long diff = st.targetStep - st.currentStep;
  if (diff == 0) {
    st.runStepCount = 0;
    return;
  }

  long absDiff = abs(diff);
  unsigned long currentInterval = CRUISE_INTERVAL_US;
  long rampSteps = max(15L, (long)round(stepsPerDeg * 4.5f));

  if (st.runStepCount < rampSteps) {
    float progress = (float)st.runStepCount / (float)rampSteps;
    currentInterval =
        START_INTERVAL_US -
        (unsigned long)(progress * (START_INTERVAL_US - CRUISE_INTERVAL_US));
  } else if (absDiff < rampSteps) {
    float progress = (float)absDiff / (float)rampSteps;
    currentInterval =
        START_INTERVAL_US -
        (unsigned long)(progress * (START_INTERVAL_US - CRUISE_INTERVAL_US));
  }

  unsigned long now = micros();
  if (now - st.lastStepMicros >= currentInterval) {
    st.lastStepMicros = now;
    int dir = (diff > 0) ? 1 : -1;
    bool dirState = (dir > 0);
    if (st.invert)
      dirState = !dirState;
    digitalWrite(st.dirPin, dirState ? HIGH : LOW);

    digitalWrite(st.stepPin, HIGH);
    delayMicroseconds(5);
    digitalWrite(st.stepPin, LOW);

    st.currentStep += dir;
    st.runStepCount++;
  }
}

// ==========================================
// LAZO CERRADO ESTABLE CON PROTECCIÓN DE SEGURIDAD (HOMBRO)
// ==========================================

void updateClosedLoopHombro() {
  if (!steppersEnabled) {
    hombroInMotion = false;
    hombroRunStepCount = 0;
    return;
  }

  // Respaldo continuo en lazo abierto si falta Home o hay corte prolongado del
  // sensor, evitando bloqueos o desincronización de la cinemática.
  if (!hombroHomeCalibrated || !hombroFeedback.ready(millis())) {
    hombroInMotion = false;
    hombroRunStepCount = 0;
    stepOneAxis(stepperHombroOpenLoop);
    return;
  }

  if (hombroFeedback.fault() != shoulder::Fault::None) {
    hombroInMotion = false;
    hombroRunStepCount = 0;
    return;
  }
  unsigned long now = micros();

  // Cálculo de error angular más corto en círculo (-180° a +180°)
  float error = targetAngleHombro - hombroCalibratedDeg;
  if (error > 180.0f)
    error -= 360.0f;
  if (error < -180.0f)
    error += 360.0f;

  float absError = abs(error);

  // Control de histéresis + espera anti-rebote tras parada para no temblar en
  // el objetivo
  if (!hombroInMotion) {
    bool settleElapsed =
        (uint32_t)(millis() - lastHombroStopMillis) >= SETTLE_COOLDOWN_MS;
    if (absError > DEAD_ZONE_START &&
        (hombroNewTargetPending || settleElapsed)) {
      hombroInMotion = true;
      hombroNewTargetPending = false;
      hombroRunStepCount = 0;
      closedLoopStepsSinceCheck = 0;
      lastCheckError = error;
      lastCheckAngle = hombroCalibratedDeg;
      stallDetectionCount = 0;
    }
  } else {
    // Si ya está en movimiento, frena al alcanzar DEAD_ZONE_STOP
    if (absError <= DEAD_ZONE_STOP) {
      hombroInMotion = false;
      hombroNewTargetPending = false;
      hombroRunStepCount = 0;
      lastHombroStopMillis = millis();
      closedLoopStepsSinceCheck = 0;
      return;
    }
  }

  if (hombroInMotion) {
    // -------------------------------------------------------------
    // PROTECCIÓN DE SEGURIDAD (Cada ~5.5° de mando)
    // -------------------------------------------------------------
    int checkSteps = max(20, (int)round(stepsPerDeg * 5.5f));
    if (closedLoopStepsSinceCheck >= checkSteps) {
      closedLoopStepsSinceCheck = 0;

      float prevAbsError = abs(lastCheckError);
      // 1. Detección de Desbocamiento Anómalo (El error creció en vez de
      // reducirse en > 10°)
      if (absError > prevAbsError + 10.0f) {
        holdHombroOnFault(shoulder::Fault::Divergence);
        return;
      }

      // 2. Detección de atasco mecánico sin bloqueo permanente ante señal débil
      float deltaAngle =
          fabsf(shoulder::delta(hombroCalibratedDeg, lastCheckAngle));
      if (deltaAngle < 0.20f) {
        stallDetectionCount++;
        if (stallDetectionCount >= 4) {
          holdHombroOnFault(shoulder::Fault::Stalled);
          return;
        }
      } else {
        stallDetectionCount = 0;
      }

      lastCheckError = error;
      lastCheckAngle = hombroCalibratedDeg;
    }

    // Rampa de aceleración al arrancar + desaceleración progresiva en 2 etapas
    unsigned long interval = CRUISE_INTERVAL_US;
    if (absError < 3.0f) {
      interval = SLOW_INTERVAL_US; // Aproximación ultra suave final
    } else if (absError < 6.0f) {
      interval = MID_INTERVAL_US; // Desaceleración intermedia
    }

    long rampSteps = max(15L, (long)round(stepsPerDeg * 4.5f));
    if (hombroRunStepCount < rampSteps) {
      float progress = (float)hombroRunStepCount / (float)rampSteps;
      unsigned long rampInterval =
          START_INTERVAL_US -
          (unsigned long)(progress * (START_INTERVAL_US - CRUISE_INTERVAL_US));
      if (rampInterval > interval) {
        interval = rampInterval;
      }
    }

    if (now - lastHombroStepMicros >= interval) {
      lastHombroStepMicros = now;

      // Sentido de giro según signo del error
      int dir = (error > 0) ? 1 : -1;
      bool dirState = (dir > 0);
      if (dirInvertHombro)
        dirState = !dirState;
      digitalWrite(PIN_DIR_HOMBRO, dirState ? HIGH : LOW);

      // Pulso de paso
      digitalWrite(PIN_STEP_HOMBRO, HIGH);
      delayMicroseconds(5);
      digitalWrite(PIN_STEP_HOMBRO, LOW);

      hombroRunStepCount++;
      closedLoopStepsSinceCheck++;
    }
  }
}

// ==========================================
// LAZO CERRADO ESTABLE CON PROTECCIÓN DE SEGURIDAD (BASE)
// ==========================================

void updateClosedLoopBase() {
  if (!steppersEnabled) {
    baseInMotion = false;
    baseRunStepCount = 0;
    return;
  }

  // Respaldo continuo en lazo abierto si falta Home o hay corte prolongado del
  // sensor
  if (!baseHomeCalibrated || !baseFeedback.ready(millis())) {
    baseInMotion = false;
    baseRunStepCount = 0;
    stepOneAxis(stepperBase);
    return;
  }

  if (baseFeedback.fault() != shoulder::Fault::None) {
    baseInMotion = false;
    baseRunStepCount = 0;
    return;
  }
  unsigned long now = micros();

  // Cálculo de error angular más corto en círculo (-180° a +180°)
  float error = targetAngleBase - baseCalibratedDeg;
  if (error > 180.0f)
    error -= 360.0f;
  if (error < -180.0f)
    error += 360.0f;

  float absError = abs(error);

  // Control de histéresis + espera anti-rebote tras parada
  if (!baseInMotion) {
    bool settleElapsed =
        (uint32_t)(millis() - lastBaseStopMillis) >= SETTLE_COOLDOWN_MS;
    if (absError > DEAD_ZONE_START && (baseNewTargetPending || settleElapsed)) {
      baseInMotion = true;
      baseNewTargetPending = false;
      baseRunStepCount = 0;
      closedLoopStepsSinceCheckBase = 0;
      lastCheckErrorBase = error;
      lastCheckAngleBase = baseCalibratedDeg;
      stallDetectionCountBase = 0;
    }
  } else {
    // Si ya está en movimiento, frena al alcanzar DEAD_ZONE_STOP
    if (absError <= DEAD_ZONE_STOP) {
      baseInMotion = false;
      baseNewTargetPending = false;
      baseRunStepCount = 0;
      lastBaseStopMillis = millis();
      closedLoopStepsSinceCheckBase = 0;
      return;
    }
  }

  if (baseInMotion) {
    // Protección de seguridad (cada ~5.5° de mando)
    int checkSteps = max(20, (int)round(stepsPerDeg * 5.5f));
    if (closedLoopStepsSinceCheckBase >= checkSteps) {
      closedLoopStepsSinceCheckBase = 0;

      float prevAbsError = abs(lastCheckErrorBase);
      // 1. Detección de Desbocamiento Anómalo (Error creció > 10°)
      if (absError > prevAbsError + 10.0f) {
        holdBaseOnFault(shoulder::Fault::Divergence);
        return;
      }

      // 2. Detección de atasco mecánico
      float deltaAngle =
          fabsf(shoulder::delta(baseCalibratedDeg, lastCheckAngleBase));
      if (deltaAngle < 0.20f) {
        stallDetectionCountBase++;
        if (stallDetectionCountBase >= 4) {
          holdBaseOnFault(shoulder::Fault::Stalled);
          return;
        }
      } else {
        stallDetectionCountBase = 0;
      }

      lastCheckErrorBase = error;
      lastCheckAngleBase = baseCalibratedDeg;
    }

    // Rampa de aceleración y desaceleración progresiva (1/8 pasos)
    unsigned long interval = CRUISE_INTERVAL_US;
    if (absError < 3.0f) {
      interval = SLOW_INTERVAL_US;
    } else if (absError < 6.0f) {
      interval = MID_INTERVAL_US;
    }

    long rampSteps = max(15L, (long)round(stepsPerDeg * 4.5f));
    if (baseRunStepCount < rampSteps) {
      float progress = (float)baseRunStepCount / (float)rampSteps;
      unsigned long rampInterval =
          START_INTERVAL_US -
          (unsigned long)(progress * (START_INTERVAL_US - CRUISE_INTERVAL_US));
      if (rampInterval > interval) {
        interval = rampInterval;
      }
    }

    if (now - lastBaseStepMicros >= interval) {
      lastBaseStepMicros = now;

      // Sentido de giro según signo del error
      int dir = (error > 0) ? 1 : -1;
      bool dirState = (dir > 0);
      if (dirInvertBase)
        dirState = !dirState;
      digitalWrite(PIN_DIR_BASE, dirState ? HIGH : LOW);

      // Pulso de paso
      digitalWrite(PIN_STEP_BASE, HIGH);
      delayMicroseconds(5);
      digitalWrite(PIN_STEP_BASE, LOW);

      baseRunStepCount++;
      closedLoopStepsSinceCheckBase++;
    }
  }
}

inline void updateSteppers() {
  pollEncoders();
  if (!steppersEnabled)
    return;
  updateClosedLoopBase();
  updateClosedLoopHombro();
}

// ==========================================
// CONTROL DE SERVOMOTORES
// ==========================================

void setServoCodoPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 270);
  targetCodoUs = map(pwmVal, 0, 270, 500, 2500);
}

void setServoPitchPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  targetPitchUs = map(pwmVal, 0, 180, 500, 2500);
}

void setServoRollPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  targetRollUs = map(pwmVal, 0, 180, 500, 2500);
}

void setServoGripperPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  targetGripperUs = map(pwmVal, 0, 180, 500, 2500);
}

void updateServoSlew() {
  unsigned long now = micros();
  if (lastServoSlewMicros == 0) {
    lastServoSlewMicros = now;
    return;
  }
  unsigned long dtUs = now - lastServoSlewMicros;
  if (dtUs < 15000UL)
    return; // Refresco a ~66 Hz (15 ms)
  lastServoSlewMicros = now;
  float dtSec = (float)dtUs / 1000000.0f;
  if (dtSec > 0.1f)
    dtSec = 0.1f;

  if (servoSpeedDegPerSec <= 0.0f) {
    // Modo directo sin rampa
    if ((int)currentCodoUs != targetCodoUs) {
      currentCodoUs = targetCodoUs;
      servoCodo.writeMicroseconds(targetCodoUs);
    }
    if ((int)currentPitchUs != targetPitchUs) {
      currentPitchUs = targetPitchUs;
      servoPitch.writeMicroseconds(targetPitchUs);
    }
    if ((int)currentRollUs != targetRollUs) {
      currentRollUs = targetRollUs;
      servoRoll.writeMicroseconds(targetRollUs);
    }
    if ((int)currentGripperUs != targetGripperUs) {
      currentGripperUs = targetGripperUs;
      servoGripper.writeMicroseconds(targetGripperUs);
    }
    return;
  }

  // 1. Codo (270° en 2000us -> 7.407 us/deg)
  float maxStepCodo = (servoSpeedDegPerSec * (2000.0f / 270.0f)) * dtSec;
  if (currentCodoUs < targetCodoUs) {
    currentCodoUs = min((float)targetCodoUs, currentCodoUs + maxStepCodo);
    servoCodo.writeMicroseconds((int)round(currentCodoUs));
  } else if (currentCodoUs > targetCodoUs) {
    currentCodoUs = max((float)targetCodoUs, currentCodoUs - maxStepCodo);
    servoCodo.writeMicroseconds((int)round(currentCodoUs));
  }

  // 2. Pitch (180° en 2000us -> 11.111 us/deg)
  float maxStepPitch = (servoSpeedDegPerSec * (2000.0f / 180.0f)) * dtSec;
  if (currentPitchUs < targetPitchUs) {
    currentPitchUs = min((float)targetPitchUs, currentPitchUs + maxStepPitch);
    servoPitch.writeMicroseconds((int)round(currentPitchUs));
  } else if (currentPitchUs > targetPitchUs) {
    currentPitchUs = max((float)targetPitchUs, currentPitchUs - maxStepPitch);
    servoPitch.writeMicroseconds((int)round(currentPitchUs));
  }

  // 3. Roll (180° en 2000us -> 11.111 us/deg)
  float maxStepRoll = (servoSpeedDegPerSec * (2000.0f / 180.0f)) * dtSec;
  if (currentRollUs < targetRollUs) {
    currentRollUs = min((float)targetRollUs, currentRollUs + maxStepRoll);
    servoRoll.writeMicroseconds((int)round(currentRollUs));
  } else if (currentRollUs > targetRollUs) {
    currentRollUs = max((float)targetRollUs, currentRollUs - maxStepRoll);
    servoRoll.writeMicroseconds((int)round(currentRollUs));
  }

  // 4. Gripper (180° en 2000us -> 11.111 us/deg, x1.5 para agilidad)
  float maxStepGripper =
      (servoSpeedDegPerSec * 1.5f * (2000.0f / 180.0f)) * dtSec;
  if (currentGripperUs < targetGripperUs) {
    currentGripperUs =
        min((float)targetGripperUs, currentGripperUs + maxStepGripper);
    servoGripper.writeMicroseconds((int)round(currentGripperUs));
  } else if (currentGripperUs > targetGripperUs) {
    currentGripperUs =
        max((float)targetGripperUs, currentGripperUs - maxStepGripper);
    servoGripper.writeMicroseconds((int)round(currentGripperUs));
  }
}

// ==========================================
// TRANSPORTE ESP-NOW / UART / SERIAL
// ==========================================
const uint8_t kBroadcastMac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
// Opcional si activas USE_UNICAST_MAC = 1: coloca aquí la MAC real impresa por
// Maestro_ESPNow
const uint8_t kMasterMac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
const uint8_t *kEspNowPeerMac = (USE_UNICAST_MAC ? kMasterMac : kBroadcastMac);

espnow_proto::RxQueue<24> armEspNowRxQueue;
uint16_t armEspNowTxSeq = 0;
bool hasLastEspNowRx = false;
uint8_t lastEspNowSrc = 0;
uint16_t lastEspNowSeq = 0;
unsigned long lastEspNowRxMs = 0;
#if ENABLE_UART_BRIDGE
String uartBridgeBuffer = "";
#endif

#if ENABLE_DIRECT_ESPNOW
#if defined(ESP_ARDUINO_VERSION) &&                                            \
    ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
void onArmEspNowRecv(const esp_now_recv_info_t *info,
                     const uint8_t *incomingData, int len) {
  (void)info;
#else
void onArmEspNowRecv(const uint8_t *mac, const uint8_t *incomingData, int len) {
  (void)mac;
#endif
  espnow_proto::Packet pkt;
  if (!espnow_proto::isValidPacket(incomingData, len, pkt)) {
    return;
  }
  if (pkt.src_id == espnow_proto::kNodeArm) {
    return;
  }
  if (pkt.dst_id != espnow_proto::kNodeArm &&
      pkt.dst_id != espnow_proto::kNodeBroadcast) {
    return;
  }
  armEspNowRxQueue.push(pkt);
}

bool isDuplicateEspNowPacket(const espnow_proto::Packet &pkt,
                             unsigned long nowMs) {
  if (hasLastEspNowRx && pkt.src_id == lastEspNowSrc &&
      pkt.seq == lastEspNowSeq && (uint32_t)(nowMs - lastEspNowRxMs) < 500UL) {
    return true;
  }
  hasLastEspNowRx = true;
  lastEspNowSrc = pkt.src_id;
  lastEspNowSeq = pkt.seq;
  lastEspNowRxMs = nowMs;
  return false;
}
#endif

void emitLine(const String &line,
              uint8_t msgType = espnow_proto::kMsgRespLine) {
  Serial.println(line);
#if ENABLE_UART_BRIDGE
  Serial2.println(line);
#endif
#if ENABLE_DIRECT_ESPNOW
  espnow_proto::Packet pkt =
      espnow_proto::makePacket(espnow_proto::kNodeArm,
                               USE_UNICAST_MAC ? espnow_proto::kNodeMaster
                                               : espnow_proto::kNodeBroadcast,
                               msgType, ++armEspNowTxSeq, line.c_str());
  esp_now_send(kEspNowPeerMac, reinterpret_cast<const uint8_t *>(&pkt),
               sizeof(pkt));
#else
  (void)msgType;
#endif
}

// ==========================================
// PARSER DE COMANDOS SERIALES
// ==========================================

void processCommand(String &cmd) {
  cmd.trim();
  if (cmd.length() == 0)
    return;

  // 0a. Respuestas recibidas desde ESP32_A (AGV) a través de UART2
  if (cmd.startsWith("OK:AGV:") || cmd.startsWith("TEL:AGV:") ||
      cmd.startsWith("ERR:AGV:")) {
    agvConnected = true;
    lastAgvHeardMs = millis();
    if (cmd.indexOf("STOPPED=1") >= 0 || cmd == "OK:AGV:STOP" ||
        cmd == "OK:AGV:STOPPED") {
      agvIsStopped = true;
    } else if (cmd.indexOf("STOPPED=0") >= 0) {
      agvIsStopped = false;
    }
    Serial.println(String("[UART2 AGV] ") + cmd);
    return;
  }

  // 0b. Comandos o consultas dirigidos al AGV (reenviar a ESP32_A por UART2)
  if (cmd.startsWith("AGV:") || cmd.startsWith("ASK:AGV:") ||
      cmd == "PING:AGV") {
    tellAgv(cmd);
    return;
  }

  // 1. Diagnóstico PING
  if (cmd == "PING") {
    emitLine("PONG");
    return;
  }

  // 2. Diagnóstico del Sensor AS5600 (Hombro y Base)
  if (cmd == "ENC" || cmd == "STATUS") {
    updateBaseSensor();
    updateHombroSensor();
    const char *magLabelH = "SIN IMAN";
    if (hombroMagStatus == 1)
      magLabelH = "OK";
    else if (hombroMagStatus == 2)
      magLabelH = "DEBIL";
    else if (hombroMagStatus == 3)
      magLabelH = "FUERTE";

    const char *magLabelB = "SIN IMAN";
    if (baseMagStatus == 1)
      magLabelB = "OK";
    else if (baseMagStatus == 2)
      magLabelB = "DEBIL";
    else if (baseMagStatus == 3)
      magLabelB = "FUERTE";

    String line = "ENC:H:RAW:" + String(hombroRawDeg, 2) +
                  ":CALIB:" + String(hombroCalibratedDeg, 2) +
                  ":TARGET:" + String(targetAngleHombro, 2) +
                  ":MAG:" + magLabelH + ":B:RAW:" + String(baseRawDeg, 2) +
                  ":CALIB:" + String(baseCalibratedDeg, 2) +
                  ":TARGET:" + String(targetAngleBase, 2) + ":MAG:" + magLabelB;
    emitLine(line);
    return;
  }

  // 3. Fijar Posición Actual como Home y Guardar en Flash (NVS)
  // 3a. Home sólo Base (0.0°)
  if (cmd == "SET_HOME:B" || cmd == "SET_HOME_BASE") {
    for (int i = 0; i < 20; i++) {
      updateBaseSensor();
      delay(5);
    }
    if (!baseFeedback.initialized()) {
      emitLine("ERR:HOME:BASE_SENSOR_NOT_READY");
      return;
    }
    const float bOffset = baseFilteredRaw;
    saveBaseHomeOffsetToNVS(bOffset);
    targetAngleBase = baseCalibratedDeg = 0.0f;
    stepperBase.currentStep = 0;
    stepperBase.targetStep = 0;
    baseInMotion = false;
    baseNewTargetPending = false;
    baseRunStepCount = 0;
    lastBaseStopMillis = millis();
    closedLoopStepsSinceCheckBase = stallDetectionCountBase = 0;
    baseFeedback.rearm(millis());
    emitLine(String("OK:HOME_BASE_SAVED_NVS:0.0:OFFSET=") + String(bOffset, 2));
    return;
  }

  // 3b. Home sólo Hombro (90.0°)
  if (cmd == "SET_HOME:H" || cmd == "SET_HOME_HOMBRO") {
    for (int i = 0; i < 20; i++) {
      updateHombroSensor();
      delay(5);
    }
    if (!hombroFeedback.initialized()) {
      emitLine("ERR:HOME:HOMBRO_SENSOR_NOT_READY");
      return;
    }
    const float hOffset = invertSensorHombro
                              ? normalizeAngle(hombroFilteredRaw + 90.0f)
                              : normalizeAngle(hombroFilteredRaw - 90.0f);
    saveHombroHomeOffsetToNVS(hOffset);
    targetAngleHombro = hombroCalibratedDeg = 90.0f;
    stepperHombroOpenLoop.currentStep = (long)round(90.0f * stepsPerDeg);
    stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
    hombroInMotion = false;
    hombroNewTargetPending = false;
    hombroRunStepCount = 0;
    lastHombroStopMillis = millis();
    closedLoopStepsSinceCheck = stallDetectionCount = 0;
    hombroFeedback.rearm(millis());
    emitLine(String("OK:HOME_HOMBRO_SAVED_NVS:90.0:OFFSET=") +
             String(hOffset, 2));
    return;
  }

  // 3c. Home Conjunto (Hombro 90.0° y Base 0.0°)
  if (cmd == "HOME" || cmd == "SET_HOME" || cmd == "SET_HOME:ALL" ||
      cmd == "SET_ZERO:1" || cmd == "CALIB_HOME") {
    for (int i = 0; i < 20; i++) {
      updateBaseSensor();
      updateHombroSensor();
      delay(5);
    }
    if (!hombroFeedback.initialized() || !baseFeedback.initialized()) {
      emitLine("ERR:HOME:SENSORS_NOT_READY");
      return;
    }
    const float hOffset = invertSensorHombro
                              ? normalizeAngle(hombroFilteredRaw + 90.0f)
                              : normalizeAngle(hombroFilteredRaw - 90.0f);
    saveHombroHomeOffsetToNVS(hOffset);
    targetAngleHombro = hombroCalibratedDeg = 90.0f;
    stepperHombroOpenLoop.currentStep = (long)round(90.0f * stepsPerDeg);
    stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
    hombroInMotion = false;
    hombroNewTargetPending = false;
    hombroRunStepCount = 0;
    lastHombroStopMillis = millis();
    closedLoopStepsSinceCheck = stallDetectionCount = 0;
    hombroFeedback.rearm(millis());

    const float bOffset = baseFilteredRaw;
    saveBaseHomeOffsetToNVS(bOffset);
    targetAngleBase = baseCalibratedDeg = 0.0f;
    stepperBase.currentStep = 0;
    stepperBase.targetStep = 0;
    baseInMotion = false;
    baseNewTargetPending = false;
    baseRunStepCount = 0;
    lastBaseStopMillis = millis();
    closedLoopStepsSinceCheckBase = stallDetectionCountBase = 0;
    baseFeedback.rearm(millis());

    emitLine(String("OK:HOME_SAVED_NVS:H=90.0:B=0.0:H_OFF=") +
             String(hOffset, 2) + ":B_OFF=" + String(bOffset, 2));
    return;
  }

  if (cmd == "REARM_B") {
    baseFeedback.rearm(millis());
    baseInMotion = false;
    baseRunStepCount = 0;
    closedLoopStepsSinceCheckBase = stallDetectionCountBase = 0;
    stepperBase.targetStep = (long)round(targetAngleBase * stepsPerDeg);
    emitLine("OK:REARM_B");
    return;
  }

  if (cmd == "REARM_H") {
    hombroFeedback.rearm(millis());
    hombroInMotion = false;
    hombroRunStepCount = 0;
    closedLoopStepsSinceCheck = stallDetectionCount = 0;
    stepperHombroOpenLoop.targetStep =
        (long)round(targetAngleHombro * stepsPerDeg);
    emitLine("OK:REARM_H");
    return;
  }

  // 4. Inversión de Sentido en Tándem (Mantiene siempre lazo cerrado estable)
  if (cmd == "INV_DIR:1" || cmd == "INV_DIR") {
    if (steppersEnabled || !hombroFeedback.initialized()) {
      emitLine("ERR:INV_DIR:DISABLE_STEPPERS_AND_CHECK_SENSOR");
      return;
    }
    dirInvertHombro = !dirInvertHombro;
    invertSensorHombro = dirInvertHombro;
    stepperHombroOpenLoop.invert = dirInvertHombro;
    prefs.begin("robot_arm", false);
    prefs.putBool("h_inv", dirInvertHombro);
    prefs.end();
    // Recalcular offset para que la postura física actual mantenga el ángulo
    // actual sin saltos
    if (invertSensorHombro) {
      hombroZeroOffset =
          normalizeAngle(hombroFilteredRaw + hombroCalibratedDeg);
    } else {
      hombroZeroOffset =
          normalizeAngle(hombroFilteredRaw - hombroCalibratedDeg);
    }
    saveHomeOffsetToNVS(hombroZeroOffset);
    targetAngleHombro = hombroCalibratedDeg;
    stepperHombroOpenLoop.currentStep =
        (long)round(hombroCalibratedDeg * stepsPerDeg);
    stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
    emitLine(String("OK:INVERT_DIR=") +
             (dirInvertHombro ? "INVERTIDO" : "NORMAL"));
    return;
  }

  // 5. Paro de Emergencia
  if (cmd == "STOP") {
    stepperBase.targetStep = stepperBase.currentStep;
    targetAngleBase = baseCalibratedDeg;
    baseInMotion = false;
    baseRunStepCount = 0;

    stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
    targetAngleHombro = hombroCalibratedDeg;
    hombroInMotion = false;
    hombroRunStepCount = 0;

    setSteppersEnabled(false);
    tellAgv("AGV:STOP");
    emitLine("OK:STOP");
    return;
  }

  // 6. Habilitar / Desenergizar Steppers
  if (cmd.startsWith("STEP_EN:")) {
    int val = cmd.substring(8).toInt();
    setSteppersEnabled(val == 1);
    if (val == 0) {
      hombroInMotion = false;
      hombroRunStepCount = 0;
      baseInMotion = false;
      baseRunStepCount = 0;
    }
    emitLine(String("OK:STEP_EN:") + val);
    return;
  }

  // 7. Ajuste Fino en Grados: JOG_DEG:H:<delta> y JOG_DEG:B:<delta>
  if (cmd.startsWith("JOG_DEG:H:")) {
    hombroFeedback.clearMotionFault();
    float delta = cmd.substring(10).toFloat();
    if (!isfinite(delta))
      return;
    targetAngleHombro = constrain(targetAngleHombro + delta, 0.0f, 180.0f);
    stepperHombroOpenLoop.targetStep =
        (long)round(targetAngleHombro * stepsPerDeg);
    hombroNewTargetPending = true;
    emitLine(String("OK:JOG_DEG:H:TARGET=") + String(targetAngleHombro, 2));
    return;
  }

  if (cmd.startsWith("JOG_DEG:B:")) {
    baseFeedback.clearMotionFault();
    float delta = cmd.substring(10).toFloat();
    if (!isfinite(delta))
      return;
    targetAngleBase = constrain(targetAngleBase + delta, -180.0f, 180.0f);
    stepperBase.targetStep = (long)round(targetAngleBase * stepsPerDeg);
    baseNewTargetPending = true;
    emitLine(String("OK:JOG_DEG:B:TARGET=") + String(targetAngleBase, 2));
    return;
  }

  // 8. Modos de pasos
  if (cmd == "STEP_MODE:1X") {
    stepsPerDeg = 1.6667f;
    emitLine("OK:STEP_MODE:1X");
    return;
  }
  if (cmd == "STEP_MODE:8X") {
    stepsPerDeg = 13.3333f;
    emitLine("OK:STEP_MODE:8X");
    return;
  }
  if (cmd == "STEP_MODE:16X") {
    stepsPerDeg = 26.6667f;
    emitLine("OK:STEP_MODE:16X");
    return;
  }

  // 8b. Configuración de rampa de velocidad en servos: SERVO_SPEED:<deg_s>
  if (cmd.startsWith("SERVO_SPEED:")) {
    float spd = cmd.substring(12).toFloat();
    if (isfinite(spd) && spd >= 0.0f) {
      servoSpeedDegPerSec = spd;
      emitLine(String("OK:SERVO_SPEED:") + String(servoSpeedDegPerSec, 1));
    } else {
      emitLine("ERR:SERVO_SPEED:INVALID");
    }
    return;
  }

  // 9. Control Directo de Ejes ('M:<valor>')
  if (cmd.length() >= 3 && cmd.charAt(1) == ':') {
    char motor = cmd.charAt(0);
    float val = cmd.substring(2).toFloat();

    switch (motor) {
    case 'B': // Base NEMA 17 (Lazo Cerrado con respaldo en Lazo Abierto)
      baseFeedback.clearMotionFault();
      if (!isfinite(val) || val < -180.0f || val > 180.0f)
        break;
      targetAngleBase = val;
      stepperBase.targetStep = (long)round(val * stepsPerDeg);
      baseNewTargetPending = true;
      break;

    case 'H': // Hombro NEMA 17 (Lazo Cerrado con respaldo en Lazo Abierto)
      hombroFeedback.clearMotionFault();
      if (!isfinite(val) || val < 0 || val > 180)
        break;
      targetAngleHombro = val;
      stepperHombroOpenLoop.targetStep = (long)round(val * stepsPerDeg);
      hombroNewTargetPending = true;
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
  armBootId = esp_random();
  armResetReason = (uint8_t)esp_reset_reason();

  // 1. Configuración de pines de Steppers
  pinMode(PIN_STEP_BASE, OUTPUT);
  pinMode(PIN_DIR_BASE, OUTPUT);
  pinMode(PIN_STEP_HOMBRO, OUTPUT);
  pinMode(PIN_DIR_HOMBRO, OUTPUT);
  pinMode(PIN_EN_STEPPERS, OUTPUT);

  // ARRANQUE SEGURO: Los steppers comienzan DESENERGIZADOS durante la
  // inicialización
  digitalWrite(PIN_STEP_BASE, LOW);
  digitalWrite(PIN_STEP_HOMBRO, LOW);
  setSteppersEnabled(false);

  // 2. Inicializar buses I2C duales a 100 kHz (Modo Estándar) para máxima
  // inmunidad al ruido eléctrico Bus I2C 0 (Wire): Base (GPIO 21 SDA, GPIO 22
  // SCL)
  I2C_Base.begin(PIN_SDA_ENC_BASE, PIN_SCL_ENC_BASE, 100000);
  delay(50);
  configureAS5600SiliconFilter(I2C_Base);

  // Bus I2C 1 (Wire1): Hombro (GPIO 25 SDA, GPIO 26 SCL)
  I2C_Hombro.begin(PIN_SDA_ENC_HOMBRO, PIN_SCL_ENC_HOMBRO, 100000);
  delay(50);
  configureAS5600SiliconFilter(I2C_Hombro);

  // 4. Cargar calibración persistente de Home y sentido de giro desde memoria
  // Flash (NVS)
  loadHomeOffsetFromNVS();
  stepperHombroOpenLoop.invert = dirInvertHombro;
  stepperBase.invert = dirInvertBase;

  // 5. Precalentamiento y cebado de filtros con 25 lecturas consecutivas (250
  // ms) Garantiza que los ángulos medidos estén completamente asentados antes
  // de retener
  for (int i = 0; i < 25; i++) {
    updateBaseSensor();
    updateHombroSensor();
    delay(10);
  }

  // Retener la postura medida, sin buscar automáticamente Home al arrancar.
  if (!baseFeedback.initialized()) {
    baseCalibratedDeg = 0.0f;
  }
  targetAngleBase = baseCalibratedDeg;
  stepperBase.currentStep = (long)round(baseCalibratedDeg * stepsPerDeg);
  stepperBase.targetStep = stepperBase.currentStep;
  baseInMotion = false;
  closedLoopStepsSinceCheckBase = 0;

  if (!hombroFeedback.initialized()) {
    hombroCalibratedDeg = 90.0f;
  }
  targetAngleHombro = hombroCalibratedDeg;
  stepperHombroOpenLoop.currentStep =
      (long)round(hombroCalibratedDeg * stepsPerDeg);
  stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
  hombroInMotion = false;
  closedLoopStepsSinceCheck = 0;

  if (hombroFeedback.ready(millis()) && hombroHomeCalibrated) {
    Serial.println("[ARRANQUE] Sensor Hombro estable; reteniendo postura.");
  } else {
    Serial.println("[ARRANQUE] Hombro en respaldo por lazo abierto.");
  }
  if (baseFeedback.ready(millis()) && baseHomeCalibrated) {
    Serial.println("[ARRANQUE] Sensor Base estable; reteniendo postura.");
  } else {
    Serial.println("[ARRANQUE] Base en respaldo por lazo abierto.");
  }

  // 7. Configuración de Servomotores (ESP32PWM)
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  ESP32PWM::allocateTimer(2);
  ESP32PWM::allocateTimer(3);

  servoCodo.setPeriodHertz(50);
  servoPitch.setPeriodHertz(50);
  servoRoll.setPeriodHertz(50);
  servoGripper.setPeriodHertz(50);

  servoCodo.attach(PIN_SERVO_ELBOW, 500, 2500);
  servoPitch.attach(PIN_SERVO_PITCH, 500, 2500);
  servoRoll.attach(PIN_SERVO_ROLL, 500, 2500);
  servoGripper.attach(PIN_SERVO_GRIPPER, 500, 2500);

  // Postura inicial Home de los servos (Calibración: Codo 0°, Pitch 90°, Roll
  // 90°, Gripper 160° Cerrado)
  setServoCodoPwm(0);
  setServoPitchPwm(90);
  setServoRollPwm(90);
  setServoGripperPwm(160);
  currentCodoUs = targetCodoUs;
  currentPitchUs = targetPitchUs;
  currentRollUs = targetRollUs;
  currentGripperUs = targetGripperUs;
  servoCodo.writeMicroseconds(targetCodoUs);
  servoPitch.writeMicroseconds(targetPitchUs);
  servoRoll.writeMicroseconds(targetRollUs);
  servoGripper.writeMicroseconds(targetGripperUs);

  // 8. Habilitar Steppers únicamente al completar toda la inicialización
  setSteppersEnabled(true);

#if ENABLE_UART_BRIDGE
  uartBridgeBuffer.reserve(espnow_proto::kMaxPayload + 16);
  Serial2.begin(UART_BRIDGE_BAUD, SERIAL_8N1, PIN_UART_RX2, PIN_UART_TX2);
  Serial.println("[UART2] Puente bidireccional RX16/TX17 con ESP32_A (AGV) "
                 "listo a 115200 baud.");
  delay(30);
  tellAgv("AGV:PING");
#endif

#if ENABLE_DIRECT_ESPNOW
  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  espnow_proto::lockChannel(espnow_proto::kChannel);
  if (esp_now_init() == ESP_OK) {
    esp_now_register_recv_cb(onArmEspNowRecv);
    if (espnow_proto::ensurePeer(kEspNowPeerMac, espnow_proto::kChannel)) {
      Serial.print("[ESPNOW] Brazo listo | MAC=");
      Serial.print(WiFi.macAddress());
      Serial.print(" | Canal=");
      Serial.println(espnow_proto::kChannel);
    } else {
      Serial.println("[ESPNOW WARN] No se pudo registrar peer Maestro.");
    }
  } else {
    Serial.println("[ESPNOW WARN] Falló esp_now_init(); operando por Serial.");
  }
#endif

  serialBuffer.reserve(espnow_proto::kMaxPayload + 16);
  Serial.println("ESP32: Pruebas_Brazo Listo con Lazo Cerrado Estable y "
                 "Proteccion Antidesbocamiento.");
}

void drainStreamLines(Stream &port, String &buffer) {
  while (port.available() > 0) {
    char c = static_cast<char>(port.read());
    if (c == '\n' || c == '\r') {
      if (buffer.length() > 0) {
        processCommand(buffer);
        buffer = "";
      }
    } else if (buffer.length() < espnow_proto::kMaxPayload - 1) {
      buffer += c;
    }
  }
}

void loop() {
  // 1. Control de motores (Lazo cerrado con histéresis y respaldo en lazo
  // abierto)
  updateSteppers();

  // 1b. Interpolador suave de servomotores (Slew Rate anti-picos de corriente)
  updateServoSlew();

  // 2. Comandos por USB Serial y UART interno (no bloqueante)
  drainStreamLines(Serial, serialBuffer);
#if ENABLE_UART_BRIDGE
  drainStreamLines(Serial2, uartBridgeBuffer);
#endif

  // 3. Comandos recibidos por ESP-NOW (desencolados en Core 1)
#if ENABLE_DIRECT_ESPNOW
  espnow_proto::Packet pkt;
  int drained = 0;
  while (drained < 4 && armEspNowRxQueue.pop(pkt)) {
    drained++;
    if (pkt.msg_type == espnow_proto::kMsgCmdLine &&
        !isDuplicateEspNowPacket(pkt, millis())) {
      String cmd(pkt.payload);
      processCommand(cmd);
    }
    updateSteppers();
    updateServoSlew();
  }
#endif

  // 4. Telemetría periódica hacia la PC cada 100 ms (10 Hz)
  unsigned long nowMs = millis();
  if (nowMs - lastTelemetryMillis >= 100) {
    lastTelemetryMillis = nowMs;
    // 1. Formato TEL:H estándar (compatibilidad)
    String tel = "TEL:H:";
    tel += String(hombroCalibratedDeg, 2);
    tel += ":T:";
    tel += String(targetAngleHombro, 2);
    tel += ":M:";
    tel += String(hombroMagStatus);
    tel += ":VALID:";
    tel += (hombroFeedback.ready(nowMs) ? "1" : "0");
    tel += ":FAULT:";
    tel += shoulder::faultName(hombroFeedback.fault());
    tel += ":CALIB:";
    tel += (hombroHomeCalibrated ? "1" : "0");
    tel += ":B:";
    tel += String(baseCalibratedDeg, 2);
    tel += ":TB:";
    tel += String(targetAngleBase, 2);
    tel += ":MB:";
    tel += String(baseMagStatus);
    tel += ":VALIDB:";
    tel += (baseFeedback.ready(nowMs) ? "1" : "0");
    tel += ":FAULTB:";
    tel += shoulder::faultName(baseFeedback.fault());
    tel += ":CALIBB:";
    tel += (baseHomeCalibrated ? "1" : "0");
    emitLine(tel, espnow_proto::kMsgTelLine);

    // 2. Formato enriquecido TEL:ARM para diagnóstico de hombro, sensor AS5600
    // y servos
    String telArm = "TEL:ARM:BOOT:";
    telArm += String(armBootId, HEX);
    telArm += ":RST:";
    telArm += String(armResetReason);
    telArm += ":H:";
    telArm += String(hombroCalibratedDeg, 2);
    telArm += ":T:";
    telArm += String(targetAngleHombro, 2);
    telArm += ":RAW:";
    telArm += String(hombroRawDeg, 2);
    telArm += ":M:";
    telArm += String(hombroMagStatus);
    telArm += ":FAULT:";
    telArm += shoulder::faultName(hombroFeedback.fault());
    telArm += ":STP:";
    telArm += String(stepperHombroOpenLoop.currentStep);
    telArm += ":EN:";
    telArm += (steppersEnabled ? "1" : "0");
    telArm += ":C:";
    telArm += String((int)round(currentCodoUs));
    telArm += ":P:";
    telArm += String((int)round(currentPitchUs));
    telArm += ":Y:";
    telArm += String((int)round(currentRollUs));
    telArm += ":G:";
    telArm += String((int)round(currentGripperUs));
    emitLine(telArm, espnow_proto::kMsgTelLine);
  }
}
