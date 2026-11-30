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
        kin = Kinematics()
        points = kin.forward_kinematics(90, 90, 0, 90, 90)
        self.assertEqual(len(points), 6) # [p0, p1, p2, p3, p4, p5]
        
        # Test pose efector final
        x, y, z, pitch = kin.get_ee_pose(90, 90, 0, 90, 90)
        self.assertIsInstance(x, (float, int))
        self.assertIsInstance(y, (float, int))
        self.assertIsInstance(z, (float, int))

        # Test IK analítica con punto alcanzable
        target = kin.get_ee_pose(0, 45, 60, 60)
        sol = kin.inverse_kinematics(*target)
        self.assertIsNotNone(sol)
        self.assertTrue(kin.solution_within_tolerance(sol, target))

    def test_robot_state_limits_clamping(self):
        state = RobotState()
        b, h, c = state.validate_and_clamp_angles(-500, 200, 300)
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

    def test_rover_differential_drive(self):
        from src.rover.differential_drive import DifferentialDriveBase
        rover = DifferentialDriveBase(wheel_radius_mm=32.5, track_gauge_mm=180.0)
        
        # Test IK de velocidades
        phi_L, phi_R = rover.inverse_kinematics(target_v=100.0, target_w=0.0)
        self.assertAlmostEqual(phi_L, phi_R, places=2)

        # Test odometría hacia adelante
        pose = rover.update_odometry(phi_dot_left=3.0, phi_dot_right=3.0, dt=1.0)
        self.assertGreater(pose.x, 0.0)
        self.assertAlmostEqual(pose.y, 0.0, places=2)

    def test_dual_operator_permission_toggle(self):
        from src.controllers.dual_operator_controller import DualOperatorController
        bridge = SerialBridge(simulation_mode=True)
        arm = ArmController(serial_bridge=bridge)
        dual = DualOperatorController(arm_controller=arm)

        # Inicialmente el operador del carro no ha habilitado el brazo
        self.assertFalse(dual.arm_control_enabled_by_car)
        # Operador 2 intenta mover articulaciones -> Rechazado
        allowed = dual.arm_set_joints(90, 45, 60)
        self.assertFalse(allowed)

        # Operador 1 habilita el brazo
        dual.toggle_arm_permission()
        self.assertTrue(dual.arm_control_enabled_by_car)

        # Ahora Operador 2 sí puede mover articulaciones
        allowed = dual.arm_set_joints(90, 45, 60)
        self.assertTrue(allowed)

    def test_servo_roll_calibration(self):
        import numpy as np
        from config import SERVO_CALIBRATION
        
        calib_y = SERVO_CALIBRATION['Y']
        sim_pts = [p[0] for p in calib_y['points']]
        pwm_pts = [p[1] for p in calib_y['points']]
        
        # 0° Izquierda -> PWM 0
        pwm_0 = float(np.interp(0, sim_pts, pwm_pts))
        self.assertEqual(int(round(pwm_0)), 0)
        
        # 90° Centro -> PWM 90
        pwm_90 = float(np.interp(90, sim_pts, pwm_pts))
        self.assertEqual(int(round(pwm_90)), 90)
        
        # 180° Derecha -> PWM 160
        pwm_180 = float(np.interp(180, sim_pts, pwm_pts))
        self.assertEqual(int(round(pwm_180)), 160)

    def test_rover_mecanum_holonomic_motion(self):
        from src.rover.differential_drive import DifferentialDriveBase
        rover = DifferentialDriveBase(wheel_radius_mm=32.5, track_gauge_mm=180.0, wheelbase_mm=220.0)

        # Desplazamiento lateral izquierdo puro (+vy): FL y RR negativos, FR y RL positivos
        strafe_l = rover.inverse_kinematics_holonomic(0.0, 150.0, 0.0)
        self.assertLess(strafe_l['FL'], 0.0)
        self.assertGreater(strafe_l['FR'], 0.0)
        self.assertGreater(strafe_l['RL'], 0.0)
        self.assertLess(strafe_l['RR'], 0.0)
        pose_l = rover.update_odometry_holonomic(
            strafe_l['FL'], strafe_l['FR'], strafe_l['RL'], strafe_l['RR'], dt=1.0
        )
        self.assertAlmostEqual(pose_l.x, 0.0, places=3)
        self.assertAlmostEqual(pose_l.y, 150.0, places=2)
        self.assertAlmostEqual(pose_l.theta, 0.0, places=4)

        # Movimiento diagonal recto (+vx, -vy) a 45°: FR y RL en 0, FL y RR iguales
        diag = rover.inverse_kinematics_holonomic(130.0, -130.0, 0.0)
        self.assertAlmostEqual(diag['FL'], diag['RR'], places=4)
        self.assertAlmostEqual(diag['FR'], 0.0, places=4)
        self.assertAlmostEqual(diag['RL'], 0.0, places=4)
        rover.reset_odometry()
        pose_d = rover.update_odometry_holonomic(
            diag['FL'], diag['FR'], diag['RL'], diag['RR'], dt=1.0
        )
        self.assertAlmostEqual(pose_d.x, 130.0, places=2)
        self.assertAlmostEqual(pose_d.y, -130.0, places=2)

if __name__ == "__main__":
    unittest.main()
