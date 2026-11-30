import os
import sys
import pytest

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.hardware.joint_calibration import joint_to_hardware, joint_from_hardware
from src.hardware.serial_manager import SerialManager


@pytest.mark.parametrize('joint', ['H', 'P'])
@pytest.mark.parametrize('angle,expected', [(0,180), (87,93), (90,90), (93,87), (180,0)])
def test_shoulder_and_pitch_reverse_physical_direction(joint, angle, expected):
    assert joint_to_hardware(joint, angle) == expected
    assert joint_from_hardware(joint, expected) == pytest.approx(angle)


@pytest.mark.parametrize('angle', [-180, -90, 0, 90, 180])
def test_base_remains_signed_without_servo_inversion(angle):
    assert joint_to_hardware('B', angle) == angle


def test_feedback_unwraps_zero_without_hiding_exceeded_range():
    assert joint_from_hardware('H', 359.8) == pytest.approx(180.2)
    assert joint_from_hardware('H', 181) == pytest.approx(-1)


@pytest.mark.parametrize('value', [-1, 181, float('nan'), float('inf')])
def test_invalid_hardware_targets_are_rejected(value):
    with pytest.raises(ValueError):
        joint_to_hardware('H', value)


def test_raw_rearm_invalidates_cached_shoulder_target():
    class Port:
        is_open = True
        in_waiting = 0
        def __init__(self): self.writes = []
        def write(self, data): self.writes.append(data)
    manager = SerialManager.__new__(SerialManager)
    manager.arduino = Port()
    manager.last_sent = {}
    manager.send_command('H', 100)
    manager.send_command('H', 100)
    assert len(manager.arduino.writes) == 1
    manager.send_raw('REARM_H')
    manager.send_command('H', 100)
    assert manager.arduino.writes == [b'H:100\n', b'REARM_H\n', b'H:100\n']


if __name__ == '__main__':
    pytest.main([__file__])
