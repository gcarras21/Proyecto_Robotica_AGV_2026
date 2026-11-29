#pragma once

#include <Arduino.h>
#include <WiFi.h>
#include <esp_now.h>
#include "esp_wifi.h"
#include "esp_arduino_version.h"

namespace espnow_proto {

static constexpr uint8_t  kMagic   = 0xA5;
static constexpr uint8_t  kVersion = 1;
static constexpr uint8_t  kChannel = 1;

static constexpr uint8_t kNodeMaster    = 0;
static constexpr uint8_t kNodeAgv       = 1;
static constexpr uint8_t kNodeArm       = 2;
static constexpr uint8_t kNodeBroadcast = 255;

static constexpr uint8_t kMsgCmdLine    = 1;
static constexpr uint8_t kMsgTelLine    = 2;
static constexpr uint8_t kMsgRespLine   = 3;
static constexpr uint8_t kMsgHeartbeat  = 4;

static constexpr size_t kMaxPayload = 128;

typedef struct __attribute__((packed)) Packet {
  uint8_t  magic;
  uint8_t  version;
  uint8_t  src_id;
  uint8_t  dst_id;
  uint8_t  msg_type;
  uint16_t seq;
  uint8_t  len;
  char     payload[kMaxPayload];
} Packet;

static_assert(sizeof(Packet) <= 250, "ESP-NOW v1 payload limit is 250 bytes");

inline Packet makePacket(uint8_t srcId, uint8_t dstId, uint8_t msgType, uint16_t seq, const char *line) {
  Packet pkt;
  memset(&pkt, 0, sizeof(pkt));
  pkt.magic = kMagic;
  pkt.version = kVersion;
  pkt.src_id = srcId;
  pkt.dst_id = dstId;
  pkt.msg_type = msgType;
  pkt.seq = seq;
  if (line != nullptr) {
    size_t n = strnlen(line, kMaxPayload - 1);
    memcpy(pkt.payload, line, n);
    pkt.payload[n] = '\0';
    pkt.len = static_cast<uint8_t>(n);
  }
  return pkt;
}

inline bool isValidPacket(const uint8_t *data, int len, Packet &out) {
  if (data == nullptr || len != static_cast<int>(sizeof(Packet))) {
    return false;
  }
  memcpy(&out, data, sizeof(Packet));
  if (out.magic != kMagic || out.version != kVersion || out.len >= kMaxPayload) {
    return false;
  }
  out.payload[out.len] = '\0';
  return true;
}

template <size_t Capacity>
class RxQueue {
 public:
  bool push(const Packet &pkt) {
    portENTER_CRITICAL(&mux_);
    if (count_ >= Capacity) {
      ++dropped_;
      portEXIT_CRITICAL(&mux_);
      return false;
    }
    buffer_[tail_] = pkt;
    tail_ = (tail_ + 1) % Capacity;
    ++count_;
    portEXIT_CRITICAL(&mux_);
    return true;
  }

  bool pop(Packet &out) {
    portENTER_CRITICAL(&mux_);
    if (count_ == 0) {
      portEXIT_CRITICAL(&mux_);
      return false;
    }
    out = buffer_[head_];
    head_ = (head_ + 1) % Capacity;
    --count_;
    portEXIT_CRITICAL(&mux_);
    return true;
  }

  uint32_t dropped() const { return dropped_; }

 private:
  Packet buffer_[Capacity] = {};
  size_t head_ = 0;
  size_t tail_ = 0;
  size_t count_ = 0;
  volatile uint32_t dropped_ = 0;
  portMUX_TYPE mux_ = portMUX_INITIALIZER_UNLOCKED;
};

inline bool ensurePeer(const uint8_t *mac, uint8_t channel = kChannel) {
  if (esp_now_is_peer_exist(mac)) {
    return true;
  }
  esp_now_peer_info_t peerInfo;
  memset(&peerInfo, 0, sizeof(peerInfo));
  memcpy(peerInfo.peer_addr, mac, 6);
  peerInfo.channel = channel;
  peerInfo.encrypt = false;
  return esp_now_add_peer(&peerInfo) == ESP_OK;
}

inline void lockChannel(uint8_t channel = kChannel) {
  esp_wifi_set_promiscuous(true);
  esp_wifi_set_channel(channel, WIFI_SECOND_CHAN_NONE);
  esp_wifi_set_promiscuous(false);
}

}  // namespace espnow_proto
