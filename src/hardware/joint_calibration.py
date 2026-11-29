"""Conversión compartida entre ángulos del modelo y protocolo del brazo.

Servos: valores PWM angulares del firmware. NEMA17: objetivos en grados,
sin alterar DIR, polaridad del encoder, pasos por grado ni el lazo cerrado.
"""
import math

from config import JOINT_LIMITS, SERVO_CALIBRATION, STEPPER_CALIBRATION


def _interpolate(value, points, extrapolate=False):
    points = sorted(points)
    if len(points) < 2 or any(not math.isfinite(v) for p in points for v in p):
        raise ValueError('Calibración inválida')
    if any(a[0] >= b[0] for a, b in zip(points, points[1:])):
        raise ValueError('La calibración necesita abscisas distintas')
    if value <= points[0][0]:
        if not extrapolate:
            return points[0][1]
        left, right = points[:2]
    elif value >= points[-1][0]:
        if not extrapolate:
            return points[-1][1]
        left, right = points[-2:]
    else:
        left, right = next((a, b) for a, b in zip(points, points[1:]) if a[0] <= value <= b[0])
    return left[1] + (value - left[0]) * (right[1] - left[1]) / (right[0] - left[0])


def joint_to_hardware(joint, angle):
    """Valida límites y convierte; se redondea solo al transportar."""
    if joint not in JOINT_LIMITS or not math.isfinite(angle):
        raise ValueError('Articulación o ángulo inválido')
    bounds = JOINT_LIMITS[joint]
    if not bounds['min'] <= angle <= bounds['max']:
        raise ValueError('Ángulo fuera de los límites del modelo')
    calibration = SERVO_CALIBRATION.get(joint) or STEPPER_CALIBRATION.get(joint)
    if calibration is None:
        return int(round(angle))
    value = _interpolate(angle, calibration['points'])
    lower = calibration.get('min_pwm', calibration.get('min_angle'))
    upper = calibration.get('max_pwm', calibration.get('max_angle'))
    return int(round(max(lower, min(upper, value))))


def joint_from_hardware(joint, angle):
    """Convierte telemetría al mismo sistema que la simulación.

    No saturar la lectura: un ángulo fuera de rango debe seguir siendo visible.
    El AS5600 del hombro publica 0..360; se desenvuelve alrededor de Home=90°.
    """
    if joint not in JOINT_LIMITS or not math.isfinite(angle):
        raise ValueError('Telemetría inválida')
    calibration = SERVO_CALIBRATION.get(joint) or STEPPER_CALIBRATION.get(joint)
    if joint == 'H':
        angle = 90.0 + (angle - 90.0 + 180.0) % 360.0 - 180.0
    if calibration is None:
        return float(angle)
    points = calibration['points']
    deltas = [b[1] - a[1] for a, b in zip(points, points[1:])]
    if not (all(v > 0 for v in deltas) or all(v < 0 for v in deltas)):
        raise ValueError('La calibración inversa debe ser monótona')
    return _interpolate(angle, [(hardware, model) for model, hardware in points], extrapolate=True)
