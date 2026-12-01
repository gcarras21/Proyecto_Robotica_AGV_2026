"""
Viewport 3D Industrial con Aceleración por GPU (OpenGL) para PyQt6.
Renderiza a 60+ FPS la arena de 1m x 1m, el chasis móvil AGV con ruedas omnidireccionales
60MM-K, y el brazo robótico articulado con cinemática directa conectada en tiempo real.
Incluye cámara orbital interactiva (rotación, traslación y zoom con el ratón).
"""

import math
import time
import numpy as np
from PyQt6.QtWidgets import QWidget
from PyQt6.QtOpenGLWidgets import QOpenGLWidget
from PyQt6.QtCore import Qt, QTimer, pyqtSignal, QPoint
from PyQt6.QtGui import QPainter, QColor, QFont

import OpenGL.GL as gl
from OpenGL.GLU import gluPerspective, gluLookAt, gluNewQuadric, gluCylinder, gluDisk, gluSphere

from config import (
    AGV_CHASSIS_LENGTH, AGV_CHASSIS_WIDTH,
    AGV_GROUND_CLEARANCE, AGV_CHASSIS_HEIGHT, ARM_BASE_Z_OFFSET
)


class GLRobotViewport(QOpenGLWidget):
    camera_changed = pyqtSignal(float, float, float) # distance, yaw, pitch

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(400, 400)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)

        # Parámetros de Cámara Orbital enfocada en el centro de la pista de 2x2m (1000, 1000)
        self.camera_dist = 3200.0  # mm
        self.camera_yaw = 45.0     # grados
        self.camera_pitch = 38.0   # grados
        self.camera_target = np.array([1000.0, 1000.0, 100.0], dtype=np.float32)

        # Control del ratón
        self.last_mouse_pos = QPoint()
        self.mouse_mode = None  # 'rotate' o 'pan'

        # Estados de Simulación (inicia en Zona de Despliegue: 250, 250, 90°)
        self.agv_x = 250.0
        self.agv_y = 250.0
        self.agv_theta = math.pi / 2.0 # radianes
        self.agv_trail = []  # Lista de (x, y)

        # Puntos y matrices del brazo robótico (del módulo de cinemática)
        self.arm_points = []
        self.arm_matrices = {}
        self.gripper_opening = 0.0 # 0 cerrado, 1 abierto

        # Entorno y visión
        self.obstacles = []
        self.vision_target = None

        # Medidor de FPS en tiempo real
        self.fps = 60.0
        self._frame_count = 0
        self._last_fps_time = time.perf_counter()

        # Quadric para primitivas cilíndricas/esféricas
        self.quadric = None

        # Timer a 60 FPS para refresco suave
        self.render_timer = QTimer(self)
        self.render_timer.timeout.connect(self.update)
        self.render_timer.start(16) # ~60 FPS

    def initializeGL(self):
        """Inicializa el contexto y las capacidades OpenGL en la GPU."""
        gl.glClearColor(0.984, 0.957, 0.941, 1.0) # #FAF4F0 (Terracota Tech Warm Sand Canvas)
        gl.glEnable(gl.GL_DEPTH_TEST)
        gl.glDepthFunc(gl.GL_LEQUAL)
        gl.glShadeModel(gl.GL_SMOOTH)
        
        # Mezcla alfa para transparencias
        gl.glEnable(gl.GL_BLEND)
        gl.glBlendFunc(gl.GL_SRC_ALPHA, gl.GL_ONE_MINUS_SRC_ALPHA)

        # Antialiasing de líneas
        gl.glEnable(gl.GL_LINE_SMOOTH)
        gl.glHint(gl.GL_LINE_SMOOTH_HINT, gl.GL_NICEST)

        # Iluminación
        gl.glEnable(gl.GL_LIGHTING)
        gl.glEnable(gl.GL_LIGHT0)
        gl.glEnable(gl.GL_COLOR_MATERIAL)
        gl.glColorMaterial(gl.GL_FRONT_AND_BACK, gl.GL_AMBIENT_AND_DIFFUSE)

        # Luz ambiental y difusa cálida para lienzo claro
        gl.glLightfv(gl.GL_LIGHT0, gl.GL_POSITION, [600.0, -800.0, 1500.0, 1.0])
        gl.glLightfv(gl.GL_LIGHT0, gl.GL_DIFFUSE, [1.0, 0.98, 0.95, 1.0])
        gl.glLightfv(gl.GL_LIGHT0, gl.GL_AMBIENT, [0.65, 0.62, 0.60, 1.0])
        gl.glLightfv(gl.GL_LIGHT0, gl.GL_SPECULAR, [0.40, 0.38, 0.36, 1.0])

        self.quadric = gluNewQuadric()

    def resizeGL(self, w, h):
        """Ajusta la matriz de proyección con relación de aspecto correcta."""
        if h == 0:
            h = 1
        gl.glViewport(0, 0, w, h)
        gl.glMatrixMode(gl.GL_PROJECTION)
        gl.glLoadIdentity()
        aspect = float(w) / float(h)
        gluPerspective(45.0, aspect, 10.0, 8000.0)
        gl.glMatrixMode(gl.GL_MODELVIEW)

    def paintGL(self):
        """Dibuja todos los elementos de la escena por GPU."""
        gl.glClear(gl.GL_COLOR_BUFFER_BIT | gl.GL_DEPTH_BUFFER_BIT)
        gl.glLoadIdentity()

        # 1. Configurar Cámara Orbital
        rad_yaw = math.radians(self.camera_yaw)
        rad_pitch = math.radians(self.camera_pitch)
        cam_x = self.camera_target[0] + self.camera_dist * math.cos(rad_pitch) * math.sin(rad_yaw)
        cam_y = self.camera_target[1] - self.camera_dist * math.cos(rad_pitch) * math.cos(rad_yaw)
        cam_z = self.camera_target[2] + self.camera_dist * math.sin(rad_pitch)

        gluLookAt(
            cam_x, cam_y, cam_z,
            self.camera_target[0], self.camera_target[1], self.camera_target[2],
            0.0, 0.0, 1.0
        )

        # 2. Arena 1.0 m x 1.0 m (1000 mm x 1000 mm)
        self._draw_arena()

        # 3. Rastro de Odometría del AGV
        self._draw_trail()

        # 4. Chasis AGV y Ruedas Omnidireccionales 60MM-K
        self._draw_agv()

        # 5. Brazo Robótico (Cinemática Directa en el marco global del AGV)
        self._draw_arm()

        # 6. Obstáculos y Target de Visión
        self._draw_environment()

        # Medición de FPS
        self._frame_count += 1
        now = time.perf_counter()
        if now - self._last_fps_time >= 0.5:
            self.fps = self._frame_count / (now - self._last_fps_time)
            self._frame_count = 0
            self._last_fps_time = now

    def paintEvent(self, event):
        """Sobrescribe paintEvent para superponer el HUD / Telemetría en 2D."""
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)

        # Badge de FPS y Telemetría en esquina superior izquierda
        painter.setPen(QColor("#EBDCD0"))
        painter.setBrush(QColor(245, 235, 225, 235))
        painter.drawRoundedRect(10, 10, 240, 75, 8, 8)

        # Texto HUD
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.setPen(QColor("#C75F41"))
        painter.drawText(20, 30, f"RENDER GPU: {self.fps:.1f} FPS")

        painter.setFont(QFont("Segoe UI", 9))
        painter.setPen(QColor("#3D2E28"))
        painter.drawText(20, 50, f"AGV: X={self.agv_x:.1f} | Y={self.agv_y:.1f} mm")
        painter.drawText(20, 68, f"Orientación: {math.degrees(self.agv_theta):.1f}°")

        # Ayuda de controles en esquina inferior derecha
        painter.setFont(QFont("Segoe UI", 8))
        painter.setPen(QColor("#8E7569"))
        hint = "Clic Izq: Orbitar | Clic Der: Paneo | Rueda: Zoom | Doble Clic: Reset"
        w_hint = painter.fontMetrics().horizontalAdvance(hint)
        painter.drawText(self.width() - w_hint - 12, self.height() - 10, hint)

        painter.end()

    # =========================================================================
    # DIBUJO DE ELEMENTOS EN 3D (OPENGL)
    # =========================================================================
    def _draw_arena(self):
        """Dibuja la pista oficial de 2m x 2m (IMEC4410) con cuadrícula, muros, bloques B1-B3 y Gate-1."""
        gl.glDisable(gl.GL_LIGHTING)

        # 1. Cuadrícula del piso de 2000 x 2000 mm (intervalos de 250 mm)
        gl.glLineWidth(1.0)
        gl.glColor4f(0.82, 0.77, 0.72, 0.7)
        gl.glBegin(gl.GL_LINES)
        for i in range(0, 2001, 250):
            # Líneas Y (constante X)
            gl.glVertex3f(float(i), 0.0, 0.0)
            gl.glVertex3f(float(i), 2000.0, 0.0)
            # Líneas X (constante Y)
            gl.glVertex3f(0.0, float(i), 0.0)
            gl.glVertex3f(2000.0, float(i), 0.0)
        gl.glEnd()

        # 2. Ejes principales y marcas de 500 mm
        gl.glLineWidth(1.8)
        gl.glColor4f(0.72, 0.65, 0.58, 0.85)
        gl.glBegin(gl.GL_LINES)
        for i in range(500, 2000, 500):
            gl.glVertex3f(float(i), 0.0, 0.1)
            gl.glVertex3f(float(i), 2000.0, 0.1)
            gl.glVertex3f(0.0, float(i), 0.1)
            gl.glVertex3f(2000.0, float(i), 0.1)
        gl.glEnd()

        # 3. Muros perimetrales oficiales (altura 150 mm)
        gl.glEnable(gl.GL_LIGHTING)
        gl.glColor4f(0.88, 0.84, 0.80, 0.45) # Muros translúcidos
        h_wall = 150.0
        self._draw_quad_wall(0, 0, 2000, 0, h_wall)
        self._draw_quad_wall(2000, 0, 2000, 2000, h_wall)
        self._draw_quad_wall(2000, 2000, 0, 2000, h_wall)
        self._draw_quad_wall(0, 2000, 0, 0, h_wall)

        # Marco perimetral superior en Warm Ochre
        gl.glDisable(gl.GL_LIGHTING)
        gl.glLineWidth(2.5)
        gl.glColor3f(0.843, 0.706, 0.396) # #D7B465 Warm Ochre
        gl.glBegin(gl.GL_LINE_LOOP)
        gl.glVertex3f(0.0, 0.0, h_wall)
        gl.glVertex3f(2000.0, 0.0, h_wall)
        gl.glVertex3f(2000.0, 2000.0, h_wall)
        gl.glVertex3f(0.0, 2000.0, h_wall)
        gl.glEnd()

        # 4. Bloques oficiales de mampostería (Slate Blue #5D7B93, altura 150 mm)
        gl.glEnable(gl.GL_LIGHTING)
        gl.glColor4f(0.365, 0.482, 0.576, 0.95) # #5D7B93 Slate Blue
        # B1: [550..1050, 450..1150] (500x700x150 mm)
        self._draw_solid_box_bounds(550, 1050, 450, 1150, 0, 150)
        # B2: [550..1350, 1550..2000] (800x450x150 mm)
        self._draw_solid_box_bounds(550, 1350, 1550, 2000, 0, 150)
        # B3: [1500..2000, 550..1050] (500x500x150 mm)
        self._draw_solid_box_bounds(1500, 2000, 550, 1050, 0, 150)

        # 5. GATE-1: Pórtico Warm Ochre en [0..550, 1030..1070] (Z_clear = 310 mm, lintel 310..350)
        gl.glColor4f(0.843, 0.706, 0.396, 0.95) # #D7B465
        self._draw_solid_box_bounds(0, 550, 1030, 1070, 310, 350)

        # 6. Zonas de Despliegue (Verde) y Extracción (Roja Terracota) en el piso
        gl.glDisable(gl.GL_LIGHTING)
        gl.glColor4f(0.18, 0.68, 0.31, 0.4) # Verde despliegue
        self._draw_floor_quad(100, 100, 400, 400, 0.2)
        gl.glColor4f(0.88, 0.28, 0.22, 0.65) # Rojo extracción terracota
        self._draw_floor_quad(1600, 100, 1900, 400, 0.2)

        # Eje de referencia en el origen (0, 0, 5)
        self._draw_axes(20, 20, 5, length=120.0)

        gl.glEnable(gl.GL_LIGHTING)

    def _draw_floor_quad(self, x0, y0, x1, y1, z):
        gl.glBegin(gl.GL_QUADS)
        gl.glVertex3f(float(x0), float(y0), float(z))
        gl.glVertex3f(float(x1), float(y0), float(z))
        gl.glVertex3f(float(x1), float(y1), float(z))
        gl.glVertex3f(float(x0), float(y1), float(z))
        gl.glEnd()

    def _draw_solid_box_bounds(self, x0, x1, y0, y1, z0, z1):
        """Dibuja una caja 3D sólida dadas sus coordenadas mínimas y máximas."""
        cx = (x0 + x1) / 2.0
        cy = (y0 + y1) / 2.0
        cz = (z0 + z1) / 2.0
        dx = x1 - x0
        dy = y1 - y0
        dz = z1 - z0
        gl.glPushMatrix()
        gl.glTranslatef(cx, cy, cz)
        self._draw_box(dx, dy, dz)
        gl.glPopMatrix()

    def _draw_quad_wall(self, x1, y1, x2, y2, h):
        gl.glBegin(gl.GL_QUADS)
        gl.glNormal3f(0.0, 0.0, 1.0)
        gl.glVertex3f(x1, y1, 0.0)
        gl.glVertex3f(x2, y2, 0.0)
        gl.glVertex3f(x2, y2, h)
        gl.glVertex3f(x1, y1, h)
        gl.glEnd()

    def _draw_axes(self, x, y, z, length=80.0):
        gl.glPushMatrix()
        gl.glTranslatef(x, y, z)
        gl.glLineWidth(3.0)
        gl.glBegin(gl.GL_LINES)
        # X: Rojo
        gl.glColor3f(0.969, 0.463, 0.557)
        gl.glVertex3f(0, 0, 0)
        gl.glVertex3f(length, 0, 0)
        # Y: Verde
        gl.glColor3f(0.620, 0.808, 0.416)
        gl.glVertex3f(0, 0, 0)
        gl.glVertex3f(0, length, 0)
        # Z: Azul
        gl.glColor3f(0.478, 0.635, 0.969)
        gl.glVertex3f(0, 0, 0)
        gl.glVertex3f(0, 0, length)
        gl.glEnd()
        gl.glPopMatrix()

    def _draw_trail(self):
        """Dibuja el rastro de la trayectoria del AGV en el piso."""
        if len(self.agv_trail) < 2:
            return
        gl.glDisable(gl.GL_LIGHTING)
        gl.glLineWidth(2.5)
        gl.glColor4f(0.780, 0.373, 0.255, 0.85) # Terracotta #C75F41 trail
        gl.glBegin(gl.GL_LINE_STRIP)
        for tx, ty in self.agv_trail:
            gl.glVertex3f(tx, ty, 2.0)
        gl.glEnd()
        gl.glEnable(gl.GL_LIGHTING)

    def _draw_agv(self):
        """Renderiza el chasis móvil AGV y las 4 ruedas omnidireccionales."""
        gl.glPushMatrix()
        # Posición y orientación global del AGV
        gl.glTranslatef(self.agv_x, self.agv_y, 0.0)
        gl.glRotatef(math.degrees(self.agv_theta), 0.0, 0.0, 1.0)

        # 1. Chasis Box (240 x 180 x 48 mm, de Z=15 mm a cubierta superior en Z=63 mm)
        l = float(AGV_CHASSIS_LENGTH)
        w = float(AGV_CHASSIS_WIDTH)
        h = float(AGV_CHASSIS_HEIGHT)
        z_base = float(ARM_BASE_Z_OFFSET) - h
        gl.glPushMatrix()
        gl.glTranslatef(0.0, 0.0, z_base + h / 2.0)
        
        # Color del chasis: Espresso Dark Bronze
        gl.glColor3f(0.24, 0.20, 0.18)
        self._draw_box(l, w, h)

        # Cubierta superior decorativa en Warm Ochre
        gl.glPushMatrix()
        gl.glTranslatef(0.0, 0.0, h/2.0 + 0.5)
        gl.glColor3f(0.843, 0.706, 0.396) # #D7B465
        self._draw_box(l * 0.92, w * 0.92, 1.0)
        gl.glPopMatrix()

        # Flecha de orientación frontal Terracota
        gl.glDisable(gl.GL_LIGHTING)
        gl.glColor3f(0.780, 0.373, 0.255) # #C75F41
        gl.glLineWidth(3.5)
        gl.glBegin(gl.GL_LINES)
        gl.glVertex3f(0.0, 0.0, h/2.0 + 2.0)
        gl.glVertex3f(l/2.0 + 25.0, 0.0, h/2.0 + 2.0)
        # Punta de flecha
        gl.glVertex3f(l/2.0 + 25.0, 0.0, h/2.0 + 2.0)
        gl.glVertex3f(l/2.0 + 10.0, -15.0, h/2.0 + 2.0)
        gl.glVertex3f(l/2.0 + 25.0, 0.0, h/2.0 + 2.0)
        gl.glVertex3f(l/2.0 + 10.0, 15.0, h/2.0 + 2.0)
        gl.glEnd()
        gl.glEnable(gl.GL_LIGHTING)

        gl.glPopMatrix() # Fin Chasis

        # 2. Ruedas Omnidireccionales 60MM-K (Radio 30mm, Ancho 24mm)
        wheel_r = 30.0
        wheel_w = 24.0
        wheel_locs = [
            (l/2.0 - 38.0,  w/2.0 + 12.0), # Delantera Izquierda
            (l/2.0 - 38.0, -w/2.0 - 12.0), # Delantera Derecha
            (-l/2.0 + 38.0, w/2.0 + 12.0), # Trasera Izquierda
            (-l/2.0 + 38.0, -w/2.0 - 12.0) # Trasera Derecha
        ]

        for wx, wy in wheel_locs:
            gl.glPushMatrix()
            gl.glTranslatef(wx, wy, wheel_r)
            # Orientar rueda perpendicular al eje Y
            gl.glRotatef(90.0, 1.0, 0.0, 0.0)

            # Neumático/Rodillo Warm Ochre Metálico (#D7B465)
            gl.glColor3f(0.843, 0.706, 0.396)
            gluCylinder(self.quadric, wheel_r, wheel_r, wheel_w, 24, 1)
            gluDisk(self.quadric, wheel_r * 0.45, wheel_r, 24, 1)
            gl.glPushMatrix()
            gl.glTranslatef(0.0, 0.0, wheel_w)
            gluDisk(self.quadric, wheel_r * 0.45, wheel_r, 24, 1)
            gl.glPopMatrix()

            # Núcleo y Rodillos Espresso (#3D2E28)
            gl.glColor3f(0.24, 0.20, 0.18)
            gluCylinder(self.quadric, wheel_r * 0.45, wheel_r * 0.45, wheel_w + 1.0, 16, 1)
            gluDisk(self.quadric, 0.0, wheel_r * 0.45, 16, 1)
            gl.glPushMatrix()
            gl.glTranslatef(0.0, 0.0, wheel_w + 1.0)
            gluDisk(self.quadric, 0.0, wheel_r * 0.45, 16, 1)
            gl.glPopMatrix()

            gl.glPopMatrix()

        gl.glPopMatrix() # Fin AGV

    def _draw_box(self, dx, dy, dz):
        """Dibuja una caja 3D sólida centrada."""
        hx, hy, hz = dx / 2.0, dy / 2.0, dz / 2.0
        gl.glBegin(gl.GL_QUADS)
        # Frontal (+X)
        gl.glNormal3f(1.0, 0.0, 0.0)
        gl.glVertex3f(hx, -hy, -hz); gl.glVertex3f(hx, hy, -hz)
        gl.glVertex3f(hx, hy, hz);   gl.glVertex3f(hx, -hy, hz)
        # Trasera (-X)
        gl.glNormal3f(-1.0, 0.0, 0.0)
        gl.glVertex3f(-hx, hy, -hz); gl.glVertex3f(-hx, -hy, -hz)
        gl.glVertex3f(-hx, -hy, hz); gl.glVertex3f(-hx, hy, hz)
        # Derecha (+Y)
        gl.glNormal3f(0.0, 1.0, 0.0)
        gl.glVertex3f(hx, hy, -hz);  gl.glVertex3f(-hx, hy, -hz)
        gl.glVertex3f(-hx, hy, hz);  gl.glVertex3f(hx, hy, hz)
        # Izquierda (-Y)
        gl.glNormal3f(0.0, -1.0, 0.0)
        gl.glVertex3f(-hx, -hy, -hz); gl.glVertex3f(hx, -hy, -hz)
        gl.glVertex3f(hx, -hy, hz);   gl.glVertex3f(-hx, -hy, hz)
        # Superior (+Z)
        gl.glNormal3f(0.0, 0.0, 1.0)
        gl.glVertex3f(-hx, -hy, hz); gl.glVertex3f(hx, -hy, hz)
        gl.glVertex3f(hx, hy, hz);   gl.glVertex3f(-hx, hy, hz)
        # Inferior (-Z)
        gl.glNormal3f(0.0, 0.0, -1.0)
        gl.glVertex3f(-hx, hy, -hz); gl.glVertex3f(hx, hy, -hz)
        gl.glVertex3f(hx, -hy, -hz); gl.glVertex3f(-hx, -hy, -hz)
        gl.glEnd()

    def _draw_arm(self):
        """Renderiza el brazo robótico montado sobre la cubierta del AGV (Z=ARM_BASE_Z_OFFSET=148mm)."""
        if not self.arm_points or len(self.arm_points) < 5:
            return

        gl.glPushMatrix()
        # Marco del AGV (63 mm suelo->AGV + 85 mm AGV->base brazo = 148 mm)
        gl.glTranslatef(self.agv_x, self.agv_y, float(ARM_BASE_Z_OFFSET))
        gl.glRotatef(math.degrees(self.agv_theta), 0.0, 0.0, 1.0)

        # 1. Base del Brazo (Torreta NEMA 17: 85 mm sobre cubierta del AGV)
        gl.glColor3f(0.20, 0.17, 0.16)
        gl.glPushMatrix()
        gl.glTranslatef(0.0, 0.0, 0.0)
        gluCylinder(self.quadric, 38.0, 32.0, 85.0, 24, 2)
        gluDisk(self.quadric, 0.0, 38.0, 24, 1)
        gl.glPopMatrix()

        # 2. Articulaciones y Eslabones
        # pts: [Base, Hombro, Vértice_L_90, Codo, Muñeca, PuntaGarra]
        pts = self.arm_points
        num_pts = len(pts)

        if num_pts >= 6:
            # Eslabón Base a Eje de Hombro (L1 = 60mm)
            self._draw_link_cylinder(pts[0], pts[1], radius=16.0, color=(0.94, 0.92, 0.89))
            # Eslabón Hombro Tramo 1 en L a 90° (60mm)
            self._draw_link_cylinder(pts[1], pts[2], radius=14.5, color=(0.90, 0.87, 0.84))
            # Eslabón Hombro Tramo 2 en L a 90° (120mm) hacia Codo
            self._draw_link_cylinder(pts[2], pts[3], radius=14.5, color=(0.90, 0.87, 0.84))
            # Eslabón Codo a Muñeca esférica (L3 = 122mm)
            self._draw_link_cylinder(pts[3], pts[4], radius=12.5, color=(0.94, 0.92, 0.89))
            # Eslabón Muñeca a Punta Garra (L5 = 110mm)
            self._draw_link_cylinder(pts[4], pts[5], radius=9.0, color=(0.94, 0.92, 0.89))

            # Esferas de Articulación Terracota (#C75F41) en cada junta y vértice
            sphere_radii = [18.0, 17.0, 14.0, 16.0, 14.0, 8.0]
            for i, p in enumerate(pts[:6]):
                gl.glPushMatrix()
                gl.glTranslatef(p[0], p[1], p[2])
                gl.glColor3f(0.780, 0.373, 0.255) # #C75F41 Terracotta Clay
                r_sphere = sphere_radii[i] if i < len(sphere_radii) else 10.0
                gluSphere(self.quadric, r_sphere, 20, 20)
                gl.glPopMatrix()
        else:
            # Fallback para 5 puntos legacy
            for i in range(num_pts - 1):
                self._draw_link_cylinder(pts[i], pts[i+1], radius=13.0, color=(0.94, 0.92, 0.89))
            for p in pts:
                gl.glPushMatrix()
                gl.glTranslatef(p[0], p[1], p[2])
                gl.glColor3f(0.780, 0.373, 0.255)
                gluSphere(self.quadric, 14.0, 16, 16)
                gl.glPopMatrix()

        # 3. Garra Mecánica (Palma y dedos orientados dinámicamente con T05)
        if self.arm_matrices and 'T05' in self.arm_matrices:
            T05 = self.arm_matrices['T05']
            gl.glPushMatrix()
            gl.glMultMatrixf(np.ascontiguousarray(T05.T, dtype=np.float32))

            # Base de garra (Palma orientada en espacio local de T05)
            gl.glColor3f(0.24, 0.20, 0.18)
            gl.glPushMatrix()
            gl.glTranslatef(-6.0, 0.0, 0.0)
            self._draw_box(16.0, 36.0, 16.0)
            gl.glPopMatrix()

            # Dedos de la garra Terracota (#C75F41)
            gl.glColor3f(0.780, 0.373, 0.255)
            gap = 6.0 + (self.gripper_opening * 28.0) # gap dinámico según apertura calibrada
            # Dedo Izquierdo (+Y)
            gl.glPushMatrix()
            gl.glTranslatef(12.0, gap / 2.0 + 3.0, 0.0)
            self._draw_box(26.0, 6.0, 12.0)
            gl.glPopMatrix()
            # Dedo Derecho (-Y)
            gl.glPushMatrix()
            gl.glTranslatef(12.0, -gap / 2.0 - 3.0, 0.0)
            self._draw_box(26.0, 6.0, 12.0)
            gl.glPopMatrix()

            gl.glPopMatrix()
        elif num_pts >= 5:
            # Fallback si no hay matrices DH cargadas
            p_ee = pts[-1]
            gl.glPushMatrix()
            gl.glTranslatef(p_ee[0], p_ee[1], p_ee[2])
            gl.glColor3f(0.24, 0.20, 0.18)
            self._draw_box(16.0, 36.0, 16.0)
            gl.glColor3f(0.780, 0.373, 0.255)
            gap = 6.0 + (self.gripper_opening * 28.0)
            gl.glPushMatrix(); gl.glTranslatef(12.0, gap / 2.0 + 3.0, 0.0); self._draw_box(26.0, 6.0, 12.0); gl.glPopMatrix()
            gl.glPushMatrix(); gl.glTranslatef(12.0, -gap / 2.0 - 3.0, 0.0); self._draw_box(26.0, 6.0, 12.0); gl.glPopMatrix()
            gl.glPopMatrix()

        gl.glPopMatrix() # Fin Arm

    def _draw_link_cylinder(self, p1, p2, radius=12.0, color=(0.8, 0.8, 0.9)):
        """Conecta dos puntos 3D con un cilindro OpenGL orientado."""
        v = np.array(p2) - np.array(p1)
        length = float(np.linalg.norm(v))
        if length < 1e-3:
            return

        gl.glPushMatrix()
        gl.glTranslatef(p1[0], p1[1], p1[2])

        # Orientación con respecto al eje Z por defecto
        vz = v / length
        ax = -vz[1]
        ay = vz[0]
        az = 0.0
        angle = math.degrees(math.acos(np.clip(vz[2], -1.0, 1.0)))

        axis_norm = math.sqrt(ax*ax + ay*ay)
        if axis_norm > 1e-4:
            gl.glRotatef(angle, ax / axis_norm, ay / axis_norm, 0.0)
        elif vz[2] < 0.0:
            gl.glRotatef(180.0, 1.0, 0.0, 0.0)

        gl.glColor3f(*color)
        gluCylinder(self.quadric, radius, radius, length, 16, 2)
        gl.glPopMatrix()

    def _draw_environment(self):
        """Renderiza obstáculos y objetivos de visión."""
        # Obstáculos cilíndricos/esféricos en la arena
        for obs in self.obstacles:
            c = obs.get('center', (0, 0, 0))
            r = obs.get('radius', 30.0)
            gl.glPushMatrix()
            gl.glTranslatef(c[0], c[1], c[2])
            gl.glColor4f(0.969, 0.463, 0.557, 0.6) # Rojo translúcido
            gluSphere(self.quadric, r, 20, 20)
            gl.glPopMatrix()

        # Objetivo de Visión (Pick target)
        if self.vision_target:
            tx, ty, tz = self.vision_target
            gl.glPushMatrix()
            gl.glTranslatef(tx, ty, tz)
            gl.glColor3f(0.780, 0.373, 0.255) # Terracotta Clay
            gluSphere(self.quadric, 15.0, 16, 16)
            gl.glPopMatrix()

    # =========================================================================
    # EVENTOS DEL RATÓN: CÁMARA ORBITAL INTERACTIVA
    # =========================================================================
    def mousePressEvent(self, event):
        self.last_mouse_pos = event.pos()
        if event.button() == Qt.MouseButton.LeftButton:
            self.mouse_mode = 'rotate'
        elif event.button() == Qt.MouseButton.RightButton:
            self.mouse_mode = 'pan'

    def mouseMoveEvent(self, event):
        dx = event.pos().x() - self.last_mouse_pos.x()
        dy = event.pos().y() - self.last_mouse_pos.y()
        self.last_mouse_pos = event.pos()

        if self.mouse_mode == 'rotate':
            self.camera_yaw = (self.camera_yaw - dx * 0.4) % 360.0
            self.camera_pitch = max(5.0, min(85.0, self.camera_pitch + dy * 0.4))
            self.camera_changed.emit(self.camera_dist, self.camera_yaw, self.camera_pitch)
        elif self.mouse_mode == 'pan':
            # Paneo en el plano de la cámara
            rad_yaw = math.radians(self.camera_yaw)
            forward = np.array([math.cos(rad_yaw), math.sin(rad_yaw), 0.0])
            right = np.array([math.sin(rad_yaw), -math.cos(rad_yaw), 0.0])
            scale = self.camera_dist * 0.001
            self.camera_target += (right * (-dx * scale) + np.array([0, 0, 1]) * (dy * scale))

    def mouseReleaseEvent(self, event):
        self.mouse_mode = None

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        # Zoom suave
        self.camera_dist = max(300.0, min(4000.0, self.camera_dist - delta * 0.8))
        self.camera_changed.emit(self.camera_dist, self.camera_yaw, self.camera_pitch)

    def mouseDoubleClickEvent(self, event):
        """Doble clic para restablecer la cámara a la vista isométrica predeterminada."""
        self.reset_camera()

    # =========================================================================
    # MÉTODOS PÚBLICOS DE ACTUALIZACIÓN
    # =========================================================================
    def set_agv_pose(self, x: float, y: float, theta_rad: float):
        """Actualiza la postura del AGV y añade al rastro."""
        self.agv_x = x
        self.agv_y = y
        self.agv_theta = theta_rad
        self.agv_trail.append((x, y))
        if len(self.agv_trail) > 200:
            self.agv_trail.pop(0)

    def set_arm_state(self, points, matrices=None, gripper_val=0.0):
        """Actualiza los puntos cinemáticos del brazo robótico."""
        self.arm_points = points
        if matrices is not None:
            self.arm_matrices = matrices
        self.gripper_opening = float(gripper_val)

    def reset_camera(self):
        """Restablece la cámara orbital a la perspectiva isométrica estándar."""
        self.camera_dist = 1400.0
        self.camera_yaw = 45.0
        self.camera_pitch = 30.0
        self.camera_target = np.array([0.0, 0.0, 120.0], dtype=np.float32)
        self.camera_changed.emit(self.camera_dist, self.camera_yaw, self.camera_pitch)

    def set_camera_preset(self, preset: str):
        """Vistas predefinidas: 'isometric', 'top', 'front', 'side'."""
        if preset == 'top':
            self.camera_yaw = 0.0
            self.camera_pitch = 89.9
        elif preset == 'front':
            self.camera_yaw = 0.0
            self.camera_pitch = 10.0
        elif preset == 'side':
            self.camera_yaw = 90.0
            self.camera_pitch = 10.0
        else: # isometric
            self.camera_yaw = 45.0
            self.camera_pitch = 30.0
        self.camera_changed.emit(self.camera_dist, self.camera_yaw, self.camera_pitch)

