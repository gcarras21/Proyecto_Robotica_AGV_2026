"""
RobotState: Modela los datos de articulación, límites mecánicos y telemetría.
"""

from dataclasses import dataclass, field
from typing import List, Tuple
from config import JOINT_LIMITS
from .kinematics import Kinematics

@dataclass
class RobotLimits:
    base_min: float = JOINT_LIMITS['B']['min']
    base_max: float = JOINT_LIMITS['B']['max']
    hombro_min: float = JOINT_LIMITS['H']['min']
    hombro_max: float = JOINT_LIMITS['H']['max']
    codo_min: float = JOINT_LIMITS['C']['min']
    codo_max: float = JOINT_LIMITS['C']['max']

@dataclass
class RobotState:
    # Ángulos articulares actuales en grados: [Base, Hombro, Codo]
    joint_angles: List[float] = field(default_factory=lambda: [float(JOINT_LIMITS[k]['init']) for k in ('B', 'H', 'C')])
    pitch_angle: float = JOINT_LIMITS['P']['init']
    roll_angle: float = JOINT_LIMITS['Y']['init']
    
    # Coordenadas cartesianas calculadas del extremo (End-Effector) en mm: (X, Y, Z)
    cartesian_pos: Tuple[float, float, float] = field(default_factory=lambda: Kinematics().get_ee_pose(
        *(JOINT_LIMITS[k]['init'] for k in ('B', 'H', 'C', 'P', 'Y')))[:3])
    
    # Estado operativo
    is_connected: bool = False
    is_playing_sequence: bool = False
    is_emergency_stop: bool = False
    last_update_timestamp: float = 0.0
    
    # Límites físicos del robot
    limits: RobotLimits = field(default_factory=RobotLimits)

    def validate_and_clamp_angles(self, base: float, hombro: float, codo: float) -> Tuple[float, float, float]:
        """Asegura que los ángulos no excedan los límites mecánicos del brazo."""
        clamped_base = max(self.limits.base_min, min(self.limits.base_max, float(base)))
        clamped_hombro = max(self.limits.hombro_min, min(self.limits.hombro_max, float(hombro)))
        clamped_codo = max(self.limits.codo_min, min(self.limits.codo_max, float(codo)))
        return clamped_base, clamped_hombro, clamped_codo

    def set_angles(self, base: float, hombro: float, codo: float):
        b, h, c = self.validate_and_clamp_angles(base, hombro, codo)
        self.joint_angles = [b, h, c]
