"""
Widget 2D de Arena y Radar de Odometría para el Chasis AGV.
Muestra en tiempo real:
- Pista de 1.0 m x 1.0 m con cuadrícula milimétrica.
- Chasis del AGV (240 x 180 mm) y 4 ruedas omnidireccionales 60MM-K.
- Rastro de odometría (trayectoria recorrida).
- Velocidades de las 4 ruedas individuales para 2x TB6612FNG (FL, FR, RL, RR).
"""

import math
from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QPolygonF


class AGVArena2DWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 420)
        
        # Estado del AGV
        self.pose_x = 0.0
        self.pose_y = 0.0
        self.pose_theta = 0.0
        self.trail = []
        
        # Velocidades de las 4 ruedas (rad/s) para los 2 puentes H TB6612FNG
        self.w_fl = 0.0 # Front Left
        self.w_fr = 0.0 # Front Right
        self.w_rl = 0.0 # Rear Left
        self.w_rr = 0.0 # Rear Right

    def set_pose(self, x: float, y: float, theta_rad: float, w_l: float = 0.0, w_r: float = 0.0,
                 w_rl: float = None, w_rr: float = None):
        """Actualiza la posición y añade al rastro de trayectoria."""
        self.pose_x = x
        self.pose_y = y
        self.pose_theta = theta_rad
        
        # Mapeo a las 4 ruedas omnidireccionales
        self.w_fl = w_l
        self.w_rl = w_l if w_rl is None else w_rl
        self.w_fr = w_r
        self.w_rr = w_r if w_rr is None else w_rr
        
        self.trail.append((x, y))
        if len(self.trail) > 250:
            self.trail.pop(0)
            
        self.update()

    def reset_trail(self):
        """Limpia el rastro."""
        self.trail.clear()
        self.update()

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        w, h = self.width(), self.height()
        side = min(w, h)
        cx, cy = w / 2.0, h / 2.0

        # Fondo del widget
        painter.fillRect(self.rect(), QColor("#151312"))

        # Escala: la arena es de 1000 mm x 1000 mm (-500 a +500)
        # Dejamos un margen del 10% (1100 mm totales)
        arena_limit = 550.0 # mm
        scale = (side * 0.92) / (arena_limit * 2.0)

        def to_screen(wx, wy):
            # +X en robótica hacia adelante (arriba en pantalla), +Y hacia la izquierda
            sx = cx - (wy * scale)
            sy = cy - (wx * scale)
            return sx, sy

        # 1. Cuadrícula de la Arena (-500 a +500 en pasos de 100 mm)
        painter.setPen(QPen(QColor("#2E2722"), 1, Qt.PenStyle.SolidLine))
        for val in range(-500, 501, 100):
            # Líneas horizontales
            x1, y1 = to_screen(val, -500)
            x2, y2 = to_screen(val, 500)
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))
            # Líneas verticales
            x1, y1 = to_screen(-500, val)
            x2, y2 = to_screen(500, val)
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))

        # Ejes centrales (X=0, Y=0)
        painter.setPen(QPen(QColor("#4A3E36"), 1.5, Qt.PenStyle.DashLine))
        x1, y1 = to_screen(-500, 0); x2, y2 = to_screen(500, 0)
        painter.drawLine(int(x1), int(y1), int(x2), int(y2))
        x1, y1 = to_screen(0, -500); x2, y2 = to_screen(0, 500)
        painter.drawLine(int(x1), int(y1), int(x2), int(y2))

        # 2. Muros perimetrales de la pista (1000 x 1000 mm)
        wall_p0 = to_screen(500, -500)
        wall_p1 = to_screen(500, 500)
        wall_p2 = to_screen(-500, 500)
        wall_p3 = to_screen(-500, -500)

        arena_poly = QPolygonF([
            QPointF(*wall_p0), QPointF(*wall_p1),
            QPointF(*wall_p2), QPointF(*wall_p3)
        ])
        painter.setPen(QPen(QColor("#FF7A00"), 2.5))
        painter.setBrush(QColor(44, 38, 35, 130))
        painter.drawPolygon(arena_poly)

        # 3. Rastro de la Trayectoria (Odometría en el piso)
        if len(self.trail) > 1:
            painter.setPen(QPen(QColor("#FFA940"), 2, Qt.PenStyle.DashLine))
            for i in range(len(self.trail) - 1):
                p_a = to_screen(*self.trail[i])
                p_b = to_screen(*self.trail[i+1])
                painter.drawLine(int(p_a[0]), int(p_a[1]), int(p_b[0]), int(p_b[1]))

        # 4. Chasis del AGV (240 x 180 mm) y 4 Ruedas 60MM-K
        painter.save()
        rcx, rcy = to_screen(self.pose_x, self.pose_y)
        painter.translate(rcx, rcy)
        # Rotación en pantalla: theta_rad. +X hacia arriba
        rot_deg = -math.degrees(self.pose_theta)
        painter.rotate(rot_deg)

        # Dimensiones en píxeles del chasis
        ch_l = 240.0 * scale
        ch_w = 180.0 * scale

        # Cuerpo del chasis
        painter.setPen(QPen(QColor("#FF7A00"), 2))
        painter.setBrush(QBrush(QColor("#26211E")))
        painter.drawRoundedRect(int(-ch_w/2), int(-ch_l/2), int(ch_w), int(ch_l), 8, 8)

        # 4 Ruedas Omnidireccionales 60MM-K (Amarillas con rodillos oscuros)
        wh_r = 30.0 * scale
        wh_w = 24.0 * scale
        
        wheel_offsets = [
            (ch_l/2 - 38*scale,  ch_w/2 + 2*scale),  # FL
            (ch_l/2 - 38*scale, -ch_w/2 - wh_w - 2*scale), # FR
            (-ch_l/2 + 38*scale, ch_w/2 + 2*scale),  # RL
            (-ch_l/2 + 38*scale, -ch_w/2 - wh_w - 2*scale) # RR
        ]

        painter.setPen(QPen(QColor("#D97706"), 1.5))
        painter.setBrush(QBrush(QColor("#F59E0B")))
        for ox, oy in wheel_offsets:
            painter.drawRoundedRect(int(oy), int(-ox - wh_r/2), int(wh_w), int(wh_r), 3, 3)

        # Flecha de Dirección Frontal Naranja (+X)
        painter.setPen(QPen(QColor("#FF5722"), 3))
        painter.drawLine(0, 0, 0, int(-ch_l/2 - 18*scale))
        painter.drawLine(0, int(-ch_l/2 - 18*scale), -6, int(-ch_l/2 - 8*scale))
        painter.drawLine(0, int(-ch_l/2 - 18*scale), 6, int(-ch_l/2 - 8*scale))

        painter.restore()

        # 5. Overlay HUD con Telemetría
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(27, 24, 22, 220))
        painter.drawRoundedRect(12, 12, 270, 95, 8, 8)

        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.setPen(QColor("#FF7A00"))
        painter.drawText(22, 32, "ARENA 2D - TELEMETRÍA AGV")

        painter.setFont(QFont("Segoe UI", 9))
        painter.setPen(QColor("#FBF7F5"))
        painter.drawText(22, 52, f"Pose: X={self.pose_x:.1f} mm | Y={self.pose_y:.1f} mm")
        painter.drawText(22, 70, f"Orientación: θ = {math.degrees(self.pose_theta):.1f}°")

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor("#22C55E"))
        painter.drawText(22, 90, f"Mecanum: FL={self.w_fl:.1f} FR={self.w_fr:.1f} RL={self.w_rl:.1f} RR={self.w_rr:.1f}")

        painter.end()

