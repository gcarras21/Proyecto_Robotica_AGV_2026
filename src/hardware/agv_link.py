"""Envío de AGV:D por el Maestro USB, compatible con el puente ESP-NOW actual."""

import time


class AGVCommandSender:
    def __init__(self):
        self.reset()

    def reset(self):
        self.last_command = None
        self.last_sent_at = float('-inf')

    def send(self, transport, percentages):
        """20 Hz en movimiento, 10 Hz en reposo; el primer cero es inmediato.

        ESP-NOW puede perder una trama. Se repite también el cero hasta que una
        orden nueva lo sustituya. Un fallo USB no confirma ni retrasa el reintento.
        """
        command = tuple(percentages)
        now = time.monotonic()
        stopped = command == (0, 0, 0)
        immediate = (self.last_command is None or
                     (stopped and self.last_command != command) or
                     (not stopped and self.last_command == (0, 0, 0)))
        interval = 0.1 if stopped else 0.05
        if not immediate and now - self.last_sent_at < interval:
            return False
        if not transport.send_raw('AGV:D:{},{},{}\n'.format(*command)):
            return False
        self.last_command = command
        self.last_sent_at = now
        return True

    def stop(self, transport):
        """Paro del carrito antes de abrir/cerrar sesión; no detiene el brazo."""
        self.reset()
        return transport.send_raw('AGV:STOP\n')
