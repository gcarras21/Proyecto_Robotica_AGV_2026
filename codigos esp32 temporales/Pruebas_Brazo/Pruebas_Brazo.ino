/*
 * ======================================================================================
 * PROYECTO ROBÓTICA AGV - CÓDIGO TEMPORAL DE PRUEBAS PARA BRAZO (ESP32)
 * ======================================================================================
 * Archivo: Pruebas_Brazo.ino
 * Carpeta: codigos esp32 temporales/Pruebas_Brazo/
 * 
 * Actuadores:
 *  - 2 Motores Paso a Paso NEMA 17 (Base y Hombro):
 *      * Motor: 200 pasos por vuelta de 360° (1.8° por paso)
 *      * Reducción de engrane: 1:3 (3 vueltas de motor = 1 vuelta de articulación = 600 pasos/360°)
 *      * Modo por defecto: 1/16 Micropasos -> 600 * 16 / 360 = 26.6667 micropasos/grado
 *      * Modo 1x Paso Completo: 600 / 360 = 1.6667 pasos/grado
 *  - 4 Servomotores:
 *      * Codo: Servo 35kg (Rango físico 270°, mapeo exacto a writeMicroseconds 500-2500 us)
 *      * Muñeca Pitch: Rango 180° (calibrado 0° arriba = 106°, 90° recto = 16°)
 *      * Muñeca Roll: Rango 180° (90° centro)
 *      * Gripper/Pinza: Rango 180° (35° cerrado a 120° abierto)
 * 
 * SOLUCIÓN CLAVE PARA HOMBRO / BASE (Seguimiento Absoluto de Pasos):
 *  - Implementa un acumulador continuo de posición absoluta de pasos (targetSteps vs currentSteps).
 *  - El streaming a 60 Hz de la PC ya NO sobreescribe ni trunca pasos pendientes.
 *  - Rampa suave de aceleración/desaceleración para torque máximo con carga pesada.
 * ======================================================================================
 */

#include <ESP32Servo.h>

// ==========================================
// ASIGNACIÓN DE PINES (ESP32)
// ==========================================

// --- NEMA 17: BASE ---
#define PIN_STEP_BASE     26
#define PIN_DIR_BASE      27

// --- NEMA 17: HOMBRO ---
#define PIN_STEP_HOMBRO   25
#define PIN_DIR_HOMBRO    33

// --- HABILITADOR DE STEPPERS ---
// LOW = Energizado / con torque, HIGH = Libre
#define PIN_EN_STEPPERS   14

// --- INVERSIÓN DE SENTIDO FÍSICO ---
#define DIR_INVERT_BASE    false
#define DIR_INVERT_HOMBRO  false  // false: s2 < 90 (dir=-1, LOW) SUBE, s2 > 90 (dir=+1, HIGH) BAJA (idéntico a calibración física)

// --- SERVOMOTORES ---
#define PIN_SERVO_CODO    18  // Servo 35 kg (270°)
#define PIN_SERVO_PITCH    5  // Servo muñeca pitch (180°)
#define PIN_SERVO_ROLL     4  // Servo muñeca roll (180°)
#define PIN_SERVO_GRIPPER 13  // Servo pinza (180°)

// ==========================================
// CONFIGURACIÓN DE PASOS Y VELOCIDADES
// ==========================================
// Motor 200 pasos * Relación 1:3 = 600 pasos/vuelta
// En 16x micropasos: 600 * 16 / 360 = 26.6667 pasos/grado
// En 1x paso completo: 600 / 360 = 1.6667 pasos/grado
float stepsPerDeg = 26.6667f;

const unsigned long CRUISE_INTERVAL_US = 600;  // Velocidad de crucero (~60 RPM, suave y sin vibración)
const unsigned long START_INTERVAL_US  = 2000; // Intervalo de arranque (alto torque para vencer inercia del brazo)

// ==========================================
// SEGUIMIENTO DE PASOS ABSOLUTOS (SIN PÉRDIDA POR STREAMING)
// ==========================================
struct StepperAxis {
  int stepPin;
  int dirPin;
  bool invert;
  long targetStep;
  long currentStep;
  long runStepCount; // Contador de pasos consecutivos para rampa
  unsigned long lastStepMicros;
};

// Inicializados en Home (Hombro en 90° = 90 * 26.6667 = 2400 pasos)
StepperAxis stepperBase   = {PIN_STEP_BASE,   PIN_DIR_BASE,   DIR_INVERT_BASE,   0, 0, 0, 0};
StepperAxis stepperHombro = {PIN_STEP_HOMBRO, PIN_DIR_HOMBRO, DIR_INVERT_HOMBRO, 2400, 2400, 0, 0};

// Servos
Servo servoCodo;
Servo servoPitch;
Servo servoRoll;
Servo servoGripper;

bool steppersEnabled = true;

// Buffer de recepción Serial
String serialBuffer = "";

// ==========================================
// MOTORES PASO A PASO: GENERADOR NO BLOQUEANTE CON RAMPA
// ==========================================

void setSteppersEnabled(bool enable) {
  steppersEnabled = enable;
  digitalWrite(PIN_EN_STEPPERS, enable ? LOW : HIGH);
}

// Actualiza el objetivo en grados absolutos (inmune a repetición o sobreescritura a 60 Hz)
void setStepperTargetAngle(int axis, float targetDeg) {
  long targetStep = (long)round(targetDeg * stepsPerDeg);
  if (axis == 0) {
    stepperBase.targetStep = targetStep;
  } else {
    stepperHombro.targetStep = targetStep;
  }
}

// Generador de pulsos continuo ejecutado en loop() sin retardos de bloqueo
inline void stepOneAxis(StepperAxis &st) {
  long diff = st.targetStep - st.currentStep;
  if (diff == 0) {
    st.runStepCount = 0; // Detenido
    return;
  }

  // Rampa de aceleración/desaceleración adaptable al modo de micropasos
  long absDiff = abs(diff);
  unsigned long currentInterval = CRUISE_INTERVAL_US;
  long rampSteps = (stepsPerDeg > 5.0f) ? 120 : 15;

  // Aceleración inicial progresiva desde arranque suave
  if (st.runStepCount < rampSteps) {
    float progress = (float)st.runStepCount / (float)rampSteps;
    currentInterval = START_INTERVAL_US - (unsigned long)(progress * (START_INTERVAL_US - CRUISE_INTERVAL_US));
  }
  // Desaceleración suave al aproximarse al destino
  else if (absDiff < rampSteps) {
    float progress = (float)absDiff / (float)rampSteps;
    currentInterval = START_INTERVAL_US - (unsigned long)(progress * (START_INTERVAL_US - CRUISE_INTERVAL_US));
  }

  unsigned long now = micros();
  if (now - st.lastStepMicros >= currentInterval) {
    st.lastStepMicros = now;

    int dir = (diff > 0) ? 1 : -1;
    bool dirState = (dir > 0);
    if (st.invert) {
      dirState = !dirState;
    }
    digitalWrite(st.dirPin, dirState ? HIGH : LOW);

    // Pulso de paso garantizado para cualquier tipo de driver (5 us)
    digitalWrite(st.stepPin, HIGH);
    delayMicroseconds(5);
    digitalWrite(st.stepPin, LOW);

    st.currentStep += dir;
    st.runStepCount++;
  }
}

inline void updateSteppers() {
  if (!steppersEnabled) return;
  stepOneAxis(stepperBase);
  stepOneAxis(stepperHombro);
}

// ==========================================
// CONTROL DE SERVOMOTORES (MICROSEGUNDOS EXACTOS)
// ==========================================

void setServoCodoPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 270);
  int us = map(pwmVal, 0, 270, 500, 2500);
  servoCodo.writeMicroseconds(us);
}

void setServoPitchPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoPitch.writeMicroseconds(us);
}

void setServoRollPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoRoll.writeMicroseconds(us);
}

void setServoGripperPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 35, 120);
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoGripper.writeMicroseconds(us);
}

// ==========================================
// PARSER DE COMANDOS SERIALES
// ==========================================

void processCommand(String &cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  // 1. Diagnóstico PING
  if (cmd == "PING") {
    Serial.println("PONG");
    return;
  }

  // 2. Paro de Emergencia
  if (cmd == "STOP") {
    setSteppersEnabled(false);
    stepperBase.targetStep = stepperBase.currentStep;
    stepperHombro.targetStep = stepperHombro.currentStep;
    Serial.println("OK:STOP");
    return;
  }

  // 3. Habilitar Steppers
  if (cmd.startsWith("STEP_EN:")) {
    int val = cmd.substring(8).toInt();
    setSteppersEnabled(val == 1);
    Serial.println(String("OK:STEP_EN:") + val);
    return;
  }

  // 4. Modo de Micropasos Dinámico (16X / 1X)
  if (cmd == "STEP_MODE:1X") {
    stepsPerDeg = 1.6667f;
    stepperBase.currentStep = 0;
    stepperBase.targetStep = 0;
    stepperHombro.currentStep = (long)round(90.0f * stepsPerDeg);
    stepperHombro.targetStep = stepperHombro.currentStep;
    Serial.println("OK:STEP_MODE:1X");
    return;
  }
  if (cmd == "STEP_MODE:16X") {
    stepsPerDeg = 26.6667f;
    stepperBase.currentStep = 0;
    stepperBase.targetStep = 0;
    stepperHombro.currentStep = (long)round(90.0f * stepsPerDeg);
    stepperHombro.targetStep = stepperHombro.currentStep;
    Serial.println("OK:STEP_MODE:16X");
    return;
  }

  // 5. Fijar Cero / Home en posición actual
  if (cmd == "HOME" || cmd == "SET_HOME") {
    stepperBase.currentStep = 0;
    stepperBase.targetStep = 0;
    stepperHombro.currentStep = (long)round(90.0f * stepsPerDeg);
    stepperHombro.targetStep = stepperHombro.currentStep;
    Serial.println("OK:HOME_SET");
    return;
  }

  // 6. Formato de Control Rápido ('M:<valor>')
  // B: Base, H: Hombro, C: Codo, P: Pitch, Y/R: Roll, G: Gripper
  if (cmd.length() >= 3 && cmd.charAt(1) == ':') {
    char motor = cmd.charAt(0);
    float val = cmd.substring(2).toFloat();

    switch (motor) {
      case 'B': // Base NEMA 17
        setStepperTargetAngle(0, val);
        break;

      case 'H': // Hombro NEMA 17
        setStepperTargetAngle(1, val);
        break;

      case 'C': // Codo Servo 35kg (270°)
        setServoCodoPwm((int)val);
        break;

      case 'P': // Pitch Servo
        setServoPitchPwm((int)val);
        break;

      case 'Y': // Roll Servo
      case 'R':
        setServoRollPwm((int)val);
        break;

      case 'G': // Gripper
        setServoGripperPwm((int)val);
        break;

      default:
        break;
    }
    return;
  }

  // 7. Formato Calibración SERVO:<id>:<pwm>
  if (cmd.startsWith("SERVO:")) {
    int p1 = cmd.indexOf(':');
    int p2 = cmd.indexOf(':', p1 + 1);
    if (p2 > 0) {
      int id = cmd.substring(p1 + 1, p2).toInt();
      int ang = cmd.substring(p2 + 1).toInt();
      if (id == 0) setServoCodoPwm(ang);
      else if (id == 1) setServoPitchPwm(ang);
      else if (id == 2) setServoRollPwm(ang);
      else if (id == 3) setServoGripperPwm(ang);
      return;
    }
  }

  // 8. Formato Calibración JOG:<axis>:<steps>:<dir>:<speed_us>
  if (cmd.startsWith("JOG:")) {
    int c1 = cmd.indexOf(':');
    int c2 = cmd.indexOf(':', c1 + 1);
    int c3 = cmd.indexOf(':', c2 + 1);
    int c4 = cmd.indexOf(':', c3 + 1);
    if (c1 > 0 && c2 > 0 && c3 > 0 && c4 > 0) {
      int id = cmd.substring(c1 + 1, c2).toInt();
      long steps = cmd.substring(c2 + 1, c3).toInt();
      int dir = cmd.substring(c3 + 1, c4).toInt();
      if (id == 0) stepperBase.targetStep += (dir > 0 ? steps : -steps);
      else stepperHombro.targetStep += (dir > 0 ? steps : -steps);
      return;
    }
  }
}

// ==========================================
// SETUP Y LOOP PRINCIPAL
// ==========================================

void setup() {
  Serial.begin(115200);
  delay(200);

  // Configuración de pines de Steppers
  pinMode(PIN_STEP_BASE, OUTPUT);
  pinMode(PIN_DIR_BASE, OUTPUT);
  pinMode(PIN_STEP_HOMBRO, OUTPUT);
  pinMode(PIN_DIR_HOMBRO, OUTPUT);
  pinMode(PIN_EN_STEPPERS, OUTPUT);

  digitalWrite(PIN_STEP_BASE, LOW);
  digitalWrite(PIN_STEP_HOMBRO, LOW);
  setSteppersEnabled(true);

  // Inicializar posiciones absolutas en Home (Base=0°, Hombro=90°)
  stepperBase.currentStep = 0;
  stepperBase.targetStep  = 0;
  stepperHombro.currentStep = (long)round(90.0f * stepsPerDeg);
  stepperHombro.targetStep  = stepperHombro.currentStep;

  // Asignar temporizadores y periodos para ESP32Servo
  ESP32PWM::allocateTimer(0);
  ESP32PWM::allocateTimer(1);
  ESP32PWM::allocateTimer(2);
  ESP32PWM::allocateTimer(3);

  servoCodo.setPeriodHertz(50);
  servoPitch.setPeriodHertz(50);
  servoRoll.setPeriodHertz(50);
  servoGripper.setPeriodHertz(50);

  servoCodo.attach(PIN_SERVO_CODO, 500, 2500);
  servoPitch.attach(PIN_SERVO_PITCH, 500, 2500);
  servoRoll.attach(PIN_SERVO_ROLL, 500, 2500);
  servoGripper.attach(PIN_SERVO_GRIPPER, 500, 2500);

  // Postura inicial Home
  setServoCodoPwm(0);       // PWM 0 = Arriba vertical (Home escalonado)
  setServoPitchPwm(16);     // PWM 16 = Nivelado horizontal recto (calibrado)
  setServoRollPwm(90);      // PWM 90 = Centro
  setServoGripperPwm(35);   // PWM 35 = Cerrado seguro (calibración 35°-120°)

  Serial.println("ESP32: Pruebas_Brazo Listo (Seguimiento Absoluto de Pasos NEMA OK).");
}

void loop() {
  // 1. Generador de pasos con rampa suave (continuo, nunca pierde pasos)
  updateSteppers();

  // 2. Procesamiento serial de alta velocidad
  while (Serial.available() > 0) {
    char c = (char)Serial.read();
    if (c == '\n' || c == '\r') {
      if (serialBuffer.length() > 0) {
        processCommand(serialBuffer);
        serialBuffer = "";
      }
    } else {
      if (serialBuffer.length() < 64) {
        serialBuffer += c;
      }
    }
    // Mantiene el tren de pulsos activo durante la recepción de caracteres
    updateSteppers();
  }
}
