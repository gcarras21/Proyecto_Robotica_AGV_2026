"""Envío de AGV:D por el Maestro USB, compatible con el puente ESP-NOW actual."""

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
