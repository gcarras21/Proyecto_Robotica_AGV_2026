"""El diagnóstico debe conservar datos sin esperar el fin de una trama USB."""
from unittest.mock import Mock

from src.hardware.serial_manager import SerialManager


class BufferedPort:
    is_open = True

    def __init__(self, data=b''):
        self.data = bytearray(data)
        self.write = Mock()
        self.readline = Mock(side_effect=AssertionError('No esperar a newline'))
        self.reset_input_buffer = Mock(side_effect=AssertionError('No descartar telemetría'))

    @property
    def in_waiting(self):
        return len(self.data)

    def read(self, n):
        assert n <= len(self.data)
        result = bytes(self.data[:n])
        del self.data[:n]
        return result


def manager(data=b''):
    result = SerialManager.__new__(SerialManager)
    result.arduino = BufferedPort(data)
    result.last_sent = {}
    result._rx_pending = bytearray()
    return result


def test_partial_usb_frames_are_retained_without_waiting():
    subject = manager(b'TEL:AGV:D2:C:1,150')
    assert subject.read_incoming_lines() == []
    subject.arduino.data.extend(b',55,10,0,0,1000,0,0,0,0,1\r\nTEL:H:90:T:90\nPART')
    assert subject.read_incoming_lines() == ['TEL:AGV:D2:C:1,150,55,10,0,0,1000,0,0,0,0,1', 'TEL:H:90:T:90']
    assert subject._rx_pending == b'PART'
    subject.arduino.readline.assert_not_called()


def test_arm_send_does_not_discard_agv_data_or_change_command():
    subject = manager(b'TEL:AGV:PWM:1,2,3,4:RPM:1,2,3,4\n' * 30)
    before = bytes(subject.arduino.data)
    assert subject.send_command('P', 87)
    assert bytes(subject.arduino.data) == before
    subject.arduino.write.assert_called_once_with(b'P:87\n')
    subject.arduino.reset_input_buffer.assert_not_called()
    assert len(subject.read_incoming_lines()) == 30


def test_failed_arm_write_is_reported_and_can_be_retried():
    subject = manager()
    subject.arduino.write.side_effect = OSError('enlace desconectado')
    assert subject.send_command('H', 95) is False
    assert 'H' not in subject.last_sent
    subject.arduino.write.side_effect = None
    assert subject.send_command('H', 95) is True
    assert subject.last_sent['H'] == 95
