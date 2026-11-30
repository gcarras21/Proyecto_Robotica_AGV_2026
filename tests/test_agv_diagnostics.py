"""Datos sintéticos para comprobar diagnóstico, no mediciones del robot real."""
import csv
import json
from unittest.mock import Mock

import pytest

from src.diagnostics import agv_diagnostics as diag
from src.hardware.agv_link import AGVCommandSender


def frames(seq=1, cmd=55, pulses=(5, 3, 0, 1), dt=150, changes=0, mode=0, age=10, ms=None):
    ms = seq * 150 if ms is None else ms
    return [f'TEL:AGV:D2:C:{seq},{ms},{cmd},{age},{changes},{mode},1000,0,0,0,0,1',
            f'TEL:AGV:D2:W:{seq},1000,1000,1000,1000,220,-210,200,210,1,-2,3,0',
            f'TEL:AGV:D2:E:{seq},{dt},20,' + ','.join(map(str, pulses))]


def feed(observer, **kwargs):
    result = None
    for line in frames(**kwargs):
        result = observer.feed_line(line)
    return result


@pytest.fixture
def observer(tmp_path, monkeypatch):
    clock = [100.0]
    monkeypatch.setattr(diag.time, 'monotonic', lambda: clock[0])
    monkeypatch.setattr(diag, 'plot_session', lambda *args: None)
    result = diag.AGVDiagnostics(tmp_path, settings={'old_simulator_cpr': 330})
    yield result, clock
    result.stop()
    if result.writer:
        result.writer.join(timeout=5)
        assert result.writer.finished.is_set()


def test_complete_correlated_samples_use_actual_window_and_firmware_cpr(observer):
    subject, clock = observer
    subject.start()
    subject.observe_inputs({'rt': 1, 'lt': 0, 'steer': 0, 'm1_rx': 0, 'm1_ry': 0.7})
    subject.observe_intent(260, 0, 0, (100, 0, 0))
    subject.observe_send(dict(monotonic_s=clock[0], command_id=55, percentages=(100, 0, 0), ok=True))
    clock[0] += 0.2
    row = feed(subject)
    assert row['matched_host_command'] == 1
    assert row['intent_action'] == row['received_action'] == 'adelante'
    assert row['input_rt'] == 1 and row['input_right_y'] == 0.7
    assert row['FL_rpm_mag'] == pytest.approx(100)
    assert row['FR_rpm_mag'] == pytest.approx(60) and row['FR_pwm'] == -210
    assert row['send_to_receive_ms'] == pytest.approx(200)
    assert row['battery_v'] == row['current_a'] == ''
    subject.mark('Se atoró al avanzar con carga')
    folder = subject.stop()
    subject.writer.join(timeout=5)
    assert not subject.writer.error
    with (folder/'muestras.csv').open(encoding='utf-8') as stream:
        saved = list(csv.DictReader(stream))
    assert saved[0]['command_id'] == '55' and saved[0]['cpr'] == '20'
    assert saved[0]['battery_v'] == saved[0]['current_a'] == ''
    metadata = json.loads((folder/'sesion.json').read_text(encoding='utf-8'))
    assert not metadata['automatic_control_actions']
    assert metadata['current_sensor'] is metadata['voltage_sensor'] is None
    assert 'Se atoró al avanzar con carga' in (folder/'informe.md').read_text(encoding='utf-8')


@pytest.mark.parametrize('line', [
    'TEL:AGV:D2:C:1,2', 'TEL:AGV:D2:X:1,2,3',
    'TEL:AGV:D2:E:1,150,0,0,0,0,0',
    'TEL:AGV:D2:E:1,150,20,-1,0,0,0',
    'TEL:AGV:D2:E:1,nan,20,0,0,0,0',
    'TEL:AGV:D2:C:1,100,55,10,0,0,1001,0,0,0,0,1',
    'TEL:AGV:D2:W:1,0,0,0,0,256,0,0,0,0,0,0,0',
])
def test_corrupt_or_partial_frames_are_not_measurements(line):
    assert diag.parse_diagnostic_part(line) is None


def test_out_of_order_parts_loss_and_duplicates_do_not_invent_zeros(observer):
    subject, clock = observer
    c, w, e = frames()
    assert subject.feed_line(e) is None
    assert subject.feed_line(w) is None
    row = subject.feed_line(c)
    assert row['FL_pulses'] == 5
    for line in (c, w, e):
        assert subject.feed_line(line) is None
    subject.feed_line(frames(seq=2)[0])  # Faltan W y E; no se emite una fila de ceros.
    assert subject.latest is row
    row = feed(subject, seq=3)
    assert row['sample_gap'] == 1
    clock[0] += 2.1
    subject.feed_line(frames(seq=4)[0])
    assert subject.incomplete_samples >= 1


def test_unmatched_commands_and_basic_telemetry_are_explicit(observer):
    subject, clock = observer
    subject.observe_intent(-260, 0, 0, (-100, 0, 0))
    row = feed(subject, cmd=123)
    assert row['matched_host_command'] == 0
    assert 'intent_action' not in row
    assert row['received_action'] == 'adelante'
    clock[0] += 1.1
    row = subject.feed_line('TEL:AGV:PWM:120,-120,0,120:RPM:50,-40,0,45')
    assert row['source'] == 'basica' and row['FR_rpm_mag'] == 40
    assert 'FL_pulses' not in row and 'cpr' not in row


def test_late_sample_does_not_make_a_giant_false_gap(observer):
    subject, _ = observer
    first = frames(seq=1)
    subject.feed_line(first[0])
    row = feed(subject, seq=2)
    subject.feed_line(first[1])
    assert subject.feed_line(first[2]) is None
    assert subject.latest is row
    row = feed(subject, seq=3)
    assert row['sample_gap'] == 0


def test_no_pulses_observation_never_changes_intent_or_output(observer):
    subject, clock = observer
    subject.observe_intent(260, 0, 0, (100, 0, 0))
    before = dict(subject.intent)
    for seq in range(1, 7):
        clock[0] += 0.15
        row = feed(subject, seq=seq, pulses=(0, 0, 0, 0))
    assert 'FL: PWM alto sin pulsos sostenidos' in row['notes']
    assert subject.intent == before and row['FL_pwm'] == 220
    row = feed(subject, seq=7, pulses=(0, 0, 0, 0), changes=1)
    assert row['mixed_window'] == 1 and 'sin pulsos sostenidos' not in row['notes']
    row = feed(subject, seq=8, pulses=(0, 0, 0, 0), mode=2, age=400)
    assert row['mode'] == 'paro_enlace_preexistente'
    assert 'sin pulsos sostenidos' not in row['notes']
    assert subject.intent == before


def test_first_window_is_not_a_zero_rpm_measurement(observer):
    subject, _ = observer
    row = feed(subject, dt=0, pulses=(0, 0, 0, 0))
    assert row['mixed_window'] == 1 and row['FL_rpm_mag'] == ''


def test_saturated_writer_drops_logs_instead_of_waiting(tmp_path):
    writer = diag.SessionWriter(tmp_path/'not_started', {}, capacity=1)
    writer.submit('sample', {'value': 1})
    writer.submit('sample', {'value': 2})
    assert writer.pending.qsize() == 1 and writer.dropped == 1
    writer.error = 'disco lleno'
    writer.submit('sample', {})
    assert writer.dropped == 2


def test_writer_disk_failure_is_contained(tmp_path):
    path = tmp_path/'already_exists'
    path.mkdir()
    writer = diag.SessionWriter(path, {})
    writer.run()
    assert writer.finished.is_set() and 'FileExistsError' in writer.error


def test_diagnostic_ids_do_not_change_wheel_axes_or_rate(monkeypatch):
    now = [10.0]
    monkeypatch.setattr(diag.time, 'monotonic', lambda: now[0])
    transport = Mock(send_raw=Mock(return_value=True))
    sender = AGVCommandSender()
    assert sender.send(transport, (40, -30, 20), diagnostics=True)
    frame = transport.send_raw.call_args.args[0]
    assert frame.startswith('AGV:D:40,-30,20,')
    assert int(frame.strip().split(',')[-1]) == sender.last_attempt['command_id']
    assert not sender.send(transport, (40, -30, 20), diagnostics=True)
    assert sender.last_attempt is None
    now[0] += 0.051
    assert sender.send(transport, (40, -30, 20))
    transport.send_raw.assert_called_with('AGV:D:40,-30,20\n')
    last_command, last_at = sender.last_command, sender.last_sent_at
    sender.configure_diagnostics(transport, False)
    transport.send_raw.assert_called_with('AGV:DIAG:0\n')
    assert (sender.last_command, sender.last_sent_at) == (last_command, last_at)


def test_report_plots_are_generated_from_samples(tmp_path, monkeypatch):
    # Esta gráfica solo vive en tmp_path y contiene datos sintéticos identificados.
    path = tmp_path/'synthetic_session'
    writer = diag.SessionWriter(path, {'synthetic_test_data': True})
    clock = [100.0]
    monkeypatch.setattr(diag.time, 'monotonic', lambda: clock[0])
    observer = diag.AGVDiagnostics(tmp_path)
    for i in range(1, 6):
        clock[0] += 0.15
        writer.submit('sample', feed(observer, seq=i))
    writer.stop_requested.set()
    writer.start(); writer.join(timeout=30)
    assert writer.finished.is_set() and not writer.error
    with (path/'muestras.csv').open(encoding='utf-8') as stream:
        rows = list(csv.DictReader(stream))
    assert float(rows[-1]['elapsed_s']) > float(rows[0]['elapsed_s'])
    assert (path/'graficas.png').stat().st_size > 1000
    text = (path/'informe.md').read_text(encoding='utf-8')
    assert '**no medidos**' in text and 'muestras.csv' in text
