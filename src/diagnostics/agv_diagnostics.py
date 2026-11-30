"""Diagnóstico pasivo del AGV. Sin dependencias Qt, puertos ni órdenes de motor.

Los encoders son de un canal: RPM es magnitud; el sentido real, la corriente,
el voltaje, el torque y el desplazamiento del chasis NO se miden aquí.
"""
from collections import OrderedDict, deque
import csv
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import queue
import threading
import time

WHEELS = ('FL', 'FR', 'RL', 'RR')
MODES = {0: 'conduccion', 1: 'prueba_rueda', 2: 'paro_enlace_preexistente',
         3: 'paro_manual', 4: 'arranque_esp32'}
BASE_FIELDS = ['pc_utc', 'elapsed_s', 'source', 'sample_id', 'mcu_ms', 'window_ms', 'cpr',
               'command_id', 'matched_host_command', 'command_age_ms', 'command_changes',
               'mode', 'rx_dropped', 'tx_failed', 'reset_reason', 'sample_gap', 'mixed_window',
               'intent_action', 'received_action', 'sent_vx_pct', 'sent_vy_pct', 'sent_w_pct',
               'received_vx_pct', 'received_vy_pct', 'received_w_pct', 'host_sent_elapsed_s',
               'send_to_receive_ms', 'intent_vx_mm_s', 'intent_vy_mm_s', 'intent_w_rad_s',
               'input_rt', 'input_lt', 'input_left_x', 'input_right_x', 'input_right_y',
               'requested_limit_pct', 'applied_limit_pct', 'applied_ceiling', 'ramp_ms',
               'encoder_correction', 'ramping', 'config_changed', 'boot_id',
               'battery_v', 'current_a', 'notes']
SAMPLE_FIELDS = BASE_FIELDS + [f'{wheel}_{field}' for wheel in WHEELS
                              for field in ('target_pct', 'requested_pwm', 'pwm', 'trim', 'rpm_mag', 'pulses')]


def action_label(vx, vy, w):
    parts = []
    if abs(vx) > 0.5:
        parts.append('adelante' if vx > 0 else 'atras')
    if abs(vy) > 0.5:
        parts.append('lateral_izquierda' if vy > 0 else 'lateral_derecha')
    if abs(w) > 0.01:
        parts.append('giro_izquierda' if w > 0 else 'giro_derecha')
    return '+'.join(parts) or 'reposo'


def parse_diagnostic_part(line):
    """Valida tramas D2 y D3 completas sin rellenar campos ausentes."""
    if not line.startswith(('TEL:AGV:D2:', 'TEL:AGV:D3:')):
        return None
    try:
        _, _, version, part, data = line.split(':', 4)
        values = [int(value) for value in data.split(',')]
        boot_id = None
        expected = {'C': 12, 'W': 13, 'E': 7}
        if version == 'D3':
            if len(values) < 2 or not 0 <= values[1] <= 0xffffffff:
                return None
            boot_id = values.pop(1)
            expected['Q'] = 11
        if part not in expected or len(values) != expected[part]:
            return None
        seq = values[0]
        if not 0 <= seq <= 0xffffffff:
            return None
        if part == 'C':
            _, ms, cmd, age, changes, mode, vx, vy, w, rx, tx, reset = values
            if any(not 0 <= value <= 0xffffffff for value in (ms, cmd, age, changes, rx, tx)):
                return None
            if mode not in MODES or not 0 <= reset <= 255 or any(abs(v) > 1000 for v in (vx, vy, w)):
                return None
            fields = dict(mcu_ms=ms, command_id=cmd, command_age_ms=age, command_changes=changes,
                          mode=mode, received_vx_pct=vx / 10, received_vy_pct=vy / 10,
                          received_w_pct=w / 10, rx_dropped=rx, tx_failed=tx, reset_reason=reset)
        elif part == 'W':
            target, pwm, trim = values[1:5], values[5:9], values[9:13]
            if any(abs(v) > 1000 for v in target) or any(abs(v) > 255 for v in pwm + trim):
                return None
            fields = dict(target=[v / 10 for v in target], pwm=pwm, trim=trim)
        elif part == 'E':
            _, dt, cpr, *pulses = values
            if not 0 <= dt <= 0xffffffff or not 1 <= cpr <= 65535:
                return None
            if any(not 0 <= v <= 0xffffffff for v in pulses):
                return None
            fields = dict(window_ms=dt, cpr=cpr, pulses=pulses)
        else:
            _, percent, ceiling, ramp, correction, ramping, changed, *requested = values
            if (not 0 <= percent <= 100 or ceiling != (percent * 255 + 50) // 100 or
                    not 1 <= ramp <= 65535 or any(flag not in (0, 1) for flag in (correction, ramping, changed)) or
                    any(abs(pwm) > 300 for pwm in requested)):
                return None
            fields = dict(applied_limit_pct=percent, applied_ceiling=ceiling, ramp_ms=ramp,
                          encoder_correction=correction, ramping=ramping, config_changed=changed,
                          requested_pwm=requested)
        if boot_id is not None:
            fields['boot_id'] = boot_id
        return part, seq, fields
    except (ValueError, TypeError):
        return None


class SessionWriter(threading.Thread):
    """Disco y gráficas fuera del hilo del mando. Si se llena la cola, pierde logs."""
    def __init__(self, folder, metadata, capacity=8192):
        super().__init__(name='agv-diagnostic-writer', daemon=False)
        self.folder = Path(folder)
        self.metadata = metadata
        self.pending = queue.Queue(maxsize=capacity)
        self.stop_requested = threading.Event()
        self.finished = threading.Event()
        self.error = ''
        self.dropped = 0

    def submit(self, kind, data):
        if self.error or self.finished.is_set():
            self.dropped += 1
            return
        try:
            self.pending.put_nowait((kind, data))
        except queue.Full:
            self.dropped += 1

    def run(self):
        try:
            self.folder.mkdir(parents=True, exist_ok=False)
            with (self.folder/'muestras.csv').open('w', encoding='utf-8', newline='') as sf, \
                 (self.folder/'eventos.csv').open('w', encoding='utf-8', newline='') as ef:
                samples = csv.DictWriter(sf, fieldnames=SAMPLE_FIELDS, extrasaction='ignore')
                events = csv.DictWriter(ef, fieldnames=['pc_utc', 'elapsed_s', 'kind', 'data_json'])
                samples.writeheader(); events.writeheader()
                self._write_metadata()
                flushed_at = time.monotonic()
                while not self.stop_requested.is_set() or not self.pending.empty():
                    try:
                        kind, data = self.pending.get(timeout=0.1)
                    except queue.Empty:
                        kind, data = None, None
                    if kind == 'sample':
                        samples.writerow(data)
                    elif kind == 'event':
                        events.writerow(data)
                    if time.monotonic() - flushed_at >= 0.5 or kind is None:
                        sf.flush(); ef.flush()
                        flushed_at = time.monotonic()
            self.metadata['finished_utc'] = utc_now()
            self.metadata['writer_dropped_events'] = self.dropped
            self._write_metadata()
            write_report(self.folder)
        except Exception as exc:
            self.error = f'{type(exc).__name__}: {exc}'
        finally:
            self.finished.set()

    def _write_metadata(self):
        (self.folder/'sesion.json').write_text(json.dumps(self.metadata, ensure_ascii=False, indent=2), encoding='utf-8')


def utc_now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')


class AGVDiagnostics:
    def __init__(self, output_root=None, settings=None):
        self.output_root = Path(output_root) if output_root else Path(__file__).resolve().parents[2]/'diagnosticos_agv'
        self.settings = settings or {}
        self.recording = False
        self.writer = None
        self.started_at = time.monotonic()
        self.latest = None
        self.latest_at = self.last_extended_at = None
        self.inputs = {}
        self.intent = {'vx': 0.0, 'vy': 0.0, 'w': 0.0, 'pct': (0, 0, 0)}
        self.sent = OrderedDict()
        self.parts = OrderedDict()
        self._last_intent_key = None
        self._last_intent_at = float('-inf')
        self._last_seq = self._last_mcu_ms = None
        self._quiet_high_pwm_ms = [0.0] * 4
        self.bad_frames = self.incomplete_samples = 0
        self.completed_ids = deque(maxlen=64)
        self._old_boot_ids = deque(maxlen=16)
        self._stream = None
        self._last_config = None
        self._previous_ramping = False
        self._requested_limit_pct = None

    def start(self):
        if self.recording:
            return self.writer.folder
        if self.writer and not self.writer.finished.is_set():
            raise RuntimeError('El registro anterior todavía se está guardando')
        self.started_at = time.monotonic()
        self.sent.clear()
        self.parts.clear()
        self.completed_ids.clear()
        self._last_seq = self._last_mcu_ms = None
        self._last_config = None
        self._previous_ramping = False
        self.latest = None
        self.latest_at = self.last_extended_at = None
        self._quiet_high_pwm_ms = [0.0] * 4
        self._last_intent_key = None
        self.bad_frames = self.incomplete_samples = 0
        name = datetime.now().astimezone().strftime('%Y-%m-%d_%H-%M-%S_%f')
        metadata = {'schema': 'agv-diagnostics/2', 'started_utc': utc_now(),
                    'wheel_order': WHEELS, 'settings': self.settings,
                    'voltage_sensor': None, 'current_sensor': None,
                    'encoder_direction_measured': False, 'automatic_control_actions': False,
                    'rpm_source': 'unsigned pulses / firmware CPR / MCU measurement window',
                    'send_to_receive_ms': 'includes sample scheduling; not one-way radio latency',
                    'notes': 'Registro observacional; no altera PWM, permisos, rampas ni paros existentes.'}
        self.writer = SessionWriter(self.output_root/name, metadata)
        self.recording = True
        self.writer.start()
        self.event('inicio', {'intent': self.intent, 'inputs': self.inputs,
                              'requested_limit_pct': self._requested_limit_pct})
        return self.writer.folder

    def stop(self):
        if self.recording:
            self.event('fin', {'bad_frames': self.bad_frames, 'incomplete_samples': self.incomplete_samples})
            self.recording = False
            self.writer.stop_requested.set()
        return self.writer.folder if self.writer else None

    def _stamp(self):
        return {'pc_utc': utc_now(), 'elapsed_s': round(time.monotonic() - self.started_at, 6)}

    def event(self, kind, data):
        if self.recording:
            self.writer.submit('event', dict(self._stamp(), kind=kind,
                               data_json=json.dumps(data, ensure_ascii=False, separators=(',', ':'))))

    def observe_inputs(self, values):
        self.inputs = {key: values.get(key, 0) for key in ('rt', 'lt', 'steer', 'm1_rx', 'm1_ry', 'agv_slot')}

    def observe_intent(self, vx, vy, w, percentages):
        self.intent = dict(vx=vx, vy=vy, w=w, pct=tuple(percentages))
        key = (vx, vy, w, tuple(percentages), tuple(self.inputs.values()))
        now = time.monotonic()
        if key != self._last_intent_key or now - self._last_intent_at >= 0.5:
            self.event('intencion', dict(self.intent, inputs=dict(self.inputs)))
            self._last_intent_key, self._last_intent_at = key, now

    def observe_send(self, attempt):
        if not attempt:
            return
        self.event('envio_usb', attempt)
        if self.recording and attempt['ok'] and attempt['command_id']:
            self.sent[attempt['command_id']] = dict(attempt, intent=dict(self.intent), inputs=dict(self.inputs))
            while len(self.sent) > 4096:
                self.sent.popitem(last=False)

    def observe_config_request(self, percent, ramp_ms, correction):
        self._requested_limit_pct = percent
        self.event('config_solicitada', dict(percent=percent, ramp_ms=ramp_ms, correction=correction))

    def mark(self, text):
        self.event('marca_operador', {'text': str(text)[:1000] or 'Evento observado en pista'})

    def feed_line(self, line):
        if not line.startswith(('TEL:AGV:', 'OK:AGV:', 'ERR:AGV:')):
            return None
        now = time.monotonic()
        self.event('recepcion', {'line': line})
        if line.startswith(('TEL:AGV:D2:', 'TEL:AGV:D3:')):
            parsed = parse_diagnostic_part(line)
            if not parsed:
                self.bad_frames += 1
                return None
            part, seq, fields = parsed
            version = line.split(':', 3)[2]
            boot_id = fields.get('boot_id')
            stream = version, boot_id
            if boot_id is not None and boot_id in self._old_boot_ids:
                return None
            if version == 'D2' and part == 'C' and stream == self._stream and self._last_mcu_ms is not None:
                delta = (fields['mcu_ms'] - self._last_mcu_ms) & 0xffffffff
                if (delta > 0x80000000 and seq < (self._last_seq or 0) and
                        self._last_mcu_ms - fields['mcu_ms'] > 1000):
                    self.event('reloj_esp32_reiniciado_o_reordenado', fields)
                    self._stream = None
                    self.completed_ids.clear()
                    self.parts.clear()
            if stream == self._stream and seq in self.completed_ids:
                return None
            key = stream, seq
            group = self.parts.setdefault(key, {'since': now})
            group[part] = fields
            for old in list(self.parts):
                if len(self.parts) > 32 or now - self.parts[old]['since'] > 2:
                    del self.parts[old]
                    self.incomplete_samples += 1
            required = ('C', 'W', 'E', 'Q') if version == 'D3' else ('C', 'W', 'E')
            if key not in self.parts or not all(name in group for name in required):
                return None
            self.parts.pop(key)
            if stream != self._stream:
                previous_boot = self._stream[1] if self._stream else None
                if previous_boot is not None and boot_id is not None:
                    self._old_boot_ids.append(previous_boot)
                    self.event('reinicio_esp32', dict(previous_boot=previous_boot, boot_id=boot_id,
                                                     reset_reason=group['C']['reset_reason']))
                self._stream = stream
                self.completed_ids.clear()
                self._last_seq = self._last_mcu_ms = None
                self._last_config = None
                self._previous_ramping = False
                self._quiet_high_pwm_ms = [0.0] * 4
            if self._last_seq is not None and ((seq - self._last_seq) & 0xffffffff) > 0x80000000:
                self.event('muestra_fuera_de_orden', {'sample_id': seq, 'last_sample_id': self._last_seq})
                return None
            self.completed_ids.append(seq)
            sample = self._make_sample(version, seq, group, now)
            self.last_extended_at = now
        elif line.startswith('TEL:AGV:PWM:') and (self.last_extended_at is None or now - self.last_extended_at > 1.0):
            sample = self._legacy_sample(line)
            if sample is None:
                self.bad_frames += 1
                return None
        else:
            return None
        self.latest, self.latest_at = sample, now
        if self.recording:
            self.writer.submit('sample', dict(sample))
        return sample

    def _make_sample(self, version, seq, group, now):
        row = dict(self._stamp(), source=version, sample_id=seq, **group['C'])
        row['window_ms'], row['cpr'] = group['E']['window_ms'], group['E']['cpr']
        row['mode'] = MODES[row['mode']]
        row['received_action'] = action_label(*(row[f'received_{axis}_pct'] for axis in ('vx', 'vy', 'w')))
        row['sample_gap'] = ((seq - self._last_seq - 1) & 0xffffffff) if self._last_seq is not None else 0
        self._last_seq, self._last_mcu_ms = seq, row['mcu_ms']
        matched = self.sent.get(row['command_id'])
        row['matched_host_command'] = int(matched is not None)
        row['mixed_window'] = int(row['command_changes'] > 0 or row['window_ms'] == 0)
        row['battery_v'] = row['current_a'] = ''
        notes = []
        if version == 'D3':
            config = {key: value for key, value in group['Q'].items() if key != 'requested_pwm'}
            row.update(config, requested_limit_pct=self._requested_limit_pct)
            current = row['applied_limit_pct'], row['ramp_ms'], row['encoder_correction']
            changed = row['config_changed'] or (self._last_config is not None and current != self._last_config)
            row['config_changed'] = int(changed)
            if changed:
                notes.append('ventana con cambio de configuración PWM')
            if row['ramping'] or self._previous_ramping:
                notes.append('ventana con rampa PWM')
            row['mixed_window'] = int(row['mixed_window'] or changed or row['ramping'] or self._previous_ramping)
            self._last_config = current
            self._previous_ramping = bool(row['ramping'])
        if matched:
            for axis, value in zip(('vx', 'vy', 'w'), matched['percentages']):
                row[f'sent_{axis}_pct'] = value
            for axis in ('vx', 'vy', 'w'):
                row[f'intent_{axis}_' + ('rad_s' if axis == 'w' else 'mm_s')] = matched['intent'][axis]
            row['intent_action'] = action_label(*(matched['intent'][axis] for axis in ('vx', 'vy', 'w')))
            row['host_sent_elapsed_s'] = matched['monotonic_s'] - self.started_at
            row['send_to_receive_ms'] = round((now - matched['monotonic_s']) * 1000, 3)
            for field, key in (('rt', 'rt'), ('lt', 'lt'), ('left_x', 'steer'), ('right_x', 'm1_rx'), ('right_y', 'm1_ry')):
                row[f'input_{field}'] = matched['inputs'].get(key, '')
            if any(abs(row[f'sent_{axis}_pct'] - row[f'received_{axis}_pct']) > 0.11 for axis in ('vx', 'vy', 'w')):
                notes.append('orden recibida difiere de su ID enviado')
        else:
            notes.append('orden sin correlacion de host')
        if row['command_changes'] > 0 or not row['window_ms']:
            notes.append('ventana con cambio de orden o inicial')
        if row['mode'] == 'paro_enlace_preexistente':
            notes.append('firmware reporta paro de enlace preexistente')
        if row['sample_gap']:
            notes.append('faltan muestras completas')
        rates = []
        for i, wheel in enumerate(WHEELS):
            pulses = group['E']['pulses'][i]
            target = group['W']['target'][i]
            pwm = group['W']['pwm'][i]
            rpm = pulses * 60000 / (row['cpr'] * row['window_ms']) if row['window_ms'] else None
            for field, value in (('pulses', pulses), ('target_pct', target), ('pwm', pwm),
                                 ('trim', group['W']['trim'][i]), ('rpm_mag', rpm)):
                row[f'{wheel}_{field}'] = value if value is not None else ''
            steady = (not row['mixed_window'] and row['mode'] == 'conduccion' and
                      row['command_age_ms'] < 300 and row['sample_gap'] == 0 and abs(target) >= 25)
            high_pwm = 180
            if version == 'D3':
                row[f'{wheel}_requested_pwm'] = group['Q']['requested_pwm'][i]
                if abs(pwm) > row['applied_ceiling']:
                    notes.append(f'{wheel}: PWM excede techo reportado')
                high_pwm = max(55, min(180, math.ceil(0.9 * row['applied_ceiling'])))
            if steady and abs(pwm) >= high_pwm and pulses == 0:
                self._quiet_high_pwm_ms[i] += row['window_ms']
            else:
                self._quiet_high_pwm_ms[i] = 0
            if self._quiet_high_pwm_ms[i] >= 900:
                notes.append(f'{wheel}: PWM alto sin pulsos sostenidos')
            if steady and rpm is not None:
                rates.append(rpm / (abs(target) / 100))
        if len(rates) >= 2 and min(rates) > 0 and max(rates) / min(rates) > 1.5:
            notes.append('respuesta desigual entre ruedas segun sus objetivos')
        row['notes'] = '; '.join(notes)
        return row

    def _legacy_sample(self, line):
        try:
            _, _, _, p, _, r = line.split(':')
            pwm = [int(value) for value in p.split(',')]
            rpm = [abs(float(value)) for value in r.split(',')]
            if len(pwm) != 4 or len(rpm) != 4 or any(abs(v) > 255 for v in pwm) or not all(math.isfinite(v) for v in rpm):
                return None
        except (ValueError, TypeError):
            return None
        row = dict(self._stamp(), source='basica', matched_host_command=0,
                   notes='sin ID, pulsos crudos ni ventana; actualizar firmware para correlacion exacta')
        for wheel, p, r in zip(WHEELS, pwm, rpm):
            row[f'{wheel}_pwm'], row[f'{wheel}_rpm_mag'] = p, r
        return row


def write_report(folder):
    """Reanalizable desde CSV: python -m src.diagnostics.agv_diagnostics <carpeta>."""
    folder = Path(folder)
    with (folder/'muestras.csv').open(encoding='utf-8', newline='') as stream:
        rows = list(csv.DictReader(stream))
    correlated = [row for row in rows if row['source'] in ('D2', 'D3') and row['matched_host_command'] == '1']
    configured = [row for row in rows if row.get('applied_limit_pct')]
    boots = {row['boot_id'] for row in configured if row.get('boot_id')}
    lines = ['# Diagnóstico del AGV en pista', '', f'Muestras: {len(rows)}. Con orden correlacionada por ID: {len(correlated)}.', '',
             'Este informe observa; no modifica el control ni demuestra una causa eléctrica.',
             'Corriente, voltaje y torque: **no medidos**. RPM es magnitud del encoder de un canal.',
             'Los encoders no confirman la dirección real, deslizamiento ni desplazamiento del chasis.', '',
             '| Rueda | PWM máximo observado | RPM máxima | Ventanas con PWM alto sin pulsos sostenidos |',
             '| --- | --- | --- | --- |']
    for wheel in WHEELS:
        pwm = max((abs(float(r[f'{wheel}_pwm'])) for r in rows if r[f'{wheel}_pwm']), default=0)
        rpm = max((float(r[f'{wheel}_rpm_mag']) for r in rows if r[f'{wheel}_rpm_mag']), default=0)
        count = sum(f'{wheel}: PWM alto sin pulsos sostenidos' in r['notes'] for r in rows)
        lines.append(f'| {wheel} | {pwm:.0f}/255 | {rpm:.1f} | {count} |')
    if configured:
        limits = sorted({int(row['applied_limit_pct']) for row in configured})
        lines += ['', 'Límites aplicados observados: ' + ', '.join(f'{pct}%' for pct in limits) + '.',
                  f'Identificadores de arranque observados: {len(boots)}.']
    lines += ['', '## Momentos para revisar', '']
    findings = [r for r in rows if ('PWM alto sin pulsos sostenidos' in r['notes'] or
                'respuesta desigual' in r['notes'] or 'excede techo' in r['notes'] or
                r['mode'] == 'paro_enlace_preexistente' or
                r['sample_gap'] not in ('', '0') or r.get('config_changed') == '1')]
    for row in findings[:100]:
        lines.append(f"- {float(row['elapsed_s']):.2f} s; {row['received_action'] or 'sin orden correlacionada'}: {row['notes']}")
    if not findings:
        lines.append('No se observaron estos patrones en los datos recibidos; esto no certifica el montaje ni la alimentación.')
    if not correlated:
        lines.append('Falta telemetría D2/D3 correlacionada: revisar firmware y enlace antes de atribuir una respuesta pobre a los motores.')
    if any(r['reset_reason'] == '9' for r in rows):
        lines.append('El ESP32 informa BROWNOUT como motivo de su último arranque. Puede ser previo a esta sesión; no es un voltímetro.')
    lines += ['', '## Marcas del operador', '']
    with (folder/'eventos.csv').open(encoding='utf-8', newline='') as stream:
        markers = [r for r in csv.DictReader(stream) if r['kind'] == 'marca_operador']
    lines += [f"- {float(r['elapsed_s']):.2f} s: {json.loads(r['data_json'])['text']}" for r in markers] or ['Sin marcas.']
    lines += ['', '## Qué probar después según el registro', '',
              '- Si arranca solo con PWM mayor y responde bien después: calibrar mínimo PWM por rueda o ensayar un impulso de arranque breve; aún no se aplicó ninguno.',
              '- Si las RPM son desiguales con órdenes proporcionales: revisar correspondencia motor/encoder y después ajustar compensación por rueda y rampa.',
              '- PWM alto sin pulsos puede significar carga, rozamiento, alimentación, motor o encoder. Comparar la misma orden con el carro vacío y cargado.',
              '- Si llega a 255/255 y no gira, el software ya no tiene margen de PWM; hace falta identificar el límite físico. No permite deducir amperios ni voltios.',
              '- Revisar ventanas de cambios, muestras perdidas y órdenes sin ID antes de interpretar falta de respuesta como falta de fuerza.', '',
              'Los eventos completos y los datos crudos siguen en eventos.csv y muestras.csv. Cada encoder usa el CPR que declara el firmware, no el valor histórico del simulador.', '']
    try:
        if rows:
            plot_session(folder, rows)
            lines += ['![Órdenes, PWM y RPM durante la sesión](graficas.png)', '']
    except Exception as exc:
        lines.append(f'Gráfica no disponible: {type(exc).__name__}. Los CSV se conservaron.')
    (folder/'informe.md').write_text('\n'.join(lines), encoding='utf-8')
    return folder/'informe.md'


def plot_session(folder, rows):
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    fig = Figure(figsize=(12, 8), constrained_layout=True)
    FigureCanvasAgg(fig)
    axes = fig.subplots(3, 1, sharex=True)
    points = rows[::max(1, len(rows) // 5000)]
    times = [float(row['elapsed_s']) for row in points]
    for field, label in (('received_vx_pct', 'Avance'), ('received_vy_pct', 'Lateral'), ('received_w_pct', 'Giro')):
        axes[0].plot(times, [float(r[field]) if r[field] else math.nan for r in points], label=label)
    limits = [float(row['applied_ceiling']) if row.get('applied_ceiling') else math.nan for row in points]
    if any(math.isfinite(limit) for limit in limits):
        axes[1].step(times, limits, where='post', color='black', linestyle='--', label='Techo aplicado')
        axes[1].step(times, [-limit for limit in limits], where='post', color='black', linestyle='--')
    for wheel in WHEELS:
        for axis, field in ((axes[1], 'pwm'), (axes[2], 'rpm_mag')):
            axis.plot(times, [float(r[f'{wheel}_{field}']) if r[f'{wheel}_{field}'] else math.nan for r in points], label=wheel)
    for axis, label in zip(axes, ('Orden recibida (%)', 'PWM firmado (0..255)', 'RPM magnitud')):
        axis.set_ylabel(label); axis.grid(alpha=0.25); axis.legend(loc='upper right', ncol=4)
    axes[-1].set_xlabel('Tiempo de recepción en PC desde inicio de sesión (s)')
    fig.suptitle('AGV: órdenes recibidas, PWM aplicado y encoders (sin medición de corriente/voltaje)')
    fig.savefig(Path(folder)/'graficas.png', dpi=130)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Recrear informe y gráfica de una sesión AGV ya registrada')
    parser.add_argument('folder')
    print(write_report(parser.parse_args().folder))
