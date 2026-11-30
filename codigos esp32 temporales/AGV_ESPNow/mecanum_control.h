#pragma once

// Mezcla lógica independiente de Arduino: orden FL, FR, RL, RR, rodillos en X.
// Las inversiones eléctricas se aplican DESPUÉS, una sola vez, en setWheelSigned.
#include <math.h>
#include <stdint.h>

namespace mecanum_control {

constexpr uint8_t kWheelCount = 4;
constexpr float kDeadbandPct = 3.0f;

inline float clampPercent(float value) {
  return fmaxf(-100.0f, fminf(100.0f, value));
}

inline void mix(float vx, float vy, float w, float out[kWheelCount], bool invertStrafe = false) {
  if (!isfinite(vx) || !isfinite(vy) || !isfinite(w)) {
    vx = vy = w = 0.0f;
  }
  vx = clampPercent(vx);
  vy = clampPercent(vy) * (invertStrafe ? -1.0f : 1.0f);
  w = clampPercent(w);
  out[0] = vx - vy - w;
  out[1] = vx + vy + w;
  out[2] = vx + vy - w;
  out[3] = vx - vy + w;
  float peak = 100.0f;
  for (uint8_t i = 0; i < kWheelCount; ++i) peak = fmaxf(peak, fabsf(out[i]));
  for (uint8_t i = 0; i < kWheelCount; ++i) {
    out[i] *= 100.0f / peak;
    if (fabsf(out[i]) < kDeadbandPct) out[i] = 0.0f;
  }
}

inline bool resetTrim(float previous, float next) {
  return next == 0.0f || ((next > 0.0f) != (previous > 0.0f));
}

inline int pwmForTarget(float pct, int trim, int minimum, int maximum) {
  if (!isfinite(pct) || fabsf(pct) < kDeadbandPct) return 0;
  const float mag = fminf(100.0f, fabsf(pct));
  const int base = (int)roundf(minimum + (mag - kDeadbandPct) /
                             (100.0f - kDeadbandPct) * (maximum - minimum));
  const int corrected = base + trim;
  const int duty = corrected < minimum ? minimum : (corrected > maximum ? maximum : corrected);
  return pct > 0.0f ? duty : -duty;
}

// Se usa al recibir cada orden, sin esperar al periodo de encoders de 80 ms.
inline void applyTargets(const float pct[kWheelCount], const int trim[kWheelCount],
                         int minimum, int maximum, void (*write)(uint8_t, int)) {
  for (uint8_t i = 0; i < kWheelCount; ++i) {
    write(i, pwmForTarget(pct[i], trim[i], minimum, maximum));
  }
}

// Pulso de diagnóstico separado del regulador. 4 significa todas las ruedas.
struct WheelTest {
  bool active = false;
  uint32_t startedAt = 0;
  int outputs[kWheelCount] = {0, 0, 0, 0};

  void stop() {
    active = false;
    for (uint8_t i = 0; i < kWheelCount; ++i) outputs[i] = 0;
  }

  bool start(int wheel, int pwm, uint32_t now) {
    stop();
    if (wheel < 0 || wheel > kWheelCount) return false;
    pwm = pwm < -255 ? -255 : (pwm > 255 ? 255 : pwm);
    for (uint8_t i = 0; i < kWheelCount; ++i) {
      if (wheel == kWheelCount || wheel == i) outputs[i] = pwm;
    }
    startedAt = now;
    active = pwm != 0;
    return true;
  }

  bool expired(uint32_t now, uint32_t duration) const {
    return active && (uint32_t)(now - startedAt) >= duration;
  }

  void apply(void (*write)(uint8_t, int)) const {
    for (uint8_t i = 0; i < kWheelCount; ++i) write(i, outputs[i]);
  }
};

}  // namespace mecanum_control
