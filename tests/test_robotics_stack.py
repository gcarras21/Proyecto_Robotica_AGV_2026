"""
Tests unitarios y de integración para la pila de software de robótica.
Verifica cinemática, controlador, estado y protocolo de colaboración.
"""

import pytest
import sys
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.core.kinematics import Kinematics
from src.core.robot_state import RobotState
from src.controllers.arm_controller import ArmController
from src.comms.serial_bridge import SerialBridge

def test_kinematics_forward_and_inverse():
    kin = Kinematics(l1=120.0, l2=100.0, l3=80.0)
    
    # Prueba FK
    x, y, z = kin.forward_kinematics(0, 45, 45)
    assert isinstance(x, float)
    assert isinstance(y, float)
    assert isinstance(z, float)
    assert z > 0

    # Prueba IK sobre un punto alcanzable
    target_x, target_y, target_z = 80.0, 80.0, 150.0
    angles = kin.inverse_kinematics(target_x, target_y, target_z)
    assert angles is not None
    base, hombro, codo = angles
    assert 0 <= base <= 180

def test_robot_state_limits_clamping():
    state = RobotState()
    # Intentar pasar límites absurdos (ej: -50 o 300)
    b, h, c = state.validate_and_clamp_angles(-50, 200, 300)
    assert b == state.limits.base_min
    assert h == state.limits.hombro_max
    assert c == state.limits.codo_max

def test_arm_controller_and_simulation():
    bridge = SerialBridge(simulation_mode=True)
    controller = ArmController(serial_bridge=bridge)
    
    success, _ = controller.connect_hardware()
    assert success is True
    assert controller.state.is_connected is True

    # Movimiento seguro
    moved = controller.set_joint_angles(90, 45, 60)
    assert moved is True
    assert controller.state.joint_angles == [90.0, 45.0, 60.0]

    # Parada de emergencia
    controller.emergency_stop()
    assert controller.state.is_emergency_stop is True

    # Movimiento bloqueado durante E-Stop
    assert controller.set_joint_angles(100, 50, 70) is False

    # Restaurar
    controller.resume_from_estop()
    assert controller.state.is_emergency_stop is False
    assert controller.set_joint_angles(100, 50, 70) is True

def test_arm_controller_sequences():
    bridge = SerialBridge(simulation_mode=True)
    controller = ArmController(serial_bridge=bridge)
    
    waypoints = [(90, 90, 90), (100, 80, 60)]
    started = controller.play_sequence(waypoints, step_delay=0.05)
    assert started is True
    assert controller.state.is_playing_sequence is True
    
    controller.stop_sequence()
    assert controller.state.is_playing_sequence is False
