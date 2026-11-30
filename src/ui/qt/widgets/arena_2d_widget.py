"""
Widget 2D de Arena y Radar de Odometría para el Chasis AGV.
Muestra en tiempo real la Pista Oficial de Examen SAR (IMEC4410):
- Pista de 2.0 m x 2.0 m (2000 mm x 2000 mm).
- 4 Marcadores ArUco perimetrales (ID 0..3 en esquinas).
- Zona de Despliegue Verde (100..400 mm) con recuadro de calibración de 260x260 mm.
- Zona de Extracción Roja (1600..1900 x 100..400 mm).
- Bloques de Mampostería B1, B2, B3 y Pórtico GATE-1 (Z_clear=310 mm).
- Víctima con pedestal en Poses A (1750,1750), B (1800,1500), C (1600,1350).
- Chasis del AGV (240 x 180 mm) y 4 ruedas Mecanum con rastro de odometría en tiempo real.
"""

import math
from PyQt6.QtWidgets import QWidget
from PyQt6.QtCore import Qt, QPointF
from PyQt6.QtGui import QPainter, QColor, QPen, QBrush, QFont, QPolygonF


class AGVArena2DWidget(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(420, 420)
        
        # Estado del AGV en coordenadas oficiales (inicia en Deployment Zone: 250, 250, 90°)
        self.pose_x = 250.0
        self.pose_y = 250.0
        self.pose_theta = math.pi / 2.0
        self.trail = []
        
        # Velocidades de las 4 ruedas (rad/s)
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
        if len(self.trail) > 350:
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
        painter.fillRect(self.rect(), QColor("#FBF4EE"))

        # Escala: Pista oficial 2000 mm x 2000 mm (margen de 2250 mm total)
        arena_size = 2000.0
        margin = 125.0
        scale = (side * 0.92) / (arena_size + margin * 2.0)

        # Conversión a coordenadas de pantalla:
        # +X hacia la derecha (0 a 2000 mm)
        # +Y hacia arriba (0 a 2000 mm)
        def to_screen(wx, wy):
            sx = cx + (wx - 1000.0) * scale
            sy = cy - (wy - 1000.0) * scale
            return sx, sy

        def rect_to_poly(x0, y0, x1, y1):
            p0 = to_screen(x0, y0)
            p1 = to_screen(x1, y0)
            p2 = to_screen(x1, y1)
            p3 = to_screen(x0, y1)
            return QPolygonF([QPointF(*p0), QPointF(*p1), QPointF(*p2), QPointF(*p3)])

        # 1. Base del piso de la pista (2000 x 2000 mm)
        arena_base = rect_to_poly(0, 0, 2000, 2000)
        painter.setPen(QPen(QColor("#EBDCD0"), 2.0))
        painter.setBrush(QColor("#F5EBE1"))
        painter.drawPolygon(arena_base)

        # Cuadrícula cada 250 mm con líneas principales cada 500 mm
        for g in range(250, 2000, 250):
            is_major = (g % 500 == 0)
            painter.setPen(QPen(QColor(199, 95, 65, 55 if is_major else 25), 1.2 if is_major else 0.8))
            x1, y1 = to_screen(g, 0); x2, y2 = to_screen(g, 2000)
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))
            x1, y1 = to_screen(0, g); x2, y2 = to_screen(2000, g)
            painter.drawLine(int(x1), int(y1), int(x2), int(y2))

        # 2. Zonas oficiales de la misión
        # Zona de Despliegue (Verde): [100..400] x [100..400]
        poly_deploy = rect_to_poly(100, 100, 400, 400)
        painter.setPen(QPen(QColor("#2EAE4E"), 2.0))
        painter.setBrush(QColor(46, 174, 78, 60))
        painter.drawPolygon(poly_deploy)

        # Recuadro blanco de calibración 260x260 mm [120..380] x [120..380]
        poly_cal = rect_to_poly(120, 120, 380, 380)
        painter.setPen(QPen(QColor("#FFFFFF"), 1.2, Qt.PenStyle.DashLine))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolygon(poly_cal)

        # Zona de Extracción Segura (Roja Terracota): [1600..1900] x [100..400]
        poly_extract = rect_to_poly(1600, 100, 1900, 400)
        painter.setPen(QPen(QColor("#C74B32"), 2.0))
        painter.setBrush(QColor(199, 75, 50, 70))
        painter.drawPolygon(poly_extract)

        # 3. Bloques de Mampostería (Slate Blue #5D7B93 con marco Terracota)
        painter.setPen(QPen(QColor("#C75F41"), 1.5))
        painter.setBrush(QColor("#5D7B93"))

        # B1: Divisor Central [550..1050, 450..1150] (500x700 mm)
        poly_b1 = rect_to_poly(550, 450, 1050, 1150)
        painter.drawPolygon(poly_b1)

        # B2: Bloque Norte [550..1350, 1550..2000] (800x450 mm)
        poly_b2 = rect_to_poly(550, 1550, 1350, 2000)
        painter.drawPolygon(poly_b2)

        # B3: Escombros Este [1500..2000, 550..1050] (500x500 mm)
        poly_b3 = rect_to_poly(1500, 550, 2000, 1050)
        painter.drawPolygon(poly_b3)

        # 4. GATE-1: Pórtico de altura Z=310 mm en [0..550, 1030..1070]
        poly_gate = rect_to_poly(0, 1030, 550, 1070)
        painter.setPen(QPen(QColor("#D7B465"), 2.2))
        painter.setBrush(QColor(215, 180, 101, 150))
        painter.drawPolygon(poly_gate)

        # 5. Poses de la Víctima (Pedestales y Cápsula)
        victim_poses = [
          ("A (1750, 1750)", 1750, 1750, True),
          ("B (1800, 1500)", 1800, 1500, False),
          ("C (1600, 1350)", 1600, 1350, False),
        ]
        for name, vx, vy, is_primary in victim_poses:
            # Pedestal 120x120 mm
            poly_plinth = rect_to_poly(vx - 60, vy - 60, vx + 60, vy + 60)
            painter.setPen(QPen(QColor("#C75F41" if is_primary else "#8E7569"), 1.5))
            painter.setBrush(QColor(199, 95, 65, 80 if is_primary else 35))
            painter.drawPolygon(poly_plinth)

            # Cápsula circular Ø40 mm
            scx, scy = to_screen(vx, vy)
            cap_r = max(4.0, 20.0 * scale)
            painter.setPen(QPen(QColor("#FFFFFF"), 1.5))
            painter.setBrush(QColor("#C75F41" if is_primary else "#8E7569"))
            painter.drawEllipse(QPointF(scx, scy), cap_r, cap_r)

            # Anillo de Standoff Visual 300 mm para Pose A
            if is_primary:
                painter.setPen(QPen(QColor("#D7B465"), 1.2, Qt.PenStyle.DashLine))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                ring_r = 300.0 * scale
                painter.drawEllipse(QPointF(scx, scy), ring_r, ring_r)

        # Marcadores ArUco en esquinas
        aruco_corners = [(0, 0, "ID0"), (2000, 0, "ID1"), (2000, 2000, "ID2"), (0, 2000, "ID3")]
        painter.setBrush(QColor("#000000"))
        painter.setPen(QPen(QColor("#FFFFFF"), 1.2))
        for ax, ay, tag in aruco_corners:
            asx, asy = to_screen(ax, ay)
            painter.drawRect(int(asx - 6), int(asy - 6), 12, 12)

        # Etiquetas de obstáculos y pasillos
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.setPen(QColor("#FFFFFF"))
        b1_x, b1_y = to_screen(800, 800)
        painter.drawText(int(b1_x - 30), int(b1_y), "B1 (500x700)")
        b2_x, b2_y = to_screen(950, 1775)
        painter.drawText(int(b2_x - 30), int(b2_y), "B2 (800x450)")
        b3_x, b3_y = to_screen(1750, 800)
        painter.drawText(int(b3_x - 30), int(b3_y), "B3 (500x500)")
        g1_x, g1_y = to_screen(275, 1050)
        painter.setPen(QColor("#3D2E28"))
        painter.drawText(int(g1_x - 45), int(g1_y - 8), "GATE-1 (Z=310)")

        # Indicadores de zonas
        painter.setPen(QColor("#2EAE4E"))
        d_x, d_y = to_screen(250, 250)
        painter.drawText(int(d_x - 22), int(d_y + 4), "DEPLOY")

        painter.setPen(QColor("#C74B32"))
        e_x, e_y = to_screen(1750, 250)
        painter.drawText(int(e_x - 26), int(e_y + 4), "EXTRACT")

        # 6. Rastro de la Trayectoria (Odometría en el piso)
        if len(self.trail) > 1:
            painter.setPen(QPen(QColor("#C75F41"), 2.2, Qt.PenStyle.DashLine))
            for i in range(len(self.trail) - 1):
                p_a = to_screen(*self.trail[i])
                p_b = to_screen(*self.trail[i+1])
                painter.drawLine(int(p_a[0]), int(p_a[1]), int(p_b[0]), int(p_b[1]))

        # 7. Chasis del AGV (240 x 180 mm) y 4 Ruedas Mecanum
        painter.save()
        rcx, rcy = to_screen(self.pose_x, self.pose_y)
        painter.translate(rcx, rcy)
        # En pantalla, 0 rad apunta hacia la derecha (+X). Rotación horaria: -theta_deg
        rot_deg = -math.degrees(self.pose_theta)
        painter.rotate(rot_deg)

        ch_l = 240.0 * scale
        ch_w = 180.0 * scale

        # Cuerpo del chasis (Centrado con frente apuntando hacia +X local)
        painter.setPen(QPen(QColor("#C75F41"), 2))
        painter.setBrush(QBrush(QColor("#3D2E28")))
        painter.drawRoundedRect(int(-ch_l/2), int(-ch_w/2), int(ch_l), int(ch_w), 6, 6)

        # 4 Ruedas Mecanum
        wh_r = 30.0 * scale
        wh_w = 16.0 * scale
        
        # FL (+X, +Y local), FR (+X, -Y local), RL (-X, +Y local), RR (-X, -Y local)
        wheel_offsets = [
            (ch_l/2 - 38*scale,  ch_w/2 - wh_w/2),  # FL
            (ch_l/2 - 38*scale, -ch_w/2 - wh_w/2),  # FR
            (-ch_l/2 + 38*scale, ch_w/2 - wh_w/2),  # RL
            (-ch_l/2 + 38*scale, -ch_w/2 - wh_w/2)  # RR
        ]

        painter.setPen(QPen(QColor("#C75F41"), 1.2))
        painter.setBrush(QBrush(QColor("#D7B465")))
        for ox, oy in wheel_offsets:
            painter.drawRoundedRect(int(ox - wh_r/2), int(oy), int(wh_r), int(wh_w), 2, 2)

        # Flecha Frontal de Avance (+X local)
        painter.setPen(QPen(QColor("#C75F41"), 2.8))
        painter.drawLine(0, 0, int(ch_l/2 + 16*scale), 0)
        painter.drawLine(int(ch_l/2 + 16*scale), 0, int(ch_l/2 + 6*scale), -5)
        painter.drawLine(int(ch_l/2 + 16*scale), 0, int(ch_l/2 + 6*scale), 5)

        painter.restore()

        # 8. Overlay HUD con Telemetría Oficial
        painter.setPen(QColor("#EBDCD0"))
        painter.setBrush(QColor(255, 253, 251, 240))
        painter.drawRoundedRect(12, 12, 290, 100, 8, 8)

        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.setPen(QColor("#C75F41"))
        painter.drawText(22, 30, "IMEC4410 SAR TRACK (2.0 × 2.0 m)")

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor("#3D2E28"))
        painter.drawText(22, 50, f"Pose AGV: X={self.pose_x:.1f} mm | Y={self.pose_y:.1f} mm")
        painter.drawText(22, 68, f"Orientación: θ = {math.degrees(self.pose_theta):.1f}°")

        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor("#5D7B93"))
        painter.drawText(22, 88, f"Mecanum: FL={self.w_fl:.1f} FR={self.w_fr:.1f} RL={self.w_rl:.1f} RR={self.w_rr:.1f}")

        painter.end()

