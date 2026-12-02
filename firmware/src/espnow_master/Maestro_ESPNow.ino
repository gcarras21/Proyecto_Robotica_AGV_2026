/*
 * ======================================================================================
 * MAESTRO ESP-NOW (HUB USB <-> ESP-NOW EN ESP32 ESTÁNDAR)
 * Carpeta: codigos esp32 temporales/Maestro_ESPNow/
 * ======================================================================================
 * Puente transparente y no bloqueante entre la PC (main_qt.py / Monitor Serial a 115200)
 * y el ESP32 del Brazo (o futuro ESP32 Hub AGV en la placa) mediante ESP-NOW.
 *
 * Modos:
 *  - USE_UNICAST_MAC 0 (recomendado para pruebas): Broadcast FF:FF:FF:FF:FF:FF sin MACs.
 *  - USE_UNICAST_MAC 1 (opcional producción): reemplaza kRobotMac con la MAC del robot.
 */

#include <Arduino.h>
#include "espnow_protocol.h"

#define USE_UNICAST_MAC 0
#define LED_STATUS_PIN  2  // LED azul integrado en la mayoría de ESP32 DevKit

const uint8_t kBroadcastMac[6] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
// Opcional si activas USE_UNICAST_MAC = 1: coloca aquí la MAC real impresa por el ESP32 del robot
const uint8_t kRobotMac[6]     = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};

const uint8_t *kTargetMac = (USE_UNICAST_MAC ? kRobotMac : kBroadcastMac);

espnow_proto::RxQueue<24> rxQueue;
String serialBuffer = "";
uint16_t txSeq = 0;

volatile uint32_t txSendOk = 0;
volatile uint32_t txSendFail = 0;
uint32_t rxPacketCount = 0;
unsigned long lastRxLedMillis = 0;
bool ledState = false;

#if defined(ESP_ARDUINO_VERSION) && ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 0, 0)
void onDataRecv(const esp_now_recv_info_t *info, const uint8_t *incomingData, int len) {
  (void)info;
#else
void onDataRecv(const uint8_t *mac, const uint8_t *incomingData, int len) {
  (void)mac;
#endif
  espnow_proto::Packet pkt;
  if (!espnow_proto::isValidPacket(incomingData, len, pkt)) {
    return;
  }
  if (pkt.src_id == espnow_proto::kNodeMaster) {
    return;
  }
  if (pkt.dst_id != espnow_proto::kNodeMaster && pkt.dst_id != espnow_proto::kNodeBroadcast) {
    return;
  }
  rxQueue.push(pkt);
}

#if defined(ESP_ARDUINO_VERSION) && ESP_ARDUINO_VERSION >= ESP_ARDUINO_VERSION_VAL(3, 3, 0)
void onDataSent(const wifi_tx_info_t *txInfo, esp_now_send_status_t status) {
  (void)txInfo;
#else
void onDataSent(const uint8_t *macAddr, esp_now_send_status_t status) {
  (void)macAddr;
#endif
  if (status == ESP_NOW_SEND_SUCCESS) {
    txSendOk++;
  } else {
    txSendFail++;
  }
}

bool isCriticalDiscreteCommand(const String &cmd) {
  return cmd == "PING" ||
         cmd == "ENC" ||
         cmd == "STATUS" ||
         cmd == "STOP" ||
         cmd == "AGV:STOP" ||
         cmd == "AGV:PING" ||
         cmd == "AGV:RESET_ENC" ||
         cmd == "HOME" ||
         cmd == "SET_HOME" ||
         cmd == "SET_ZERO:1" ||
         cmd == "CALIB_HOME" ||
         cmd == "REARM_H" ||
         cmd.startsWith("INV_DIR") ||
         cmd.startsWith("STEP_EN:") ||
         cmd.startsWith("STEP_MODE:") ||
         cmd.startsWith("JOG_DEG:");
}

void sendCommandLine(const String &line) {
  const uint8_t dstId = line.startsWith("AGV:")
                            ? espnow_proto::kNodeAgv
                            : (USE_UNICAST_MAC ? espnow_proto::kNodeArm : espnow_proto::kNodeBroadcast);
  const uint16_t seq = ++txSeq;
  espnow_proto::Packet pkt = espnow_proto::makePacket(
      espnow_proto::kNodeMaster,
      dstId,
      espnow_proto::kMsgCmdLine,
      seq,
      line.c_str());

  esp_now_send(kTargetMac, reinterpret_cast<const uint8_t *>(&pkt), sizeof(pkt));

  // Los comandos discretos críticos se repiten 1 vez con el mismo seq para inmunidad en Broadcast.
  if (!USE_UNICAST_MAC && isCriticalDiscreteCommand(line)) {
    delay(2);
    esp_now_send(kTargetMac, reinterpret_cast<const uint8_t *>(&pkt), sizeof(pkt));
  }
}

void processLocalSerialLine(String &cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  if (cmd == "MASTER_MAC" || cmd == "MASTER_INFO") {
    Serial.print("MASTER:MAC:");
    Serial.print(WiFi.macAddress());
    Serial.print(":CH:");
    Serial.print(espnow_proto::kChannel);
    Serial.print(":MODE:");
    Serial.print(USE_UNICAST_MAC ? "UNICAST" : "BROADCAST");
    Serial.print(":TX_OK:");
    Serial.print(txSendOk);
    Serial.print(":TX_FAIL:");
    Serial.print(txSendFail);
    Serial.print(":RX:");
    Serial.print(rxPacketCount);
    Serial.print(":DROP:");
    Serial.println(rxQueue.dropped());
    return;
  }

  sendCommandLine(cmd);
}

void setup() {
  Serial.begin(115200);
  serialBuffer.reserve(espnow_proto::kMaxPayload + 16);

  pinMode(LED_STATUS_PIN, OUTPUT);
  digitalWrite(LED_STATUS_PIN, LOW);

  WiFi.mode(WIFI_STA);
  WiFi.disconnect();
  espnow_proto::lockChannel(espnow_proto::kChannel);

  if (esp_now_init() != ESP_OK) {
    Serial.println("ERR:MASTER:ESPNOW_INIT_FAILED");
    return;
  }

  esp_now_register_recv_cb(onDataRecv);
  esp_now_register_send_cb(onDataSent);

  if (!espnow_proto::ensurePeer(kTargetMac, espnow_proto::kChannel)) {
    Serial.println("ERR:MASTER:ESPNOW_PEER_FAILED");
    return;
  }

  Serial.print("[MAESTRO_ESPNOW] Listo | MAC=");
  Serial.print(WiFi.macAddress());
  Serial.print(" | Canal=");
  Serial.print(espnow_proto::kChannel);
  Serial.print(" | Modo=");
  Serial.println(USE_UNICAST_MAC ? "UNICAST" : "BROADCAST");
}

void loop() {
  // 1. Leer comandos entrantes desde la PC sin bloquear
  while (Serial.available() > 0) {
    char c = static_cast<char>(Serial.read());
    if (c == '\n' || c == '\r') {
      if (serialBuffer.length() > 0) {
        processLocalSerialLine(serialBuffer);
        serialBuffer = "";
      }
    } else if (serialBuffer.length() < espnow_proto::kMaxPayload - 1) {
      serialBuffer += c;
    }
  }

  // 2. Reenviar a la PC toda telemetría o respuesta recibida por ESP-NOW
  espnow_proto::Packet pkt;
  int drained = 0;
  while (drained < 12 && rxQueue.pop(pkt)) {
    drained++;
    rxPacketCount++;
    Serial.println(pkt.payload);
    ledState = true;
    lastRxLedMillis = millis();
    digitalWrite(LED_STATUS_PIN, HIGH);
  }

  if (ledState && (millis() - lastRxLedMillis >= 40UL)) {
    ledState = false;
    digitalWrite(LED_STATUS_PIN, LOW);
  }
}
