#include <assert.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include "mecanum_control.h"

static int applied[4] = {0, 0, 0, 0};
static int writes = 0;
static void capture(uint8_t wheel, int pwm) {
  applied[wheel] = pwm;
  ++writes;
}

int main() {
  using namespace mecanum_control;
  float target[4];
  int trim[4] = {0, 0, 0, 0};
  mix(100, 0, 0, target);
  applyTargets(target, trim, 55, 255, capture);
  assert(writes == 4);
  for (int pwm : applied) assert(pwm == 255);

  // Reversa y paro se aplican en la misma llamada, sin tick de encoder.
  mix(-100, 0, 0, target);
  applyTargets(target, trim, 55, 255, capture);
  for (int pwm : applied) assert(pwm == -255);
  mix(0, 0, 0, target);
  applyTargets(target, trim, 55, 255, capture);
  for (int pwm : applied) assert(pwm == 0);

  mix(0, 100, 0, target);
  assert(target[0] == -100 && target[1] == 100 && target[2] == 100 && target[3] == -100);
  mix(0, 0, 100, target);
  assert(target[0] == -100 && target[1] == 100 && target[2] == -100 && target[3] == 100);
  mix(100, -100, 0, target);
  applyTargets(target, trim, 55, 255, capture);
  assert(applied[0] == 255 && applied[1] == 0 && applied[2] == 0 && applied[3] == 255);
  assert(resetTrim(50, -50) && resetTrim(-50, 50) && resetTrim(50, 0));
  assert(!resetTrim(50, 60) && !resetTrim(-50, -60));
  assert(pwmForTarget(2, 45, 55, 255) == 0);
  assert(pwmForTarget(3, -45, 55, 255) == 55);
  assert(pwmForTarget(-100, 45, 55, 255) == -255);
  mix(NAN, 10, 10, target);
  for (float value : target) assert(value == 0);

  WheelTest pulse;
  assert(pulse.start(2, 120, 1000));
  pulse.apply(capture);
  assert(applied[0] == 0 && applied[1] == 0 && applied[2] == 120 && applied[3] == 0);
  assert(pulse.active && !pulse.expired(1080, 750)); // No se corta a los 80 ms.
  assert(!pulse.expired(1749, 750) && pulse.expired(1750, 750));
  assert(pulse.start(4, -300, 0xfffffff0u));
  pulse.apply(capture);
  for (int pwm : applied) assert(pwm == -255);
  assert(!pulse.expired(0x10u, 750));
  assert(pulse.expired(0x300u, 750)); // millis() puede desbordarse.
  pulse.stop();
  pulse.apply(capture);
  for (int pwm : applied) assert(pwm == 0);
  assert(!pulse.active && !pulse.start(7, 120, 0));

  // Oráculo cruzado: Python compara la mezcla del receptor real en 343 casos.
  const float values[] = {-100, -50, -3, 0, 3, 50, 100};
  for (float vx : values) for (float vy : values) for (float w : values) {
    mix(vx, vy, w, target);
    printf("MIX,%g,%g,%g,%.7g,%.7g,%.7g,%.7g\n", vx, vy, w,
           target[0], target[1], target[2], target[3]);
  }
  puts("C++ mecanum control checks passed");
}
