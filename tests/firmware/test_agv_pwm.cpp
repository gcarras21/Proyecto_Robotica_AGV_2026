#include <assert.h>
#include <limits.h>
#include <stdio.h>
#include "agv_drive_pwm.h"

using namespace agv_drive_pwm;

static Settings motorSettings;
static int applied[4];

static void writeWheel(uint8_t wheel, int pwm) {
  applied[wheel] = motorSettings.clampDuty(pwm);
}

static void testCeilingsAndTrim() {
  int raw[4];
  float limited[4];
  const float pct[] = {100, 50, -50, 0};
  const int noTrim[4] = {};
  const int trim[] = {45, -45, 45, 45};
  const int percentages[] = {0, 10, 60, 100};
  for (int percent : percentages) {
    motorSettings.percent = percent;
    const int ceiling = motorSettings.ceiling();
    driveTargets(pct, noTrim, ceiling, raw, limited);
    assert(raw[0] == ceiling && raw[3] == 0);
    if (ceiling > 0) assert(raw[1] > 0 && raw[1] < raw[0] && raw[2] == -raw[1]);
    driveTargets(pct, trim, ceiling, raw, limited);
    assert(fabsf(limited[0] - ceiling) < 0.001f && limited[3] == 0);
    for (int i = 0; i < 4; ++i) assert(abs((int)roundf(limited[i])) <= ceiling);
    if (ceiling > 0) assert(fabsf(limited[2] / limited[0] - (float)raw[2] / raw[0]) < 0.0001f);
  }
  const long noisy[] = {LONG_MAX, 0, 1, 0};
  int correction[4] = {};
  correctEncoders(pct, noisy, correction);
  assert(correction[0] == -45 && correction[1] == 45 && correction[2] == 45 && correction[3] == 0);
}

static void testRamp() {
  Settings settings;
  Ramp ramp;
  const float full[4] = {153, 76.5f, -153, -76.5f};
  const float reverse[4] = {-153, -76.5f, 153, 76.5f};
  ramp.reset(0);
  assert(!ramp.step(4, full, settings));
  for (uint32_t now = 5; now <= 600; now += 5) {
    assert(ramp.step(now, full, settings));
    assert(fabsf(ramp.output[0] - 153.0f * now / 600) < 0.01f);
    assert(fabsf(ramp.output[1] * 2 - ramp.output[0]) < 0.01f);
  }
  assert(!ramp.active);
  for (uint32_t now = 605; now < 1200; now += 5) {
    assert(ramp.step(now, reverse, settings));
    assert(ramp.output[0] > 0);
  }
  ramp.step(1200, reverse, settings);
  assert(ramp.output[0] == 0);
  ramp.step(1205, reverse, settings);
  assert(ramp.output[0] < 0);
  ramp.reset(1210);
  assert(!ramp.active && peakMagnitude(ramp.output) == 0);
  const float stopped[4] = {};
  ramp.step(1250, stopped, settings);
  assert(!ramp.active && peakMagnitude(ramp.output) == 0);
  ramp.step(1300, full, settings);
  assert(fabsf(ramp.output[0] - 5.1f) < 0.001f); // 50 ms de pausa se limitan a 20 ms.
  for (uint32_t now = 1305; now <= 1950; now += 5) ramp.step(now, full, settings);
  settings.percent = 10;
  limitTogether(ramp.output, settings.ceiling());
  assert((int)roundf(ramp.output[0]) == 26 && (int)roundf(ramp.output[2]) == -26);
}

int main() {
  assert(motorSettings.ceiling() == 153);
  assert(parseSettings("100,600,0", motorSettings));
  assert(motorSettings.ceiling() == 255 && !motorSettings.correction);
  const char *invalid[] = {"101,600,1", "60,0,1", "60,65536,1", "60,600,2",
                           "60,600,1,2", "60,600", "-1,600,1", "60,600,1x", "999999999999999999,600,1"};
  for (const char *line : invalid) assert(!parseSettings(line, motorSettings));
  assert(motorSettings.percent == 100 && !motorSettings.correction);
  testCeilingsAndTrim();
  testRamp();
  assert(parseSettings("10,600,1", motorSettings));
  mecanum_control::WheelTest pulse;
  assert(pulse.start(3, -200, 100));
  pulse.apply(writeWheel);
  assert(applied[0] == 0 && applied[3] == -26 && !pulse.expired(849, 750));
  assert(pulse.expired(850, 750));
  motorSettings.percent = 0;
  pulse.apply(writeWheel);
  assert(applied[3] == 0);
  puts("C++ AGV PWM checks passed");
}
