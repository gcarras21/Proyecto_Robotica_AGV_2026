"""Diagnóstico pasivo del brazo robótico (NEMA 17 hombro, sensor AS5600 y servomotores).

Sin dependencias Qt, puertos serie ni control de motores.
Permite evaluar en tiempo real y registrar en CSV / gráficas:
- Relación entre consigna del operador (UI / Gamepad) y posición angular del AS5600.
- Fallas de lazo cerrado (desbocamiento / divergencia, atasco, pérdida de imán).
- Detección de reinicios por caída de tensión (Brownout Reset).
- Correlación temporal entre movimientos bruscos de servos y desmayos del NEMA.
"""

from collections import deque
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import queue
import threading
import time

ARM_JOINTS = ('B', 'H', 'C', 'P', 'Y', 'G')
MAG_STATUS_NAMES = {0: 'SIN_IMAN', 1: 'OK', 2: 'DEBIL', 3: 'FUERTE'}
RESET_REASONS = {
    1: 'POWERON',
    3: 'SW',
    4: 'OWDT',
    5: 'DEEPSLEEP',
    6: 'SDIO',
    7: 'TG0WDT',
    8: 'TG1WDT',
    9: 'RTCWDT_BROWN_OUT',
    10: 'TGWDT',
    11: 'XTAL32K',
    12: 'CLK_GLITCH',
    13: 'EFUSE',
    14: 'PWR_GLITCH'
}

BASE_FIELDS = [
    'pc_utc', 'elapsed_s', 'source', 'sample_id', 'boot_id', 'reset_reason',
    'reset_name', 'intent_h', 'intent_c', 'intent_p', 'intent_y', 'intent_g',
    'target_h', 'calib_deg', 'raw_deg', 'mag_status', 'mag_name', 'error_deg',
    'fault', 'stepper_steps', 'steppers_enabled',
    'codo_us', 'pitch_us', 'roll_us', 'gripper_us',
    'brownout_detected', 'notes'
]


def parse_arm_diagnostic(line):
    """Parsea tramas TEL:ARM:... y de retrocompatibilidad TEL:H:... sin fallar."""
    if not line or not isinstance(line, str):
        return None
    line = line.strip()
    if line.startswith('TEL:ARM:'):
        # Formato: TEL:ARM:BOOT:<hex>:RST:<int>:H:<float>:T:<float>:RAW:<float>:M:<int>:FAULT:<str>:STP:<int>:EN:<int>:C:<us>:P:<us>:Y:<us>:G:<us>
        try:
            tokens = line[8:].split(':')
            if len(tokens) % 2 != 0:
                return None
            fields = dict(zip(tokens[0::2], tokens[1::2]))
            calib = float(fields.get('H', '0.0'))
            raw_val = float(fields.get('RAW', '0.0'))
            c_val = int(fields.get('C', '1500'))
            p_val = int(fields.get('P', '1500'))
            y_val = int(fields.get('Y', '1500'))
            g_val = int(fields.get('G', '888'))
            return {
                'source': 'ARM',
                'boot_id': fields.get('BOOT', '0'),
                'reset_reason': int(fields.get('RST', '0')),
                'calib_deg': calib,
                'actual_h': calib,
                'target_h': float(fields.get('T', '0.0')),
                'raw_deg': raw_val,
                'raw_sensor': raw_val,
                'mag_status': int(fields.get('M', '0')),
                'fault': fields.get('FAULT', 'NONE'),
                'stepper_steps': int(fields.get('STP', '0')),
                'step_position': int(fields.get('STP', '0')),
                'steppers_enabled': int(fields.get('EN', '0')),
                'stepper_en': int(fields.get('EN', '0')),
                'codo_us': c_val,
                'pitch_us': p_val,
                'roll_us': y_val,
                'gripper_us': g_val,
                'servo_c_us': c_val,
                'servo_p_us': p_val,
                'servo_y_us': y_val,
                'servo_g_us': g_val,
            }
        except (ValueError, TypeError):
            return None

    if line.startswith('TEL:H:'):
        # Formato legado: TEL:H:<calibDeg>:T:<targetDeg>:M:<magStatus>:VALID:<0|1>:FAULT:<name>:CALIB:<0|1>
        try:
            tokens = line[4:].split(':')
            if len(tokens) % 2 != 0:
                return None
            fields = dict(zip(tokens[0::2], tokens[1::2]))
            calib = float(fields.get('H', '0.0'))
            return {
                'source': 'H_LEGACY',
                'boot_id': 'LEGACY',
                'reset_reason': 0,
                'calib_deg': calib,
                'actual_h': calib,
                'target_h': float(fields.get('T', '0.0')),
                'raw_deg': calib,
                'mag_status': int(fields.get('M', '0')),
                'fault': fields.get('FAULT', 'NONE'),
                'stepper_steps': 0,
                'steppers_enabled': 1,
                'codo_us': 1500,
                'pitch_us': 1500,
                'roll_us': 1500,
                'gripper_us': 888,
            }
        except (ValueError, TypeError):
            return None

    return None


class ArmDiagnosticWriter:
    """Escritor no bloqueante de sesiones de diagnóstico en hilo desacoplado."""

    def __init__(self, folder):
        self.folder = Path(folder)
        self.folder.mkdir(parents=True, exist_ok=True)

        # Crear encabezados inmediatamente de forma síncrona
        samples_path = self.folder / 'muestras.csv'
        events_path = self.folder / 'eventos.csv'
        with samples_path.open('w', encoding='utf-8', newline='') as f_s:
            csv.DictWriter(f_s, fieldnames=BASE_FIELDS).writeheader()
        with events_path.open('w', encoding='utf-8', newline='') as f_e:
            csv.DictWriter(f_e, fieldnames=['pc_utc', 'elapsed_s', 'kind', 'label', 'data_json']).writeheader()

        self.queue = queue.Queue(maxsize=10000)
        self.finished = threading.Event()
        self.error = ''
        self.dropped = 0
        self.thread = threading.Thread(target=self._run, daemon=True)
        self.thread.start()

    def record_sample(self, row):
        try:
            self.queue.put_nowait(('sample', row))
        except queue.Full:
            self.dropped += 1

    def record_event(self, kind, elapsed_s, data, label=None):
        if label is None:
            if isinstance(data, dict):
                label = data.get('text') or data.get('fault') or kind
            else:
                label = str(kind)
        try:
            self.queue.put_nowait(('event', {
                'pc_utc': datetime.now(timezone.utc).isoformat(),
                'elapsed_s': f'{elapsed_s:.3f}',
                'kind': kind,
                'label': str(label),
                'data_json': json.dumps(data)
            }))
        except queue.Full:
            self.dropped += 1

    def close(self):
        self.queue.put(None)
        self.thread.join(timeout=3.0)

    def _run(self):
        samples_path = self.folder / 'muestras.csv'
        events_path = self.folder / 'eventos.csv'
        try:
            with samples_path.open('a', encoding='utf-8', newline='') as f_s, \
                 events_path.open('a', encoding='utf-8', newline='') as f_e:
                w_s = csv.DictWriter(f_s, fieldnames=BASE_FIELDS, extrasaction='ignore')
                w_e = csv.DictWriter(f_e, fieldnames=['pc_utc', 'elapsed_s', 'kind', 'label', 'data_json'], extrasaction='ignore')

                while True:
                    item = self.queue.get()
                    if item is None:
                        break
                    kind, payload = item
                    if kind == 'sample':
                        w_s.writerow(payload)
                        f_s.flush()
                    elif kind == 'event':
                        w_e.writerow(payload)
                        f_e.flush()
        except Exception as exc:
            self.error = str(exc)
        finally:
            try:
                write_report(self.folder)
            except Exception as exc:
                if not self.error:
                    self.error = str(exc)
            self.finished.set()


class ArmDiagnostics:
    """Observador pasivo de telemetría y consignas del brazo robótico."""

    def __init__(self, base_folder='diagnosticos_brazo', log_dir=None):
        self.base_folder = Path(log_dir) if log_dir else Path(base_folder)
        self.recording = False
        self.writer = None
        self.session_start = None
        self.sample_id = 0
        self.intent = {'H': 90.0, 'C': 0.0, 'P': 90.0, 'Y': 90.0, 'G': 35.0}
        self.latest = None
        self.latest_at = None
        self.last_boot_id = None
        self.brownout_count = 0
        self.history = deque(maxlen=2000)

    @property
    def is_recording(self):
        return self.recording

    @property
    def brownout_resets(self):
        return self.brownout_count

    @property
    def fault_events(self):
        return sum(1 for s in self.history if s.get('fault') not in (None, '', 'NONE', 'None'))

    def start_session(self, base_folder=None):
        if self.recording:
            return self.writer.folder if self.writer else None
        timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        base = Path(base_folder) if base_folder else self.base_folder
        folder = base / timestamp
        self.writer = ArmDiagnosticWriter(folder)
        self.session_start = time.monotonic()
        self.sample_id = 0
        self.recording = True
        self.last_boot_id = None
        self.brownout_count = 0
        self.writer.record_event('inicio_sesion', 0.0, {'timestamp': timestamp})
        return folder

    def stop_session(self):
        if not self.recording or not self.writer:
            return None
        elapsed = time.monotonic() - self.session_start
        self.writer.record_event('fin_sesion', elapsed, {'total_muestras': self.sample_id})
        self.recording = False
        folder = self.writer.folder
        self.writer.close()
        write_report(folder)
        plot_session(folder)
        return folder

    def mark_event(self, text):
        if not self.recording or not self.writer:
            return
        elapsed = time.monotonic() - self.session_start
        self.writer.record_event('marca_operador', elapsed, {'text': text})

    def observe_intent(self, target_h=None, h=None, c=None, p=None, y=None, g=None, source='UI',
                       target_c=None, target_p=None, target_y=None, target_g=None):
        """Registra la consigna objetivo que el usuario ordenó por UI o Gamepad."""
        h_val = target_h if target_h is not None else h
        c_val = target_c if target_c is not None else c
        p_val = target_p if target_p is not None else p
        y_val = target_y if target_y is not None else y
        g_val = target_g if target_g is not None else g

        if h_val is not None:
            self.intent['H'] = float(h_val)
        if c_val is not None:
            self.intent['C'] = float(c_val)
        if p_val is not None:
            self.intent['P'] = float(p_val)
        if y_val is not None:
            self.intent['Y'] = float(y_val)
        if g_val is not None:
            self.intent['G'] = float(g_val)

    def observe_line(self, line):
        parsed = parse_arm_diagnostic(line)
        if not parsed:
            return None

        now_mono = time.monotonic()
        self.latest_at = now_mono
        elapsed = (now_mono - self.session_start) if self.session_start else 0.0
        self.sample_id += 1

        boot_id = parsed['boot_id']
        reset_reason = parsed['reset_reason']
        brownout = 0
        notes = []

        # Detección de reinicio por caída de tensión
        if (self.last_boot_id is not None and boot_id != self.last_boot_id) or reset_reason == 9:
            brownout = 1
            self.brownout_count += 1
            if self.last_boot_id is not None and boot_id != self.last_boot_id:
                notes.append(f'REINICIO_ESP32_DETECTADO(boot={boot_id})')
            if reset_reason == 9:
                notes.append('CAUSA_BROWNOUT(caida_de_tension_por_servos_o_bateria)')

        if boot_id != '0' and boot_id != 'LEGACY':
            self.last_boot_id = boot_id

        # Evaluación de fallas magnéticas y de lazo cerrado
        mag = parsed['mag_status']
        if mag == 0:
            notes.append('SIN_IMAN')
        elif mag == 2:
            notes.append('IMAN_DEBIL')
        elif mag == 3:
            notes.append('IMAN_FUERTE')

        fault = parsed['fault']
        if fault and fault not in ('NONE', 'None'):
            notes.append(f'FALLA_{fault}')

        # Cálculo del error angular
        target = parsed['target_h']
        calib = parsed['calib_deg']
        error = target - calib
        if error > 180.0:
            error -= 360.0
        elif error < -180.0:
            error += 360.0

        if abs(error) > 8.0:
            notes.append(f'ERROR_ALTO({error:.1f}deg)')

        if parsed['steppers_enabled'] == 0:
            notes.append('STEPPERS_DESENERGIZADOS')

        row = {
            'pc_utc': datetime.now(timezone.utc).isoformat(),
            'elapsed_s': f'{elapsed:.3f}',
            'source': parsed['source'],
            'sample_id': self.sample_id,
            'boot_id': boot_id,
            'reset_reason': reset_reason,
            'reset_name': RESET_REASONS.get(reset_reason, 'DESCONOCIDO'),
            'intent_h': f"{self.intent['H']:.2f}",
            'intent_c': f"{self.intent['C']:.2f}",
            'intent_p': f"{self.intent['P']:.2f}",
            'intent_y': f"{self.intent['Y']:.2f}",
            'intent_g': f"{self.intent['G']:.2f}",
            'target_h': f"{target:.2f}",
            'calib_deg': f"{calib:.2f}",
            'actual_h': calib,
            'raw_deg': f"{parsed['raw_deg']:.2f}",
            'mag_status': mag,
            'mag_name': MAG_STATUS_NAMES.get(mag, 'DESCONOCIDO'),
            'error_deg': f'{error:.2f}',
            'error_h': error,
            'fault': fault,
            'stepper_steps': parsed['stepper_steps'],
            'steppers_enabled': parsed['steppers_enabled'],
            'codo_us': parsed['codo_us'],
            'pitch_us': parsed['pitch_us'],
            'roll_us': parsed['roll_us'],
            'gripper_us': parsed['gripper_us'],
            'brownout_detected': brownout,
            'notes': '; '.join(notes) if notes else 'OK'
        }

        self.latest = row
        self.history.append(row)

        if self.recording and self.writer:
            self.writer.record_sample(row)
            if brownout:
                self.writer.record_event('alerta_brownout', elapsed, {
                    'boot_id': boot_id,
                    'reset_reason': reset_reason
                }, label=f'ALERTA_BROWNOUT(boot={boot_id},rst={reset_reason})')
            if fault and fault not in ('NONE', 'None'):
                self.writer.record_event('alerta_falla', elapsed, {
                    'fault': fault,
                    'error_deg': error
                }, label=f'FALLA_{fault}')

        return row


def write_report(folder):
    """Genera informe Markdown detallado y gráficas a partir de muestras.csv."""
    folder = Path(folder)
    samples_file = folder / 'muestras.csv'
    events_file = folder / 'eventos.csv'
    if not samples_file.exists():
        return None

    with samples_file.open('r', encoding='utf-8') as f:
        rows = list(csv.DictReader(f))

    markers = []
    if events_file.exists():
        with events_file.open('r', encoding='utf-8') as f:
            for r in csv.DictReader(f):
                if r['kind'] == 'marca_operador':
                    try:
                        markers.append((float(r['elapsed_s']), json.loads(r['data_json']).get('text', '')))
                    except Exception:
                        pass

    lines = [
        '# Informe de Diagnóstico: Brazo Robótico (Hombro NEMA + AS5600 + Servos)',
        '',
        f'- **Total de muestras registradas**: {len(rows)}',
        f'- **Fecha de análisis**: {datetime.now().strftime("%Y-%m-%d %H:%M:%S")}',
        '',
        '## 1. Hallazgos Principales de Diagnóstico Físico',
        ''
    ]

    # Evaluación de Brownouts
    boots = set()
    brownouts = 0
    divergences = 0
    weak_magnets = 0
    stalls = 0
    max_error = 0.0

    for r in rows:
        b = r.get('boot_id', '0')
        if b and b != '0':
            boots.add(b)
        if r.get('brownout_detected') == '1' or 'CAUSA_BROWNOUT' in r.get('notes', ''):
            brownouts += 1
        if 'DIVERGENCE' in r.get('fault', ''):
            divergences += 1
        if 'STALLED' in r.get('fault', ''):
            stalls += 1
        if r.get('mag_status') in ('0', '2'):
            weak_magnets += 1
        try:
            err = abs(float(r.get('error_deg', '0')))
            if err > max_error:
                max_error = err
        except ValueError:
            pass

    if len(boots) > 1 or brownouts > 0:
        lines.append(f'> [!CAUTION] **SE DETECTARON {len(boots) - 1} REINICIOS DEL ESP32 (BROWNOUT)**.')
        lines.append('> El microcontrolador se apagó y volvió a encender durante la sesión. '
                     'Esto ocurre típicamente cuando los servomotores (Codo 35kg o Pitch) demandan un pico de corriente '
                     'que hace colapsar el regulador de 5V por debajo de 2.8V. Al reiniciarse, el firmware desenergiza los '
                     'steppers en `setup()`, provocando que el hombro se desmaye inmediatamente.')
    else:
        lines.append('> [!NOTE] No se detectaron reinicios del ESP32 en esta sesión.')

    if divergences > 0:
        lines.append(f'\n> [!WARNING] **SE REGISTRARON {divergences} EVENTOS DE DIVERGENCIA (`Fault::Divergence`)**.')
        lines.append('> El error angular creció en vez de disminuir. Posibles causas: el sentido del motor '
                     'está invertido respecto al sensor, o el brazo no tuvo suficiente torque para vencer la gravedad '
                     'y resbaló hacia atrás.')

    if stalls > 0:
        lines.append(f'\n> [!WARNING] **SE REGISTRARON {stalls} EVENTOS DE ATASCO MECÁNICO (`Fault::Stalled`)**.')

    if weak_magnets > 0:
        lines.append(f'\n> [!IMPORTANT] **EL SENSOR AS5600 REGISTRÓ {weak_magnets} MUESTRAS CON IMÁN DÉBIL O PERDIDO**.')
        lines.append('> Revisa la distancia física entre el imán diametral y el chip AS5600 (debe ser entre 0.5 mm y 1.5 mm).')

    lines.append(f'\n- **Error angular máximo observado**: `{max_error:.2f}°`')

    # Sección de marcas
    lines.append('\n## 2. Marcas del Operador en Vivo\n')
    if markers:
        for t_s, txt in markers:
            lines.append(f'- **[{t_s:.2f} s]**: {txt}')
    else:
        lines.append('Sin marcas de operador registradas.')

    # Generación de gráficas
    try:
        plot_session(folder, rows)
        lines.append('\n## 3. Gráficas Temporales de Comportamiento\n')
        lines.append('![Gráficas del Brazo](graficas.png)')
    except Exception as exc:
        lines.append(f'\n*(Gráfica no generada: {exc})*')

    report_path = folder / 'informe.md'
    report_path.write_text('\n'.join(lines), encoding='utf-8')
    return report_path


def plot_session(folder, rows=None):
    """Genera 3 gráficas temporales sincronizadas con Matplotlib."""
    folder = Path(folder)
    if rows is None:
        csv_path = folder / 'muestras.csv'
        if not csv_path.exists():
            return None
        with csv_path.open('r', encoding='utf-8') as f:
            rows = list(csv.DictReader(f))
    if not rows:
        return None
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt

    times = []
    targets = []
    actuals = []
    errors = []
    codo_us = []
    pitch_us = []
    mags = []
    brownouts_x = []

    for r in rows:
        try:
            t = float(r['elapsed_s'])
            times.append(t)
            targets.append(float(r['target_h']))
            actuals.append(float(r['calib_deg']))
            errors.append(abs(float(r['error_deg'])))
            codo_us.append(float(r['codo_us']))
            pitch_us.append(float(r['pitch_us']))
            mags.append(int(r['mag_status']))
            if r.get('brownout_detected') == '1':
                brownouts_x.append(t)
        except (ValueError, KeyError):
            continue

    if not times:
        return

    fig, (ax1, ax2, ax3) = plt.subplots(3, 1, figsize=(11, 9), sharex=True)
    fig.patch.set_facecolor('#FBF4EE')

    for ax in (ax1, ax2, ax3):
        ax.set_facecolor('#FFFDFB')
        ax.grid(True, linestyle='--', alpha=0.5, color='#EBDCD0')
        ax.tick_params(colors='#3D2E28')
        for spine in ax.spines.values():
            spine.set_color('#EBDCD0')

    # Subplot 1: Hombro Objetivo vs AS5600 Real
    ax1.plot(times, targets, label='Objetivo Hombro (°)', color='#C75F41', linewidth=2.0)
    ax1.plot(times, actuals, label='AS5600 Real (°)', color='#5D7B93', linewidth=1.8, linestyle='--')
    ax1.set_ylabel('Ángulo (°)', color='#3D2E28', fontweight='bold')
    ax1.set_title('Diagnóstico del Hombro NEMA 17 y Sensor AS5600', color='#3D2E28', fontweight='bold')
    ax1.legend(loc='upper right')

    for bx in brownouts_x:
        ax1.axvline(bx, color='#C74B32', linestyle=':', linewidth=2, label='Brownout ESP32' if bx == brownouts_x[0] else "")

    # Subplot 2: Error Angular y Estado del Imán
    ax2.plot(times, errors, label='Error |T - H| (°)', color='#D7B465', linewidth=1.8)
    ax2.set_ylabel('Error (°)', color='#3D2E28', fontweight='bold')
    ax2.legend(loc='upper left')

    ax2_mag = ax2.twinx()
    ax2_mag.plot(times, mags, label='Imán (1=OK, 2=Débil, 0=Sin Imán)', color='#8E7569', linewidth=1.2, linestyle=':')
    ax2_mag.set_ylabel('Estado Imán', color='#8E7569')
    ax2_mag.set_yticks([0, 1, 2, 3])
    ax2_mag.set_ylim(-0.2, 3.2)

    # Subplot 3: Pulsos de Servos (Codo 35kg y Pitch)
    ax3.plot(times, codo_us, label='Servo Codo (µs)', color='#3D2E28', linewidth=1.6)
    ax3.plot(times, pitch_us, label='Servo Pitch (µs)', color='#C75F41', linewidth=1.4, linestyle='-.')
    ax3.set_ylabel('Servo PWM (µs)', color='#3D2E28', fontweight='bold')
    ax3.set_xlabel('Tiempo transcurrido (segundos)', color='#3D2E28', fontweight='bold')
    ax3.legend(loc='upper right')

    plt.tight_layout()
    chart_path = folder / 'graficas.png'
    fig.savefig(chart_path, dpi=120)
    plt.close(fig)
