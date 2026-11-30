#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include "agv_diagnostics.h"

int main() {
  using namespace agv_diagnostics;
  Observer observer;
  uint32_t counts[4] = {0xfffffffdu, 10, 20, 30};
  float target[4] = {100, -50, 25, 0};
  int pwm[4] = {255, -152, 100, 0}, trim[4] = {1, -2, 3, 0};
  observer.enable(true);
  observer.command(4294967290u, 100, 0, 0);
  Snapshot first = observer.capture(0xfffffff0u, counts, target, pwm, trim, 20, 10, 0, 0, 9);
  assert(first.dt == 0 && first.pulses[0] == 0 && first.changes == 1);
  observer.command(4294967291u, 100, 0, 0); // Heartbeat, no cambio de movimiento.
  counts[0] = 2; counts[1] = 13;
  Snapshot next = observer.capture(0x86u, counts, target, pwm, trim, 20, 15, 2, 1, 9);
  assert(next.dt == 150 && next.pulses[0] == 5 && next.pulses[1] == 3);
  assert(next.commandId == 4294967291u && next.changes == 0);
  assert(next.target10[0] == 1000 && next.pwm[1] == -152 && next.trim[2] == 3);
  assert(counts[0] == 2 && target[0] == 100 && pwm[0] == 255 && trim[0] == 1);
  next.bootId = 0xffffffffu;
  next.limitPct = 60; next.ceiling = 153; next.rampMs = 600;
  next.correction = true; next.ramping = true; next.configChanged = true;
  next.requestedPwm[0] = 196;
  char line[128];
  for (int part = 0; part < kPartCount; ++part) {
    assert(format(next, part, line, sizeof(line)));
    puts(line);
  }
  // Máximos de uint32_t y vectores con signo: ninguna trama puede truncarse.
  next.sequence = next.ms = next.commandId = next.age = next.changes = 0xffffffffu;
  next.rxDropped = next.txFailed = next.dt = 0xffffffffu;
  next.resetReason = 255; next.cpr = 65535;
  for (int i = 0; i < 4; ++i) {
    next.pulses[i] = 0xffffffffu;
    next.target10[i] = -1000; next.pwm[i] = -255; next.trim[i] = -45;
    if (i < 3) next.axes10[i] = -1000;
  }
  for (int part = 0; part < kPartCount; ++part) {
    assert(format(next, part, line, sizeof(line)) && strlen(line) < 128);
    assert(!format(next, part, line, 8));
  }
  observer.enable(false);
  assert(!observer.enabled && !observer.baselineValid);
  assert(pwm[0] == 255 && pwm[1] == -152); // Ni activar ni desactivar cambia salidas.
  puts("C++ passive AGV diagnostics checks passed");
}
