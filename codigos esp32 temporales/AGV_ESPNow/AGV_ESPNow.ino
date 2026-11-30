/*
 * ==============================================================================
 *  PROYECTO: IMEC4410 - AGV 7-DOF (ESP32_A PRINCIPAL)
 *  Carpeta: codigos esp32 temporales/AGV_ESPNow/
 * ==============================================================================
 *  Responsabilidades de ESP32_A (Chasis AGV):
 *  1. Única radio ESP-NOW del robot (Canal 1) comunicándose con Maestro_ESPNow.
 *  2. Puente interno por UART2 (Serial2: RX=GPIO 16, TX=GPIO 17 a 115200 baud)
 *     hacia ESP32_B (Pruebas_Brazo):
 *       - Comandos "AGV:..." los ejecuta localmente en las 4 ruedas Mecanum.
 *       - "STOP" frena las 4 ruedas y además reenvía "STOP" al Brazo.
 *       - Cualquier otro comando (B/H/C/P/Y/G, SET_HOME, STEP_EN, etc.) se
 *         reenvía por Serial2 al Brazo, y la telemetría del Brazo regresa por ESP-NOW.
 *  3. Control omnidireccional Mecanum 45° para 4 motores en 2x TB6612FNG
 *     con compensación proporcional por encoders para desplazamiento recto 360°.
 */

#include <Arduino.h>
#include <math.h>
#include "espnow_protocol.h"
#include "agv_drive_pwm.h"
#include "agv_diagnostics.h"
#include <esp_system.h>

// ==============================================================================
// CONFIGURACIÓN DE TRANSPORTE ESP-NOW Y UART2 (RX=16, TX=17)
// ==============================================================================
#define USE_UNICAST_MAC    0
#define PIN_UART_RX2      16
#define PIN_UART_TX2      17
#define UART_BRIDGE_BAUD 115200

// ==============================================================================
// PINOUT OFICIAL DE LOS 4 MOTORES Y ENCODERS EN ESP32_A
// ==============================================================================
// Delantera Izquierda (FL) - TB6612 #1 (U3 - Motor A)
const int PIN_FL_PWM = 32;
const int PIN_FL_IN1 = 33;
const int PIN_FL_IN2 = 25;
const int PIN_ENC_FL = 36; // GPIO36 (VP)

// Delantera Derecha (FR) - TB6612 #1 (U3 - Motor B)
const int PIN_FR_PWM = 26;
const int PIN_FR_IN1 = 27;
const int PIN_FR_IN2 = 14;
const int PIN_ENC_FR = 39; // GPIO39 (VN)

// Trasera Izquierda (RL) - TB6612 #2 (U4 - Motor A)
const int PIN_RL_PWM = 19;
const int PIN_RL_IN1 = 18;
const int PIN_RL_IN2 = 5;
const int PIN_ENC_RL = 34;

// Trasera Derecha (RR) - TB6612 #2 (U4 - Motor B)
const int PIN_RR_PWM = 4;
const int PIN_RR_IN1 = 21;
const int PIN_RR_IN2 = 22;
const int PIN_ENC_RR = 35;

// Banderas de polaridad calibradas según prueba física en banco:
// FL estaba en reversa -> INV_FL true (ahora gira al frente)
// FR estaba en reversa -> INV_FR false (ahora gira al frente)
// RL giraba al frente  -> INV_RL false (se mantiene al frente)
// RR giraba al frente  -> INV_RR true  (se mantiene al frente)
#define INV_FL true
#define INV_FR false
#define INV_RL false
#define INV_RR true
#define MECANUM_INVERT_STRAFE false

// ==============================================================================
// PARÁMETROS DE ENCODERS, PWM Y SEGURIDAD
// ==============================================================================
const int   PULSOS_POR_VUELTA = 20;     // 20 ranuras del disco encoder
const int   PWM_FREQ_HZ       = 20000;  // 20 kHz silencioso
const int   PWM_RES_BITS      = 8;      // 0..255
const unsigned long CONTROL_PERIOD_MS   = 80;
const unsigned long TELEMETRY_PERIOD_MS = 150;
const unsigned long COMMAND_TIMEOUT_MS  = 380; // Deadman: frena si pierde enlace en movimiento
const unsigned long WHEEL_TEST_TIMEOUT_MS = 750; // Pulso de banco, nunca indefinido

// ==============================================================================
// ESTRUCTURAS DE CONTROL DE RUEDAS
// ==============================================================================
enum WheelIdx { W_FL = 0, W_FR = 1, W_RL = 2, W_RR = 3, NUM_WHEELS = 4 };

struct WheelPins {
  int pwm;
  int in1;
  int in2;
  int enc;
  bool invert;
};

const WheelPins kWheels[NUM_WHEELS] = {
  {PIN_FL_PWM, PIN_FL_IN1, PIN_FL_IN2, PIN_ENC_FL, INV_FL},
  {PIN_FR_PWM, PIN_FR_IN1, PIN_FR_IN2, PIN_ENC_FR, INV_FR},
  {PIN_RL_PWM, PIN_RL_IN1, PIN_RL_IN2, PIN_ENC_RL, INV_RL},
  {PIN_RR_PWM, PIN_RR_IN1, PIN_RR_IN2, PIN_ENC_RR, INV_RR},
};

volatile long wheelPulses[NUM_WHEELS] = {0, 0, 0, 0};
long prevPulses[NUM_WHEELS]           = {0, 0, 0, 0};

void IRAM_ATTR isrFL() { wheelPulses[W_FL]++; }
void IRAM_ATTR isrFR() { wheelPulses[W_FR]++; }
void IRAM_ATTR isrRL() { wheelPulses[W_RL]++; }
void IRAM_ATTR isrRR() { wheelPulses[W_RR]++; }

float targetPct[NUM_WHEELS]  = {0, 0, 0, 0}; // -100..100 por rueda
int   trimPwm[NUM_WHEELS]    = {0, 0, 0, 0};
int   appliedPwm[NUM_WHEELS] = {0, 0, 0, 0}; // PWM con signo aplicado (-255..255)
float wheelRpm[NUM_WHEELS]   = {0, 0, 0, 0};
mecanum_control::WheelTest wheelTest;
agv_drive_pwm::Settings driveSettings;
agv_drive_pwm::Ramp driveRamp;
int requestedPwm[NUM_WHEELS] = {};
uint32_t bootId = 0;

float cmdVxPct = 0.0f;
float cmdVyPct = 0.0f;
float cmdWPct  = 0.0f;

unsigned long lastDriveCmdMillis = 0;
unsigned long lastControlMillis  = 0;
unsigned long lastTelMillis      = 0;

// Diagnóstico opcional: solo observa; no decide ni altera el movimiento.
agv_diagnostics::Observer driveObserver;
agv_diagnostics::Snapshot diagnosticSnapshot;
int diagnosticPart = agv_diagnostics::kPartCount;
uint32_t lastDiagnosticPartMs = 0, diagnosticTxFailed = 0;
uint8_t bootResetReason = 0;

// ==============================================================================
// VARIABLES DE TRANSPORTE ESP-NOW + UART2
// ==============================================================================
const uint8_t kBroadcastMac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
const uint8_t kMasterMac[6]    = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
const uint8_t *kEspNowPeerMac  = (USE_UNICAST_MAC ? kMasterMac : kBroadcastMac);

espnow_proto::RxQueue<24> espNowRxQueue;
uint16_t espNowTxSeq = 0;
bool     hasLastRx   = false;
uint8_t  lastRxSrc   = 0;
uint16_t lastRxSeq   = 0;
unsigned long lastRxMs = 0;

String usbSerialBuf = "";
String armUartBuf   = "";

// ==============================================================================
// FUNCIONES DE POTENCIA Y MEZCLA MECANUM 45°
// ==============================================================================
void writeWheelPwm(uint8_t idx, int duty) {
#if defined(ESP_ARDUINO_VERSION) && ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
  ledcWrite(kWheels[idx].pwm, duty);
#else
  ledcWrite(idx, duty);
#endif
}

void setWheelSigned(uint8_t idx, int signedPwm) {
  signedPwm = driveSettings.clampDuty(signedPwm);
  appliedPwm[idx] = signedPwm;

  if (signedPwm == 0) {
    digitalWrite(kWheels[idx].in1, LOW);
    digitalWrite(kWheels[idx].in2, LOW);
    writeWheelPwm(idx, 0);
    return;
  }

  bool forward = (signedPwm > 0);
  if (kWheels[idx].invert) forward = !forward;

  if (forward) {
    digitalWrite(kWheels[idx].in1, HIGH);
    digitalWrite(kWheels[idx].in2, LOW);
  } else {
    digitalWrite(kWheels[idx].in1, LOW);
    digitalWrite(kWheels[idx].in2, HIGH);
  }
  writeWheelPwm(idx, abs(signedPwm));
}

void brakeAllWheels() {
  wheelTest.stop();
  driveRamp.reset(millis());
  cmdVxPct = cmdVyPct = cmdWPct = 0.0f;
  for (uint8_t i = 0; i < NUM_WHEELS; ++i) {
    targetPct[i] = 0.0f;
    trimPwm[i] = requestedPwm[i] = 0;
    setWheelSigned(i, 0);
  }
}

void setHolonomicTargets(float vxPct, float vyPct, float wPct) {
  if (wheelTest.active) brakeAllWheels();
  cmdVxPct = constrain(vxPct, -100.0f, 100.0f);
  cmdVyPct = constrain(vyPct, -100.0f, 100.0f);
  cmdWPct  = constrain(wPct,  -100.0f, 100.0f);

  // +vx frente, +vy izquierda, +w antihorario; orden FL, FR, RL, RR.
  float raw[NUM_WHEELS];
  mecanum_control::mix(cmdVxPct, cmdVyPct, cmdWPct, raw, MECANUM_INVERT_STRAFE);

  const bool wasAnyActive = agv_drive_pwm::peakMagnitude(targetPct) > 0;
  lastDriveCmdMillis = millis();
  if (driveSettings.ceiling() == 0 || agv_drive_pwm::peakMagnitude(raw) == 0) {
    brakeAllWheels();
    // Mantener la orden realmente recibida para el diagnóstico aun con techo cero.
    cmdVxPct = mecanum_control::clampPercent(vxPct);
    cmdVyPct = mecanum_control::clampPercent(vyPct);
    cmdWPct = mecanum_control::clampPercent(wPct);
    return;
  }

  for (uint8_t i = 0; i < NUM_WHEELS; ++i) {
    // Reiniciar trim si la rueda frena o cambia de signo para evitar rebotes
    if (mecanum_control::resetTrim(targetPct[i], raw[i])) {
      trimPwm[i] = 0;
    }
    targetPct[i] = raw[i];
  }
  if (!wasAnyActive) {
    driveRamp.reset(lastDriveCmdMillis);
    noInterrupts();
    for (uint8_t i = 0; i < NUM_WHEELS; ++i) {
      prevPulses[i] = wheelPulses[i];
    }
    interrupts();
    lastControlMillis = lastDriveCmdMillis;
  }
}

void applyDriveConfiguration(const agv_drive_pwm::Settings &settings) {
  const bool correctionChanged = settings.correction != driveSettings.correction;
  const int oldCeiling = driveSettings.ceiling();
  driveObserver.configChanged |= settings.percent != driveSettings.percent ||
      settings.rampMs != driveSettings.rampMs || correctionChanged;
  driveSettings = settings;
  const int ceiling = driveSettings.ceiling();
  if (correctionChanged) {
    noInterrupts();
    for (int i = 0; i < NUM_WHEELS; ++i) {
      trimPwm[i] = 0;
      prevPulses[i] = wheelPulses[i];
    }
    interrupts();
    lastControlMillis = millis();
  }
  if (ceiling == 0 && oldCeiling > 0) {
    brakeAllWheels();
  } else if (ceiling < oldCeiling) {
    agv_drive_pwm::limitTogether(driveRamp.output, ceiling);
    for (int i = 0; i < NUM_WHEELS; ++i) {
      setWheelSigned(i, wheelTest.active ? appliedPwm[i] : (int)roundf(driveRamp.output[i]));
    }
  }
}

void updateWheelsAndEncoders() {
  unsigned long now = millis();

  if (wheelTest.expired(now, WHEEL_TEST_TIMEOUT_MS)) {
    brakeAllWheels();
    driveObserver.command(0, 0, 0, 0, agv_diagnostics::kWheelTest);
    return;
  }

  // Watchdog de seguridad si se deja de recibir AGV:D mientras avanzaba
  const bool anyActive = agv_drive_pwm::peakMagnitude(targetPct) > 0;
  if (anyActive && (now - lastDriveCmdMillis >= COMMAND_TIMEOUT_MS)) {
    brakeAllWheels();
    driveObserver.command(driveObserver.commandId, 0, 0, 0, agv_diagnostics::kExistingLinkStop);
    return;
  }

  if (now - lastControlMillis >= CONTROL_PERIOD_MS) {
    unsigned long dt = now - lastControlMillis;
    lastControlMillis = now;

    // Lectura atómica de pulsos de los 4 encoders
    long act[NUM_WHEELS];
    noInterrupts();
    for (uint8_t i = 0; i < NUM_WHEELS; ++i) {
      act[i] = wheelPulses[i];
    }
    interrupts();

    long d[NUM_WHEELS];
    for (uint8_t i = 0; i < NUM_WHEELS; ++i) {
      d[i] = act[i] - prevPulses[i];
      prevPulses[i] = act[i];
      float rpmMag = ((float)d[i] / PULSOS_POR_VUELTA) * (60000.0f / max(1UL, dt));
      float sign   = (appliedPwm[i] < 0) ? -1.0f : (appliedPwm[i] > 0 ? 1.0f : 0.0f);
      wheelRpm[i]  = sign * rpmMag;
    }

    if (anyActive && driveSettings.correction) {
      agv_drive_pwm::correctEncoders(targetPct, d, trimPwm);
    }
  }

  if (anyActive && now - driveRamp.updatedAt >= agv_drive_pwm::kStepMs) {
    float limited[NUM_WHEELS];
    agv_drive_pwm::driveTargets(targetPct, trimPwm, driveSettings.ceiling(), requestedPwm, limited);
    if (driveRamp.step(now, limited, driveSettings)) {
      for (int i = 0; i < NUM_WHEELS; ++i) {
        const int pwm = (int)roundf(driveRamp.output[i]);
        if (pwm != appliedPwm[i]) setWheelSigned(i, pwm);
      }
    }
  }
}

// ==============================================================================
// COMUNICACIÓN ESP-NOW Y REENVÍO CON ESP32_B (SERIAL2)
// ==============================================================================
#if defined(ESP_ARDUINO_VERSION) && ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
void onAgvEspNowRecv(const esp_now_recv_info_t *info, const uint8_t *incomingData, int len) {
  (void)info;
#else
void onAgvEspNowRecv(const uint8_t *mac, const uint8_t *incomingData, int len) {
  (void)mac;
#endif
  espnow_proto::Packet pkt;
  if (!espnow_proto::isValidPacket(incomingData, len, pkt)) {
    return;
  }
  if (pkt.src_id == espnow_proto::kNodeAgv) {
    return;
  }
  if (pkt.dst_id != espnow_proto::kNodeAgv && pkt.dst_id != espnow_proto::kNodeBroadcast) {
    return;
  }
  espNowRxQueue.push(pkt);
}

bool isDuplicatePacket(const espnow_proto::Packet &pkt, unsigned long nowMs) {
  if (hasLastRx &&
      pkt.src_id == lastRxSrc &&
      pkt.seq == lastRxSeq &&
      (uint32_t)(nowMs - lastRxMs) < 500UL) {
    return true;
  }
  hasLastRx = true;
  lastRxSrc = pkt.src_id;
  lastRxSeq = pkt.seq;
  lastRxMs  = nowMs;
  return false;
}

bool sendToMaster(const String &line, uint8_t msgType = espnow_proto::kMsgRespLine) {
  espnow_proto::Packet pkt = espnow_proto::makePacket(
      espnow_proto::kNodeAgv,
      USE_UNICAST_MAC ? espnow_proto::kNodeMaster : espnow_proto::kNodeBroadcast,
      msgType,
      ++espNowTxSeq,
      line.c_str());
  return esp_now_send(kEspNowPeerMac, reinterpret_cast<const uint8_t *>(&pkt), sizeof(pkt)) == ESP_OK;
}

void processAgvOrBridgeLine(String &cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  // 1. Paro total: frena chasis Y reenvía STOP al Brazo por Serial2
  if (cmd == "STOP") {
    brakeAllWheels();
    driveObserver.command(0, 0, 0, 0, agv_diagnostics::kManualStop);
    Serial2.println("STOP");
    sendToMaster("OK:AGV:STOP");
    return;
  }

  // 2. Comandos propios del AGV
  if (cmd == "AGV:STOP") {
    brakeAllWheels();
    driveObserver.command(0, 0, 0, 0, agv_diagnostics::kManualStop);
    sendToMaster("OK:AGV:STOP");
    return;
  }

  if (cmd == "AGV:PING") {
    sendToMaster("OK:AGV:PONG");
    Serial2.println("OK:AGV:PONG");
    return;
  }

  if (cmd == "AGV:STATUS?" || cmd == "ASK:AGV:STATUS" || cmd == "AGV:IS_STOPPED?") {
    bool stopped = (appliedPwm[W_FL] == 0 && appliedPwm[W_FR] == 0 &&
                    appliedPwm[W_RL] == 0 && appliedPwm[W_RR] == 0 &&
                    targetPct[W_FL] == 0.0f && targetPct[W_FR] == 0.0f &&
                    targetPct[W_RL] == 0.0f && targetPct[W_RR] == 0.0f);
    String resp = "OK:AGV:STATUS:STOPPED=" + String(stopped ? "1" : "0") +
                  ":VX=" + String(cmdVxPct, 1) + ":VY=" + String(cmdVyPct, 1) + ":W=" + String(cmdWPct, 1);
    sendToMaster(resp);
    Serial2.println(resp);
    return;
  }

  if (cmd.startsWith("AGV:CFG:")) {
    agv_drive_pwm::Settings next;
    if (!agv_drive_pwm::parseSettings(cmd.c_str() + 8, next)) {
      sendToMaster("ERR:AGV:CFG:INVALID");
      return;
    }
    applyDriveConfiguration(next);
    char reply[80];
    snprintf(reply, sizeof(reply), "OK:AGV:CFG:%u,%u,%u,%lu",
             (unsigned)next.percent, (unsigned)next.rampMs, (unsigned)next.correction,
             (unsigned long)bootId);
    sendToMaster(String(reply));
    return;
  }

  if (cmd == "AGV:INFO") {
    sendToMaster("OK:AGV:INFO:FW=2026-11-30-D3:CPR=20:ORDER=FL,FR,RL,RR:INV=" +
                 String(INV_FL) + "," + String(INV_FR) + "," + String(INV_RL) + "," + String(INV_RR));
    return;
  }

  if (cmd == "AGV:DIAG:1" || cmd == "AGV:DIAG:0") {
    driveObserver.enable(cmd.endsWith("1"));
    diagnosticPart = agv_diagnostics::kPartCount;
    sendToMaster(String("OK:AGV:DIAG:") + (driveObserver.enabled ? "1" : "0") + ":FW=2026-11-30-D3:CPR=20");
    return; // Solo telemetría: no llama a freno, PWM ni setHolonomicTargets.
  }

  if (cmd == "AGV:RESET_ENC") {
    noInterrupts();
    for (uint8_t i = 0; i < NUM_WHEELS; ++i) {
      wheelPulses[i] = 0;
      prevPulses[i]  = 0;
    }
    interrupts();
    driveObserver.baselineValid = false;
    sendToMaster("OK:AGV:ENC_RESET");
    return;
  }

  // AGV:D:<vxPct>,<vyPct>,<wPct>[,<idHost>] (id opcional, solo correlación).
  if (cmd.startsWith("AGV:D:")) {
    String args = cmd.substring(6);
    int c1 = args.indexOf(',');
    int c2 = args.indexOf(',', c1 + 1);
    int c3 = args.indexOf(',', c2 + 1);
    if (c1 > 0 && c2 > c1) {
      float vx = args.substring(0, c1).toFloat();
      float vy = args.substring(c1 + 1, c2).toFloat();
      float w  = (c3 > c2 ? args.substring(c2 + 1, c3) : args.substring(c2 + 1)).toFloat();
      if (isfinite(vx) && isfinite(vy) && isfinite(w)) {
        setHolonomicTargets(vx, vy, w);
        uint32_t id = c3 > c2 ? (uint32_t)strtoul(args.substring(c3 + 1).c_str(), nullptr, 10) : 0;
        driveObserver.command(id, cmdVxPct, cmdVyPct, cmdWPct);
      }
    }
    return;
  }

  // Prueba directa de ruedas para diagnóstico en banco (0=FL, 1=FR, 2=RL, 3=RR o ALL):
  // Ejemplo: "AGV:W:0,120" mueve solo FL durante 750 ms. AGV:STOP cancela antes.
  if (cmd.startsWith("AGV:W:")) {
    String args = cmd.substring(6);
    int comma = args.indexOf(',');
    if (comma > 0) {
      String target = args.substring(0, comma);
      int val = args.substring(comma + 1).toInt();
      val = constrain(val, -255, 255);
      brakeAllWheels();
      if (target != "ALL" && target != "0" && target != "1" && target != "2" && target != "3") {
        sendToMaster("ERR:AGV:WHEEL_INDEX");
        return;
      }
      const int idx = target == "ALL" ? NUM_WHEELS : target.toInt();
      lastDriveCmdMillis = millis();
      if (driveSettings.ceiling() > 0) {
        wheelTest.start(idx, val, lastDriveCmdMillis);
        wheelTest.apply(setWheelSigned);
      }
      driveObserver.command(0, 0, 0, 0, agv_diagnostics::kWheelTest);
      sendToMaster("OK:AGV:WHEEL_TEST:" + target + "=" + String(appliedPwm[idx == NUM_WHEELS ? 0 : idx]));
    }
    return;
  }

  // 3. Cualquier otro comando (B/H/C/P/Y/G, SET_HOME, STEP_EN, INV_DIR, ENC, PING) -> UART2 Brazo
  Serial2.println(cmd);
}

void setup() {
  bootResetReason = (uint8_t)esp_reset_reason();
  Serial.begin(115200);
  usbSerialBuf.reserve(espnow_proto::kMaxPayload + 16);
  armUartBuf.reserve(espnow_proto::kMaxPayload + 16);

  // 1. Enlace UART físico oficial con ESP32_B (Brazo): RX=16, TX=17
  Serial2.begin(UART_BRIDGE_BAUD, SERIAL_8N1, PIN_UART_RX2, PIN_UART_TX2);

  // 2. Configurar salidas PWM y dirección de los 4 motores
  for (uint8_t i = 0; i < NUM_WHEELS; ++i) {
    pinMode(kWheels[i].in1, OUTPUT);
    pinMode(kWheels[i].in2, OUTPUT);
#if defined(ESP_ARDUINO_VERSION) && ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
    ledcAttach(kWheels[i].pwm, PWM_FREQ_HZ, PWM_RES_BITS);
#else
    ledcSetup(i, PWM_FREQ_HZ, PWM_RES_BITS);
    ledcAttachPin(kWheels[i].pwm, i);
#endif
    pinMode(kWheels[i].enc, INPUT);
  }
  brakeAllWheels();

  // Encoders con interrupción por flanco de bajada
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_FL), isrFL, FALLING);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_FR), isrFR, FALLING);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_RL), isrRL, FALLING);
  attachInterrupt(digitalPinToInterrupt(PIN_ENC_RR), isrRR, FALLING);

  // 3. Inicializar radio ESP-NOW principal del robot
  WiFi.mode(WIFI_STA);
  bootId = esp_random();
  WiFi.disconnect();
  espnow_proto::lockChannel(espnow_proto::kChannel);

  if (esp_now_init() != ESP_OK) {
    Serial.println("ERR:AGV:ESPNOW_INIT_FAILED");
  } else {
    esp_now_register_recv_cb(onAgvEspNowRecv);
    if (!espnow_proto::ensurePeer(kEspNowPeerMac, espnow_proto::kChannel)) {
      Serial.println("ERR:AGV:ESPNOW_PEER_FAILED");
    } else {
      Serial.print("[AGV_ESPNOW] Listo (4 Mecanum + UART2 RX16/TX17) | MAC=");
      Serial.println(WiFi.macAddress());
    }
  }

  lastControlMillis = millis();
  lastTelMillis     = millis();
}

void processCommandFromArm(String &cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  // 1. Si el brazo solicita parada de emergencia (STOP o AGV:STOP)
  if (cmd == "STOP" || cmd == "AGV:STOP") {
    brakeAllWheels();
    driveObserver.command(0, 0, 0, 0, agv_diagnostics::kManualStop);
    Serial2.println("OK:AGV:STOPPED");
    sendToMaster("OK:AGV:STOP");
    return;
  }

  // 2. Si el brazo pregunta por el estado del AGV (AGV:STATUS? o ASK:AGV:STATUS o AGV:IS_STOPPED?)
  if (cmd == "AGV:STATUS?" || cmd == "ASK:AGV:STATUS" || cmd == "AGV:IS_STOPPED?") {
    bool stopped = (appliedPwm[W_FL] == 0 && appliedPwm[W_FR] == 0 &&
                    appliedPwm[W_RL] == 0 && appliedPwm[W_RR] == 0 &&
                    targetPct[W_FL] == 0.0f && targetPct[W_FR] == 0.0f &&
                    targetPct[W_RL] == 0.0f && targetPct[W_RR] == 0.0f);
    String resp = "OK:AGV:STATUS:STOPPED=" + String(stopped ? "1" : "0") +
                  ":VX=" + String(cmdVxPct, 1) + ":VY=" + String(cmdVyPct, 1) + ":W=" + String(cmdWPct, 1);
    Serial2.println(resp);
    sendToMaster(resp);
    return;
  }

  // 3. Ping desde el brazo hacia el AGV
  if (cmd == "AGV:PING" || cmd == "PING:AGV") {
    Serial2.println("OK:AGV:PONG");
    sendToMaster("OK:AGV:PONG_FROM_ARM");
    return;
  }

  // 4. Si el brazo envía un comando de movimiento holonómico o de ruedas al chasis
  if (cmd.startsWith("AGV:D:") || cmd.startsWith("AGV:CFG:") || cmd == "AGV:RESET_ENC" || cmd.startsWith("AGV:W:")) {
    processAgvOrBridgeLine(cmd);
    Serial2.println("OK:AGV:EXEC");
    return;
  }

  // 5. Si no es comando para el AGV (es telemetría del brazo TEL:H:... o respuesta OK:..., ENC:..., etc.)
  // se reenvía a la PC vía ESP-NOW hacia el Maestro y por Serial USB local
  uint8_t msgType = cmd.startsWith("TEL:")
                        ? espnow_proto::kMsgTelLine
                        : espnow_proto::kMsgRespLine;
  sendToMaster(cmd, msgType);
  Serial.println(cmd);
}

void loop() {
  // 1. Procesar paquetes ESP-NOW entrantes desde Maestro_ESPNow
  espnow_proto::Packet pkt;
  int drained = 0;
  while (drained < 8 && espNowRxQueue.pop(pkt)) {
    drained++;
    if (pkt.msg_type == espnow_proto::kMsgCmdLine && !isDuplicatePacket(pkt, millis())) {
      String cmd(pkt.payload);
      processAgvOrBridgeLine(cmd);
    }
  }

  // 2. Permitir también pruebas locales directas por USB Serial en ESP32_A
  while (Serial.available() > 0) {
    char c = static_cast<char>(Serial.read());
    if (c == '\n' || c == '\r') {
      if (usbSerialBuf.length() > 0) {
        processAgvOrBridgeLine(usbSerialBuf);
        usbSerialBuf = "";
      }
    } else if (usbSerialBuf.length() < espnow_proto::kMaxPayload - 1) {
      usbSerialBuf += c;
    }
  }

  // 3. Puente e interlocución bidireccional UART2: procesar comandos del Brazo hacia el AGV, ESP-NOW o USB Serial
  while (Serial2.available() > 0) {
    char c = static_cast<char>(Serial2.read());
    if (c == '\n' || c == '\r') {
      if (armUartBuf.length() > 0) {
        processCommandFromArm(armUartBuf);
        armUartBuf = "";
      }
    } else if (armUartBuf.length() < espnow_proto::kMaxPayload - 1) {
      armUartBuf += c;
    }
  }

  // 4. Lazo de control de los 4 motores con encoders
  updateWheelsAndEncoders();

  // 5. Telemetría periódica del AGV hacia la PC cada 150 ms
  unsigned long nowMs = millis();
  if (nowMs - lastTelMillis >= TELEMETRY_PERIOD_MS) {
    lastTelMillis = nowMs;
    String tel = "TEL:AGV:PWM:";
    tel += String(appliedPwm[W_FL]) + "," + String(appliedPwm[W_FR]) + "," +
           String(appliedPwm[W_RL]) + "," + String(appliedPwm[W_RR]);
    tel += ":RPM:";
    tel += String((int)roundf(wheelRpm[W_FL])) + "," + String((int)roundf(wheelRpm[W_FR])) + "," +
           String((int)roundf(wheelRpm[W_RL])) + "," + String((int)roundf(wheelRpm[W_RR]));
    sendToMaster(tel, espnow_proto::kMsgTelLine);
    if (driveObserver.enabled) {
      uint32_t counts[NUM_WHEELS];
      noInterrupts();
      for (uint8_t i = 0; i < NUM_WHEELS; ++i) counts[i] = (uint32_t)wheelPulses[i];
      interrupts();
      diagnosticSnapshot = driveObserver.capture(nowMs, counts, targetPct, appliedPwm, trimPwm,
          PULSOS_POR_VUELTA, nowMs - lastDriveCmdMillis, espNowRxQueue.dropped(), diagnosticTxFailed, bootResetReason);
      diagnosticSnapshot.bootId = bootId;
      diagnosticSnapshot.limitPct = driveSettings.percent;
      diagnosticSnapshot.ceiling = driveSettings.ceiling();
      diagnosticSnapshot.rampMs = driveSettings.rampMs;
      diagnosticSnapshot.correction = driveSettings.correction;
      diagnosticSnapshot.ramping = driveRamp.active;
      diagnosticSnapshot.configChanged = driveObserver.takeConfigChange();
      for (int i = 0; i < NUM_WHEELS; ++i) {
        diagnosticSnapshot.requestedPwm[i] = wheelTest.active ? wheelTest.outputs[i] : requestedPwm[i];
      }
      diagnosticPart = 0;
    }
  }

  // Espaciar las partes sin delay ni esperas de respuesta; control se procesa primero.
  if (driveObserver.enabled && diagnosticPart < agv_diagnostics::kPartCount && nowMs - lastDiagnosticPartMs >= 8) {
    char line[espnow_proto::kMaxPayload];
    if (agv_diagnostics::format(diagnosticSnapshot, diagnosticPart, line, sizeof(line))) {
      if (!sendToMaster(String(line), espnow_proto::kMsgTelLine)) ++diagnosticTxFailed;
    } else {
      ++diagnosticTxFailed;
    }
    ++diagnosticPart;
    lastDiagnosticPartMs = nowMs;
  }
}
