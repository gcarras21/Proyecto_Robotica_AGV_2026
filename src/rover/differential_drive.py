"""Cinemática y odometría diferencial y Mecanum de 45° (orden FL, FR, RL, RR)."""

import math
import time
from dataclasses import dataclass
from typing import Tuple, Dict

WHEEL_ORDER = ('FL', 'FR', 'RL', 'RR')
MECANUM_DEADBAND_PCT = 3.0  # Mismo umbral que AGV_ESPNow/mecanum_control.h.


def mix_mecanum_percent(vx: float, vy: float, w: float) -> Dict[str, float]:
    """Replica AGV:D: +vx frente, +vy izquierda, +w antihorario.

    w es esfuerzo tangencial porcentual, NO grados ni radianes por segundo.
    Se limita el conjunto conservando proporciones antes de la banda muerta.
    """
    if not all(math.isfinite(value) for value in (vx, vy, w)):
        return dict.fromkeys(WHEEL_ORDER, 0.0)
    vx, vy, w = (max(-100.0, min(100.0, value)) for value in (vx, vy, w))
    raw = (vx - vy - w, vx + vy + w, vx + vy - w, vx - vy + w)
    scale = 100.0 / max(100.0, *(abs(value) for value in raw))
    return {name: value * scale if abs(value * scale) >= MECANUM_DEADBAND_PCT else 0.0
            for name, value in zip(WHEEL_ORDER, raw)}


@dataclass(frozen=True)
class MecanumCommand:
    percentages: Tuple[int, int, int]
    wheel_speeds: Dict[str, float]  # rad/s nominales, no realimentación de encoders


class AGVPwmEstimate:
    """Aproximación lineal sobre ruedas nominales, sin realimentación física."""

    def __init__(self):
        self._output = dict.fromkeys(WHEEL_ORDER, 0.0)

    def step(self, nominal, max_wheel_rate, percent, ramp_ms, dt):
        ceiling = max_wheel_rate * percent / 100
        if ceiling == 0 or not any(nominal.values()):
            self._output = dict.fromkeys(WHEEL_ORDER, 0.0)
            return self._output
        peak = max(abs(value) for value in self._output.values())
        if peak > ceiling:
            self._output = {wheel: value * ceiling / peak for wheel, value in self._output.items()}
        targets = {wheel: value * percent / 100 for wheel, value in nominal.items()}
        destinations = {wheel: targets[wheel] if previous * targets[wheel] >= 0 else 0.0
                        for wheel, previous in self._output.items()}
        deltas = {wheel: destinations[wheel] - previous for wheel, previous in self._output.items()}
        peak_delta = max(abs(delta) for delta in deltas.values())
        max_change = ceiling * max(0.0, min(0.02, dt)) * 1000 / ramp_ms
        if peak_delta <= max_change or math.isclose(peak_delta, max_change, rel_tol=1e-12):
            self._output = destinations
        else:
            fraction = max_change / peak_delta
            self._output = {wheel: previous + deltas[wheel] * fraction
                            for wheel, previous in self._output.items()}
        return self._output


@dataclass
class OdometryPose:
    x: float = 0.0        # Posición X en mm
    y: float = 0.0        # Posición Y en mm
    theta: float = 0.0    # Orientación en radianes (-pi a pi)

    @property
    def theta_deg(self) -> float:
        return math.degrees(self.theta)

class DifferentialDriveBase:
    def __init__(
        self,
        wheel_radius_mm: float = 32.5,
        track_gauge_mm: float = 180.0,
        wheelbase_mm: float = 220.0,
        init_x: float = 0.0,
        init_y: float = 0.0,
        init_theta: float = 0.0,
    ):
        self.r = wheel_radius_mm
        self.L = track_gauge_mm
        self.lx = wheelbase_mm / 2.0
        self.ly = track_gauge_mm / 2.0
        self.pose = OdometryPose(x=init_x, y=init_y, theta=init_theta)
        
        # Velocidades actuales
        self.linear_v = 0.0   # mm/s
        self.linear_vx = 0.0  # mm/s
        self.linear_vy = 0.0  # mm/s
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

        # Delimitar dentro de la pista oficial de 2.0 m x 2.0 m (con margen para maniobras)
        x_min, x_max = -500.0, 2500.0
        y_min, y_max = -500.0, 2500.0
        self.pose.x = max(x_min, min(x_max, self.pose.x))
        self.pose.y = max(y_min, min(y_max, self.pose.y))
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

    def inverse_kinematics_holonomic(self, target_vx: float, target_vy: float, target_w: float) -> Dict[str, float]:
        """Cinemática inversa holonómica para 4 ruedas Mecanum 45° (rad/s)."""
        k = self.lx + self.ly
        return {
            'FL': (target_vx - target_vy - k * target_w) / self.r,
            'FR': (target_vx + target_vy + k * target_w) / self.r,
            'RL': (target_vx + target_vy - k * target_w) / self.r,
            'RR': (target_vx - target_vy + k * target_w) / self.r,
        }

    def command_holonomic(self, vx: float, vy: float, w: float,
                          max_wheel_speed: float) -> MecanumCommand:
        """Una misma orden limitada para el receptor ESP-NOW y el simulador.

        La mezcla física usa k*w con k = semilargo + semiancho. Convertir w
        por una escala angular independiente cambia las proporciones al combinar
        giro y traslación. Se cuantiza una sola vez al formato AGV:D entero y se
        simula su mezcla exacta, incluida la saturación y banda muerta de ruedas.
        """
        if max_wheel_speed <= 0 or self.r <= 0 or self.lx + self.ly <= 0:
            raise ValueError('Dimensiones y velocidad máxima deben ser positivas')
        if not all(math.isfinite(value) for value in (vx, vy, w)):
            vx = vy = w = 0.0
        axes = (vx, vy, (self.lx + self.ly) * w)
        raw = self.inverse_kinematics_holonomic(vx, vy, w)
        peak = max(max_wheel_speed, *(abs(value * self.r) for value in raw.values()))
        percentages = tuple(int(round(value * 100.0 / peak)) for value in axes)
        wheel_pct = mix_mecanum_percent(*percentages)
        wheels = {name: value * max_wheel_speed / (100.0 * self.r)
                  for name, value in wheel_pct.items()}
        return MecanumCommand(percentages, wheels)

    def update_odometry_holonomic(
        self,
        w_fl: float,
        w_fr: float,
        w_rl: float,
        w_rr: float,
        dt: float = None,
    ) -> OdometryPose:
        """Integra desplazamiento omnidireccional (vx, vy, omega) en coordenadas globales."""
        now = time.time()
        if dt is None:
            dt = max(1e-4, now - self.last_update_time)
        self.last_update_time = now

        k = self.lx + self.ly
        vx = (self.r / 4.0) * (w_fl + w_fr + w_rl + w_rr)
        vy = (self.r / 4.0) * (-w_fl + w_fr + w_rl - w_rr)
        omega = (self.r / (4.0 * k)) * (-w_fl + w_fr - w_rl + w_rr)

        self.linear_vx = vx
        self.linear_vy = vy
        self.linear_v = math.hypot(vx, vy) * (1.0 if vx >= 0 else -1.0)
        self.angular_w = omega

        mid_theta = self.pose.theta + (omega * dt / 2.0)
        cos_t = math.cos(mid_theta)
        sin_t = math.sin(mid_theta)
        self.pose.x += (vx * cos_t - vy * sin_t) * dt
        self.pose.y += (vx * sin_t + vy * cos_t) * dt
        self.pose.theta += omega * dt
        self.pose.theta = math.atan2(math.sin(self.pose.theta), math.cos(self.pose.theta))

        x_min, x_max = -500.0, 2500.0
        y_min, y_max = -500.0, 2500.0
        self.pose.x = max(x_min, min(x_max, self.pose.x))
        self.pose.y = max(y_min, min(y_max, self.pose.y))
        return self.pose

    def reset_odometry(self, x: float = 0.0, y: float = 0.0, theta_rad: float = 0.0):
        self.pose.x = x
        self.pose.y = y
        self.pose.theta = theta_rad
        self.last_update_time = time.time()
