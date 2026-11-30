import serial
import time

class SerialManager:
    def __init__(self, port, baudrate):
        self.port = port
        self.baudrate = baudrate
        self.arduino = None
        self.last_sent = {}
        self._rx_pending = bytearray()
        self._connect()

    def _connect(self):
        try:
            print(f"[*] Intentando conectar con Arduino en {self.port} a {self.baudrate} baudios...")
            self.arduino = serial.Serial(self.port, self.baudrate, timeout=1)
            time.sleep(2) # Esperar a que el Arduino se reinicie tras la conexión
            print("[+] ¡Conexión Serial establecida exitosamente!")
            
            # Limpiar buffer inicial
            if self.arduino.in_waiting > 0:
                print("Mensaje inicial del Arduino:", self.arduino.readline().decode().strip())
                
        except Exception as e:
            print(f"[-] Error al conectar con el puerto Serial: {e}")
            print(f"    Verifica que el Arduino esté conectado en {self.port} y cierra el Monitor Serial de Arduino IDE.")
            self.arduino = None

    def send_command(self, motor_id, angle):
        """
        Envía el comando estructurado al Arduino.
        Ejemplo: 'B:90\n'
        """
        angle = int(angle)
        if self.last_sent.get(motor_id) == angle:
            return True # Ya se envió este valor, evitamos saturar
            
        if self.arduino and self.arduino.is_open:
            # La telemetría pendiente pertenece al consumidor de lectura. No
            # descartarla al mover el brazo: perdería muestras del AGV en pista.
            comando = f"{motor_id}:{angle}\n"
            try:
                self.arduino.write(comando.encode('utf-8'))
                self.last_sent[motor_id] = angle
            except Exception as e:
                print(f"[-] Error al escribir en Serial: {e}")
                return False
            
            # Leer confirmación (opcional, útil para debugging)
            # time.sleep(0.01)
            # if self.arduino.in_waiting > 0:
            #     respuesta = self.arduino.readline().decode('utf-8').strip()
            #     # print(f"Arduino dice: {respuesta}")
            return True
        else:
            print(f"[-] No hay conexión con Arduino. Comando {motor_id}:{angle} descartado.")
            return False

    def send_raw(self, cmd_str):
        """Envía un comando de texto plano directo (ej. 'SET_HOME\n', 'STEP_EN:0\n')."""
        if self.arduino and self.arduino.is_open:
            try:
                if not cmd_str.endswith('\n'):
                    cmd_str += '\n'
                self.arduino.write(cmd_str.encode('utf-8'))
                command = cmd_str.strip().split(':', 1)[0]
                if command in {'REARM_H', 'SET_HOME', 'HOME', 'CALIB_HOME', 'INV_DIR', 'STEP_EN', 'STOP'}:
                    # El firmware retiene la postura medida o cancela el destino.
                    # El siguiente H igual al anterior debe enviarse otra vez.
                    self.last_sent.pop('H', None)
                    if command == 'STOP':
                        self.last_sent.pop('B', None)
                return True
            except Exception as e:
                print(f"[-] Error al enviar comando raw '{cmd_str.strip()}': {e}")
                return False
        return False

    def read_incoming_lines(self):
        """Consume solo bytes ya disponibles; conserva tramas parciales sin readline."""
        lines = []
        if self.arduino and self.arduino.is_open:
            try:
                available = self.arduino.in_waiting
                if available:
                    self._rx_pending.extend(self.arduino.read(available))
                while b'\n' in self._rx_pending:
                    raw, _, rest = self._rx_pending.partition(b'\n')
                    self._rx_pending = bytearray(rest)
                    line = raw.decode('utf-8', errors='replace').strip()
                    if line:
                        lines.append(line)
            except Exception:
                pass
        return lines

    def close(self):
        if self.arduino and self.arduino.is_open:
            self.arduino.close()
            print("[*] Conexión Serial cerrada.")
