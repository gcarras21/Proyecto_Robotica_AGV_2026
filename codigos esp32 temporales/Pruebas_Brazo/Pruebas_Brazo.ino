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
// Con DIR del AS5600 conectado a GND, dirInvertHombro en false asegura lazo cerrado con retroalimentacion negativa estable
bool dirInvertHombro          = false;  
bool invertSensorHombro       = false; 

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

float targetAngleHombro   = 90.0f; // Objetivo hombro (90° = Home horizontal)
float targetAngleBase     = 0.0f;  // Objetivo base

// Filtro digital reforzado y banda muerta con histéresis (evita oscilación/temblor)
const float DEAD_ZONE_START            = 2.5f;   // Error mínimo para iniciar movimiento
const float DEAD_ZONE_STOP             = 1.0f;   // Error para parada completa y retención
const unsigned long SETTLE_COOLDOWN_MS = 350;    // Espera anti-rebote tras detenerse para que asiente el filtro
bool hombroInMotion                    = false;  // Bandera de movimiento activo
bool hombroNewTargetPending            = false;  // Permite respuesta inmediata ante nuevo comando manual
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
float stepsPerDeg = 26.6667f; // 16x micropasos por defecto

const unsigned long CRUISE_INTERVAL_US = 750;  // Velocidad de crucero suave
const unsigned long MID_INTERVAL_US    = 1350; // Desaceleración intermedia (< 6°)
const unsigned long SLOW_INTERVAL_US   = 2200; // Aproximación fina sin sobreimpulso (< 3°)
const unsigned long START_INTERVAL_US  = 2200; // Intervalo de arranque suave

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

unsigned long lastHombroStepMicros = 0;
unsigned long lastSensorReadMicros = 0;
unsigned long lastTelemetryMillis  = 0;
shoulder::Feedback hombroFeedback;
uint8_t hombroI2CFailures = 0;
unsigned long lastI2CRecoveryMillis = 0;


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
  // STATUS + RAW_ANGLE forman tres registros consecutivos. Rechazar
  // transacciones incompletas; nunca reutilizar el estado de una lectura vieja.
  wirePort.beginTransmission(0x36);
  wirePort.write(0x0B);
  if (wirePort.endTransmission(false) != 0) return 0;
  if (wirePort.requestFrom((uint8_t)0x36, (uint8_t)3) != 3 || wirePort.available() < 3) return 0;
  const uint8_t status = wirePort.read();
  const uint16_t msb = wirePort.read();
  const uint16_t lsb = wirePort.read();
  if (status & 0x20) {
    magStatus = (status & 0x10) ? 2 : ((status & 0x08) ? 3 : 1);
  }
  angleDeg = (((msb & 0x0F) << 8) | lsb) * 360.0f / 4096.0f;
  return 1;
}

void updateHombroSensor() {
  float raw = 0.0f;
  uint8_t magnet = 0;
  const bool linkOK = readAS5600(I2C_Hombro, raw, magnet) != 0;
  hombroMagStatus = magnet;
  if (linkOK) {
    hombroRawDeg = raw;
    hombroI2CFailures = 0;
  } else if (hombroI2CFailures < 255) {
    ++hombroI2CFailures;
  }
  hombroFeedback.sample(raw, linkOK, magnet, millis(), hombroInMotion || !steppersEnabled);
  if (hombroFeedback.ready(millis())) {
    hombroFilteredRaw = hombroFeedback.angle();
    float angle = hombroFilteredRaw - hombroZeroOffset;
    if (invertSensorHombro) angle = -angle;
    hombroCalibratedDeg = normalizeAngle(angle);
  }
  if (!hombroFeedback.motionAllowed(millis())) {
    hombroInMotion = false;
    closedLoopStepsSinceCheck = 0;
    if (!hombroFeedback.ready(millis())) {
      // Solo descartar destino si el sensor realmente se perdió (>500 ms), no por micro-cortes de señal débil.
      targetAngleHombro = hombroCalibratedDeg;
      hombroNewTargetPending = false;
    }
  }
}

void pollHombroSensor() {
  const unsigned long now = micros();
  // Seguir muestreando aun sin imán, con fallo o con drivers desenergizados.
  const unsigned long period = hombroFeedback.ready(millis()) ? 4000UL : 20000UL;
  if (now - lastSensorReadMicros >= period) {
    lastSensorReadMicros = now;
    updateHombroSensor();
  }
  hombroFeedback.tick(millis());
  // Auto-desbloqueo seguro tras pausa por atasco/divergencia (el objetivo ya quedó igualado al ángulo actual)
  if ((hombroFeedback.fault() == shoulder::Fault::Stalled ||
       hombroFeedback.fault() == shoulder::Fault::Divergence) &&
      (uint32_t)(millis() - lastMotionFaultMillis) >= 1200UL) {
    hombroFeedback.clearMotionFault();
  }
  // Solo errores del bus requieren reinicializar I2C; ausencia de imán no.
  if (hombroI2CFailures >= 3 && millis() - lastI2CRecoveryMillis >= 500) {
    lastI2CRecoveryMillis = millis();
    I2C_Hombro.end();
    I2C_Hombro.begin(PIN_SDA_HOMBRO, PIN_SCL_HOMBRO, 100000);
    I2C_Hombro.setTimeOut(5);
    configureAS5600SiliconFilter(I2C_Hombro);
    hombroI2CFailures = 0;
  }
}

void holdHombroOnFault(shoulder::Fault fault) {
  hombroFeedback.trip(fault);
  lastMotionFaultMillis = millis();
  hombroInMotion = false;
  hombroNewTargetPending = false;
  targetAngleHombro = hombroCalibratedDeg;
  closedLoopStepsSinceCheck = 0;
  Serial.print("FAULT:H:");
  Serial.println(shoulder::faultName(fault));
}

// ==========================================
// CONTROL DE MOTORES PASO A PASO
// ==========================================

void setSteppersEnabled(bool enable) {
  if (enable != steppersEnabled) {
    targetAngleHombro = hombroCalibratedDeg;
    hombroInMotion = false;
    closedLoopStepsSinceCheck = 0;
  }
  steppersEnabled = enable;
  digitalWrite(PIN_EN_STEPPERS, enable ? LOW : HIGH);
}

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
// LAZO CERRADO ESTABLE CON PROTECCIÓN DE SEGURIDAD (HOMBRO)
// ==========================================

void updateClosedLoopHombro() {
  if (!steppersEnabled) {
    hombroInMotion = false;
    return;
  }

  // Sin señal fresca/calibrada no se permiten pasos, tampoco en lazo abierto.
  if (!hombroHomeCalibrated || !hombroFeedback.motionAllowed(millis())) {
    hombroInMotion = false;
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
      lastHombroStopMillis = millis();
      closedLoopStepsSinceCheck = 0;
      return;
    }
  }

  if (hombroInMotion) {
    // -------------------------------------------------------------
    // PROTECCIÓN DE SEGURIDAD (Cada 120 micropasos ≈ 4.5° de mando)
    // -------------------------------------------------------------
    if (closedLoopStepsSinceCheck >= 120) {
      closedLoopStepsSinceCheck = 0;

      float prevAbsError = abs(lastCheckError);
      // 1. Detección de Desbocamiento Anómalo (El error creció en vez de reducirse en > 8°)
      if (absError > prevAbsError + 8.0f) {
        holdHombroOnFault(shoulder::Fault::Divergence);
        return;
      }

      // 2. Detección de Sensor Bloqueado / Imán Desprendido (360 pasos sin cambio apreciable)
      float deltaAngle = fabsf(shoulder::delta(hombroCalibratedDeg, lastCheckAngle));
      if (deltaAngle < 0.25f) {
        stallDetectionCount++;
        if (stallDetectionCount >= 3) {
          holdHombroOnFault(shoulder::Fault::Stalled);
          return;
        }
      } else {
        stallDetectionCount = 0;
      }

      lastCheckError = error;
      lastCheckAngle = hombroCalibratedDeg;
    }

    // Rampa de desaceleración progresiva en 2 etapas para evitar sobreimpulso y oscilación
    unsigned long interval = CRUISE_INTERVAL_US;
    if (absError < 3.0f) {
      interval = SLOW_INTERVAL_US; // Aproximación ultra suave final
    } else if (absError < 6.0f) {
      interval = MID_INTERVAL_US;  // Desaceleración intermedia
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
    Serial.print(":DIR_INV:");
    Serial.print(dirInvertHombro ? "1" : "0");
    Serial.print(":MAG_STAT:");
    if (hombroMagStatus == 1) Serial.println("OK");
    else if (hombroMagStatus == 2) Serial.println("DEBIL");
    else if (hombroMagStatus == 3) Serial.println("FUERTE");
    else Serial.println("SIN IMAN / I2C DESC");
    return;
  }

  // 3. Fijar Posición Actual como Home (90°) y Guardar en Flash (NVS)
  if (cmd == "HOME" || cmd == "SET_HOME" || cmd == "SET_ZERO:1" || cmd == "CALIB_HOME") {
    // 20 muestras consecutivas de cebado para garantizar que hombroFilteredRaw esté 100% asentado
    for (int i = 0; i < 20; i++) {
      updateHombroSensor();
      delay(5);
    }
    if (!hombroFeedback.ready(millis())) {
      Serial.println("ERR:HOME:SENSOR_NOT_READY");
      return;
    }
    const float newOffset = invertSensorHombro
        ? normalizeAngle(hombroFilteredRaw + 90.0f)
        : normalizeAngle(hombroFilteredRaw - 90.0f);
    saveHomeOffsetToNVS(newOffset);
    targetAngleHombro = hombroCalibratedDeg = 90.0f;
    hombroInMotion = false;
    closedLoopStepsSinceCheck = stallDetectionCount = 0;
    hombroFeedback.rearm(millis());
    Serial.println("OK:HOME_SAVED_NVS:90.0");
    return;
  }

  if (cmd == "REARM_H") {
    if (!hombroHomeCalibrated || !hombroFeedback.rearm(millis())) {
      Serial.println("ERR:REARM_H:SENSOR_OR_HOME_NOT_READY");
      return;
    }
    targetAngleHombro = hombroCalibratedDeg;
    hombroInMotion = false;
    closedLoopStepsSinceCheck = stallDetectionCount = 0;
    Serial.println("OK:REARM_H");
    return;
  }

  // 4. Inversión de Sentido en Tándem (Mantiene siempre lazo cerrado estable)
  if (cmd == "INV_DIR:1" || cmd == "INV_DIR") {
    if (steppersEnabled || !hombroFeedback.ready(millis())) {
      Serial.println("ERR:INV_DIR:DISABLE_STEPPERS_AND_CHECK_SENSOR");
      return;
    }
    dirInvertHombro = !dirInvertHombro;
    invertSensorHombro = dirInvertHombro;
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
    Serial.print("OK:INVERT_DIR=");
    Serial.println(dirInvertHombro ? "INVERTIDO" : "NORMAL");
    return;
  }

  // 5. Paro de Emergencia
  if (cmd == "STOP") {
    stepperBase.targetStep = stepperBase.currentStep;
    setSteppersEnabled(false);
    targetAngleHombro = hombroCalibratedDeg;
    hombroInMotion = false;
    Serial.println("OK:STOP");
    return;
  }

  // 6. Habilitar / Desenergizar Steppers
  if (cmd.startsWith("STEP_EN:")) {
    int val = cmd.substring(8).toInt();
    setSteppersEnabled(val == 1);
    if (val == 0) {
      hombroInMotion = false;
    }
    Serial.println(String("OK:STEP_EN:") + val);
    return;
  }

  // 7. Ajuste Fino en Grados: JOG_DEG:H:<delta>
  if (cmd.startsWith("JOG_DEG:H:")) {
    hombroFeedback.clearMotionFault();
    if (!hombroHomeCalibrated || !hombroFeedback.motionAllowed(millis())) {
      Serial.println("ERR:H:SENSOR_REARM_REQUIRED");
      return;
    }
    float delta = cmd.substring(10).toFloat();
    if (!isfinite(delta)) return;
    targetAngleHombro = constrain(targetAngleHombro + delta, 0.0f, 180.0f);
    hombroNewTargetPending = true;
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

      case 'H': // Hombro NEMA 17 (Lazo Cerrado)
        hombroFeedback.clearMotionFault();
        if (!hombroHomeCalibrated || !hombroFeedback.motionAllowed(millis())) {
          Serial.println("ERR:H:SENSOR_REARM_REQUIRED");
          break;
        }
        if (!isfinite(val) || val < 0 || val > 180) break;
        targetAngleHombro = val;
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

  // 2. Inicializar bus I2C secundario (Wire1) a 400 kHz
  I2C_Hombro.begin(PIN_SDA_HOMBRO, PIN_SCL_HOMBRO, 100000);
  I2C_Hombro.setTimeOut(5);
  delay(50);

  // 3. Configurar filtro de silicio interno en el chip AS5600 (Slow Filter 16x + Histéresis 3 LSB)
  configureAS5600SiliconFilter(I2C_Hombro);

  // 4. Cargar calibración persistente de Home y sentido de giro desde memoria Flash (NVS)
  loadHomeOffsetFromNVS();

  // 5. Precalentamiento y cebado del filtro EMA con 20 lecturas consecutivas (200 ms)
  // Garantiza que el ángulo medido esté completamente asentado antes de mover o retener el motor
  for (int i = 0; i < 20; i++) {
    updateHombroSensor();
    delay(10);
  }

  // Retener la postura medida, sin buscar automáticamente Home al arrancar.
  targetAngleHombro = hombroCalibratedDeg;
  hombroInMotion = false;
  closedLoopStepsSinceCheck = 0;
  if (hombroFeedback.ready(millis()) && hombroHomeCalibrated) {
    Serial.println("[ARRANQUE] Sensor estable; hombro reteniendo su postura actual.");
  } else {
    Serial.println("[ARRANQUE] Hombro bloqueado: revisar sensor/Home; no hay fallback sin sensor.");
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

  Serial.println("ESP32: Pruebas_Brazo Listo con Lazo Cerrado Estable y Proteccion Antidesbocamiento.");
}

void loop() {
  // 1. Control de motores (Lazo cerrado con histéresis y protección de seguridad)
  updateSteppers();

  // 2. Procesamiento serial de comandos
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
    Serial.print("TEL:H:");
    Serial.print(hombroCalibratedDeg, 2);
    Serial.print(":T:");
    Serial.print(targetAngleHombro, 2);
    Serial.print(":M:");
    Serial.print(hombroMagStatus);
    Serial.print(":VALID:");
    Serial.print(hombroFeedback.ready(nowMs) ? "1" : "0");
    Serial.print(":FAULT:");
    Serial.print(!hombroHomeCalibrated && hombroFeedback.fault() == shoulder::Fault::None
                 ? "HOME_REQUIRED" : shoulder::faultName(hombroFeedback.fault()));
    Serial.print(":CALIB:");
    Serial.println(hombroHomeCalibrated ? "1" : "0");
  }
}
