"""
Kinematics: Cálculo de Cinemática Directa (Forward Kinematics) y
Cinemática Inversa (Inverse Kinematics) para brazo robótico articulado.
"""

import math
from typing import Tuple, Optional

class Kinematics:
    def __init__(self, l1: float = 120.0, l2: float = 100.0, l3: float = 80.0):
        """
        Dimensiones de los eslabones en milímetros:
        l1: Altura de la base al eje del hombro
        l2: Longitud del eslabón del hombro al codo
        l3: Longitud del eslabón del codo a la pinza/extremo
        """
        self.l1 = l1
        self.l2 = l2
        self.l3 = l3

    def forward_kinematics(self, theta_base: float, theta_hombro: float, theta_codo: float) -> Tuple[float, float, float]:
        """
        Calcula las coordenadas X, Y, Z del extremo a partir de los ángulos en grados.
        """
        tb_rad = math.radians(theta_base)
        th_rad = math.radians(theta_hombro)
        tc_rad = math.radians(theta_codo)

        # Alcance radial en el plano vertical
        # Consideramos el ángulo del codo respecto al eslabón anterior
        r = self.l2 * math.cos(th_rad) + self.l3 * math.cos(th_rad + tc_rad)
        
        # Coordenada vertical Z
        z = self.l1 + self.l2 * math.sin(th_rad) + self.l3 * math.sin(th_rad + tc_rad)

        # Proyección en el plano horizontal X-Y
        x = r * math.cos(tb_rad)
        y = r * math.sin(tb_rad)

        return round(x, 2), round(y, 2), round(z, 2)

    def inverse_kinematics(self, x: float, y: float, z: float) -> Optional[Tuple[float, float, float]]:
        """
        Calcula los ángulos necesarios (theta_base, theta_hombro, theta_codo) en grados
        para alcanzar una posición X, Y, Z en el espacio de trabajo.
        Devuelve None si el punto está fuera del espacio de trabajo.
        """
        # 1. Ángulo de la Base
        theta_base = math.degrees(math.atan2(y, x))
        if theta_base < 0:
            theta_base += 360

        # 2. Distancia radial proyectada
        r = math.sqrt(x**2 + y**2)
        dz = z - self.l1

        # Distancia al extremo desde la articulación del hombro
        d_sq = r**2 + dz**2
        d = math.sqrt(d_sq)

        # Verificación de alcance geométrico
        if d > (self.l2 + self.l3) or d < abs(self.l2 - self.l3):
            return None # Fuera del alcance físico

        # Ley del Coseno para el Codo
        cos_codo = (d_sq - self.l2**2 - self.l3**2) / (2 * self.l2 * self.l3)
        cos_codo = max(-1.0, min(1.0, cos_codo)) # Protección contra imprecisión flotante
        codo_rad = math.acos(cos_codo)
        theta_codo = math.degrees(codo_rad)

        # Ley del Coseno para el Hombro
        alpha = math.atan2(dz, r)
        cos_beta = (self.l2**2 + d_sq - self.l3**2) / (2 * self.l2 * d)
        cos_beta = max(-1.0, min(1.0, cos_beta))
        beta = math.acos(cos_beta)
        theta_hombro = math.degrees(alpha + beta)

        return round(theta_base, 1), round(theta_hombro, 1), round(theta_codo, 1)
