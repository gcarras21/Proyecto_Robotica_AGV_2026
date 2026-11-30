"""Pruebas de configuración, simulación y telemetría D3 sin hardware."""
from unittest.mock import Mock

import pytest

from src.diagnostics.agv_diagnostics import AGVDiagnostics, parse_diagnostic_part
from src.hardware import agv_link
from src.hardware.agv_link import AGVCommandSender, AGVConfigLink, AGVDriveConfig, parse_config_ack
from src.rover.differential_drive import AGVPwmEstimate, WHEEL_ORDER


def test_config_coalesces_updates_and_leaves_drive_heartbeat_unchanged(monkeypatch):
    clock = [10.0]
    monkeypatch.setattr(agv_link.time, 'monotonic', lambda: clock[0])
    driver = AGVCommandSender()
    link = AGVConfigLink()
    port = Mock(send_raw=Mock(return_value=True))
    assert driver.send(port, (100, 0, 0))
    assert link.send_due(port)['ok']
    port.send_raw.assert_called_with('AGV:CFG:60,600,1\n')
    for tick in (0.025, 0.05, 0.075):
        clock[0] = 10.0 + tick
        link.request(AGVDriveConfig(round(tick * 1000)))
        assert link.send_due(port) is None
    link.request(AGVDriveConfig(45, 600, False), resend=True)
    clock[0] = 10.1
    assert link.send_due(port)['ok']
    port.send_raw.assert_called_with('AGV:CFG:45,600,0\n')
    clock[0] = 11.09
    assert link.send_due(port) is None
    clock[0] = 11.1
    assert link.send_due(port)['ok']
    port.send_raw.assert_called_with('AGV:CFG:45,600,0\n')
    assert driver.last_command == (100, 0, 0) and driver.last_sent_at == 10.0
    assert driver.send(port, (0, 0, 0))
    port.send_raw.assert_called_with('AGV:D:0,0,0\n')


def test_config_ack_loss_reboot_and_reconnect(monkeypatch):
    clock = [10.0]
    monkeypatch.setattr(agv_link.time, 'monotonic', lambda: clock[0])
    link = AGVConfigLink()
    port = Mock(send_raw=Mock(return_value=True))
    link.request(AGVDriveConfig(80))
    assert link.send_due(port)['ok']
    assert link.reported() is None
    link.receive(*parse_config_ack('OK:AGV:CFG:80,600,1,48'))
    assert link.reported() == link.requested
    clock[0] = 10.2
    link.receive(*parse_config_ack('OK:AGV:CFG:60,600,1,49'))
    assert link.reported().percent == 60
    assert link.send_due(port)['ok']
    link.receive(*parse_config_ack('OK:AGV:CFG:80,600,1,48'))
    assert link.reported().percent == 60
    clock[0] = 13
    assert link.reported() is None
    link.reset_connection()
    assert link.reported() is None and link.requested.percent == 80
    assert link.send_due(port)['ok']


@pytest.mark.parametrize('line', ['ERR:AGV:CFG:INVALID', 'OK:AGV:CFG:101,600,1,7',
                                  'OK:AGV:CFG:80,600,2,7', 'OK:AGV:CFG:80,0,1,7',
                                  'OK:AGV:CFG:80,600,1,4294967296'])
def test_invalid_ack_has_no_reported_config(line):
    assert parse_config_ack(line) is None


def test_simulation_respects_proportions_limit_ramp_reversal_and_release():
    subject = AGVPwmEstimate()
    nominal = dict(zip(WHEEL_ORDER, (10, -5, 5, -10)))
    for _ in range(30):
        actual = subject.step(nominal, 10, 60, 600, 0.020)
    assert list(actual.values()) == pytest.approx([6, -3, 3, -6])
    actual = subject.step(nominal, 10, 10, 600, 0.020)
    assert list(actual.values()) == pytest.approx([1, -0.5, 0.5, -1])
    reverse = {wheel: -v for wheel, v in nominal.items()}
    for _ in range(29):
        actual = subject.step(reverse, 10, 10, 600, 0.020)
        assert actual['FL'] > 0
    assert subject.step(reverse, 10, 10, 600, 0.020)['FL'] == pytest.approx(0)
    assert subject.step(reverse, 10, 10, 600, 0.020)['FL'] < 0
    assert not any(subject.step(nominal, 10, 0, 600, 0.020).values())
    assert not any(subject.step(dict.fromkeys(WHEEL_ORDER, 0), 10, 100, 600, 0.020).values())


def d3_frames(seq, boot, changed=0, ramping=0):
    return (f'TEL:AGV:D3:C:{seq},{boot},150,55,10,0,0,1000,0,0,0,0,1',
            f'TEL:AGV:D3:W:{seq},{boot},1000,1000,1000,1000,153,108,153,153,0,0,0,0',
            f'TEL:AGV:D3:E:{seq},{boot},150,20,5,3,0,1',
            f'TEL:AGV:D3:Q:{seq},{boot},60,153,600,0,{ramping},{changed},198,108,153,153')


def test_d3_uses_complete_sample_never_mixes_boots_and_preserves_raw_encoders(tmp_path):
    diagnostics = AGVDiagnostics(tmp_path)
    diagnostics.observe_config_request(70, 600, True)
    command, wheels, encoders, config = d3_frames(1, 24, changed=1, ramping=1)
    assert diagnostics.feed_line(config) is None
    assert diagnostics.feed_line(wheels) is None
    assert diagnostics.feed_line(d3_frames(1, 25)[2]) is None
    assert diagnostics.feed_line(command) is None
    row = diagnostics.feed_line(encoders)
    assert row['boot_id'] == 24 and row['source'] == 'D3'
    assert row['FL_pulses'] == 5 and row['FL_trim'] == 0 and row['encoder_correction'] == 0
    assert row['FL_requested_pwm'] == 198 and row['FL_pwm'] == 153
    assert row['requested_limit_pct'] == 70 and row['applied_limit_pct'] == 60
    assert row['config_changed'] and row['ramping'] and row['mixed_window']
    assert row['battery_v'] == row['current_a'] == ''
    for line in d3_frames(1, 25):
        row = diagnostics.feed_line(line) or row
    assert row['boot_id'] == 25 and row['sample_gap'] == 0
    assert all(diagnostics.feed_line(line) is None for line in d3_frames(2, 24))
    assert parse_diagnostic_part(config.replace(',153,600,', ',154,600,')) is None
