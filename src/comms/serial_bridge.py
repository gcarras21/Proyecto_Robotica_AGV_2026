"""
SerialBridge: Administra la conexión USB Serial con Arduino/ESP32.
Soporta modo simulación automático para que el equipo pueda probar
sin tener el robot físico conectado.
"""

import time
import threading
import json

try:
    import serial
    import serial.tools.list_ports
    HAS_PYSERIAL = True
except ImportError:
    HAS_PYSERIAL = False

class SerialBridge:
    def __init__(self, port=None, baudrate=115200, simulation_mode=False):
        self.port = port
        self.baudrate = baudrate
        self.simulation_mode = simulation_mode or (not HAS_PYSERIAL)
        self.serial_conn = None
        self.is_connected = False
        self.telemetry_callbacks = []
        
        self._rx_thread = None
        self._running = False
        
        # Estado simulado interno
        self._sim_angles = [90, 90, 90]
        self._sim_estop = False

    @staticmethod
    def list_available_ports():
        """Devuelve una lista de nombres de puertos COM disponibles."""
        if not HAS_PYSERIAL:
            return ["SIMULATOR_PORT"]
        ports = serial.tools.list_ports.comports()
        return [p.device for p in ports] or ["SIMULATOR_PORT"]

    def connect(self, port=None):
        if port:
            self.port = port

        if self.simulation_mode or self.port == "SIMULATOR_PORT":
            self.is_connected = True
            self._running = True
            self._rx_thread = threading.Thread(target=self._simulated_read_loop, daemon=True)
            self._rx_thread.start()
            return True, "Conectado en Modo Simulación"

        if not HAS_PYSERIAL:
            self.simulation_mode = True
            return self.connect("SIMULATOR_PORT")

        try:
            self.serial_conn = serial.Serial(self.port, self.baudrate, timeout=1.0)
            time.sleep(2.0) # Esperar reset de Arduino/ESP32
            self.is_connected = True
            self._running = True
            self._rx_thread = threading.Thread(target=self._real_read_loop, daemon=True)
            self._rx_thread.start()
            return True, f"Conectado exitosamente al puerto {self.port}"
        except Exception as e:
            # Fallback a simulación si falla el puerto físico
            self.simulation_mode = True
            self.is_connected = True
            self._running = True
            self._rx_thread = threading.Thread(target=self._simulated_read_loop, daemon=True)
            self._rx_thread.start()
            return True, f"Aviso: Falló puerto físico ({e}). Activado Modo Simulación."

    def disconnect(self):
        self._running = False
        self.is_connected = False
        if self.serial_conn and self.serial_conn.is_open:
            try:
                self.serial_conn.close()
            except Exception:
                pass

    def send_angles(self, base: int, hombro: int, codo: int):
        """Envía comando de ángulos al robot."""
        cmd = f"A:{int(base)},{int(hombro)},{int(codo)}\n"
        return self._send_raw(cmd)

    def send_stop(self):
        """Envía parada de emergencia."""
        return self._send_raw("STOP\n")

    def send_home(self):
        """Envía comando de volver a posición inicial."""
        return self._send_raw("HOME\n")

    def _send_raw(self, payload: str):
        if not self.is_connected:
            return False

        if self.simulation_mode:
            if "STOP" in payload:
                self._sim_estop = True
            elif "HOME" in payload:
                self._sim_angles = [90, 90, 90]
                self._sim_estop = False
            elif payload.startswith("A:"):
                try:
                    parts = payload.strip()[2:].split(",")
                    self._sim_angles = [int(p) for p in parts]
                except Exception:
                    pass
            return True

        try:
            self.serial_conn.write(payload.encode("utf-8"))
            return True
        except Exception:
            return False

    def add_telemetry_callback(self, callback):
        self.telemetry_callbacks.append(callback)

    def _real_read_loop(self):
        while self._running and self.serial_conn and self.serial_conn.is_open:
            try:
                line = self.serial_conn.readline().decode("utf-8", errors="ignore").strip()
                if line:
                    self._dispatch_telemetry(line)
            except Exception:
                break

    def _simulated_read_loop(self):
        while self._running:
            time.sleep(0.5)
            telemetry = {
                "pos": list(self._sim_angles),
                "estop": self._sim_estop,
                "mode": "SIMULATION"
            }
            self._dispatch_telemetry(json.dumps(telemetry))

    def _dispatch_telemetry(self, raw_data):
        for cb in self.telemetry_callbacks:
            try:
                cb(raw_data)
            except Exception:
                pass
