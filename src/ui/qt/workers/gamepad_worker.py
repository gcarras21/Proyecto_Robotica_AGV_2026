"""
Worker Multihilo de Mandos Xbox (XInput) para PyQt6.
Ejecuta la lectura y procesamiento de dos mandos simultáneos a 60 Hz en un QThread
dedicado, garantizando cero latencia y sin bloquear la interfaz gráfica.
"""

import time
from PyQt6.QtCore import QThread, pyqtSignal, pyqtSlot

try:
    import XInput
except ImportError:
    XInput = None


class GamepadWorker(QThread):
    # Señales para comunicar con la UI principal
    telemetry_updated = pyqtSignal(dict)
    agv_drive_cmd = pyqtSignal(float, float, float, float, float)  # v, w, rt, lt, steer
    arm_cartesian_cmd = pyqtSignal(float, float, float)            # dx, dy, dz
    arm_wrist_cmd = pyqtSignal(int, int)                           # delta_pitch, delta_yaw
    gripper_toggle_cmd = pyqtSignal()
    go_home_cmd = pyqtSignal()
    arm_auth_changed = pyqtSignal(bool)
    vision_pick_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.running = True
        self.agv_slot = 0
        self.arm_slot = 1
        self.single_slot_role = "agv"  # 'agv' o 'arm' cuando solo hay 1 mando conectado
        self.arm_authorized = True

        # Estados de flanco de subida (detección de pulsación única)
        self.m1_x_prev = False
        self.m1_a_prev = False
        self.m2_x_prev = False
        self.m2_a_prev = False

        # Temporizadores de control de velocidad y vibración
        self._last_ik_time = 0.0
        self._last_dpad_time = 0.0
        self._vibrating_slots = {}

    def run(self):
        """Bucle continuo de alta prioridad a 60 Hz (16.6 ms)."""
        while self.running:
            t_start = time.perf_counter()

            if XInput:
                try:
                    connected = XInput.get_connected()
                    active_slots = [i for i, c in enumerate(connected) if c]

                    # Auto-asignación inteligente y mutuamente excluyente de slots
                    if len(active_slots) == 0:
                        self.agv_slot = -1
                        self.arm_slot = -1
                        m1_conn = False
                        m2_conn = False
                    elif len(active_slots) == 1:
                        # MODO 1 CONTROL: Asignación exclusiva según el rol actual
                        ctrl_slot = active_slots[0]
                        self.arm_authorized = True  # En modo 1 mando, el brazo siempre tiene autorización

                        if self.single_slot_role == "agv":
                            self.agv_slot = ctrl_slot
                            self.arm_slot = -1
                            m1_conn = True
                            m2_conn = False
                        else:  # "arm"
                            self.agv_slot = -1
                            self.arm_slot = ctrl_slot
                            m1_conn = False
                            m2_conn = True
                    else:
                        # MODO DUAL (2 o más mandos activos)
                        if self.agv_slot not in active_slots:
                            self.agv_slot = active_slots[0]
                        rem = [s for s in active_slots if s != self.agv_slot]
                        if self.arm_slot not in rem:
                            self.arm_slot = rem[0]

                        m1_conn = (0 <= self.agv_slot < len(connected) and connected[self.agv_slot])
                        m2_conn = (0 <= self.arm_slot < len(connected) and connected[self.arm_slot])

                    telemetry = {
                        "connected_slots": active_slots,
                        "agv_slot": self.agv_slot,
                        "arm_slot": self.arm_slot,
                        "m1_connected": m1_conn,
                        "m2_connected": m2_conn,
                        "arm_authorized": self.arm_authorized,
                        "rt": 0.0,
                        "lt": 0.0,
                        "steer": 0.0,
                        "m2_lx": 0.0,
                        "m2_ly": 0.0,
                        "m2_rx": 0.0,
                        "m2_ry": 0.0,
                    }

                    # =========================================================
                    # 1. PROCESAR MANDO 1: CHASIS AGV (MAESTRO)
                    # =========================================================
                    if m1_conn:
                        state_m1 = XInput.get_state(self.agv_slot)
                        lt, rt = XInput.get_trigger_values(state_m1)
                        (lx1, ly1), _ = XInput.get_thumb_values(state_m1)
                        btns1 = XInput.get_button_values(state_m1)

                        # Deadzones
                        rt_val = rt if rt > 0.08 else 0.0
                        lt_val = lt if lt > 0.08 else 0.0
                        steer_val = lx1 if abs(lx1) > 0.18 else 0.0

                        telemetry["rt"] = rt_val
                        telemetry["lt"] = lt_val
                        telemetry["steer"] = steer_val

                        # Velocidades del AGV: v (adelante/atrás en mm/s), w (giro en rad/s)
                        v_cmd = (rt_val - lt_val) * 260.0
                        w_cmd = -steer_val * 2.2
                        self.agv_drive_cmd.emit(v_cmd, w_cmd, rt_val, lt_val, steer_val)

                        # Botón X: Permiso Maestro de Brazo (Toggle)
                        m1_x = btns1.get('X', False)
                        if m1_x and not self.m1_x_prev:
                            self.arm_authorized = not self.arm_authorized
                            self.arm_auth_changed.emit(self.arm_authorized)
                            self.trigger_vibration(self.arm_slot, 0.7, 0.7, 300)
                        self.m1_x_prev = m1_x

                        # Botón A: Pick & Place Autónomo por Visión
                        m1_a = btns1.get('A', False)
                        if m1_a and not self.m1_a_prev:
                            self.vision_pick_requested.emit()
                        self.m1_a_prev = m1_a

                    # =========================================================
                    # 2. PROCESAR MANDO 2: BRAZO ROBÓTICO (SUBORDINADO)
                    # =========================================================
                    if m2_conn:
                        state_m2 = XInput.get_state(self.arm_slot)
                        (lx2, ly2), (rx2, ry2) = XInput.get_thumb_values(state_m2)
                        btns2 = XInput.get_button_values(state_m2)

                        # Deadzones
                        lx2 = lx2 if abs(lx2) > 0.18 else 0.0
                        ly2 = ly2 if abs(ly2) > 0.18 else 0.0
                        rx2 = rx2 if abs(rx2) > 0.18 else 0.0
                        ry2 = ry2 if abs(ry2) > 0.18 else 0.0

                        telemetry["m2_lx"] = lx2
                        telemetry["m2_ly"] = ly2
                        telemetry["m2_rx"] = rx2
                        telemetry["m2_ry"] = ry2

                        # Solo operar si Mando 1 otorgó permiso
                        if self.arm_authorized:
                            now_t = time.perf_counter()

                            # Movimiento Cartesiano (X / Y / Z) regulado a 30 Hz suaves (~33 ms)
                            if (lx2 != 0.0 or ly2 != 0.0 or ry2 != 0.0) and (now_t - self._last_ik_time >= 0.032):
                                self._last_ik_time = now_t
                                # Priorizar eje dominante
                                if abs(lx2) > abs(ly2):
                                    ly2 = 0.0
                                else:
                                    lx2 = 0.0
                                # Paso suave de 4.5 mm por tick a escala completa (idéntico a main.py)
                                dx = ly2 * 4.5   # Avance frontal
                                dy = -lx2 * 4.5  # Desplazamiento lateral
                                dz = ry2 * 4.5   # Elevación Z
                                self.arm_cartesian_cmd.emit(dx, dy, dz)

                            # D-Pad para Orientación de Muñeca (Pitch y Yaw) regulado a 25 Hz
                            if now_t - self._last_dpad_time >= 0.040:
                                dp_up = btns2.get('DPAD_UP', False)
                                dp_down = btns2.get('DPAD_DOWN', False)
                                dp_left = btns2.get('DPAD_LEFT', False)
                                dp_right = btns2.get('DPAD_RIGHT', False)

                                d_pitch = (2 if dp_up else 0) - (2 if dp_down else 0)
                                # D-Pad: Izquierda baja a 0° (Giro Izq), Derecha sube a 180° (Giro Der)
                                d_yaw = (3 if dp_right else 0) - (3 if dp_left else 0)
                                if d_pitch != 0 or d_yaw != 0:
                                    self._last_dpad_time = now_t
                                    self.arm_wrist_cmd.emit(d_pitch, d_yaw)

                            # Botón A: Abrir / Cerrar Garra
                            m2_a = btns2.get('A', False)
                            if m2_a and not self.m2_a_prev:
                                self.gripper_toggle_cmd.emit()
                            self.m2_a_prev = m2_a

                            # Botón X: Volver a Home
                            m2_x = btns2.get('X', False)
                            if m2_x and not self.m2_x_prev:
                                self.go_home_cmd.emit()
                            self.m2_x_prev = m2_x

                    self.telemetry_updated.emit(telemetry)

                    # Gestionar temporizadores de vibración
                    now = time.time()
                    for slot, end_time in list(self._vibrating_slots.items()):
                        if now >= end_time:
                            XInput.set_vibration(slot, 0.0, 0.0)
                            del self._vibrating_slots[slot]

                except Exception as e:
                    pass

            # Control preciso de 60 Hz (~16.6 ms)
            elapsed = (time.perf_counter() - t_start) * 1000.0
            sleep_time = max(1, int(16.6 - elapsed))
            self.msleep(sleep_time)

    @pyqtSlot()
    def swap_slots(self):
        """Intercambia los roles de los mandos de forma segura para 1 o 2 mandos."""
        if not XInput:
            return
        try:
            connected = XInput.get_connected()
            active_slots = [i for i, c in enumerate(connected) if c]
        except Exception:
            active_slots = []

        if len(active_slots) == 1:
            ctrl_slot = active_slots[0]
            if self.single_slot_role == "agv":
                self.single_slot_role = "arm"
                self.agv_slot = -1
                self.arm_slot = ctrl_slot
            else:
                self.single_slot_role = "agv"
                self.agv_slot = ctrl_slot
                self.arm_slot = -1
            self.trigger_vibration(ctrl_slot, 0.8, 0.8, 350)
        elif len(active_slots) >= 2:
            self.agv_slot, self.arm_slot = self.arm_slot, self.agv_slot
            if self.agv_slot in active_slots:
                self.trigger_vibration(self.agv_slot, 0.8, 0.8, 350)
            if self.arm_slot in active_slots:
                self.trigger_vibration(self.arm_slot, 0.5, 0.5, 200)
        else:
            self.single_slot_role = "arm" if self.single_slot_role == "agv" else "agv"
            self.agv_slot, self.arm_slot = self.arm_slot, self.agv_slot

    @pyqtSlot(bool)
    def set_arm_authorized(self, authorized: bool):
        """Fuerza la autorización del brazo."""
        self.arm_authorized = authorized
        self.arm_auth_changed.emit(self.arm_authorized)

    def trigger_vibration(self, slot: int, left: float, right: float, duration_ms: int):
        """Activa la vibración háptica en el mando indicado."""
        if not XInput or slot < 0:
            return
        try:
            connected = XInput.get_connected()
            if slot < len(connected) and connected[slot]:
                XInput.set_vibration(slot, left, right)
                self._vibrating_slots[slot] = time.time() + (duration_ms / 1000.0)
        except Exception:
            pass

    def stop(self):
        """Detiene de forma segura el hilo."""
        self.running = False
        self.wait(1000)

