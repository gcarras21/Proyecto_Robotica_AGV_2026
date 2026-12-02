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
// Filtro continuo estable (mediana circular + EMA adaptativa) sin reseteos bruscos ni bloqueos.
class Feedback {
 public:
  static constexpr unsigned Window = 5;
  static constexpr uint32_t MaxAgeMs = 600;       // Margen amplio ante micro-cortes de señal débil
  static constexpr unsigned BadStreakLimit = 30;

  bool sample(float raw, bool linkOK, uint8_t magnet, uint32_t now, bool moving) {
    if (!linkOK || !isfinite(raw)) {
      if (badStreak_ < BadStreakLimit) ++badStreak_;
      return false;
    }
    if (magnet == 0) {
      if (badStreak_ < BadStreakLimit) ++badStreak_;
      return false;
    }

    raw = wrap360(raw);
    badStreak_ = 0;

    // Rechazar picos aislados imposibles (>15°) sin alterar el buffer ni reiniciar el filtro.
    if (initialized_ && fabsf(delta(raw, lastRaw_)) > 15.0f) {
      if (++rejected_ < 10) {
        return false;
      }
      rejected_ = 0;
    } else {
      rejected_ = 0;
    }

    lastRaw_ = raw;
    lastGoodMs_ = now;
    samples_[index_] = raw;
    index_ = (index_ + 1) % Window;
    if (count_ < Window) ++count_;

    // Antes de completar la primera ventana de 5 lecturas limpias, usar promedio EMA suave si ya había valor
    if (count_ < Window) {
      if (!initialized_) {
        filtered_ = raw;
      }
      return false;
    }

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
      const float diff = delta(median, filtered_);
      float alpha;
      if (moving) {
        alpha = 0.12f;  // Seguimiento suave y estable en movimiento
      } else if (fabsf(diff) < 0.35f) {
        alpha = 0.01f;  // Amortiguación máxima en reposo para evitar temblor
      } else {
        alpha = 0.03f;  // Filtrado estacionario muy estable para señal débil
      }
      filtered_ = wrap360(filtered_ + alpha * diff);
    }

    ready_ = true;
    fault_ = Fault::None;
    return true;
  }

  void tick(uint32_t now) {
    (void)now;
  }

  bool ready(uint32_t now) const {
    return ready_ && (badStreak_ < BadStreakLimit) && (uint32_t(now - lastGoodMs_) <= MaxAgeMs);
  }

  bool initialized() const { return initialized_; }

  bool motionAllowed(uint32_t now) const {
    (void)now;
    return initialized_ && fault_ == Fault::None;
  }

  float angle() const { return filtered_; }
  Fault fault() const { return fault_; }

  void trip(Fault fault) { fault_ = fault; }

  void clearMotionFault() { fault_ = Fault::None; }

  bool rearm(uint32_t now) {
    (void)now;
    fault_ = Fault::None;
    return initialized_;
  }

 private:
  float samples_[Window] = {};
  float filtered_ = 0.0f;
  float lastRaw_ = 0.0f;
  uint32_t lastGoodMs_ = 0;
  unsigned count_ = 0, index_ = 0, rejected_ = 0, badStreak_ = 0;
  bool initialized_ = false, ready_ = false;
  Fault fault_ = Fault::None;
};

}  // namespace shoulder
