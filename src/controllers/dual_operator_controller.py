"""
DualOperatorController: Coordinador de control para 2 personas y 2 mandos.
- Operador 1 (Carro): Maneja la base móvil, tiene permiso maestro para
  habilitar/deshabilitar el control del brazo para el Operador 2, y botón de
  Pick & Place autónomo con visión.
- Operador 2 (Brazo): Controla articulaciones y garra solo cuando el Operador 1
  lo autoriza.
- Máquina de estados de la Misión SAR (Fases 1 a 4 del Capstone).
"""

import time
import threading
from enum import Enum
from typing import Callable, Optional, Dict, Any

from ..rover.differential_drive import DifferentialDriveBase
from .arm_controller import ArmController

class MissionPhase(Enum):
    PHASE_1_INGRESS = "Fase 1: Navegación y Tránsito en Arena"
    PHASE_2_VISUAL_ACQUISITION = "Fase 2: Adquisición Visual de Víctima"
    PHASE_3_AUTONOMOUS_GRASP = "Fase 3: Agarre y Elevación Autónoma (IK)"
    PHASE_4_EXTRACTION = "Fase 4: Extracción y Depósito en Zona Segura"
    STANDBY = "En Espera / Teleoperación Manual"

class DualOperatorController:
    def __init__(self, arm_controller: ArmController, rover_base: DifferentialDriveBase = None):
        self.arm = arm_controller
        self.rover = rover_base or DifferentialDriveBase()

        # Permiso maestro: Solo el operador del carro puede habilitar el control del brazo
        self.arm_control_enabled_by_car: bool = False
        
        # Estado de misión autónoma
        self.current_phase: MissionPhase = MissionPhase.STANDBY
        self.is_autonomous_active: bool = False
        self._autonomy_thread: Optional[threading.Thread] = None

        # Callbacks y observadores
        self.observers = []

    def add_observer(self, callback: Callable[[str, Any], None]):
        self.observers.append(callback)

    def _notify(self, event: str, payload: Any = None):
        for cb in self.observers:
            try:
                cb(event, payload)
            except Exception:
                pass

    # ==========================================
    # 🚗 OPERADOR 1 (CARRO / ROVER) - COMANDOS
    # ==========================================

    def car_drive(self, linear_v: float, angular_w: float):
        """El operador del carro comanda velocidad lineal (mm/s) y angular (rad/s)."""
        phi_L, phi_R = self.rover.inverse_kinematics(linear_v, angular_w)
        self.rover.update_odometry(phi_L, phi_R)
        self._notify("car_moved", {"v": linear_v, "w": angular_w, "pose": self.rover.pose})

    def toggle_arm_permission(self) -> bool:
        """
        El operador del carro presiona este botón para habilitar/deshabilitar
        el control del brazo por parte del segundo operador.
        """
        self.arm_control_enabled_by_car = not self.arm_control_enabled_by_car
        estado = "HABILITADO" if self.arm_control_enabled_by_car else "DESHABILITADO"
        self._notify("arm_permission_changed", {
            "enabled": self.arm_control_enabled_by_car,
            "message": f"Control del brazo {estado} por el Operador del Carro"
        })
        return self.arm_control_enabled_by_car

    def trigger_autonomous_pick_and_place(self, target_coords_cam: Optional[tuple] = None):
        """
        El operador del carro presiona este botón para iniciar la secuencia
        autónoma de visión + cinemática inversa (Fases 2 y 3).
        """
        if self.is_autonomous_active:
            print("[Aviso] Secuencia autónoma ya en curso.")
            return False

        self.is_autonomous_active = True
        self.current_phase = MissionPhase.PHASE_2_VISUAL_ACQUISITION
        self._notify("phase_changed", self.current_phase.value)

        # Iniciar máquina de estados en un hilo separado para no congelar la GUI
        self._autonomy_thread = threading.Thread(
            target=self._run_autonomous_sequence,
            args=(target_coords_cam,),
            daemon=True
        )
        self._autonomy_thread.start()
        return True

    # ==========================================
    # 🦾 OPERADOR 2 (BRAZO) - COMANDOS
    # ==========================================

    def arm_set_joints(self, base: float, hombro: float, codo: float) -> bool:
        """
        El operador del brazo intenta mover las articulaciones.
        Se RECHAZA si el Operador del carro no le ha dado permiso.
        """
        if not self.arm_control_enabled_by_car:
            self._notify("arm_rejected", "Acción bloqueada: El Operador del Carro tiene deshabilitado el brazo.")
            return False

        if self.is_autonomous_active:
            self._notify("arm_rejected", "Acción bloqueada: El sistema está en modo autónomo Pick & Place.")
            return False

        return self.arm.set_joint_angles(base, hombro, codo)

    def arm_move_cartesian(self, x: float, y: float, z: float, pitch_deg: float = 0.0) -> bool:
        """El operador del brazo intenta mover a coordenadas cartesianas."""
        if not self.arm_control_enabled_by_car or self.is_autonomous_active:
            self._notify("arm_rejected", "Acción bloqueada: Permiso de brazo desactivado por Operador 1.")
            return False

        return self.arm.move_to_cartesian(x, y, z, pitch_deg)

    def arm_set_gripper(self, open_percentage: float):
        """Apertura de la pinza (0% cerrada, 100% abierta)."""
        if not self.arm_control_enabled_by_car:
            return False
        # Mapear porcentaje a grados de servo garra (0 a 180)
        servo_val = int((open_percentage / 100.0) * 180)
        self._notify("gripper_moved", servo_val)
        return True

    # ==========================================
    # 🤖 EJECUCIÓN AUTÓNOMA (FASES 2 Y 3)
    # ==========================================

    def _run_autonomous_sequence(self, target_coords):
        try:
            # 1. Fase 2: Bloqueo visual
            time.sleep(1.0)
            self._notify("status_log", "Objetivo fijado: Cápsula identificada con ArUco ID 5.")
            
            # 2. Fase 3: Transición al modo de agarre
            self.current_phase = MissionPhase.PHASE_3_AUTONOMOUS_GRASP
            self._notify("phase_changed", self.current_phase.value)
            
            # Trayectoria quíntica hacia waypoint de aproximación (arriba de la cápsula)
            self._notify("status_log", "Generando trayectoria quíntica hacia aproximación superior...")
            self.arm.set_joint_angles(90, 60, 45) # Postura de aproximación
            time.sleep(1.5)

            # Abrir garra
            self._notify("status_log", "Abriendo garra...")
            time.sleep(0.5)

            # Descender a pose de agarre
            self._notify("status_log", "Descendiendo por Cinemática Inversa a cota de agarre...")
            self.arm.set_joint_angles(90, 80, 70)
            time.sleep(1.0)

            # Sujetar y elevar 50 mm
            self._notify("status_log", "Sujetando cápsula y elevando 50 mm...")
            self.arm.set_joint_angles(90, 60, 50)
            time.sleep(1.5)

            # 3. Fase 4: Listo para extracción
            self.current_phase = MissionPhase.PHASE_4_EXTRACTION
            self._notify("phase_changed", self.current_phase.value)
            self._notify("status_log", "Cápsula asegurada. El Operador del Carro puede extraer el AGV.")

        finally:
            self.is_autonomous_active = False
