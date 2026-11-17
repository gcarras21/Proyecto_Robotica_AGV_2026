/*
 * ======================================================================================
 * PROYECTO ROBÓTICA AGV - CÓDIGO TEMPORAL DE PRUEBAS PARA BRAZO (ESP32)
 * ======================================================================================
 * Archivo: Pruebas_Brazo.ino
 * Carpeta: codigos esp32 temporales/Pruebas_Brazo/
 * 
 * Actuadores:
 *  - 2 Motores Paso a Paso NEMA 17 (Base y Hombro) con drivers A4988 / TMC2208 (1/16 microsteps)
 *  - 4 Servomotores (Codo 35kg, Muñeca Pitch, Muñeca Roll, Gripper/Pinza)
 * 
 * Corrección de Inversión FÍSICA:
 *  - El motor del HOMBRO tiene el sentido de giro invertido (DIR_INVERT_HOMBRO = true).
 *    Sumar grados (+) mueve el brazo hacia ARRIBA / ADELANTE.
 *    Restar grados (-) mueve el brazo hacia ABAJO / ATRÁS.
 * 
 * Protocolo Serial USB (115200 baudios):
 *  - Acepta comandos de la Suite PyQt6:
 *      'B:<angulo>' -> Mover Base (ej. B:0, B:45, B:-30)
 *      'H:<angulo>' -> Mover Hombro (ej. H:90, H:45)
 *      'C:<angulo>' -> Mover Codo (ej. C:0, C:90, C:180)
 *      'P:<angulo>' -> Mover Pitch (ej. P:90, P:0)
 *      'Y:<angulo>' o 'R:<angulo>' -> Mover Roll (ej. Y:90, R:45)
 *      'G:<angulo>' -> Mover Garra (ej. G:35 [cerrado], G:120 [abierto])
 *  - Acepta comandos de calibración:
 *      'PING', 'STOP', 'STEP_EN:0/1', 'SERVO:<id>:<angulo>', 'JOG:<id>:<pasos>:<dir>:<us>'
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

// --- HABILITADOR DE MOTORES PASO A PASO (Común) ---
// En A4988 / TMC2208: LOW = Energizado / con torque, HIGH = Libre
#define PIN_EN_STEPPERS   14

// --- INVERSIÓN DE SENTIDO ---
#define DIR_INVERT_BASE    false
#define DIR_INVERT_HOMBRO  true   // ¡Invertido para que + sea ARRIBA y - sea ABAJO!

// --- SERVOMOTORES ---
#define PIN_SERVO_CODO    18  // Servo 35 kg
#define PIN_SERVO_PITCH    5  // Servo muñeca pitch
#define PIN_SERVO_ROLL     4  // Servo muñeca roll
#define PIN_SERVO_GRIPPER 13  // Servo pinza

// ==========================================
// CONFIGURACIÓN DE PASOS Y VELOCIDADES
// ==========================================
// En 1/16 de micropaso: 200 pasos * 16 = 3200 micropasos por vuelta de motor (360°)
// Con reducción o directo: ~26.6667 micropasos por grado
const float STEPS_PER_DEG = 26.6667f;
const unsigned long STEP_PULSE_US = 2; // Ancho del pulso STEP en microsegundos
const unsigned long STEP_DELAY_US = 550; // Velocidad de crucero (~60-70 RPM, suave y sin vibración)

// ==========================================
// OBJETOS Y VARIABLES DE CONTROL
// ==========================================
Servo servoCodo;
Servo servoPitch;
Servo servoRoll;
Servo servoGripper;

// Estado de ángulos actuales (inician en Home de calibración)
float currentAngleBase   = 0.0f;
float currentAngleHombro = 90.0f;
int   currentAngleCodo   = 0;
int   currentAnglePitch  = 16;   // PWM 16° = Nivelado horizontal recto (según calibración)
int   currentAngleRoll   = 90;
int   currentAngleGrip   = 35;

bool steppersEnabled = true;

// ==========================================
// FUNCIONES AUXILIARES PARA MOTORES A PASOS
// ==========================================

void setSteppersEnabled(bool enable) {
  steppersEnabled = enable;
  digitalWrite(PIN_EN_STEPPERS, enable ? LOW : HIGH);
}

// Genera un número de micropasos en una articulación paso a paso
void stepAxis(int axis, long steps, int dir, unsigned long delayMicros = STEP_DELAY_US) {
  if (!steppersEnabled || steps <= 0) return;

  int stepPin = (axis == 0) ? PIN_STEP_BASE : PIN_STEP_HOMBRO;
  int dirPin  = (axis == 0) ? PIN_DIR_BASE  : PIN_DIR_HOMBRO;
  bool invert = (axis == 0) ? DIR_INVERT_BASE : DIR_INVERT_HOMBRO;

  // Lógica de dirección física con compensación de inversión
  bool dirState = (dir > 0);
  if (invert) {
    dirState = !dirState;
  }
  digitalWrite(dirPin, dirState ? HIGH : LOW);
  delayMicroseconds(5); // Tiempo de establecimiento de dirección

  // Emisión de tren de pulsos no bloqueante con delay
  for (long i = 0; i < steps; i++) {
    digitalWrite(stepPin, HIGH);
    delayMicroseconds(STEP_PULSE_US);
    digitalWrite(stepPin, LOW);
    delayMicroseconds(delayMicros);
  }
}

// Mueve una articulación NEMA 17 a un ángulo absoluto en grados
void gotoStepperAngle(int axis, float targetDeg) {
  float currentDeg = (axis == 0) ? currentAngleBase : currentAngleHombro;
  float delta = targetDeg - currentDeg;

  if (abs(delta) < 0.2f) return; // Umbral de zona muerta

  long steps = (long)round(abs(delta) * STEPS_PER_DEG);
  int dir = (delta > 0) ? 1 : -1;

  stepAxis(axis, steps, dir);

  if (axis == 0) {
    currentAngleBase = targetDeg;
  } else {
    currentAngleHombro = targetDeg;
  }
}

// ==========================================
// FUNCIONES DE CONTROL DE SERVOMOTORES
// ==========================================

void setServoCodo(int angle) {
  angle = constrain(angle, 0, 180);
  currentAngleCodo = angle;
  servoCodo.write(angle);
}

void setServoPitch(int angle) {
  angle = constrain(angle, 0, 180);
  currentAnglePitch = angle;
  servoPitch.write(angle);
}

void setServoRoll(int angle) {
  angle = constrain(angle, 0, 180);
  currentAngleRoll = angle;
  servoRoll.write(angle);
}

void setServoGripper(int angle) {
  // Rango seguro calibrado: 35° cerrado a 120° abierto
  angle = constrain(angle, 35, 120);
  currentAngleGrip = angle;
  servoGripper.write(angle);
}

// ==========================================
// PARSER DE COMANDOS SERIALES
// ==========================================

void processCommand(String cmd) {
  cmd.trim();
  if (cmd.length() == 0) return;

  // 1. Comando PING
  if (cmd == "PING") {
    Serial.println("PONG");
    return;
  }

  // 2. Parada de Emergencia
  if (cmd == "STOP") {
    setSteppersEnabled(false);
    Serial.println("OK:STOP");
    return;
  }

  // 3. Habilitación de Steppers
  if (cmd.startsWith("STEP_EN:")) {
    int val = cmd.substring(8).toInt();
    setSteppersEnabled(val == 1);
    Serial.print("OK:STEP_EN:");
    Serial.println(val);
    return;
  }

  // 4. Formato Suite PyQt6 ('M:<angulo>')
  // Ejemplo: B:0, H:90, C:45, P:90, Y:90, R:90, G:35
  if (cmd.length() >= 3 && cmd.charAt(1) == ':') {
    char motor = cmd.charAt(0);
    float val = cmd.substring(2).toFloat();

    switch (motor) {
      case 'B': // Base (NEMA 17)
        gotoStepperAngle(0, val);
        Serial.print("OK:B:");
        Serial.println(val);
        break;

      case 'H': // Hombro (NEMA 17 con inversión corregida)
        gotoStepperAngle(1, val);
        Serial.print("OK:H:");
        Serial.println(val);
        break;

      case 'C': // Codo (Servo 35kg)
        setServoCodo((int)val);
        Serial.print("OK:C:");
        Serial.println((int)val);
        break;

      case 'P': // Pitch (Servo)
        setServoPitch((int)val);
        Serial.print("OK:P:");
        Serial.println((int)val);
        break;

      case 'Y': // Roll (Servo)
      case 'R':
        setServoRoll((int)val);
        Serial.print("OK:R:");
        Serial.println((int)val);
        break;

      case 'G': // Gripper (Servo calibrado 35° - 120°)
        setServoGripper((int)val);
        Serial.print("OK:G:");
        Serial.println((int)val);
        break;

      default:
        Serial.print("ERR:UNKNOWN_MOTOR:");
        Serial.println(motor);
        break;
    }
    return;
  }

  // 5. Formato de Calibración / Jog ('JOG:<axis>:<steps>:<dir>:<us>')
  if (cmd.startsWith("JOG:")) {
    int p1 = cmd.indexOf(':');
    int p2 = cmd.indexOf(':', p1 + 1);
    int p3 = cmd.indexOf(':', p2 + 1);
    int p4 = cmd.indexOf(':', p3 + 1);

    if (p1 > 0 && p2 > 0 && p3 > 0 && p4 > 0) {
      int axis = cmd.substring(p1 + 1, p2).toInt();
      long steps = cmd.substring(p2 + 1, p3).toInt();
      int dir = cmd.substring(p3 + 1, p4).toInt();
      unsigned long us = cmd.substring(p4 + 1).toInt();
      if (us < 200) us = STEP_DELAY_US;

      stepAxis(axis, steps, dir, us);

      float degMoved = (float)steps / STEPS_PER_DEG * (dir > 0 ? 1.0f : -1.0f);
      if (axis == 0) currentAngleBase += degMoved;
      else currentAngleHombro += degMoved;

      Serial.print("OK:JOG:");
      Serial.println(axis);
      return;
    }
  }

  // 6. Formato de Servos de Calibración ('SERVO:<id>:<angulo>')
  if (cmd.startsWith("SERVO:")) {
    int p1 = cmd.indexOf(':');
    int p2 = cmd.indexOf(':', p1 + 1);
    if (p2 > 0) {
      int id = cmd.substring(p1 + 1, p2).toInt();
      int ang = cmd.substring(p2 + 1).toInt();
      if (id == 0) setServoCodo(ang);
      else if (id == 1) setServoPitch(ang);
      else if (id == 2) setServoRoll(ang);
      else if (id == 3) setServoGripper(ang);
      Serial.print("OK:SERVO:");
      Serial.println(id);
      return;
    }
  }

  Serial.print("ERR:UNKNOWN_CMD:");
  Serial.println(cmd);
}

// ==========================================
// SETUP Y LOOP PRINCIPAL
// ==========================================

void setup() {
  Serial.begin(115200);
  delay(500);

  // Configurar pines de Steppers
  pinMode(PIN_STEP_BASE, OUTPUT);
  pinMode(PIN_DIR_BASE, OUTPUT);
  pinMode(PIN_STEP_HOMBRO, OUTPUT);
  pinMode(PIN_DIR_HOMBRO, OUTPUT);
  pinMode(PIN_EN_STEPPERS, OUTPUT);

  digitalWrite(PIN_STEP_BASE, LOW);
  digitalWrite(PIN_STEP_HOMBRO, LOW);
  setSteppersEnabled(true);

  // Asignar temporizadores y pines de Servomotores en ESP32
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
  setServoCodo(0);       // 0° = Arriba vertical (Home escalonado)
  setServoPitch(16);     // 16° PWM = Nivelado horizontal recto (según calibración)
  setServoRoll(90);      // 90° = Centro
  setServoGripper(35);   // 35° = Cerrado seguro (calibración 35°-120°)

  Serial.println("ESP32: Pruebas_Brazo Listo (Sentido Hombro Invertido OK).");
}

void loop() {
  if (Serial.available() > 0) {
    String cmd = Serial.readStringUntil('\n');
    processCommand(cmd);
  }
}
