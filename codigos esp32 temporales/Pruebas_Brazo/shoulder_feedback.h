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
// Filtrado reforzado anti-oscilación tolerante a señal magnética débil con auto-recuperación.
class Feedback {
 public:
  static constexpr unsigned Window = 5;
  static constexpr uint32_t MaxAgeMs = 500;       // Tolerante a micro-cortes de señal débil
  static constexpr unsigned BadStreakLimit = 25;  // ~100 ms continuos de falla real antes de pausar

  bool sample(float raw, bool linkOK, uint8_t magnet, uint32_t now, bool moving) {
    if (!linkOK || !isfinite(raw)) {
      return handleBadSample(Fault::I2C, now);
    }
    if (magnet == 0) {
      return handleBadSample(Fault::Missing, now);
    }

    raw = wrap360(raw);
    badStreak_ = 0;

    // Rechazar picos aislados sin bloquear el brazo ante vibración/ruido magnético.
    if (initialized_ && fabsf(delta(raw, lastRaw_)) > 12.0f) {
      if (++rejected_ < 8) {
        return false;
      }
      // Si el cambio grande persiste >= 8 muestras (~32 ms), re-anclar suavemente la ventana.
      resetWindow(raw);
    } else {
      rejected_ = 0;
    }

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
      const float diff = delta(median, filtered_);
      float alpha;
      if (moving) {
        alpha = 0.12f;   // Seguimiento suave sin amplificar ruido del imán
      } else if (fabsf(diff) < 0.35f) {
        alpha = 0.015f;  // Amortiguación fuerte en reposo contra vibración fina
      } else {
        alpha = 0.04f;   // Filtrado estacionario anti-oscilación
      }
      filtered_ = wrap360(filtered_ + alpha * diff);
    }
    ready_ = true;
    // Auto-recuperación automática para fallos transitorios de señal/bus
    if (fault_ == Fault::Missing || fault_ == Fault::I2C ||
        fault_ == Fault::Stale || fault_ == Fault::Jump) {
      fault_ = Fault::None;
    }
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

  void clearMotionFault() {
    if (fault_ == Fault::Divergence || fault_ == Fault::Stalled) {
      fault_ = Fault::None;
    }
  }

  bool rearm(uint32_t now) {
    if (!ready(now)) return false;
    fault_ = Fault::None;
    return true;
  }

 private:
  bool handleBadSample(Fault fault, uint32_t now) {
    if (badStreak_ < BadStreakLimit) ++badStreak_;
    if (ready_ && badStreak_ < BadStreakLimit && uint32_t(now - lastGoodMs_) <= MaxAgeMs) {
      // Micro-corte transitorio (señal débil): conservar último ángulo filtrado estable sin bloquear.
      return false;
    }
    invalidate(fault);
    return false;
  }

  void resetWindow(float raw) {
    for (unsigned i = 0; i < Window; ++i) samples_[i] = raw;
    count_ = Window;
    index_ = 0;
    rejected_ = 0;
  }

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
  unsigned count_ = 0, index_ = 0, rejected_ = 0, badStreak_ = 0;
  bool initialized_ = false, ready_ = false;
  Fault fault_ = Fault::None;
};

}  // namespace shoulder
