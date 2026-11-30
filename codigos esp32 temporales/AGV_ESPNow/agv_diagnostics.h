#pragma once

// Observador sin acceso a GPIO, PWM ni funciones de paro.
#include <math.h>
#include <stdint.h>
#include <stdio.h>

namespace agv_diagnostics {

enum Mode { kDrive = 0, kWheelTest = 1, kExistingLinkStop = 2, kManualStop = 3, kBoot = 4 };

struct Snapshot {
  uint32_t sequence = 0, ms = 0, commandId = 0, age = 0, changes = 0, dt = 0;
  uint32_t pulses[4] = {0, 0, 0, 0};
  uint32_t rxDropped = 0, txFailed = 0;
  uint16_t cpr = 20;
  uint8_t mode = kBoot, resetReason = 0;
  int axes10[3] = {0, 0, 0};
  int target10[4] = {0, 0, 0, 0};
  int pwm[4] = {0, 0, 0, 0}, trim[4] = {0, 0, 0, 0};
};

struct Observer {
  bool enabled = false, baselineValid = false;
  uint32_t sequence = 0, commandId = 0, changes = 0, previousMs = 0;
  uint32_t previousPulses[4] = {0, 0, 0, 0};
  float axes[3] = {0, 0, 0};
  uint8_t mode = kBoot;

  void enable(bool value) {
    enabled = value;
    baselineValid = false;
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

// Tres partes con el mismo número de muestra; cada línea cabe en payload[128].
// No se envía una línea truncada. El receptor PC une las partes por sequence.
inline bool format(const Snapshot &s, int part, char *out, size_t capacity) {
  int n = -1;
  if (part == 0) {
    n = snprintf(out, capacity, "TEL:AGV:D2:C:%lu,%lu,%lu,%lu,%lu,%u,%d,%d,%d,%lu,%lu,%u",
                 (unsigned long)s.sequence, (unsigned long)s.ms, (unsigned long)s.commandId,
                 (unsigned long)s.age, (unsigned long)s.changes, (unsigned)s.mode,
                 s.axes10[0], s.axes10[1], s.axes10[2], (unsigned long)s.rxDropped,
                 (unsigned long)s.txFailed, (unsigned)s.resetReason);
  } else if (part == 1) {
    n = snprintf(out, capacity, "TEL:AGV:D2:W:%lu,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d",
                 (unsigned long)s.sequence, s.target10[0], s.target10[1], s.target10[2], s.target10[3],
                 s.pwm[0], s.pwm[1], s.pwm[2], s.pwm[3], s.trim[0], s.trim[1], s.trim[2], s.trim[3]);
  } else if (part == 2) {
    n = snprintf(out, capacity, "TEL:AGV:D2:E:%lu,%lu,%u,%lu,%lu,%lu,%lu",
                 (unsigned long)s.sequence, (unsigned long)s.dt, (unsigned)s.cpr,
                 (unsigned long)s.pulses[0], (unsigned long)s.pulses[1],
                 (unsigned long)s.pulses[2], (unsigned long)s.pulses[3]);
  }
  return n >= 0 && (size_t)n < capacity;
}

}  // namespace agv_diagnostics
