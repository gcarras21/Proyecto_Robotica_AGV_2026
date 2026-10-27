import cv2
import numpy as np
import json
import os
import math

class CameraKinematics:
    def __init__(self, config_path="src/vision/calib_matrix.json"):
        self.config_path = config_path
        self.H = None
        self.image_points = None
        self.load_calibration()
        
    def load_calibration(self):
        if os.path.exists(self.config_path):
            try:
                with open(self.config_path, "r") as f:
                    data = json.load(f)
                    self.H = np.array(data["H"])
                    if "image_points" in data:
                        self.image_points = data["image_points"]
                    print("Matriz de homografía cargada con éxito.")
            except:
                print("Error al cargar la calibración de cámara.")
        else:
            print("No hay calibración de cámara previa.")
            
    def save_calibration(self):
        if self.H is not None:
            data_to_save = {"H": self.H.tolist()}
            if self.image_points is not None:
                data_to_save["image_points"] = self.image_points
                
            with open(self.config_path, "w") as f:
                json.dump(data_to_save, f, indent=4)
                
    def calibrate(self, image_points, robot_points):
        """
        Calcula la matriz de homografía.
        image_points: Lista de 4 tuplas (cx, cy) en la imagen
        robot_points: Lista de 4 tuplas (X, Y) en el espacio del robot (con Base = 90)
        """
        if len(image_points) != 4 or len(robot_points) != 4:
            raise ValueError("Se requieren exactamente 4 puntos para la calibración.")
            
        pts_src = np.array(image_points, dtype=float)
        pts_dst = np.array(robot_points, dtype=float)
        
        # Calcular matriz de homografía
        self.H, status = cv2.findHomography(pts_src, pts_dst)
        self.image_points = image_points
        self.save_calibration()
        return self.H is not None

    def pixel_to_robot(self, cx, cy, current_base_angle):
        """
        Convierte un píxel de la cámara a coordenadas Cartesianas globales (X, Y) del robot.
        Considera que la cámara gira con la base del robot.
        """
        if self.H is None:
            return None, None
            
        # 1. Transformar píxel a coordenadas "Locales" (asumiendo Base = 90)
        pt = np.array([[[float(cx), float(cy)]]])
        pt_local = cv2.perspectiveTransform(pt, self.H)
        x_local, y_local = pt_local[0][0]
        
        # 2. Rotar el punto basándonos en cuánto ha girado la base respecto a 90 grados
        # El ángulo de rotación es (current_base_angle - 90) en grados, negativo porque gira en sentido horario?
        # Matemáticamente, si el brazo giró a la derecha (ej. 45 grados), el punto local está relativo a esa nueva dirección.
        # Para llevarlo a coordenadas globales, rotamos el vector por (current_base_angle - 90)
        
        # En la cinemática del robot, 90º es apuntar hacia adelante (Eje Y o Eje X dependiendo de tu convención).
        # Según kinematics.py: q1 = math.radians(s1 - 90). Base: 90º = al frente (Eje X)
        
        angle_diff_rad = math.radians(current_base_angle - 90)
        
        # Rotación 2D estándar
        x_global = x_local * math.cos(angle_diff_rad) - y_local * math.sin(angle_diff_rad)
        y_global = x_local * math.sin(angle_diff_rad) + y_local * math.cos(angle_diff_rad)
        
        # Snapping a cuadrícula de 20x20mm para estabilizar la medición
        x_snap = round(x_global / 20.0) * 20.0
        y_snap = round(y_global / 20.0) * 20.0
        
        return x_snap, y_snap
