#pragma once
#include <math.h>
#include <stdint.h>

namespace shoulder {

inline float wrap360(float angle) {
  angle = fmodf(angle, 360.0f);
  return angle < 0 ? angle + 360.0f : angle;
}

inline float delta(float angle, float reference) {
  return wrap360(angle - reference + 180.0f) - 180.0f;
}

enum class Fault { None, Missing, I2C, Stale, Jump, Divergence, Stalled };

inline const char* faultName(Fault fault) {
  switch (fault) {
    case Fault::None: return "NONE";
    case Fault::Missing: return "NO_MAGNET";
    case Fault::I2C: return "I2C";
    case Fault::Stale: return "STALE";
    case Fault::Jump: return "JUMP";
    case Fault::Divergence: return "DIVERGENCE";
    case Fault::Stalled: return "STALLED";
  }
  return "UNKNOWN";
}

// Sin dependencias Arduino: la misma implementación se prueba en el PC.
class Feedback {
 public:
  static constexpr unsigned Window = 5;
  static constexpr uint32_t MaxAgeMs = 100;

  bool sample(float raw, bool linkOK, uint8_t magnet, uint32_t now, bool moving) {
    if (!linkOK || !isfinite(raw)) {
      invalidate(Fault::I2C);
      return false;
    }
    if (magnet == 0) {
      invalidate(Fault::Missing);
      return false;
    }
    raw = wrap360(raw);
    // Una muestra aislada imposible no debe arrastrar al filtro ni al motor.
    if (initialized_ && fabsf(delta(raw, lastRaw_)) > 12.0f) {
      if (++rejected_ >= 3 || uint32_t(now - lastGoodMs_) > MaxAgeMs) {
        invalidate(Fault::Jump);
      }
      return false;
    }
    rejected_ = 0;
    lastRaw_ = raw;
    lastGoodMs_ = now;
    samples_[index_] = raw;
    index_ = (index_ + 1) % Window;
    if (count_ < Window) ++count_;
    if (count_ < Window) return false;

    float sorted[Window];
    const float reference = initialized_ ? filtered_ : raw;
    for (unsigned i = 0; i < Window; ++i) sorted[i] = delta(samples_[i], reference);
    for (unsigned i = 1; i < Window; ++i) {
      float value = sorted[i];
      unsigned j = i;
      while (j > 0 && sorted[j-1] > value) {
        sorted[j] = sorted[j-1];
        --j;
      }
      sorted[j] = value;
    }
    const float median = wrap360(reference + sorted[Window/2]);
    if (!initialized_) {
      filtered_ = median;
      initialized_ = true;
    } else {
      const float alpha = moving ? 0.18f : 0.04f;
      filtered_ = wrap360(filtered_ + alpha * delta(median, filtered_));
    }
    ready_ = true;
    return true;
  }

  void tick(uint32_t now) {
    if (ready_ && uint32_t(now - lastGoodMs_) > MaxAgeMs) invalidate(Fault::Stale);
  }

  bool ready(uint32_t now) const {
    return ready_ && uint32_t(now - lastGoodMs_) <= MaxAgeMs;
  }

  bool motionAllowed(uint32_t now) const { return ready(now) && fault_ == Fault::None; }
  float angle() const { return filtered_; }
  Fault fault() const { return fault_; }

  void trip(Fault fault) { fault_ = fault; }

  bool rearm(uint32_t now) {
    if (!ready(now)) return false;
    fault_ = Fault::None;
    return true;
  }

 private:
  void invalidate(Fault fault) {
    fault_ = fault;
    ready_ = initialized_ = false;
    count_ = index_ = rejected_ = 0;
    // Se conserva el último ángulo, marcado como inválido; nunca inventar 90°.
  }

  float samples_[Window] = {};
  float filtered_ = 0.0f;
  float lastRaw_ = 0.0f;
  uint32_t lastGoodMs_ = 0;
  unsigned count_ = 0, index_ = 0, rejected_ = 0;
  bool initialized_ = false, ready_ = false;
  Fault fault_ = Fault::None;
};

}  // namespace shoulder
