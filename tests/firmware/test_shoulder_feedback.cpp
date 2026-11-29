#include "shoulder_feedback.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>


using shoulder::Feedback;
using shoulder::Fault;

static void prime(Feedback& feedback, float angle, uint32_t& now) {
  for (int i = 0; i < 5; ++i) {
    now += 4;
    feedback.sample(angle, true, 1, now, false);
  }
  assert(feedback.ready(now));
}

int main() {
  uint32_t now = 0;
  Feedback zero;
  prime(zero, 0, now);
  assert(zero.angle() == 0 && zero.motionAllowed(now));

  Feedback quiet;
  prime(quiet, 90, now);
  float squaredNoise = 0;
  for (int i = 0; i < 1000; ++i) {
    now += 4;
    quiet.sample(90 + (i % 2 ? 3.5f : -3.5f), true, 2, now, false);
    if (i > 100) squaredNoise += powf(quiet.angle() - 90, 2);
  }
  const float rms = sqrtf(squaredNoise / 899);
  assert(rms < 0.2f);  // Reducir oscilación ±3.5°, sin inventar señal ausente.
  assert(quiet.motionAllowed(now));
  printf("Stationary noise RMS: %.4f deg\n", rms);

  Feedback wrap;
  prime(wrap, 359.8f, now);
  for (int i = 0; i < 100; ++i) {
    now += 4;
    wrap.sample(i % 2 ? 0.2f : 359.8f, true, 1, now, false);
    assert(fabsf(shoulder::delta(wrap.angle(), 0)) < 0.5f);
  }

  Feedback moving;
  prime(moving, 45, now);
  float actual = 45;
  for (int i = 0; i < 250; ++i) {
    now += 4;
    actual += 0.2f;  // 50°/s: conservar seguimiento durante el movimiento.
    moving.sample(actual, true, 1, now, true);
    assert(moving.motionAllowed(now));
  }
  assert(fabsf(moving.angle() - actual) < 2.0f);

  Feedback spike;
  prime(spike, 90, now);
  for (int i = 0; i < 4; ++i) {
    now += 4;
    assert(!spike.sample(170, true, 1, now, false));
    assert(spike.motionAllowed(now) && spike.angle() == 90);
  }
  now += 4;
  spike.sample(90, true, 1, now, false);
  assert(spike.motionAllowed(now));
  for (int i = 0; i < 8; ++i) {
    now += 4;
    spike.sample(170, true, 1, now, false);
  }
  assert(spike.ready(now) && spike.motionAllowed(now));

  Feedback lost;
  prime(lost, 123, now);
  // Micro-cortes breves de imán débil (< BadStreakLimit) no deben desconectar el hombro.
  for (int i = 0; i < 5; ++i) {
    now += 4;
    lost.sample(0, true, 0, now, false);
    assert(lost.ready(now) && lost.motionAllowed(now));
    assert(lost.angle() == 123);
  }
  // Pérdida sostenida (>= BadStreakLimit) sí detiene pasos de forma segura.
  for (int i = 0; i < 25; ++i) {
    now += 4;
    lost.sample(0, true, 0, now, false);
  }
  assert(!lost.ready(now) && !lost.motionAllowed(now));
  assert(lost.angle() == 123 && lost.fault() == Fault::Missing);
  assert(!lost.rearm(now));
  // Auto-recuperación al volver señal estable sin requerir rearme manual.
  prime(lost, 125, now);
  assert(lost.ready(now) && lost.motionAllowed(now) && lost.fault() == Fault::None);

  for (int i = 0; i < 25; ++i) {
    now += 4;
    lost.sample(0, false, 0, now, false);
  }
  assert(lost.fault() == Fault::I2C && !lost.motionAllowed(now));
  prime(lost, 125, now);
  assert(lost.motionAllowed(now) && lost.fault() == Fault::None);

  Feedback stale;
  prime(stale, 90, now);
  now += 501;
  stale.tick(now);
  assert(!stale.ready(now) && stale.fault() == Fault::Stale);
  prime(stale, 91, now);
  assert(stale.motionAllowed(now) && stale.fault() == Fault::None);

  Feedback latched;
  prime(latched, 90, now);
  const Fault retainedFaults[] = {Fault::Stalled, Fault::Divergence};
  for (Fault fault : retainedFaults) {
    latched.trip(fault);
    for (int i = 0; i < 10; ++i) {
      now += 4;
      latched.sample(90, true, 1, now, false);
      assert(latched.ready(now) && !latched.motionAllowed(now));
    }
    latched.clearMotionFault();
    assert(latched.motionAllowed(now));
  }

  Feedback rollover;
  now = UINT32_MAX - 8;
  prime(rollover, 90, now);
  now += 300;
  rollover.tick(now);
  assert(rollover.motionAllowed(now));
  now += 201;
  rollover.tick(now);
  assert(!rollover.motionAllowed(now));

  Feedback invalid;
  now += 4;
  invalid.sample(NAN, true, 1, now, false);
  assert(!invalid.ready(now));
  puts("C++ shoulder feedback checks passed");
}
