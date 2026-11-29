/*
 * Brazo de 5 GDL + gripper, ESP32 + AS5600 en hombro NEMA17.
 * Filtro circular mediana(5) + EMA adaptativa, lectura continua independiente
 * de STEP_EN y recuperación I2C. Una señal perdida bloquea el hombro; cuando
 * vuelve una lectura estable, REARM_H permite continuar sin reiniciar.
 * DIR y polaridad AS5600 existentes se conservan. La inversión del montaje
 * de H y del servo Pitch se realiza en la calibración del PC.
 */

#include <Wire.h>
#include <ESP32Servo.h>
#include <Preferences.h>
#include "shoulder_feedback.h"
#include "espnow_protocol.h"

// ==========================================
// TRANSPORTE INALÁMBRICO Y PUENTE UART PCB
// ==========================================
#define ENABLE_DIRECT_ESPNOW 1   // 1 = Enlace directo Maestro <-> Brazo por ESP-NOW (mientras no montan el AGV)
#define ENABLE_UART_BRIDGE   0   // 1 = Habilitar UART2 (RX2/TX2) cuando confirmen pines del segundo ESP32 AGV
#define USE_UNICAST_MAC      0   // 0 = Broadcast FF:FF:FF:FF:FF:FF (sin MACs), 1 = MAC fija del Maestro
#define PIN_UART_RX2        16
#define PIN_UART_TX2        17
#define UART_BRIDGE_BAUD 115200

// ==========================================
// ASIGNACIÓN DE PINES (ESP32)
// ==========================================

// --- SENSOR MAGNÉTICO AS5600 (HOMBRO) ---
#define PIN_SDA_HOMBRO    25
#define PIN_SCL_HOMBRO    26

// --- NEMA 17: BASE ---
#define PIN_STEP_BASE     19
#define PIN_DIR_BASE      21

// --- NEMA 17: HOMBRO ---
#define PIN_STEP_HOMBRO   32
#define PIN_DIR_HOMBRO    33

// --- HABILITADOR DE STEPPERS (LOW = Activo/Torque, HIGH = Libre) ---
#define PIN_EN_STEPPERS   23

// --- SENTIDO DE GIRO ---
#define DIR_INVERT_BASE    false
// Con DIR del AS5600 conectado a GND, dirInvertHombro en false asegura lazo cerrado con retroalimentacion negativa estable
bool dirInvertHombro          = false;  
bool invertSensorHombro       = false; 

// --- SERVOMOTORES ---
#define PIN_SERVO_CODO    13  // Servo 35 kg (270°)
#define PIN_SERVO_PITCH    5  // Servo muñeca pitch (180°)
#define PIN_SERVO_ROLL     4  // Servo muñeca roll (180°)
#define PIN_SERVO_GRIPPER 18  // Servo pinza (180°)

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

float targetAngleHombro   = 90.0f; // Objetivo hombro (90° = Home horizontal)
float targetAngleBase     = 0.0f;  // Objetivo base

// Filtro digital reforzado y banda muerta con histéresis (evita oscilación/temblor)
const float DEAD_ZONE_START            = 2.5f;   // Error mínimo para iniciar movimiento
const float DEAD_ZONE_STOP             = 1.0f;   // Error para parada completa y retención
const unsigned long SETTLE_COOLDOWN_MS = 350;    // Espera anti-rebote tras detenerse para que asiente el filtro
bool hombroInMotion                    = false;  // Bandera de movimiento activo
bool hombroNewTargetPending            = false;  // Permite respuesta inmediata ante nuevo comando manual
long hombroRunStepCount                = 0;      // Contador para rampa suave de aceleración en hombro
unsigned long lastHombroStopMillis     = 0;
unsigned long lastMotionFaultMillis    = 0;

// Variables de diagnóstico y seguridad
int closedLoopStepsSinceCheck = 0;
float lastCheckError          = 0.0f;
float lastCheckAngle          = 0.0f;
int stallDetectionCount       = 0;

// ==========================================
// CONFIGURACIÓN DE PASOS Y VELOCIDADES
// ==========================================
float stepsPerDeg = 13.3333f; // 1/8 micropasos por defecto (M2 desconectado / GND)

const unsigned long CRUISE_INTERVAL_US = 1600; // Velocidad de crucero suave en 1/8 paso
const unsigned long MID_INTERVAL_US    = 2700; // Desaceleración intermedia (< 6°)
const unsigned long SLOW_INTERVAL_US   = 4400; // Aproximación fina sin sobreimpulso (< 3°)
const unsigned long START_INTERVAL_US  = 4400; // Intervalo de arranque suave (alto torque)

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
StepperAxis stepperHombroOpenLoop = {PIN_STEP_HOMBRO, PIN_DIR_HOMBRO, false, 1200, 1200, 0, 0};

unsigned long lastHombroStepMicros = 0;
unsigned long lastSensorReadMicros = 0;
unsigned long lastTelemetryMillis  = 0;
shoulder::Feedback hombroFeedback;


// Servos
Servo servoCodo;
Servo servoPitch;
Servo servoRoll;
Servo servoGripper;

bool steppersEnabled = false;
String serialBuffer = "";

// ==========================================
// GESTIÓN DE MEMORIA PERMANENTE (NVS)
// ==========================================

void loadHomeOffsetFromNVS() {
  prefs.begin("robot_arm", true);
  hombroZeroOffset = prefs.getFloat("h_offset", 0.0f);
  hombroHomeCalibrated = prefs.getBool("h_calib", false);
  bool savedInv = prefs.getBool("h_inv", false); // Por defecto false (retroalimentacion negativa estable)
  dirInvertHombro = savedInv;
  invertSensorHombro = savedInv;
  prefs.end();

  if (hombroHomeCalibrated) {
    Serial.print("[NVS] Home cargado de Flash: Offset=");
    Serial.print(hombroZeroOffset, 2);
    Serial.print(" | Sentido Invertido=");
    Serial.println(dirInvertHombro ? "SI" : "NO");
  } else {
    Serial.println("[NVS] Sin calibracion previa. Usa 'SET_HOME' desde la UI.");
  }
}

void saveHomeOffsetToNVS(float offset) {
  prefs.begin("robot_arm", false);
  prefs.putFloat("h_offset", offset);
  prefs.putBool("h_calib", true);
  prefs.putBool("h_inv", dirInvertHombro);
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

void configureAS5600SiliconFilter(TwoWire &wirePort) {
  // Configuración de filtro interno en el silicio del AS5600:
  // Slow Filter 16x (SF=00) + Histéresis 3 LSBs (HYST=11) + Power Mode Normal (PM=00) -> 0x0C en registro 0x08
  wirePort.beginTransmission(0x36);
  wirePort.write(0x07); // Registro CONF MSB
  wirePort.write(0x00); // MSB
  wirePort.write(0x0C); // LSB
  wirePort.endTransmission();
}

uint8_t readAS5600(TwoWire &wirePort, float &angleDeg, uint8_t &magStatus) {
  magStatus = 0;
  // 1. Leer estado del imán (Registro 0x0B) con transacción I2C estándar estable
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

  if (!md)      magStatus = 0;
  else if (ml)  magStatus = 2; // Débil
  else if (mh)  magStatus = 3; // Fuerte
  else          magStatus = 1; // Óptimo (OK)

  // 2. Leer Ángulo Filtrado en Silicio (Registros 0x0E y 0x0F - Slow Filter 16x + Histéresis 3 LSB)
  wirePort.beginTransmission(0x36);
  wirePort.write(0x0E);
  if (wirePort.endTransmission() != 0) return 0;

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

  const bool accepted = hombroFeedback.sample(raw, linkOK, magnet, millis(), hombroInMotion || !steppersEnabled);
  if (hombroFeedback.initialized()) {
    hombroFilteredRaw = hombroFeedback.angle();
    float angle = hombroFilteredRaw - hombroZeroOffset;
    if (invertSensorHombro) angle = -angle;
    hombroCalibratedDeg = normalizeAngle(angle);
    if (accepted && hombroHomeCalibrated) {
      stepperHombroOpenLoop.currentStep = (long)round(hombroCalibratedDeg * stepsPerDeg);
    }
  }
}

void pollHombroSensor() {
  const unsigned long now = micros();
  if (now - lastSensorReadMicros >= 4000UL) {
    lastSensorReadMicros = now;
    updateHombroSensor();
  }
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
  } else if (!wasEnabled) {
    targetAngleHombro = hombroCalibratedDeg;
    stepperHombroOpenLoop.currentStep = (long)round(hombroCalibratedDeg * stepsPerDeg);
    stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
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
// LAZO CERRADO ESTABLE CON PROTECCIÓN DE SEGURIDAD (HOMBRO)
// ==========================================

void updateClosedLoopHombro() {
  if (!steppersEnabled) {
    hombroInMotion = false;
    hombroRunStepCount = 0;
    return;
  }

  // Respaldo continuo en lazo abierto si falta Home o hay corte prolongado del sensor,
  // evitando bloqueos o desincronización de la cinemática.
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
  if (error > 180.0f) error -= 360.0f;
  if (error < -180.0f) error += 360.0f;

  float absError = abs(error);

  // Control de histéresis + espera anti-rebote tras parada para no temblar en el objetivo
  if (!hombroInMotion) {
    bool settleElapsed = (uint32_t)(millis() - lastHombroStopMillis) >= SETTLE_COOLDOWN_MS;
    if (absError > DEAD_ZONE_START && (hombroNewTargetPending || settleElapsed)) {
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
      // 1. Detección de Desbocamiento Anómalo (El error creció en vez de reducirse en > 10°)
      if (absError > prevAbsError + 10.0f) {
        holdHombroOnFault(shoulder::Fault::Divergence);
        return;
      }

      // 2. Detección de atasco mecánico sin bloqueo permanente ante señal débil
      float deltaAngle = fabsf(shoulder::delta(hombroCalibratedDeg, lastCheckAngle));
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
      interval = MID_INTERVAL_US;  // Desaceleración intermedia
    }

    long rampSteps = max(15L, (long)round(stepsPerDeg * 4.5f));
    if (hombroRunStepCount < rampSteps) {
      float progress = (float)hombroRunStepCount / (float)rampSteps;
      unsigned long rampInterval = START_INTERVAL_US -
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
      if (dirInvertHombro) dirState = !dirState;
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

inline void updateSteppers() {
  pollHombroSensor();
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
// TRANSPORTE ESP-NOW / UART / SERIAL
// ==========================================
const uint8_t kBroadcastMac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
// Opcional si activas USE_UNICAST_MAC = 1: coloca aquí la MAC real impresa por Maestro_ESPNow
const uint8_t kMasterMac[6]    = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
const uint8_t *kEspNowPeerMac  = (USE_UNICAST_MAC ? kMasterMac : kBroadcastMac);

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
#if defined(ESP_ARDUINO_VERSION) && ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
void onArmEspNowRecv(const esp_now_recv_info_t *info, const uint8_t *incomingData, int len) {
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
  if (pkt.dst_id != espnow_proto::kNodeArm && pkt.dst_id != espnow_proto::kNodeBroadcast) {
    return;
  }
  armEspNowRxQueue.push(pkt);
}

bool isDuplicateEspNowPacket(const espnow_proto::Packet &pkt, unsigned long nowMs) {
  if (hasLastEspNowRx &&
      pkt.src_id == lastEspNowSrc &&
      pkt.seq == lastEspNowSeq &&
      (uint32_t)(nowMs - lastEspNowRxMs) < 500UL) {
    return true;
  }
  hasLastEspNowRx = true;
  lastEspNowSrc = pkt.src_id;
  lastEspNowSeq = pkt.seq;
  lastEspNowRxMs = nowMs;
  return false;
}
#endif

void emitLine(const String &line, uint8_t msgType = espnow_proto::kMsgRespLine) {
  Serial.println(line);
#if ENABLE_UART_BRIDGE
  Serial2.println(line);
#endif
#if ENABLE_DIRECT_ESPNOW
  espnow_proto::Packet pkt = espnow_proto::makePacket(
      espnow_proto::kNodeArm,
      USE_UNICAST_MAC ? espnow_proto::kNodeMaster : espnow_proto::kNodeBroadcast,
      msgType,
      ++armEspNowTxSeq,
      line.c_str());
  esp_now_send(kEspNowPeerMac, reinterpret_cast<const uint8_t *>(&pkt), sizeof(pkt));
#else
  (void)msgType;
#endif
}

// ==========================================
// PARSER DE COMANDOS SERIALES
// ==========================================

void processCommand(String &cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  // 1. Diagnóstico PING
  if (cmd == "PING") {
    emitLine("PONG");
    return;
  }

  // 2. Diagnóstico del Sensor AS5600
  if (cmd == "ENC" || cmd == "STATUS") {
    updateHombroSensor();
    const char *magLabel = "SIN IMAN / I2C DESC";
    if (hombroMagStatus == 1) magLabel = "OK";
    else if (hombroMagStatus == 2) magLabel = "DEBIL";
    else if (hombroMagStatus == 3) magLabel = "FUERTE";

    String line = "ENC:HOMBRO:RAW:";
    line += String(hombroRawDeg, 2);
    line += ":CALIB:";
    line += String(hombroCalibratedDeg, 2);
    line += ":TARGET:";
    line += String(targetAngleHombro, 2);
    line += ":DIR_INV:";
    line += (dirInvertHombro ? "1" : "0");
    line += ":MAG_STAT:";
    line += magLabel;
    emitLine(line);
    return;
  }

  // 3. Fijar Posición Actual como Home (90°) y Guardar en Flash (NVS)
  if (cmd == "HOME" || cmd == "SET_HOME" || cmd == "SET_ZERO:1" || cmd == "CALIB_HOME") {
    // 20 muestras consecutivas de cebado para garantizar que hombroFilteredRaw esté 100% asentado
    for (int i = 0; i < 20; i++) {
      updateHombroSensor();
      delay(5);
    }
    if (!hombroFeedback.initialized()) {
      emitLine("ERR:HOME:SENSOR_NOT_READY");
      return;
    }
    const float newOffset = invertSensorHombro
        ? normalizeAngle(hombroFilteredRaw + 90.0f)
        : normalizeAngle(hombroFilteredRaw - 90.0f);
    saveHomeOffsetToNVS(newOffset);
    targetAngleHombro = hombroCalibratedDeg = 90.0f;
    stepperHombroOpenLoop.currentStep = (long)round(90.0f * stepsPerDeg);
    stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
    hombroInMotion = false;
    hombroNewTargetPending = false;
    hombroRunStepCount = 0;
    lastHombroStopMillis = millis();
    closedLoopStepsSinceCheck = stallDetectionCount = 0;
    hombroFeedback.rearm(millis());
    emitLine("OK:HOME_SAVED_NVS:90.0");
    return;
  }

  if (cmd == "REARM_H") {
    hombroFeedback.rearm(millis());
    hombroInMotion = false;
    hombroRunStepCount = 0;
    closedLoopStepsSinceCheck = stallDetectionCount = 0;
    stepperHombroOpenLoop.targetStep = (long)round(targetAngleHombro * stepsPerDeg);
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
    // Recalcular offset para que la postura física actual mantenga el ángulo actual sin saltos
    if (invertSensorHombro) {
      hombroZeroOffset = normalizeAngle(hombroFilteredRaw + hombroCalibratedDeg);
    } else {
      hombroZeroOffset = normalizeAngle(hombroFilteredRaw - hombroCalibratedDeg);
    }
    saveHomeOffsetToNVS(hombroZeroOffset);
    targetAngleHombro = hombroCalibratedDeg;
    stepperHombroOpenLoop.currentStep = (long)round(hombroCalibratedDeg * stepsPerDeg);
    stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
    emitLine(String("OK:INVERT_DIR=") + (dirInvertHombro ? "INVERTIDO" : "NORMAL"));
    return;
  }

  // 5. Paro de Emergencia
  if (cmd == "STOP") {
    stepperBase.targetStep = stepperBase.currentStep;
    setSteppersEnabled(false);
    targetAngleHombro = hombroCalibratedDeg;
    hombroInMotion = false;
    hombroRunStepCount = 0;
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
    }
    emitLine(String("OK:STEP_EN:") + val);
    return;
  }

  // 7. Ajuste Fino en Grados: JOG_DEG:H:<delta>
  if (cmd.startsWith("JOG_DEG:H:")) {
    hombroFeedback.clearMotionFault();
    float delta = cmd.substring(10).toFloat();
    if (!isfinite(delta)) return;
    targetAngleHombro = constrain(targetAngleHombro + delta, 0.0f, 180.0f);
    stepperHombroOpenLoop.targetStep = (long)round(targetAngleHombro * stepsPerDeg);
    hombroNewTargetPending = true;
    emitLine(String("OK:JOG_DEG:H:TARGET=") + String(targetAngleHombro, 2));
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

  // 9. Control Directo de Ejes ('M:<valor>')
  if (cmd.length() >= 3 && cmd.charAt(1) == ':') {
    char motor = cmd.charAt(0);
    float val = cmd.substring(2).toFloat();

    switch (motor) {
      case 'B': // Base NEMA 17
        if (!isfinite(val)) break;
        targetAngleBase = constrain(val, -180.0f, 180.0f);
        stepperBase.targetStep = (long)round(targetAngleBase * stepsPerDeg);
        break;

      case 'H': // Hombro NEMA 17 (Lazo Cerrado con respaldo en Lazo Abierto)
        hombroFeedback.clearMotionFault();
        if (!isfinite(val) || val < 0 || val > 180) break;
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

  // 1. Configuración de pines de Steppers
  pinMode(PIN_STEP_BASE, OUTPUT);
  pinMode(PIN_DIR_BASE, OUTPUT);
  pinMode(PIN_STEP_HOMBRO, OUTPUT);
  pinMode(PIN_DIR_HOMBRO, OUTPUT);
  pinMode(PIN_EN_STEPPERS, OUTPUT);

  // ARRANQUE SEGURO: Los steppers comienzan DESENERGIZADOS durante la inicialización
  digitalWrite(PIN_STEP_BASE, LOW);
  digitalWrite(PIN_STEP_HOMBRO, LOW);
  setSteppersEnabled(false);

  // 2. Inicializar bus I2C secundario (Wire1) a 200 kHz para mejor margen eléctrico
  I2C_Hombro.begin(PIN_SDA_HOMBRO, PIN_SCL_HOMBRO, 200000);
  delay(50);

  // 3. Configurar filtro de silicio interno en el chip AS5600 (Slow Filter 16x + Histéresis 3 LSB)
  configureAS5600SiliconFilter(I2C_Hombro);

  // 4. Cargar calibración persistente de Home y sentido de giro desde memoria Flash (NVS)
  loadHomeOffsetFromNVS();
  stepperHombroOpenLoop.invert = dirInvertHombro;

  // 5. Precalentamiento y cebado del filtro con 25 lecturas consecutivas (250 ms)
  // Garantiza que el ángulo medido esté completamente asentado antes de mover o retener el motor
  for (int i = 0; i < 25; i++) {
    updateHombroSensor();
    delay(10);
  }

  // Retener la postura medida, sin buscar automáticamente Home al arrancar.
  if (!hombroFeedback.initialized()) {
    hombroCalibratedDeg = 90.0f;
  }
  targetAngleHombro = hombroCalibratedDeg;
  stepperHombroOpenLoop.currentStep = (long)round(hombroCalibratedDeg * stepsPerDeg);
  stepperHombroOpenLoop.targetStep = stepperHombroOpenLoop.currentStep;
  hombroInMotion = false;
  closedLoopStepsSinceCheck = 0;
  if (hombroFeedback.ready(millis()) && hombroHomeCalibrated) {
    Serial.println("[ARRANQUE] Sensor estable; hombro reteniendo su postura actual.");
  } else {
    Serial.println("[ARRANQUE] Hombro en respaldo por lazo abierto (sin bloquear cinemática).");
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

  servoCodo.attach(PIN_SERVO_CODO, 500, 2500);
  servoPitch.attach(PIN_SERVO_PITCH, 500, 2500);
  servoRoll.attach(PIN_SERVO_ROLL, 500, 2500);
  servoGripper.attach(PIN_SERVO_GRIPPER, 500, 2500);

  // Postura inicial Home de los servos (Calibración 3 Puntos: Codo 0°, Pitch 90°, Roll 90°, Gripper 35°)
  setServoCodoPwm(0);
  setServoPitchPwm(90);
  setServoRollPwm(90);
  setServoGripperPwm(35);

  // 8. Habilitar Steppers únicamente al completar toda la inicialización
  setSteppersEnabled(true);

#if ENABLE_UART_BRIDGE
  uartBridgeBuffer.reserve(espnow_proto::kMaxPayload + 16);
  Serial2.begin(UART_BRIDGE_BAUD, SERIAL_8N1, PIN_UART_RX2, PIN_UART_TX2);
  Serial.println("[UART2] Puente interno RX/TX listo.");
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
  Serial.println("ESP32: Pruebas_Brazo Listo con Lazo Cerrado Estable y Proteccion Antidesbocamiento.");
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
  // 1. Control de motores (Lazo cerrado con histéresis y respaldo en lazo abierto)
  updateSteppers();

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
    if (pkt.msg_type == espnow_proto::kMsgCmdLine && !isDuplicateEspNowPacket(pkt, millis())) {
      String cmd(pkt.payload);
      processCommand(cmd);
    }
    updateSteppers();
  }
#endif

  // 4. Telemetría periódica hacia la PC cada 100 ms (10 Hz)
  unsigned long nowMs = millis();
  if (nowMs - lastTelemetryMillis >= 100) {
    lastTelemetryMillis = nowMs;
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
    emitLine(tel, espnow_proto::kMsgTelLine);
  }
}
