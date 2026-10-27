"""
RobotState: Modela los datos de articulación, límites mecánicos y telemetría.
"""

from dataclasses import dataclass, field
from typing import List, Tuple

@dataclass
class RobotLimits:
    base_min: float = 0.0
    base_max: float = 180.0
    hombro_min: float = 15.0
    hombro_max: float = 165.0
    codo_min: float = 10.0
    codo_max: float = 170.0

@dataclass
class RobotState:
    # Ángulos articulares actuales en grados: [Base, Hombro, Codo]
    joint_angles: List[float] = field(default_factory=lambda: [90.0, 90.0, 90.0])
    
    # Coordenadas cartesianas calculadas del extremo (End-Effector) en mm: (X, Y, Z)
    cartesian_pos: Tuple[float, float, float] = (0.0, 150.0, 100.0)
    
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
