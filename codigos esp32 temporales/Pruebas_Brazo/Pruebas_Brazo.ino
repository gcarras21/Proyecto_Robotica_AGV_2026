/*
 * ======================================================================================
 * PROYECTO ROBÓTICA AGV - CÓDIGO TEMPORAL DE PRUEBAS PARA BRAZO (ESP32)
 * ======================================================================================
 * Archivo: Pruebas_Brazo.ino
 * Carpeta: codigos esp32 temporales/Pruebas_Brazo/
 * 
 * Actuadores:
 *  - 2 Motores Paso a Paso NEMA 17 (Base y Hombro) con drivers A4988 / TMC2208 (1/16 microsteps)
 *  - 4 Servomotores:
 *      * Codo: Servo 35kg (Rango físico 270°, mapeo exacto a writeMicroseconds)
 *      * Muñeca Pitch: Rango 180°
 *      * Muñeca Roll: Rango 180°
 *      * Gripper/Pinza: Rango 180° (calibrado 35° cerrado a 120° abierto)
 * 
 * Características Clave:
 *  - Generación de micropasos 100% NO BLOQUEANTE (la CPU nunca se congela en bucles 'for').
 *  - Lectura serial continua sin esperas ni timeouts para latencia cero (<1 ms).
 *  - Sin saturación del buffer TX de UART (no spamea ecos innecesarios en streaming).
 *  - Sentido de Hombro corregido (+ sube, - baja).
 *  - Home escalonado idéntico al Gemelo Digital y a la calibración física real.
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
#define DIR_INVERT_HOMBRO  true   // ¡Invertido para que + sea ARRIBA y - sea ABAJO!

// --- SERVOMOTORES ---
#define PIN_SERVO_CODO    18  // Servo 35 kg (270°)
#define PIN_SERVO_PITCH    5  // Servo muñeca pitch (180°)
#define PIN_SERVO_ROLL     4  // Servo muñeca roll (180°)
#define PIN_SERVO_GRIPPER 13  // Servo pinza (180°)

// ==========================================
// CONFIGURACIÓN DE PASOS Y VELOCIDADES
// ==========================================
const float STEPS_PER_DEG = 26.6667f;       // 1/16 micropasos en motor 200 p/v (3200 p/rev)
const unsigned long STEP_INTERVAL_US = 600; // Periodo entre pasos (~65 RPM, suave y sin vibración)

// ==========================================
// ESTRUCTURA DE CONTROL NO BLOQUEANTE PARA STEPPERS
// ==========================================
struct StepperAxis {
  int stepPin;
  int dirPin;
  bool invert;
  long stepsRemaining;
  int dir;
  unsigned long lastStepMicros;
};

StepperAxis stepperBase   = {PIN_STEP_BASE, PIN_DIR_BASE, DIR_INVERT_BASE, 0, 1, 0};
StepperAxis stepperHombro = {PIN_STEP_HOMBRO, PIN_DIR_HOMBRO, DIR_INVERT_HOMBRO, 0, 1, 0};

// Servos
Servo servoCodo;
Servo servoPitch;
Servo servoRoll;
Servo servoGripper;

// Estado de ángulos actuales
float currentAngleBase   = 0.0f;
float currentAngleHombro = 90.0f;
int   currentPwmCodo     = 0;    // PWM 0° = Arriba vertical (Home escalonado)
int   currentPwmPitch    = 16;   // PWM 16° = Nivelado horizontal recto (calibrado)
int   currentPwmRoll     = 90;   // 90° = Centro
int   currentPwmGrip     = 35;   // 35° = Cerrado seguro

bool steppersEnabled = true;

// Buffer de recepción Serial
String serialBuffer = "";

// ==========================================
// FUNCIONES DE MOTORES PASO A PASO NO BLOQUEANTES
// ==========================================

void setSteppersEnabled(bool enable) {
  steppersEnabled = enable;
  digitalWrite(PIN_EN_STEPPERS, enable ? LOW : HIGH);
}

void gotoStepperAngle(int axis, float targetDeg) {
  float currentDeg = (axis == 0) ? currentAngleBase : currentAngleHombro;
  float delta = targetDeg - currentDeg;

  if (abs(delta) < 0.2f) return; // Umbral de zona muerta para no sobrecargar micropasos

  long steps = (long)round(abs(delta) * STEPS_PER_DEG);
  int dir = (delta > 0) ? 1 : -1;

  StepperAxis &st = (axis == 0) ? stepperBase : stepperHombro;
  st.dir = dir;

  bool dirState = (dir > 0);
  if (st.invert) {
    dirState = !dirState;
  }
  digitalWrite(st.dirPin, dirState ? HIGH : LOW);
  st.stepsRemaining = steps;

  if (axis == 0) {
    currentAngleBase = targetDeg;
  } else {
    currentAngleHombro = targetDeg;
  }
}

// Generador de pulsos de micropasos ejecutado en el loop principal (0 ms bloqueo)
inline void updateSteppers() {
  if (!steppersEnabled) return;
  unsigned long now = micros();

  // Eje Base
  if (stepperBase.stepsRemaining > 0) {
    if (now - stepperBase.lastStepMicros >= STEP_INTERVAL_US) {
      stepperBase.lastStepMicros = now;
      digitalWrite(stepperBase.stepPin, HIGH);
      delayMicroseconds(2);
      digitalWrite(stepperBase.stepPin, LOW);
      stepperBase.stepsRemaining--;
    }
  }

  // Eje Hombro
  if (stepperHombro.stepsRemaining > 0) {
    if (now - stepperHombro.lastStepMicros >= STEP_INTERVAL_US) {
      stepperHombro.lastStepMicros = now;
      digitalWrite(stepperHombro.stepPin, HIGH);
      delayMicroseconds(2);
      digitalWrite(stepperHombro.stepPin, LOW);
      stepperHombro.stepsRemaining--;
    }
  }
}

// ==========================================
// FUNCIONES DE CONTROL DE SERVOMOTORES (MICROSEGUNDOS EXACTOS)
// ==========================================

// Codo: Servo de 35 kg con rango físico de 270° (500 a 2500 us)
void setServoCodoPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 270);
  currentPwmCodo = pwmVal;
  int us = map(pwmVal, 0, 270, 500, 2500);
  servoCodo.writeMicroseconds(us);
}

// Muñeca Pitch: Servo estándar 180° (500 a 2500 us)
void setServoPitchPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  currentPwmPitch = pwmVal;
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoPitch.writeMicroseconds(us);
}

// Muñeca Roll: Servo estándar 180° (500 a 2500 us)
void setServoRollPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 0, 180);
  currentPwmRoll = pwmVal;
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoRoll.writeMicroseconds(us);
}

// Gripper/Pinza: Rango calibrado 35° (cerrado) a 120° (abierto)
void setServoGripperPwm(int pwmVal) {
  pwmVal = constrain(pwmVal, 35, 120);
  currentPwmGrip = pwmVal;
  int us = map(pwmVal, 0, 180, 500, 2500);
  servoGripper.writeMicroseconds(us);
}

// ==========================================
// PARSER DE COMANDOS SERIALES DE ALTA VELOCIDAD
// ==========================================

void processCommand(String &cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  // 1. Comando PING (diagnóstico de conexión)
  if (cmd == "PING") {
    Serial.println("PONG");
    return;
  }

  // 2. Paro de Emergencia
  if (cmd == "STOP") {
    setSteppersEnabled(false);
    stepperBase.stepsRemaining = 0;
    stepperHombro.stepsRemaining = 0;
    Serial.println("OK:STOP");
    return;
  }

  // 3. Habilitación de Steppers
  if (cmd.startsWith("STEP_EN:")) {
    int val = cmd.substring(8).toInt();
    setSteppersEnabled(val == 1);
    Serial.println(String("OK:STEP_EN:") + val);
    return;
  }

  // 4. Formato de Control Rápido ('M:<valor>')
  // B: Base, H: Hombro, C: Codo, P: Pitch, Y/R: Roll, G: Gripper
  if (cmd.length() >= 3 && cmd.charAt(1) == ':') {
    char motor = cmd.charAt(0);
    float val = cmd.substring(2).toFloat();

    switch (motor) {
      case 'B': // Base (NEMA 17)
        gotoStepperAngle(0, val);
        break;

      case 'H': // Hombro (NEMA 17)
        gotoStepperAngle(1, val);
        break;

      case 'C': // Codo (Servo 35kg)
        setServoCodoPwm((int)val);
        break;

      case 'P': // Pitch (Servo)
        setServoPitchPwm((int)val);
        break;

      case 'Y': // Roll (Servo)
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

  // 5. Formato de Calibración Servo ('SERVO:<id>:<pwm>')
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

  // Postura inicial Home (Exacta según Foto 2 y calibración física)
  setServoCodoPwm(0);       // PWM 0 = Arriba vertical (Home escalonado)
  setServoPitchPwm(16);     // PWM 16 = Nivelado horizontal recto (según calibración)
  setServoRollPwm(90);      // PWM 90 = Centro
  setServoGripperPwm(35);   // PWM 35 = Cerrado seguro (calibración 35°-120°)

  Serial.println("ESP32: Pruebas_Brazo Listo (Modo No Bloqueante + 270 Deg Codo OK).");
}

void loop() {
  // 1. Generación fluida de pasos sin bloqueo de CPU
  updateSteppers();

  // 2. Procesamiento de comandos seriales con buffer continuo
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
    // Mantiene el tren de pulsos activo durante la recepción
    updateSteppers();
  }
}
