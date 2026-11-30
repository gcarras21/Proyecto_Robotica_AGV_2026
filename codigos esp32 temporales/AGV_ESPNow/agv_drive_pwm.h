#pragma once

#include <stdlib.h>
#include "mecanum_control.h"

namespace agv_drive_pwm {

constexpr int kFullDuty = 255;
constexpr int kNominalMinimum = 55;
constexpr uint32_t kStepMs = 5;
constexpr uint32_t kMaxStepMs = 20;

struct Settings {
  uint8_t percent = 60;
  uint16_t rampMs = 600;
  bool correction = true;

  int ceiling() const { return (percent * kFullDuty + 50) / 100; }

  int clampDuty(int duty) const {
    const int limit = ceiling();
    return duty > limit ? limit : (duty < -limit ? -limit : duty);
  }
};

// Validate the whole frame before changing any setting.
inline bool parseSettings(const char *value, Settings &out) {
  unsigned fields[3] = {};
  for (int i = 0; i < 3; ++i) {
    if (*value < '0' || *value > '9') return false;
    while (*value >= '0' && *value <= '9') {
      fields[i] = fields[i] * 10 + (*value++ - '0');
      if (fields[i] > 65535) return false;
    }
    if (*value++ != (i < 2 ? ',' : '\0')) return false;
  }
  if (fields[0] > 100 || fields[1] == 0 || fields[2] > 1) return false;
  out.percent = fields[0];
  out.rampMs = fields[1];
  out.correction = fields[2] != 0;
  return true;
}

inline float peakMagnitude(const float values[4]) {
  float peak = 0;
  for (int i = 0; i < 4; ++i) peak = fmaxf(peak, fabsf(values[i]));
  return peak;
}

inline void limitTogether(float values[4], int ceiling) {
  const float peak = peakMagnitude(values);
  if (peak <= ceiling) return;
  const float scale = ceiling / peak;
  for (int i = 0; i < 4; ++i) values[i] *= scale;
}

// Raw PWM is signed, after trim and the minimum, before the shared ceiling.
inline void driveTargets(const float pct[4], const int trim[4], int ceiling,
                         int raw[4], float limited[4]) {
  // Reserve part of a low ceiling for proportional response across the trigger.
  const int minimum = ceiling / 2 < kNominalMinimum ? ceiling / 2 : kNominalMinimum;
  for (int i = 0; i < 4; ++i) {
    const int base = mecanum_control::pwmForTarget(pct[i], 0, minimum, ceiling);
    const int magnitude = (int)fmaxf(minimum, abs(base) + trim[i]);
    const bool moving = isfinite(pct[i]) && fabsf(pct[i]) >= mecanum_control::kDeadbandPct;
    raw[i] = moving ? (pct[i] > 0 ? magnitude : -magnitude) : 0;
    limited[i] = raw[i];
  }
  limitTogether(limited, ceiling);
}

inline void correctEncoders(const float pct[4], const long pulses[4], int trim[4]) {
  float sum = 0;
  int count = 0;
  for (int i = 0; i < 4; ++i) {
    const float ratio = fabsf(pct[i]) / 100.0f;
    if (ratio >= 0.25f && pulses[i] > 0) {
      sum += pulses[i] / ratio;
      ++count;
    }
  }
  const float average = count >= 2 ? sum / count : 0;
  for (int i = 0; i < 4; ++i) {
    const float ratio = fabsf(pct[i]) / 100.0f;
    if (pct[i] == 0 || count == 0) {
      trim[i] = 0;
    } else if (average >= 1.0f && ratio >= 0.25f) {
      const float next = 0.65f * trim[i] + 1.6f * (average * ratio - pulses[i]);
      trim[i] = (int)roundf(fmaxf(-45, fminf(45, next)));
    }
  }
}

struct Ramp {
  float output[4] = {};
  uint32_t updatedAt = 0;
  bool active = false;

  void reset(uint32_t now) {
    for (int i = 0; i < 4; ++i) output[i] = 0;
    updatedAt = now;
    active = false;
  }

  bool step(uint32_t now, const float target[4], const Settings &settings) {
    const uint32_t elapsed = now - updatedAt;
    if (elapsed < kStepMs) return false;
    updatedAt = now;
    const uint32_t dt = elapsed > kMaxStepMs ? kMaxStepMs : elapsed;
    const float maxChange = (float)settings.ceiling() * dt / settings.rampMs;
    float destination[4];
    float delta[4];
    for (int i = 0; i < 4; ++i) {
      destination[i] = output[i] * target[i] < 0 ? 0.0f : target[i];
      delta[i] = destination[i] - output[i];
    }
    const float peak = peakMagnitude(delta);
    const float fraction = peak - maxChange > 0.0001f ? maxChange / peak : 1.0f;
    active = false;
    for (int i = 0; i < 4; ++i) {
      output[i] = fraction == 1.0f ? destination[i] : output[i] + delta[i] * fraction;
      active |= output[i] != target[i];
    }
    return true;
  }
};

}  // namespace agv_drive_pwm
