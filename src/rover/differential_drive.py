"""
DifferentialDriveBase: Cinemática de la base móvil diferencial (2-DOF AGV)
Implementa las ecuaciones 3.1 del Manual de Proyecto Final:
- Cinemática directa de velocidades (v, omega) a partir de velocidades angulares de rueda.
- Odometría discreta de punto muerto (dead-reckoning).
- Cinemática inversa: mapeo de comandos (v, omega) a velocidades de rueda izquierda y derecha.
"""

import math
import time
from dataclasses import dataclass
from typing import Tuple, Dict

@dataclass
class OdometryPose:
    x: float = 0.0        # Posición X en mm
    y: float = 0.0        # Posición Y en mm
    theta: float = 0.0    # Orientación en radianes (-pi a pi)

    @property
    def theta_deg(self) -> float:
        return math.degrees(self.theta)

class DifferentialDriveBase:
    def __init__(self, wheel_radius_mm: float = 32.5, track_gauge_mm: float = 180.0):
        self.r = wheel_radius_mm
        self.L = track_gauge_mm
        self.pose = OdometryPose()
        
        # Velocidades actuales
        self.linear_v = 0.0   # mm/s
        self.angular_w = 0.0  # rad/s
        self.last_update_time = time.time()

    def update_odometry(self, phi_dot_left: float, phi_dot_right: float, dt: float = None) -> OdometryPose:
        """
        Actualización de Odometría Discreta según Ecuación 3.1:
        phi_dot_left, phi_dot_right: rad/s de cada rueda
        dt: intervalo de tiempo en segundos
        """
        now = time.time()
        if dt is None:
            dt = max(1e-4, now - self.last_update_time)
        self.last_update_time = now

        # Ecuación 3.1 del PDF:
        # v = (r / 2) * (d_phi_R + d_phi_L)
        # omega = (r / L) * (d_phi_R - d_phi_L)
        self.linear_v = (self.r / 2.0) * (phi_dot_right + phi_dot_left)
        self.angular_w = (self.r / self.L) * (phi_dot_right - phi_dot_left)

        # Propagación de estado cinemático (Discrete Odometry):
        # x[k+1] = x[k] + v[k] * cos(theta[k] + omega[k]*dt/2) * dt
        # y[k+1] = y[k] + v[k] * sin(theta[k] + omega[k]*dt/2) * dt
        # theta[k+1] = theta[k] + omega[k] * dt
        mid_theta = self.pose.theta + (self.angular_w * dt / 2.0)
        self.pose.x += self.linear_v * math.cos(mid_theta) * dt
        self.pose.y += self.linear_v * math.sin(mid_theta) * dt
        self.pose.theta += self.angular_w * dt

        # Normalizar theta a [-pi, pi]
        self.pose.theta = math.atan2(math.sin(self.pose.theta), math.cos(self.pose.theta))

        # Delimitar dentro de la pista de 1m x 1m (márgenes de seguridad para el chasis)
        arena_limit = 420.0 # mm desde el centro para chasis de 240x180
        self.pose.x = max(-arena_limit, min(arena_limit, self.pose.x))
        self.pose.y = max(-arena_limit, min(arena_limit, self.pose.y))
        return self.pose

    def inverse_kinematics(self, target_v: float, target_w: float) -> Tuple[float, float]:
        """
        Calcula las velocidades angulares necesarias de cada rueda (rad/s)
        para alcanzar la velocidad lineal v (mm/s) y angular w (rad/s).
        Retorna: (phi_dot_left, phi_dot_right)
        Para el chasis de 4 ruedas con 2x TB6612FNG:
          - Ruedas izquierdas (Delantera y Trasera): phi_dot_left
          - Ruedas derechas (Delantera y Trasera): phi_dot_right
        """
        phi_dot_right = (target_v + (self.L / 2.0) * target_w) / self.r
        phi_dot_left  = (target_v - (self.L / 2.0) * target_w) / self.r
        return phi_dot_left, phi_dot_right

    def get_four_wheel_speeds(self, target_v: float, target_w: float) -> Dict[str, float]:
        """Velocidades individuales para los 4 motores DC en los 2x TB6612FNG."""
        phi_l, phi_r = self.inverse_kinematics(target_v, target_w)
        return {
            'FL': phi_l,  # Front Left (TB6612 #1 Canal A)
            'RL': phi_l,  # Rear Left (TB6612 #1 Canal B)
            'FR': phi_r,  # Front Right (TB6612 #2 Canal A)
            'RR': phi_r   # Rear Right (TB6612 #2 Canal B)
        }

    def reset_odometry(self, x: float = 0.0, y: float = 0.0, theta_rad: float = 0.0):
        self.pose.x = x
        self.pose.y = y
        self.pose.theta = theta_rad
        self.last_update_time = time.time()
