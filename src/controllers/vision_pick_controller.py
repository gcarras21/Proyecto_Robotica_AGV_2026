"""Planificación y ejecución incremental de recogida; sin Qt ni puertos seriales."""
from dataclasses import dataclass
import math

from config import JOINT_LIMITS, GRIPPER_OPEN_DEG, GRIPPER_CLOSED_DEG
from src.core.collision import distance_point_to_segment


@dataclass
class PickStage:
    name: str
    commands: list


@dataclass
class PickPlan:
    stages: list
    initial_joints: dict
    target_mm: tuple
    pitch_deg: float


@dataclass
class ShoulderFeedback:
    angle: float
    target: float
    valid: bool
    calibrated: bool
    received_at: float


def build_pick_plan(kin, initial, target_mm, pitch_deg, clearance_mm=40.0,
                    lift_mm=60.0, ground_z_mm=0.0, obstacles=()):
    """Validar TODO antes del primer comando; descenso/retirada cartesianos.

    Y se conserva como roll; el yaw del ArUco no se convierte en ese servo.
    El piso se expresa en el marco del brazo, considerando su altura en el AGV.
    """
    initial = dict(initial)
    target = tuple(map(float, target_mm))
    if len(target) != 3 or not all(math.isfinite(v) for v in (*target, pitch_deg, ground_z_mm)):
        raise ValueError('Destino de visión no finito')
    if not all(math.isfinite(v) and 0 < v <= 200 for v in (clearance_mm, lift_mm)):
        raise ValueError('Alturas de aproximación y retirada deben estar entre 0 y 200 mm')
    if any(k not in initial or not math.isfinite(initial[k]) or not limit['min'] <= initial[k] <= limit['max']
           for k, limit in JOINT_LIMITS.items()):
        raise ValueError('Postura inicial inválida')
    keys = ('B', 'H', 'C', 'P')

    def check(q):
        if not kin.valid_joint_angles(q):
            raise ValueError('Ruta fuera de los límites articulares')
        points = kin.forward_kinematics(*q, initial['Y'])
        if any(p[2] < ground_z_mm - 1 for p in points[1:]):
            raise ValueError('La ruta calculada cruza el plano de referencia')
        for obstacle in obstacles:
            if any(distance_point_to_segment(obstacle['center'], a, b) < obstacle['radius'] + 30
                   for a, b in zip(points, points[1:])):
                raise ValueError('La ruta calculada cruza un obstáculo registrado')

    def interpolate(start, end):
        # 1° por comando; a 80 ms equivale a 12.5°/s, sin cambiar firmware.
        count = max(1, math.ceil(max(abs(a - b) for a, b in zip(start, end))))
        path = []
        for i in range(1, count + 1):
            q = tuple(a + (b - a) * i / count for a, b in zip(start, end))
            check(q)
            path.append(dict(zip(keys, q)))
        return path

    seed = tuple(initial[k] for k in keys)
    check(seed)
    approach = (*target[:2], target[2] + clearance_mm)
    goal = kin.inverse_kinematics(*approach, pitch_deg, seed=seed)
    if goal is None:
        raise ValueError('Aproximación fuera de alcance con el pitch elegido')
    approach_commands = interpolate(seed, goal)

    def vertical(start_point, end_point, start_q):
        count = max(1, math.ceil(math.dist(start_point, end_point) / 3.0))
        commands, q = [], start_q
        for i in range(1, count + 1):
            point = tuple(a + (b - a) * i / count for a, b in zip(start_point, end_point))
            solved = kin.inverse_kinematics(*point, pitch_deg, seed=q)
            if solved is None:
                raise ValueError('Descenso/retirada fuera de alcance; acercar el AGV o cambiar pitch/alturas')
            if max(abs(a - b) for a, b in zip(q, solved)) > 20:
                raise ValueError('La ruta requiere un salto de rama cinemática')
            commands.extend(interpolate(q, solved))
            q = solved
        return commands, q

    descent, grasp_q = vertical(approach, target, goal)
    lift, _ = vertical(target, (*target[:2], target[2] + lift_mm), grasp_q)
    return PickPlan([
        PickStage('aproximación', approach_commands),
        PickStage('abrir garra', [{'G': GRIPPER_OPEN_DEG}]),
        PickStage('descenso', descent),
        PickStage('cerrar garra', [{'G': GRIPPER_CLOSED_DEG}]),
        PickStage('retirada', lift),
    ], initial, target, float(pitch_deg))


class VisionPickController:
    """Un tick envía como máximo un comando; nunca duerme ni bloquea el mando.

    En hardware requiere telemetría fresca/calibrada de H. Los demás ejes no
    tienen feedback de llegada: su asentamiento es una estimación explícita.
    Cancelar descarta comandos pendientes; no sustituye al E-STOP del equipo.
    """
    interval_s = .08
    settle_s = 1.0
    shoulder_tolerance_deg = 3.0  # El firmware arranca H a partir de 2.5°.

    def __init__(self):
        self.active = False
        self.status = 'inactivo'

    def start(self, plan, now, hardware=False):
        if self.active:
            raise RuntimeError('Ya hay una recogida activa')
        self.plan, self.hardware = plan, hardware
        self.stage_index = self.command_index = 0
        self.expected = dict(plan.initial_joints)
        self._next_at = now
        self._waiting_since = None
        self._stage_deadline = now + 60
        self.active = True
        self.status = plan.stages[0].name

    def cancel(self, reason='cancelado'):
        self.active = False
        self.status = reason

    @staticmethod
    def feedback_fresh(feedback, now):
        return (feedback is not None and feedback.valid and feedback.calibrated
                and all(math.isfinite(v) for v in (feedback.angle, feedback.target, feedback.received_at))
                and 0 <= now - feedback.received_at <= .75)

    def tick(self, now, send, feedback=None):
        if not self.active:
            return
        if self.hardware and not self.feedback_fresh(feedback, now):
            self.cancel('cancelado: falta lectura válida y calibrada del hombro')
            return
        if now > self._stage_deadline:
            self.cancel('cancelado: la etapa no terminó a tiempo')
            return
        stage = self.plan.stages[self.stage_index]
        if self._waiting_since is not None:
            if now - self._waiting_since < self.settle_s:
                return
            if self.hardware and (feedback.received_at <= self._waiting_since or
                                  abs(feedback.angle - self.expected['H']) > self.shoulder_tolerance_deg or
                                  abs(feedback.target - self.expected['H']) > 1.1):
                return
            self.stage_index += 1
            if self.stage_index == len(self.plan.stages):
                self.cancel('recogida terminada; agarre sin sensor de confirmación')
                return
            self.command_index = 0
            self._waiting_since = None
            self._stage_deadline = now + 60
            self.status = self.plan.stages[self.stage_index].name
            return
        if now < self._next_at:
            return
        # H no debe acumular un destino lejano mientras sigue alcanzando el anterior.
        if self.hardware and abs(feedback.angle - self.expected['H']) > 4:
            return
        command = stage.commands[self.command_index]
        try:
            accepted = send(command)
        except Exception as exc:
            self.cancel(f'cancelado: error enviando comando: {exc}')
            return
        if not accepted:
            self.cancel('cancelado: no se pudo aplicar el comando')
            return
        self.expected.update(command)
        self.command_index += 1
        self._next_at = now + self.interval_s
        if self.command_index == len(stage.commands):
            self._waiting_since = now
            self._stage_deadline = now + 20
