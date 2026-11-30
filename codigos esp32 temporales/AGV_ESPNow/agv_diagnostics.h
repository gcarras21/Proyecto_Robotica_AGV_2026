#pragma once

// Observador sin acceso a GPIO, PWM ni funciones de paro.
#include <math.h>
#include <stdint.h>
#include <stdio.h>

namespace agv_diagnostics {

constexpr int kPartCount = 4;

enum Mode { kDrive = 0, kWheelTest = 1, kExistingLinkStop = 2, kManualStop = 3, kBoot = 4 };

struct Snapshot {
  uint32_t sequence = 0, ms = 0, commandId = 0, age = 0, changes = 0, dt = 0;
  uint32_t pulses[4] = {0, 0, 0, 0};
  uint32_t rxDropped = 0, txFailed = 0;
  uint16_t cpr = 20;
  uint8_t mode = kBoot, resetReason = 0;
  int axes10[3] = {0, 0, 0};
  int target10[4] = {0, 0, 0, 0};
  uint32_t bootId = 0;
  uint16_t rampMs = 0, ceiling = 0;
  uint8_t limitPct = 0;
  bool correction = false, ramping = false, configChanged = false;
  int requestedPwm[4] = {};
  int pwm[4] = {0, 0, 0, 0}, trim[4] = {0, 0, 0, 0};
};

struct Observer {
  bool enabled = false, baselineValid = false, configChanged = false;

  bool takeConfigChange() {
    const bool changed = configChanged;
    configChanged = false;
    return changed;
  }
  uint32_t sequence = 0, commandId = 0, changes = 0, previousMs = 0;
  uint32_t previousPulses[4] = {0, 0, 0, 0};
  float axes[3] = {0, 0, 0};
  uint8_t mode = kBoot;

  void enable(bool value) {
    enabled = value;
    baselineValid = false;
    configChanged = false;
    changes = 0;
  }

  void command(uint32_t id, float vx, float vy, float w, uint8_t nextMode = kDrive) {
    if (axes[0] != vx || axes[1] != vy || axes[2] != w || mode != nextMode) ++changes;
    axes[0] = vx; axes[1] = vy; axes[2] = w;
    commandId = id;
    mode = nextMode;
  }

  Snapshot capture(uint32_t now, const uint32_t counts[4], const float target[4],
                   const int applied[4], const int correction[4], uint16_t cpr,
                   uint32_t commandAge, uint32_t rxDropped, uint32_t txFailed, uint8_t resetReason) {
    Snapshot out;
    out.sequence = ++sequence;
    out.ms = now; out.commandId = commandId; out.age = commandAge;
    out.changes = changes; out.mode = mode; out.cpr = cpr;
    out.rxDropped = rxDropped; out.txFailed = txFailed; out.resetReason = resetReason;
    out.dt = baselineValid ? (uint32_t)(now - previousMs) : 0;
    for (int i = 0; i < 3; ++i) out.axes10[i] = (int)roundf(axes[i] * 10);
    for (int i = 0; i < 4; ++i) {
      out.pulses[i] = baselineValid ? (uint32_t)(counts[i] - previousPulses[i]) : 0;
      previousPulses[i] = counts[i];
      out.target10[i] = (int)roundf(target[i] * 10);
      out.pwm[i] = applied[i]; out.trim[i] = correction[i];
    }
    previousMs = now; baselineValid = true; changes = 0;
    return out;
  }
};

// Cada parte incluye el arranque y la secuencia para poder reunirlas aunque se reordenen.
inline bool format(const Snapshot &s, int part, char *out, size_t capacity) {
  const unsigned long seq = s.sequence;
  const unsigned long boot = s.bootId;
  int n = -1;
  if (part == 0) {
    n = snprintf(out, capacity, "TEL:AGV:D3:C:%lu,%lu,%lu,%lu,%lu,%lu,%u,%d,%d,%d,%lu,%lu,%u",
                 seq, boot, (unsigned long)s.ms, (unsigned long)s.commandId,
                 (unsigned long)s.age, (unsigned long)s.changes, (unsigned)s.mode,
                 s.axes10[0], s.axes10[1], s.axes10[2], (unsigned long)s.rxDropped,
                 (unsigned long)s.txFailed, (unsigned)s.resetReason);
  } else if (part == 1) {
    n = snprintf(out, capacity, "TEL:AGV:D3:W:%lu,%lu,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d",
                 seq, boot, s.target10[0], s.target10[1], s.target10[2], s.target10[3],
                 s.pwm[0], s.pwm[1], s.pwm[2], s.pwm[3], s.trim[0], s.trim[1], s.trim[2], s.trim[3]);
  } else if (part == 2) {
    n = snprintf(out, capacity, "TEL:AGV:D3:E:%lu,%lu,%lu,%u,%lu,%lu,%lu,%lu",
                 seq, boot, (unsigned long)s.dt, (unsigned)s.cpr,
                 (unsigned long)s.pulses[0], (unsigned long)s.pulses[1],
                 (unsigned long)s.pulses[2], (unsigned long)s.pulses[3]);
  } else if (part == 3) {
    n = snprintf(out, capacity, "TEL:AGV:D3:Q:%lu,%lu,%u,%u,%u,%u,%u,%u,%d,%d,%d,%d",
                 seq, boot, (unsigned)s.limitPct, (unsigned)s.ceiling, (unsigned)s.rampMs,
                 (unsigned)s.correction, (unsigned)s.ramping, (unsigned)s.configChanged,
                 s.requestedPwm[0], s.requestedPwm[1], s.requestedPwm[2], s.requestedPwm[3]);
  }
  return n >= 0 && (size_t)n < capacity;
}

}  // namespace agv_diagnostics
