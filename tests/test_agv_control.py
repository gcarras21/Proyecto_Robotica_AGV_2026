"""Mezcla Mecanum y transporte de órdenes, sin abrir puertos ni mover motores."""
import os
import sys
import math
from unittest.mock import Mock

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import pytest

from config import ROVER_WHEEL_RADIUS, ROVER_TRACK_GAUGE, ROVER_WHEELBASE, ROVER_MAX_LINEAR_SPEED
from src.hardware import agv_link
from src.rover.differential_drive import DifferentialDriveBase, mix_mecanum_percent, WHEEL_ORDER


@pytest.fixture
def rover():
    return DifferentialDriveBase(ROVER_WHEEL_RADIUS, ROVER_TRACK_GAUGE, ROVER_WHEELBASE)


@pytest.mark.parametrize('twist,signs', [
    ((260, 0, 0), (1, 1, 1, 1)),
    ((-260, 0, 0), (-1, -1, -1, -1)),
    ((0, 260, 0), (-1, 1, 1, -1)),
    ((0, -260, 0), (1, -1, -1, 1)),
    ((0, 0, 2.2), (-1, 1, -1, 1)),
    ((0, 0, -2.2), (1, -1, 1, -1)),
])
def test_distinct_wheel_patterns_and_body_motion(rover, twist, signs):
    command = rover.command_holonomic(*twist, ROVER_MAX_LINEAR_SPEED)
    speeds = [command.wheel_speeds[name] for name in WHEEL_ORDER]
    assert tuple(1 if value > 0 else -1 for value in speeds) == signs
    pose = rover.update_odometry_holonomic(*speeds, dt=0.1)
    if twist[2] == 0:
        assert pose.theta == pytest.approx(0)
        assert pose.x == pytest.approx(twist[0] * 0.1)
        assert pose.y == pytest.approx(twist[1] * 0.1)
    else:
        assert pose.x == pose.y == 0
        assert math.copysign(1, pose.theta) == math.copysign(1, twist[2])


def test_mixed_turn_translation_preserves_ratio_with_wheel_limit(rover):
    command = rover.command_holonomic(260, -130, 2.2, ROVER_MAX_LINEAR_SPEED)
    wheels = command.wheel_speeds
    assert max(abs(value * rover.r) for value in wheels.values()) <= ROVER_MAX_LINEAR_SPEED + 1e-6
    # La trama cuantizada produce EXACTAMENTE las ruedas usadas por el simulador.
    expected = mix_mecanum_percent(*command.percentages)
    for name in WHEEL_ORDER:
        assert wheels[name] == pytest.approx(expected[name] * 260 / (100 * rover.r))
    rover.update_odometry_holonomic(*(wheels[name] for name in WHEEL_ORDER), dt=0.1)
    assert rover.linear_vy / rover.linear_vx == pytest.approx(-0.5, abs=0.035)
    assert rover.angular_w / rover.linear_vx == pytest.approx(2.2 / 260, abs=0.0004)


def test_deadband_diagonal_and_invalid_input(rover):
    assert mix_mecanum_percent(2, 0, 0) == dict.fromkeys(WHEEL_ORDER, 0)
    assert mix_mecanum_percent(3, 0, 0) == dict.fromkeys(WHEEL_ORDER, 3)
    command = rover.command_holonomic(260, -260, 0, 260)
    assert command.percentages == (50, -50, 0)
    assert command.wheel_speeds['FR'] == command.wheel_speeds['RL'] == 0
    for invalid in (math.nan, math.inf, -math.inf):
        command = rover.command_holonomic(invalid, 0, 0, 260)
        assert command.percentages == (0, 0, 0)
        assert not any(command.wheel_speeds.values())


@pytest.fixture
def sender(monkeypatch):
    clock = [10.0]
    monkeypatch.setattr(agv_link.time, 'monotonic', lambda: clock[0])
    return agv_link.AGVCommandSender(), Mock(send_raw=Mock(return_value=True)), clock


def test_sender_immediate_start_stop_and_zero_retry(sender):
    link, transport, clock = sender
    assert link.send(transport, (0, 0, 0))
    clock[0] += 0.001
    assert link.send(transport, (50, 0, 0))
    clock[0] += 0.001
    assert not link.send(transport, (60, 0, 0))
    assert link.send(transport, (0, 0, 0))  # Paro sin esperar al throttle.
    assert not link.send(transport, (0, 0, 0))
    clock[0] += 0.101
    assert link.send(transport, (0, 0, 0))  # Recupera un cero perdido en ESP-NOW.
    assert transport.send_raw.call_args.args == ('AGV:D:0,0,0\n',)


def test_sender_heartbeats_keep_drive_alive_and_retry_failed_usb(sender):
    link, transport, clock = sender
    transport.send_raw.return_value = False
    assert not link.send(transport, (100, 0, 0))
    assert link.last_command is None
    transport.send_raw.return_value = True
    assert link.send(transport, (100, 0, 0))
    for _ in range(20):
        clock[0] += 0.051
        assert link.send(transport, (100, 0, 0))
    clock[0] += 0.051
    transport.send_raw.return_value = False
    assert not link.send(transport, (0, 0, 0))
    assert link.last_command == (100, 0, 0)
    transport.send_raw.return_value = True
    assert link.send(transport, (0, 0, 0))
    assert link.stop(transport)
    transport.send_raw.assert_called_with('AGV:STOP\n')
    assert link.last_command is None


if __name__ == '__main__':
    pytest.main([__file__])
