"""
Ejecutor de pruebas sin dependencias externas (usa unittest estándar).
"""

import unittest
import sys
import os

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from src.core.kinematics import Kinematics
from src.core.robot_state import RobotState
from src.controllers.arm_controller import ArmController
from src.comms.serial_bridge import SerialBridge

class TestRoboticsStack(unittest.TestCase):
    def test_kinematics_forward_and_inverse(self):
        kin = Kinematics(l1=120.0, l2=100.0, l3=80.0)
        x, y, z = kin.forward_kinematics(0, 45, 45)
        self.assertIsInstance(x, float)
        self.assertIsInstance(y, float)
        self.assertIsInstance(z, float)
        self.assertTrue(z > 0)

        target_x, target_y, target_z = 80.0, 80.0, 150.0
        angles = kin.inverse_kinematics(target_x, target_y, target_z)
        self.assertIsNotNone(angles)
        base, hombro, codo = angles
        self.assertTrue(0 <= base <= 180)

    def test_robot_state_limits_clamping(self):
        state = RobotState()
        b, h, c = state.validate_and_clamp_angles(-50, 200, 300)
        self.assertEqual(b, state.limits.base_min)
        self.assertEqual(h, state.limits.hombro_max)
        self.assertEqual(c, state.limits.codo_max)

    def test_arm_controller_and_simulation(self):
        bridge = SerialBridge(simulation_mode=True)
        controller = ArmController(serial_bridge=bridge)
        
        success, _ = controller.connect_hardware()
        self.assertTrue(success)
        self.assertTrue(controller.state.is_connected)

        moved = controller.set_joint_angles(90, 45, 60)
        self.assertTrue(moved)
        self.assertEqual(controller.state.joint_angles, [90.0, 45.0, 60.0])

        controller.emergency_stop()
        self.assertTrue(controller.state.is_emergency_stop)
        self.assertFalse(controller.set_joint_angles(100, 50, 70))

        controller.resume_from_estop()
        self.assertFalse(controller.state.is_emergency_stop)
        self.assertTrue(controller.set_joint_angles(100, 50, 70))

    def test_arm_controller_sequences(self):
        bridge = SerialBridge(simulation_mode=True)
        controller = ArmController(serial_bridge=bridge)
        
        waypoints = [(90, 90, 90), (100, 80, 60)]
        started = controller.play_sequence(waypoints, step_delay=0.05)
        self.assertTrue(started)
        self.assertTrue(controller.state.is_playing_sequence)
        
        controller.stop_sequence()
        self.assertFalse(controller.state.is_playing_sequence)

if __name__ == "__main__":
    unittest.main()
