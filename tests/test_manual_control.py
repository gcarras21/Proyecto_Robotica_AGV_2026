"""Control manual: widgets Qt reales, XInput y transporte físico simulados."""
import math
import os
import sys
from types import SimpleNamespace, MethodType
from unittest.mock import Mock, call

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import pytest
from PyQt6.QtWidgets import QApplication, QWidget, QPushButton

from config import JOINT_LIMITS, SERVO_CALIBRATION
from src.core.kinematics import Kinematics
from src.ui.qt import main_window
from src.ui.qt.workers import gamepad_worker
from src.ui.qt.workers import vision_worker


class ViewportStub(QWidget):
    def __init__(self):
        super().__init__()
        self.agv_trail = []

    def set_arm_state(self, points, matrices, opening):
        self.points = points

    def set_agv_pose(self, *args):
        pass

    def set_camera_preset(self, *args):
        pass

    def reset_camera(self):
        pass


@pytest.fixture(scope='session')
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def window(app, monkeypatch, tmp_path):
    monkeypatch.setattr(main_window, 'VISION_SETTINGS_PATH', tmp_path / 'ui_settings.json')
    monkeypatch.setattr(main_window, 'GLRobotViewport', ViewportStub)
    monkeypatch.setattr(gamepad_worker.GamepadWorker, 'start', lambda self: None)
    monkeypatch.setattr(gamepad_worker.GamepadWorker, 'stop', lambda self: None)
    monkeypatch.setattr(main_window.serial.tools.list_ports, 'comports', lambda: [])
    monkeypatch.setattr(main_window, 'SerialManager', Mock(side_effect=AssertionError('No abrir puertos en pruebas')))
    monkeypatch.setattr(vision_worker, 'Camera', Mock(side_effect=AssertionError('No abrir cámaras en pruebas')))
    monkeypatch.setattr(main_window.QMessageBox, 'warning', Mock())
    result = main_window.IndustrialPendantWindow()
    result.gamepad_worker._needs_neutral = False
    result.serial_manager = SimpleNamespace(send_command=Mock(), send_raw=Mock(), close=Mock())
    result.is_hardware_connected = True
    yield result
    result.close()


def set_request(window, target, roll=90):
    for spin, value in zip((window.spin_x, window.spin_y, window.spin_z, window.spin_pitch, window.spin_yaw), (*target, roll)):
        spin.setValue(value)


def test_coordinates_button_applies_roll_and_preserves_pose(window):
    target = window.kin.get_ee_pose(0, 45, 60, 60)
    window._apply_joint_values(dict(zip(('B','H','C','P'), (0,45,60,60))))
    set_request(window, target, roll=123)
    button = next(b for b in window.findChildren(QPushButton) if 'Salto Directo' in b.text())
    button.click()
    result = window.kin.get_ee_pose(*(window.servos[k] for k in ('B','H','C','P')))
    assert math.dist(result[:3], target[:3]) < 0.15
    assert result[3] == pytest.approx(target[3])
    assert window.servos['H'] == pytest.approx(45, abs=0.2)
    assert window.servos['Y'] == 123
    assert window.joint_sliders['Y'].value() == 123


def test_unreachable_orientation_sends_no_motor_command(window):
    before = window.servos.copy()
    set_request(window, (150, 0, 50, 45), roll=120)
    window.execute_direct_ik()
    assert window.servos == before
    window.serial_manager.send_command.assert_not_called()
    main_window.QMessageBox.warning.assert_called_once()


def test_small_joystick_steps_survive_slider_quantization(window):
    window._apply_joint_values(dict(zip(('B','H','C','P'), (0,45,60,60))))
    origin = window.target_x
    for _ in range(30):
        window.on_arm_cartesian_cmd(0.05, 0, 0)
    assert window.target_x == pytest.approx(origin + 1.5, abs=1e-5)
    assert window.target_pitch == pytest.approx(-30, abs=1e-5)
    assert window.servos['H'] != int(window.servos['H'])


def test_wrist_and_presets_resynchronize_following_jog(window):
    window.on_arm_wrist_cmd(-2, 3)
    assert window.servos['P'] == 88
    assert window.servos['Y'] == 93
    assert window.target_pitch == pytest.approx(2)
    window.set_preset_pose(45, 60, 60)
    target = window.kin.get_ee_pose(0, 45, 60, 60)
    assert window.target_x == pytest.approx(target[0])
    window.on_arm_cartesian_cmd(0.1, 0, 0)
    assert window.target_x == pytest.approx(target[0] + 0.1, abs=1e-5)


def test_home_cancels_pending_rrt_and_accepts_fractional_waypoints(window):
    path = [(0,90,0,90), (0,89.5,1.25,88.75)]
    window.animate_trajectory(path, roll=120)
    while window._trajectory_path:
        previous_roll = window.servos['Y']
        window._advance_trajectory()
        assert abs(window.servos['Y'] - previous_roll) <= 2.00001
    assert window.servos['C'] == 1.25
    assert window.servos['Y'] == 120
    window.animate_trajectory(path)
    window.go_home()
    window._advance_trajectory()
    assert not window._trajectory_path
    assert not window._trajectory_timer.isActive()
    assert window.servos == {k:v['init'] for k,v in JOINT_LIMITS.items()}


def test_permission_blocks_every_arm_gamepad_action(window):
    window.on_arm_auth_changed(False)
    before = window.servos.copy()
    window.on_arm_gripper_cmd()
    window.on_arm_home_cmd()
    window.on_arm_wrist_cmd(-2, 3)
    window.on_arm_cartesian_cmd(1, 1, 1)
    assert window.servos == before
    window.serial_manager.send_command.assert_not_called()


def test_estop_sends_stop_and_blocks_pending_and_manual_commands(window):
    window.animate_trajectory([(0,90,0,90), (0,80,10,80)])
    before = window.servos.copy()
    window.emergency_stop()
    # El heartbeat de cero del carrito puede acompañar al STOP general.
    assert [c for c in window.serial_manager.send_raw.call_args_list
            if c.args[0] != 'AGV:D:0,0,0\n'] == [call('STOP\n')]
    window._advance_trajectory()
    window.go_home()
    window.toggle_gripper()
    window.on_arm_wrist_cmd(-2, 3)
    window.on_arm_cartesian_cmd(1, 0, 0)
    window.set_preset_pose(40, 60, 60)
    window.jog_hombro_deg(10)
    window.set_current_as_home()
    assert window.servos == before
    assert not window._trajectory_timer.isActive()
    window.serial_manager.send_command.assert_not_called()
    window.resume_manual_control()
    assert not window.steppers_energized
    assert window.gamepad_worker._needs_neutral
    window.on_arm_gripper_cmd()
    window.on_arm_home_cmd()
    window.on_arm_cartesian_cmd(1, 0, 0)
    window.serial_manager.send_command.assert_not_called()


class XInputStub:
    def __init__(self, slots=(0,1)):
        self.slots = slots
        self.data = {i: {'triggers': (0,0), 'thumbs': ((0,0),(0,0)), 'buttons': {}} for i in range(4)}

    def get_connected(self):
        return tuple(i in self.slots for i in range(4))

    def get_state(self, slot):
        return self.data[slot]

    def get_trigger_values(self, state):
        return state['triggers']

    def get_thumb_values(self, state):
        return state['thumbs']

    def get_button_values(self, state):
        return state['buttons']

    def set_vibration(self, *args):
        pass


@pytest.fixture
def pad(app, monkeypatch):
    device = XInputStub()
    monkeypatch.setattr(gamepad_worker, 'XInput', device)
    worker = gamepad_worker.GamepadWorker()
    worker.poll_once()  # Asignación inicial con mandos en neutro.
    return worker, device


def test_single_pad_swap_restores_authorization(pad):
    worker, device = pad
    auth = []
    worker.arm_auth_changed.connect(auth.append)
    worker.set_arm_authorized(False)
    device.slots = (2,)
    worker.poll_once()
    assert worker.agv_slot == 2 and worker.arm_slot == -1
    worker.swap_slots()
    worker.poll_once()
    assert worker.arm_slot == 2 and worker.agv_slot == -1
    assert worker.arm_authorized and auth[-1] is True


def test_agv_a_requests_vision_once_and_releasing_trigger_still_stops(pad):
    worker, device = pad
    vision, drive = [], []
    worker.vision_pick_requested.connect(lambda: vision.append(True))
    worker.agv_drive_cmd.connect(lambda *values: drive.append(values))
    device.data[0]['buttons'] = {'A': True}
    device.data[0]['triggers'] = (0,1)
    worker.poll_once()
    assert vision == [True] and drive[-1][0] == 260
    device.data[0]['triggers'] = (0,0)
    worker.poll_once()
    assert drive[-1] == (0,0,0,0,0)
    assert vision == [True]  # Retener A no repite solicitudes.
    device.slots = ()
    worker.poll_once()
    assert drive[-1] == (0,0,0,0,0)


def test_buttons_are_edges_and_not_replayed_after_permission(pad):
    worker, device = pad
    gripper, home = [], []
    worker.gripper_toggle_cmd.connect(lambda: gripper.append(True))
    worker.go_home_cmd.connect(lambda: home.append(True))
    worker.set_arm_authorized(False)
    device.data[1]['buttons'] = {'A': True, 'X': True}
    worker.poll_once()
    worker.set_arm_authorized(True)
    worker.poll_once()
    assert not gripper and not home
    device.data[1]['buttons'] = {}
    worker.poll_once()
    device.data[1]['buttons'] = {'A': True, 'X': True}
    worker.poll_once()
    worker.poll_once()
    assert len(gripper) == len(home) == 1


def test_sticks_dpad_and_rearm_neutral_gate(pad):
    worker, device = pad
    moves, wrist = [], []
    worker.arm_jog_cmd.connect(lambda *q: moves.append(q))
    worker.arm_wrist_cmd.connect(lambda *q: wrist.append(q))
    device.data[1]['thumbs'] = ((0.5,1),(0,1))
    device.data[1]['buttons'] = {'DPAD_UP': True, 'DPAD_RIGHT': True}
    worker.poll_once()
    assert moves[-1] == (4.5,0,4.5)
    assert wrist[-1] == (-2,3)
    worker.set_inputs_enabled(False)
    worker.poll_once()
    worker.set_inputs_enabled(True)
    worker._last_ik_time = 0
    worker.poll_once()
    assert len(moves) == 1
    device.data[1]['thumbs'] = ((0,0),(0,0))
    device.data[1]['buttons'] = {}
    worker.poll_once()
    device.data[1]['thumbs'] = ((1,0),(0,0))
    worker._last_ik_time = 0
    worker.poll_once()
    assert moves[-1] == (0,-1.5,0)


@pytest.fixture
def legacy():
    # No construir una ventana Tk ni iniciar lectura de dispositivos.
    from src.ui.gui_pendant import RobotPendantApp
    class Var:
        def __init__(self, value): self.value = value
        def get(self): return self.value
        def set(self, value): self.value = value
    harness = SimpleNamespace(
        kin=Kinematics(), servos={k:Var(v['init']) for k,v in JOINT_LIMITS.items()},
        slider_labels={k:SimpleNamespace(configure=Mock()) for k in JOINT_LIMITS},
        _motion_job=None, connected=True, serial=SimpleNamespace(send_command=Mock()),
        update_plot=Mock(), after=Mock(return_value='scheduled'), after_cancel=Mock(),
        get_step_size=lambda: 1.5,
    )
    for name in ('_sync_manual_target','_cancel_manual_motion','_read_manual_pose','solve_ik',
                 'start_path_execution','move_step','send_to_arduino'):
        setattr(harness, name, MethodType(getattr(RobotPendantApp, name), harness))
    harness.coords = {k:Var(str(v)) for k,v in zip(('X','Y','Z','Pitch','Yaw'), (230,0,242,0,90))}
    return harness, Var


def test_legacy_coordinates_reach_fractional_goal_and_roll(legacy):
    harness, Var = legacy
    for k,v in zip(('B','H','C','P'), (0,45,60,60)):
        harness.servos[k].set(v)
    target = harness.kin.get_ee_pose(0,45,60,60)
    harness.coords = {k:Var(str(v)) for k,v in zip(('X','Y','Z','Pitch','Yaw'), (*target, 105.5))}
    harness.solve_ik()
    for _ in range(100):
        if not harness.is_moving:
            break
        harness.move_step()
    assert not harness.is_moving
    angles = tuple(harness.servos[k].get() for k in ('B','H','C','P'))
    assert harness.kin.get_ee_pose(*angles) == pytest.approx(target, abs=1e-5)
    assert harness.servos['Y'].get() == 105.5


@pytest.mark.parametrize('key', ('B','H','C','P','Y','G'))
def test_both_interfaces_use_same_calibration(legacy, window, key):
    harness, _ = legacy
    for angle in (JOINT_LIMITS[key]['min'], JOINT_LIMITS[key]['init'], JOINT_LIMITS[key]['max']):
        harness.send_to_arduino(key, angle)
        harness.serial.send_command.assert_called_with(key, window.angle_to_hardware_pwm(key, angle))


def test_rrt_button_uses_requested_roll(window, monkeypatch):
    target = window.kin.get_ee_pose(0, 45, 60, 60)
    set_request(window, target, roll=130)
    monkeypatch.setattr(window.rrt, 'plan', lambda start, end: [start, end])
    button = next(b for b in window.findChildren(QPushButton) if 'RRT Plan' in b.text())
    button.click()
    while window._trajectory_path:
        window._advance_trajectory()
    assert window.servos['Y'] == 130
    assert window.target_pitch == pytest.approx(-30, abs=1e-5)


def test_legacy_driver_error_keeps_polling(legacy):
    from src.ui.gui_pendant import RobotPendantApp
    harness, _ = legacy
    harness._closing = False
    harness._poll_xbox_once = Mock(side_effect=OSError('Dispositivo desconectado'))
    harness.drive_agv = Mock()
    harness.xbox_loop = MethodType(RobotPendantApp.xbox_loop, harness)
    harness.xbox_loop()
    harness.drive_agv.assert_called_once_with(0.0, 0.0)
    harness.after.assert_called_once_with(33, harness.xbox_loop)


def test_base_stick_crosses_center_in_both_directions(window):
    window._apply_joint_values({'B':60})
    before = [window.servos[k] for k in ('H','C','P')]
    for _ in range(80):
        window.on_arm_jog_cmd(0,-1.5,0)
    assert window.servos['B'] == pytest.approx(-60)
    assert window.viewport_main.points[-1][1] < 0
    for _ in range(80):
        window.on_arm_jog_cmd(0,1.5,0)
    assert window.servos['B'] == pytest.approx(60)
    assert window.viewport_main.points[-1][1] > 0
    assert [window.servos[k] for k in ('H','C','P')] == before


def test_signed_base_slider_still_moves_both_sides(window):
    slider = window.joint_sliders['B']
    assert (slider.minimum(),slider.maximum()) == (-180,180)
    slider.setValue(-90)
    assert window.servos['B'] == -90
    assert window.viewport_main.points[-1][1] == pytest.approx(-230)
    slider.setValue(90)
    assert window.servos['B'] == 90
    assert window.viewport_main.points[-1][1] == pytest.approx(230)


def feed_shoulder(window, *lines):
    window.serial_manager.read_incoming_lines = Mock(return_value=list(lines))
    window.poll_serial_telemetry()


def test_sensor_loss_is_visible_and_does_not_block_kinematics(window):
    window._apply_joint_values({'H': 100})
    feed_shoulder(window, 'TEL:H:90:T:90:M:0:VALID:0:FAULT:NO_MAGNET:CALIB:1')
    assert not window._shoulder_sensor_fault
    assert 'Respaldo abierto' in window.lbl_as5600_status.text()
    assert 'SIN IMÁN' in window.lbl_as5600_status.text()
    assert not hasattr(window, 'btn_rearm_sensor')
    assert window._apply_joint_values({'H': 95})
    assert window.servos['H'] == 95
    window.on_arm_jog_cmd(0, -1.5, 0)
    assert window.servos['B'] == -1.5


def test_shoulder_feedback_uses_reversed_frame_and_allows_weak_magnet(window):
    feed_shoulder(window, 'TEL:H:100:T:100:M:2:VALID:1:FAULT:NONE:CALIB:1')
    assert '80.0°' in window.lbl_as5600_status.text()
    assert 'DÉBIL' in window.lbl_as5600_status.text()
    assert not window._shoulder_sensor_fault
    assert window._apply_joint_values({'H': 85})
    assert window.servos['H'] == 85
    window.serial_manager.send_command.assert_called_with('H', 95)


def test_home_calibration_waits_for_esp32_ack_and_does_not_power_motors(window):
    window._apply_joint_values({'H':100})
    window.serial_manager.send_raw.reset_mock()
    window.set_current_as_home()
    assert window.servos['H'] == 100
    assert [c for c in window.serial_manager.send_raw.call_args_list
            if c.args[0] != 'AGV:D:0,0,0\n'] == [call('SET_HOME\n')]
    feed_shoulder(window,'ERR:HOME:SENSOR_NOT_READY')
    assert window.servos['H'] == 100
    window.set_current_as_home()
    feed_shoulder(window,'OK:HOME_SAVED_NVS:90.0')
    assert window.servos['H'] == 90


def test_agv_right_stick_omnidirectional_drive_and_telemetry(pad, window):
    worker, device = pad
    omni = []
    worker.agv_omni_cmd.connect(lambda *vals: omni.append(vals))
    device.data[0]['thumbs'] = ((0.0, 0.0), (1.0, 0.5))
    worker.poll_once()
    assert omni[-1][0] == pytest.approx(0.0)  # Der Y no debe avanzar.
    assert omni[-1][1] == pytest.approx(-260.0)
    assert omni[-1][2] == pytest.approx(0.0)

    window.serial_manager.send_raw.reset_mock()
    window.rover.reset_odometry()
    window.on_agv_omni_cmd(130.0, -260.0, 0.0)
    window.serial_manager.send_raw.assert_called_with('AGV:D:33,-67,0\n')
    assert window.rover.pose.x > 0.0 and window.rover.pose.y < 0.0

    window.on_agv_omni_cmd(0.0, 0.0, 0.0)
    window.serial_manager.send_raw.assert_called_with('AGV:D:0,0,0\n')
    feed_shoulder(window, 'TEL:AGV:PWM:120,-120,-120,120:RPM:85,-85,-85,85')
    assert 'RPM:85,-85,-85,85' in window.lbl_agv_hw_tel.text()


@pytest.mark.parametrize('triggers,thumbs,expected', [
    ((0, 1), ((0, 0), (0, 0)), (260, 0, 0)),
    ((1, 0), ((0, 0), (0, 0)), (-260, 0, 0)),
    ((0, 0), ((-1, 0), (0, 0)), (0, 0, 2.2)),
    ((0, 0), ((1, 0), (0, 0)), (0, 0, -2.2)),
    ((0, 0), ((0, 0), (-1, 0)), (0, 260, 0)),
    ((0, 0), ((0, 0), (1, 0)), (0, -260, 0)),
    ((0, 0), ((0, 0), (0, 1)), (0, 0, 0)),
    ((0, 0), ((0, 0), (0, -1)), (0, 0, 0)),
])
def test_agv_exact_requested_mapping(pad, triggers, thumbs, expected):
    worker, device = pad
    commands = []
    worker.agv_omni_cmd.connect(lambda *values: commands.append(values))
    device.data[0].update(triggers=triggers, thumbs=thumbs)
    worker.poll_once()
    assert commands[-1] == pytest.approx(expected)


def test_agv_x_still_toggles_permission_once_per_press(pad):
    worker, device = pad
    device.data[0]['buttons'] = {'X': True}
    worker.poll_once()
    assert not worker.arm_authorized
    worker.poll_once()
    assert not worker.arm_authorized
    device.data[0]['buttons'] = {}
    worker.poll_once()
    device.data[0]['buttons'] = {'X': True}
    worker.poll_once()
    assert worker.arm_authorized


def test_agv_simulation_integrates_real_poll_time(window, monkeypatch):
    clock = [10.0]
    monkeypatch.setattr(main_window.time, 'monotonic', lambda: clock[0])
    window.rover.reset_odometry()
    window.drive_agv(0, 0, dt=0)
    for _ in range(60):
        clock[0] += 1 / 60
        window.on_agv_omni_cmd(260, 0, 0)
    assert window.rover.pose.x == pytest.approx(110.5)
    assert window.rover.pose.y == pytest.approx(0)
    assert window.rover.pose.theta == pytest.approx(0)
    clock[0] += 10  # Una pausa de UI no teletransporta el modelo.
    window.on_agv_omni_cmd(260, 0, 0)
    assert window.rover.pose.x <= 118.30001


def test_agv_worker_drives_one_omni_update_and_disconnect_stops(window, pad):
    worker, device = pad
    calls = []
    window.drive_agv = Mock(side_effect=lambda *args, **kw: calls.append((args, kw)))
    # Usar las conexiones de la ventana real, sin conectar la señal diferencial.
    window.gamepad_worker.poll_once()  # Asignar los mandos estando en neutro.
    calls.clear()
    device.data[0]['triggers'] = (0, 1)
    window.gamepad_worker.poll_once()
    assert len(calls) == 1
    assert calls[0][0] == (260, 0)
    assert calls[0][1]['vy'] == 0
    window.serial_manager.send_raw.reset_mock()
    window.toggle_hardware_connection()
    window.serial_manager.send_raw.assert_called_once_with('AGV:STOP\n')


def test_diagnostic_start_and_finish_do_not_gate_or_stop_control(window, tmp_path, monkeypatch):
    from src.diagnostics.agv_diagnostics import AGVDiagnostics
    from src.diagnostics import agv_diagnostics
    monkeypatch.setattr(agv_diagnostics, 'plot_session', lambda *args: None)
    window.agv_diagnostics = AGVDiagnostics(tmp_path)
    before = (window.gamepad_worker.inputs_enabled, window.gamepad_worker._needs_neutral,
              window.arm_authorized, window._emergency_stopped, dict(window.servos))
    window.serial_manager.send_raw.reset_mock()
    window.start_agv_diagnostics()
    window.serial_manager.send_raw.assert_called_once_with('AGV:DIAG:1\n')
    window.drive_agv(260, 0)
    assert window.serial_manager.send_raw.call_args.args[0].startswith('AGV:D:100,0,0,')
    window.finish_agv_diagnostics()
    window.serial_manager.send_raw.assert_called_with('AGV:DIAG:0\n')
    commands = [c.args[0] for c in window.serial_manager.send_raw.call_args_list]
    assert 'STOP\n' not in commands and 'AGV:STOP\n' not in commands and 'AGV:D:0,0,0\n' not in commands
    assert before == (window.gamepad_worker.inputs_enabled, window.gamepad_worker._needs_neutral,
                      window.arm_authorized, window._emergency_stopped, window.servos)
    window.agv_diagnostics.writer.join(timeout=5)
    assert window.agv_diagnostics.writer.finished.is_set()


def test_broken_diagnostic_cannot_prevent_wheel_command(window, monkeypatch):
    monkeypatch.setattr(window.agv_diagnostics, 'observe_intent', Mock(side_effect=RuntimeError('fallo de registro')))
    monkeypatch.setattr(window.agv_diagnostics, 'observe_send', Mock(side_effect=RuntimeError('disco lleno')))
    window.drive_agv(260, 0)
    window.serial_manager.send_raw.assert_called_with('AGV:D:100,0,0\n')
    assert not window._emergency_stopped and window.gamepad_worker.inputs_enabled


def test_agv_config_ui_shows_requested_and_confirmed_independently(window, monkeypatch):
    clock = [10.0]
    monkeypatch.setattr(main_window.time, 'monotonic', lambda: clock[0])
    window.serial_manager.read_incoming_lines = Mock(return_value=['OK:AGV:CFG:60,600,1,91'])
    assert window.agv_pwm_slider.value() == 60
    assert window.agv_correction_checkbox.isChecked()
    window.poll_serial_telemetry()
    assert '60% — 153/255' in window.lbl_agv_pwm_confirmed.text()
    window.agv_pwm_slider.setValue(0)
    assert '0% — 0/255 solicitado' in window.lbl_agv_pwm_requested.text()
    assert '60% — 153/255' in window.lbl_agv_pwm_confirmed.text()
    assert 'pendiente' in window.lbl_agv_pwm_confirmed.text()
    window.serial_manager.send_raw.assert_called_with('AGV:CFG:0,600,1\n')
    window.serial_manager.read_incoming_lines.return_value = ['OK:AGV:CFG:0,600,1,91']
    window.poll_serial_telemetry()
    assert '0% — 0/255' in window.lbl_agv_pwm_confirmed.text()
    assert 'pendiente' not in window.lbl_agv_pwm_confirmed.text()
    clock[0] += 3
    window._refresh_agv_config_status()
    assert 'Sin confirmación' in window.lbl_agv_pwm_confirmed.text()


def test_diagnostic_panel_clears_stale_readings(window, monkeypatch):
    diag = window.agv_diagnostics
    diag.feed_line('TEL:AGV:PWM:120,-120,120,-120:RPM:50,-50,50,-50')
    window.agv_diag_panel.refresh(diag)
    assert window.agv_diag_panel.table.item(0, 3).text() == '50.0'
    diag.latest_at -= 2
    window.agv_diag_panel.refresh(diag)
    assert window.agv_diag_panel.table.item(0, 3).text() == '—'
    assert window.gamepad_worker.inputs_enabled


def test_gripper_toggle_calibrated_range_and_button_a(window):
    from config import GRIPPER_CLOSED_DEG, GRIPPER_OPEN_DEG
    assert window.servos['G'] == GRIPPER_CLOSED_DEG == 160.0
    assert "Cerrada" in window.lbl_m2_gripper.text()
    assert "160" in window.lbl_m2_gripper.text()

    # Toggle 1: abrir
    window.toggle_gripper()
    assert window.servos['G'] == GRIPPER_OPEN_DEG == 35.0
    assert "Abierta" in window.lbl_m2_gripper.text()
    assert "35" in window.lbl_m2_gripper.text()

    # Toggle 2: cerrar
    window.toggle_gripper()
    assert window.servos['G'] == GRIPPER_CLOSED_DEG == 160.0
    assert "Cerrada" in window.lbl_m2_gripper.text()
    assert "160" in window.lbl_m2_gripper.text()

    # on_arm_gripper_cmd (invocado por botón A del mando del brazo)
    window.on_arm_gripper_cmd()
    assert window.servos['G'] == GRIPPER_OPEN_DEG == 35.0

    # Acciones rápidas de calibración
    window.set_gripper_deg(145)
    assert window.servos['G'] == 145.0
    # Guardar como cerrado
    window.save_current_as_gripper_closed()
    assert window.gripper_closed_deg == 145.0
    # Restaurar a 160
    window.set_gripper_deg(160)
    window.save_current_as_gripper_closed()
    assert window.gripper_closed_deg == 160.0


def test_gripper_jog_continuous_control_l1_r1(window, pad):
    worker, device = pad
    # Inicialmente en 160
    window.set_gripper_deg(160)
    assert window.servos['G'] == 160.0

    # L1 (LB) decrece ángulo/PWM (abrir continuo)
    window.on_arm_gripper_jog(-2.0)
    assert window.servos['G'] == 158.0
    assert "Abriendo" in window.lbl_m2_gripper.text()

    # R1 (RB) incrementa ángulo/PWM (cerrar continuo)
    window.on_arm_gripper_jog(2.0)
    assert window.servos['G'] == 160.0
    assert "Cerrando" in window.lbl_m2_gripper.text()

    # Verificar emisión desde gamepad_worker con botones LEFT_SHOULDER y RIGHT_SHOULDER
    received = []
    worker.gripper_jog_cmd.connect(received.append)

    # Presionar LEFT_SHOULDER (L1) en mando 2
    device.data[1]['buttons'] = {'LEFT_SHOULDER': True}
    worker._last_gripper_jog_time = 0.0
    worker.poll_once()
    assert -2.0 in received

    # Presionar RIGHT_SHOULDER (R1) en mando 2
    received.clear()
    device.data[1]['buttons'] = {'RIGHT_SHOULDER': True}
    worker._last_gripper_jog_time = 0.0
    worker.poll_once()
    assert 2.0 in received


def test_fk_ik_floor_z_reference_and_collision_floor(window):
    from config import AGV_GROUND_CLEARANCE, AGV_CHASSIS_HEIGHT, ARM_BASE_Z_OFFSET

    assert AGV_GROUND_CLEARANCE == pytest.approx(63.0)
    assert AGV_CHASSIS_HEIGHT == pytest.approx(85.0)
    assert ARM_BASE_Z_OFFSET == pytest.approx(148.0)

    # En Home (B=0, H=90, C=0, P=90): Z_base = 242 mm, Z_suelo = 390 mm
    assert window.spin_z.value() == pytest.approx(242.0, abs=0.1)
    assert "Z_suelo=390.0" in window.lbl_math_ee.text()
    assert "Z_suelo=390.0" in window.lbl_joints_fk.text()

    # Activar referencia desde el suelo (+148 mm)
    window.chk_z_from_floor.setChecked(True)
    assert window.spin_z.value() == pytest.approx(390.0, abs=0.1)

    # 1) Cinemática Directa: mover ángulos y leer coordenadas desde el suelo
    target_angles = (30.0, 75.0, 60.0, 45.0)
    window._apply_joint_values(dict(zip(('B', 'H', 'C', 'P'), target_angles)))
    x_fk, y_fk, z_base_fk, pitch_fk = window.kin.get_ee_pose(*target_angles)
    assert window.spin_x.value() == pytest.approx(x_fk, abs=0.1)
    assert window.spin_y.value() == pytest.approx(y_fk, abs=0.1)
    assert window.spin_z.value() == pytest.approx(z_base_fk + 148.0, abs=0.1)
    assert window.spin_pitch.value() == pytest.approx(pitch_fk, abs=0.1)

    # 2) Cinemática Inversa: volver a Home y regresar exactamente por coordenadas desde el suelo
    saved = (window.spin_x.value(), window.spin_y.value(), window.spin_z.value(), window.spin_pitch.value())
    window.go_home()
    assert window.servos['B'] == pytest.approx(0.0)
    set_request(window, saved, roll=105)
    window.execute_direct_ik()
    # Verificar que FK de la solución IK alcanza la coordenada exacta desde el suelo (puede elegir la rama codo arriba/abajo más cercana a Home)
    res_pose = window.kin.get_ee_pose(*(window.servos[k] for k in ('B', 'H', 'C', 'P')))
    assert math.dist((res_pose[0], res_pose[1], res_pose[2] + 148.0), saved[:3]) < 0.2
    assert res_pose[3] == pytest.approx(saved[3], abs=0.1)
    assert window.servos['B'] == pytest.approx(30.0, abs=0.2)
    assert window.servos['Y'] == pytest.approx(105.0)

    # 3) Colisiones: el piso real está a Z_base = -148 mm (Z_suelo = 0 mm)
    assert window.col.floor_z == pytest.approx(-148.0)
    # Postura debajo de la base del brazo (Z_base = -2.4 mm -> Z_suelo = +145.6 mm): NO colisiona con el suelo
    assert not window.col.is_collision(-30, 110, 90, 45)
    # Postura que atraviesa el suelo real (Z_base = -174.6 mm -> Z_suelo = -26.6 mm): SÍ colisiona
    assert window.col.is_collision(0, 130, 140, 40)

    # Regresar a referencia base del brazo
    window.chk_z_from_floor.setChecked(False)
    assert window.spin_z.value() == pytest.approx(z_base_fk, abs=0.2)


if __name__ == '__main__':
    pytest.main([__file__])

