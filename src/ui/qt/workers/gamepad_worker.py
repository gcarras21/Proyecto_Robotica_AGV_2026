"""Lectura XInput a 60 Hz; despacho de control manual por señales Qt."""

import time
from PyQt6.QtCore import QThread, pyqtSignal, pyqtSlot
from config import ROVER_MAX_LINEAR_SPEED, ROVER_MAX_ANGULAR_SPEED

try:
    import XInput
except ImportError:
    XInput = None


class GamepadWorker(QThread):
    telemetry_updated = pyqtSignal(dict)
    agv_drive_cmd = pyqtSignal(float, float, float, float, float)
    agv_omni_cmd = pyqtSignal(float, float, float)  # vx mm/s, vy mm/s, w rad/s
    arm_cartesian_cmd = pyqtSignal(float, float, float)
    arm_jog_cmd = pyqtSignal(float, float, float)  # radio mm, base grados, Z mm
    arm_wrist_cmd = pyqtSignal(int, int)
    gripper_toggle_cmd = pyqtSignal()
    gripper_jog_cmd = pyqtSignal(float)
    go_home_cmd = pyqtSignal()
    arm_auth_changed = pyqtSignal(bool)
    vision_pick_requested = pyqtSignal()  # A del mando del carrito, una vez por pulsación.

    def __init__(self, parent=None):
        super().__init__(parent)
        self.running = True
        self.agv_slot = 0
        self.arm_slot = 1
        self.single_slot_role = "agv"
        self.arm_authorized = True
        self.inputs_enabled = True
        self._needs_neutral = True
        self._binding = None
        self.m1_x_prev = self.m1_a_prev = False
        self.m2_x_prev = self.m2_a_prev = False
        self._last_ik_time = self._last_dpad_time = self._last_gripper_jog_time = 0.0
        self._vibrating_slots = {}

    @staticmethod
    def _deadzone(value, threshold=0.18):
        return value if abs(value) > threshold else 0.0

    @staticmethod
    def _read_slot(slot):
        if slot < 0:
            return (0.0, 0.0), ((0.0, 0.0), (0.0, 0.0)), {}
        state = XInput.get_state(slot)
        return (XInput.get_trigger_values(state), XInput.get_thumb_values(state),
                XInput.get_button_values(state))

    def _stop_agv(self):
        self.agv_drive_cmd.emit(0.0, 0.0, 0.0, 0.0, 0.0)
        self.agv_omni_cmd.emit(0.0, 0.0, 0.0)

    def poll_once(self):
        """Un ciclo verificable sin iniciar hilos ni requerir mandos físicos."""
        connected = XInput.get_connected() if XInput else ()
        active = [i for i, value in enumerate(connected) if value]
        if len(active) == 1:
            self.agv_slot = active[0] if self.single_slot_role == "agv" else -1
            self.arm_slot = active[0] if self.single_slot_role == "arm" else -1
            if not self.arm_authorized:
                self.set_arm_authorized(True)
        elif len(active) >= 2:
            if self.agv_slot not in active:
                self.agv_slot = active[0]
            remaining = [s for s in active if s != self.agv_slot]
            if self.arm_slot not in remaining:
                self.arm_slot = remaining[0]
        else:
            self.agv_slot = self.arm_slot = -1

        binding = (self.agv_slot, self.arm_slot)
        if binding != self._binding:
            self._binding = binding
            self._needs_neutral = True
            self._stop_agv()

        triggers, thumbs1, buttons1 = self._read_slot(self.agv_slot)
        _, thumbs2, buttons2 = self._read_slot(self.arm_slot)
        lt, rt = (self._deadzone(v, 0.05) for v in triggers)
        steer = self._deadzone(thumbs1[0][0])
        m1_rx, m1_ry = (self._deadzone(v) for v in thumbs1[1])
        (lx, ly), (rx, ry) = thumbs2
        lx, ly, rx, ry = (self._deadzone(v) for v in (lx, ly, rx, ry))
        telemetry = {
            "connected_slots": active, "agv_slot": self.agv_slot, "arm_slot": self.arm_slot,
            "m1_connected": self.agv_slot >= 0, "m2_connected": self.arm_slot >= 0,
            "arm_authorized": self.arm_authorized, "rt": rt, "lt": lt, "steer": steer,
            "m1_rx": m1_rx, "m1_ry": m1_ry,
            "m2_lx": lx, "m2_ly": ly, "m2_rx": rx, "m2_ry": ry,
        }
        now = time.perf_counter()
        if self._needs_neutral:
            neutral = (not any((lt, rt, steer, m1_rx, lx, ly, rx, ry)) and
                       not any(buttons1.values()) and not any(buttons2.values()))
            if neutral and self.inputs_enabled:
                self._needs_neutral = False

        if not self.inputs_enabled or self._needs_neutral:
            self._stop_agv()
        else:
            # RT/LT: avance/reversa. Izq X: giro. Der X: lateral sin giro.
            # Der Y no conduce, incluso cuando se sueltan ambos gatillos.
            vx_trig = (rt - lt) * ROVER_MAX_LINEAR_SPEED
            w_cmd = -steer * ROVER_MAX_ANGULAR_SPEED
            vy_omni = -m1_rx * ROVER_MAX_LINEAR_SPEED
            self.agv_drive_cmd.emit(vx_trig, w_cmd, rt, lt, steer)
            self.agv_omni_cmd.emit(vx_trig, vy_omni, w_cmd)
            m1_x = buttons1.get('X', False)
            if len(active) >= 2 and m1_x and not self.m1_x_prev:
                self.set_arm_authorized(not self.arm_authorized)
                self.trigger_vibration(self.arm_slot, 0.7, 0.7, 300)

            if self.agv_slot >= 0 and self.arm_authorized and buttons1.get('A', False) and not self.m1_a_prev:
                self.vision_pick_requested.emit()

            if self.arm_slot >= 0 and self.arm_authorized:
                if any((lx, ly, ry)) and now - self._last_ik_time >= 0.032:
                    self._last_ik_time = now
                    if abs(lx) > abs(ly):
                        ly = 0.0
                    else:
                        lx = 0.0
                    self.arm_jog_cmd.emit(ly * 4.5, -lx * 1.5, ry * 4.5)

                if now - self._last_dpad_time >= 0.040:
                    # Arriba aumenta el pitch cartesiano: el servo P disminuye.
                    dp = (2 if buttons2.get('DPAD_DOWN') else 0) - (2 if buttons2.get('DPAD_UP') else 0)
                    dr = (3 if buttons2.get('DPAD_RIGHT') else 0) - (3 if buttons2.get('DPAD_LEFT') else 0)
                    if dp or dr:
                        self._last_dpad_time = now
                        self.arm_wrist_cmd.emit(dp, dr)
                if now - self._last_gripper_jog_time >= 0.035:
                    # L1 / LB: Abre pinza (- ángulo hacia 35°) | R1 / RB: Cierra pinza (+ ángulo hacia 160°)
                    dg = (2.0 if buttons2.get('RIGHT_SHOULDER') else 0.0) - (2.0 if buttons2.get('LEFT_SHOULDER') else 0.0)
                    if dg != 0.0:
                        self._last_gripper_jog_time = now
                        self.gripper_jog_cmd.emit(dg)

                if buttons2.get('A', False) and not self.m2_a_prev:
                    self.gripper_toggle_cmd.emit()
                if buttons2.get('X', False) and not self.m2_x_prev:
                    self.go_home_cmd.emit()

        # Registrar flancos incluso bloqueado evita ejecutar botones retenidos
        # cuando otro operador vuelve a conceder el permiso.
        self.m1_x_prev = buttons1.get('X', False)
        self.m1_a_prev = buttons1.get('A', False)
        self.m2_x_prev = buttons2.get('X', False)
        self.m2_a_prev = buttons2.get('A', False)
        telemetry['arm_authorized'] = self.arm_authorized
        self.telemetry_updated.emit(telemetry)
        for slot, until in list(self._vibrating_slots.items()):
            if now >= until or slot not in active:
                if XInput and slot in active:
                    XInput.set_vibration(slot, 0.0, 0.0)
                del self._vibrating_slots[slot]
        return telemetry

    def run(self):
        while self.running:
            start = time.perf_counter()
            try:
                self.poll_once()
            except Exception:
                # Un fallo o desconexión nunca debe dejar la última velocidad activa.
                self._stop_agv()
                self._needs_neutral = True
            self.msleep(max(1, int(16.6 - (time.perf_counter() - start) * 1000)))

    @pyqtSlot()
    def swap_slots(self):
        active = [i for i, value in enumerate(XInput.get_connected() if XInput else ()) if value]
        self._stop_agv()
        self._needs_neutral = True
        if len(active) <= 1:
            self.single_slot_role = "arm" if self.single_slot_role == "agv" else "agv"
        else:
            self.agv_slot, self.arm_slot = self.arm_slot, self.agv_slot
        for slot in active[:2]:
            self.trigger_vibration(slot, 0.6, 0.6, 250)

    @pyqtSlot(bool)
    def set_arm_authorized(self, authorized):
        self.arm_authorized = bool(authorized)
        self.arm_auth_changed.emit(self.arm_authorized)

    def set_inputs_enabled(self, enabled):
        self.inputs_enabled = bool(enabled)
        self._needs_neutral = True
        self._stop_agv()

    def trigger_vibration(self, slot, left, right, duration_ms):
        if not XInput or slot < 0:
            return
        try:
            connected = XInput.get_connected()
            if slot < len(connected) and connected[slot]:
                XInput.set_vibration(slot, left, right)
                self._vibrating_slots[slot] = time.perf_counter() + duration_ms / 1000.0
        except Exception:
            pass

    def stop(self):
        self.running = False
        self.wait(1000)
        self._stop_agv()
        for slot in list(self._vibrating_slots):
            if XInput:
                try:
                    XInput.set_vibration(slot, 0.0, 0.0)
                except Exception:
                    pass
        self._vibrating_slots.clear()
