"""Envío de AGV:D por el Maestro USB, compatible con el puente ESP-NOW actual."""

from collections import deque
from dataclasses import dataclass
import time


class AGVCommandSender:
    def __init__(self):
        self._diagnostic_sequence = time.monotonic_ns() & 0xffffffff
        self.reset()

    def reset(self):
        self.last_command = None
        self.last_sent_at = float('-inf')
        self.last_attempt = None

    def send(self, transport, percentages, diagnostics=False):
        """20 Hz en movimiento, 10 Hz en reposo; el primer cero es inmediato.

        ESP-NOW puede perder una trama. Se repite también el cero hasta que una
        orden nueva lo sustituya. Un fallo USB no confirma ni retrasa el reintento.
        """
        command = tuple(percentages)
        self.last_attempt = None
        now = time.monotonic()
        stopped = command == (0, 0, 0)
        immediate = (self.last_command is None or
                     (stopped and self.last_command != command) or
                     (not stopped and self.last_command == (0, 0, 0)))
        interval = 0.1 if stopped else 0.05
        if not immediate and now - self.last_sent_at < interval:
            return False
        frame = 'AGV:D:{},{},{}'.format(*command)
        command_id = 0
        if diagnostics:
            self._diagnostic_sequence = (self._diagnostic_sequence + 1) & 0xffffffff or 1
            command_id = self._diagnostic_sequence
            frame += f',{command_id}'
        ok = transport.send_raw(frame + '\n')
        self.last_attempt = {'monotonic_s': now, 'command_id': command_id,
                             'percentages': command, 'ok': bool(ok)}
        if not ok:
            return False
        self.last_command = command
        self.last_sent_at = now
        return True

    def stop(self, transport):
        """Paro del carrito antes de abrir/cerrar sesión; no detiene el brazo."""
        self.reset()
        return transport.send_raw('AGV:STOP\n')

    @staticmethod
    def configure_diagnostics(transport, enabled):
        """Solo pide telemetría; este comando no conduce ni detiene motores."""
        return transport.send_raw('AGV:DIAG:1\n' if enabled else 'AGV:DIAG:0\n')


@dataclass(frozen=True)
class AGVDriveConfig:
    percent: int = 60
    ramp_ms: int = 600
    correction: bool = True

    @property
    def ceiling(self):
        return (self.percent * 255 + 50) // 100

    def frame(self):
        return f'AGV:CFG:{self.percent},{self.ramp_ms},{int(self.correction)}\n'


def parse_config_ack(line):
    prefix = 'OK:AGV:CFG:'
    if not line.startswith(prefix):
        return None
    values = line[len(prefix):].split(',')
    if len(values) != 4 or any(len(v) > 10 or not v.isascii() or not v.isdecimal() for v in values):
        return None
    percent, ramp_ms, correction, boot_id = map(int, values)
    if percent > 100 or not 1 <= ramp_ms <= 65535 or correction > 1 or boot_id > 0xffffffff:
        return None
    return AGVDriveConfig(percent, ramp_ms, bool(correction)), boot_id


class AGVConfigLink:
    """Conserva el ajuste de esta sesión y confirma solo valores reportados por el receptor."""

    def __init__(self):
        self.requested = AGVDriveConfig()
        self.reset_connection()

    def reset_connection(self):
        self._last_send = float('-inf')
        self._pending = True
        self._boot_id = None
        self._old_boot_ids = deque(maxlen=16)
        self._reported = None
        self._reported_at = float('-inf')

    def request(self, config, resend=False):
        self._pending |= resend or config != self.requested
        self.requested = config

    def send_due(self, transport):
        """Agrupa cambios al valor más reciente y reitera el ajuste cada segundo."""
        now = time.monotonic()
        interval = 0.1 if self._pending else 1.0
        if now - self._last_send + 1e-9 < interval:
            return None
        self._last_send = now
        ok = bool(transport.send_raw(self.requested.frame()))
        self._pending = not ok
        return dict(percent=self.requested.percent, ramp_ms=self.requested.ramp_ms,
                    correction=self.requested.correction, ok=ok)

    def receive(self, config, boot_id):
        if boot_id in self._old_boot_ids:
            return
        if self._boot_id is not None and boot_id != self._boot_id:
            self._old_boot_ids.append(self._boot_id)
            self._pending = True
        self._boot_id = boot_id
        self._reported = config
        self._reported_at = time.monotonic()

    def reported(self):
        if time.monotonic() - self._reported_at <= 2.5:
            return self._reported
        return None
