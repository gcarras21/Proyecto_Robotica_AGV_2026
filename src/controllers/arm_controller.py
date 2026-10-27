"""
ArmController: Orquestador desacoplado del brazo robótico.
Conecta la cinemática, el estado del robot y la comunicación física.
Proporciona métodos de alto nivel (play, pause, stop, home, move)
para que la interfaz gráfica (UI) solo dispare llamadas sin contener lógica de hardware.
"""

import time
import threading
from typing import List, Tuple, Callable
from ..core.robot_state import RobotState
from ..core.kinematics import Kinematics
from ..comms.serial_bridge import SerialBridge

class ArmController:
    def __init__(self, serial_bridge: SerialBridge = None):
        self.state = RobotState()
        self.kinematics = Kinematics()
        self.bridge = serial_bridge or SerialBridge(simulation_mode=True)
        
        # Conectar telemetría recibida del hardware al estado local
        self.bridge.add_telemetry_callback(self._on_telemetry_received)
        
        # Control de secuencias
        self._sequence_thread = None
        self._is_paused = False
        self._observers: List[Callable] = []

    def connect_hardware(self, port: str = None) -> Tuple[bool, str]:
        """Conecta con el hardware (o inicia el simulador)."""
        success, msg = self.bridge.connect(port)
        self.state.is_connected = success
        self._notify_observers("connection_changed", success)
        return success, msg

    def disconnect_hardware(self):
        self.bridge.disconnect()
        self.state.is_connected = False
        self._notify_observers("connection_changed", False)

    def set_joint_angles(self, base: float, hombro: float, codo: float, pitch: float = 90.0, yaw: float = 90.0) -> bool:
        """
        Mueve las articulaciones a los ángulos especificados (en grados).
        Valida límites físicos antes de enviar.
        """
        if self.state.is_emergency_stop:
            return False

        b, h, c = self.state.validate_and_clamp_angles(base, hombro, codo)
        p = max(0.0, min(180.0, float(pitch)))
        y = max(0.0, min(180.0, float(yaw)))
        self.state.set_angles(b, h, c)
        
        # Recalcular coordenadas cartesianas X, Y, Z usando get_ee_pose de Kinematics
        try:
            x, y_pos, z, pitch_deg = self.kinematics.get_ee_pose(b, h, c, p, y)
            self.state.cartesian_pos = (round(float(x), 2), round(float(y_pos), 2), round(float(z), 2))
        except Exception:
            pass
        
        # Enviar comando al hardware o simulador
        self.bridge.send_angles(int(b), int(h), int(c))
        self._notify_observers("angles_updated", [b, h, c, p, y])
        return True

    def move_to_cartesian(self, x: float, y: float, z: float, pitch_deg: float = 0.0) -> bool:
        """
        Calcula cinemática inversa y mueve el brazo al punto cartesiano objetivo.
        """
        sol = self.kinematics.inverse_kinematics(x, y, z, pitch_deg)
        if sol is None:
            # Fallback a solver numérico DLS si el analítico no converge
            try:
                s1, s2, s3, s4 = [int(v) for v in self.state.joint_angles[:4]] if len(self.state.joint_angles) >= 4 else (90, 90, 90, 90)
                dls_res = self.kinematics.inverse_kinematics_dls(x, y, z, pitch_deg, s1, s2, s3, s4)
                if dls_res and dls_res[4] < 5.0: # Error de posicion < 5 mm
                    sol = (int(dls_res[0]), int(dls_res[1]), int(dls_res[2]), int(dls_res[3]))
            except Exception:
                sol = None

        if sol is None:
            return False # Punto inalcanzable
        
        b, h, c, p = sol
        return self.set_joint_angles(b, h, c, p)

    def home(self):
        """Envía el brazo a su posición inicial segura de reposo."""
        self.bridge.send_home()
        self.set_joint_angles(90.0, 90.0, 0.0, 90.0, 90.0)
        self._notify_observers("status_message", "Brazo en posición Home")

    def emergency_stop(self):
        """Parada de emergencia inmediata."""
        self.state.is_emergency_stop = True
        self.state.is_playing_sequence = False
        self.bridge.send_stop()
        self._notify_observers("emergency_stop_triggered", True)

    def resume_from_estop(self):
        """Restablece el sistema tras una parada de emergencia."""
        self.state.is_emergency_stop = False
        self.bridge._send_raw("RESUME\n")
        self._notify_observers("emergency_stop_triggered", False)

    # --- Métodos de Secuencia (Play, Pause, Stop) ---

    def play_sequence(self, waypoints: List[Tuple[float, float, float]], step_delay: float = 1.0):
        """
        Inicia la reproducción de una lista de waypoints angulares [(b, h, c), ...].
        Se ejecuta en un hilo separado para no congelar la GUI.
        """
        if self.state.is_playing_sequence or self.state.is_emergency_stop:
            return False

        self.state.is_playing_sequence = True
        self._is_paused = False
        self._sequence_thread = threading.Thread(
            target=self._sequence_runner,
            args=(waypoints, step_delay),
            daemon=True
        )
        self._sequence_thread.start()
        self._notify_observers("sequence_started", True)
        return True

    def pause_sequence(self):
        """Pausa temporalmente la secuencia."""
        self._is_paused = True
        self._notify_observers("sequence_paused", True)

    def resume_sequence(self):
        """Reanuda la secuencia pausada."""
        self._is_paused = False
        self._notify_observers("sequence_paused", False)

    def stop_sequence(self):
        """Detiene por completo la secuencia en curso."""
        self.state.is_playing_sequence = False
        self._is_paused = False
        self._notify_observers("sequence_stopped", True)

    def _sequence_runner(self, waypoints: List[Tuple[float, float, float]], step_delay: float):
        for b, h, c in waypoints:
            while self._is_paused and self.state.is_playing_sequence:
                time.sleep(0.1)

            if not self.state.is_playing_sequence or self.state.is_emergency_stop:
                break

            self.set_joint_angles(b, h, c)
            time.sleep(step_delay)

        self.state.is_playing_sequence = False
        self._notify_observers("sequence_finished", True)

    def add_observer(self, callback: Callable):
        """Permite que la GUI se suscriba a eventos sin acoplarse directamente."""
        self._observers.append(callback)

    def _notify_observers(self, event_name: str, data=None):
        for obs in self._observers:
            try:
                obs(event_name, data)
            except Exception:
                pass

    def _on_telemetry_received(self, raw_data: str):
        # Callback cuando llega telemetría del ESP32/Arduino
        pass
