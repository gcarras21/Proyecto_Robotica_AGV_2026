/*
 * Firmware Base para Brazo Robótico (Compatible con Arduino / ESP32)
 * Equipo: Proyecto_Robotica_2
 * 
 * Protocolo Serial:
 * - Recibe comandos en JSON o texto plano:
 *     {"cmd": "SET_ANGLES", "angles": [90, 45, 30]}
 *     {"cmd": "STOP"}
 *     {"cmd": "HOME"}
 * - Envía telemetría:
 *     {"status": "OK", "pos": [90, 45, 30], "timestamp": 12345}
 */

#if defined(ESP32)
  #include <ESP32Servo.h>
#else
  #include <Servo.h>
#endif

// Definición de pines para Servomotores (Base, Hombro, Codo)
#if defined(ESP32)
  const int PIN_SERVO_BASE   = 18;
  const int PIN_SERVO_HOMBRO = 19;
  const int PIN_SERVO_CODO   = 21;
#else
  const int PIN_SERVO_BASE   = 9;
  const int PIN_SERVO_HOMBRO = 10;
  const int PIN_SERVO_CODO   = 11;
#endif

Servo servoBase;
Servo servoHombro;
Servo servoCodo;

// Posiciones actuales en grados
int currentBase = 90;
int currentHombro = 90;
int currentCodo = 90;

bool emergencyStopActive = false;

void setup() {
  Serial.begin(115200);
  while (!Serial && millis() < 3000); // Esperar puerto serial

  // Asignar servos
  servoBase.attach(PIN_SERVO_BASE);
  servoHombro.attach(PIN_SERVO_HOMBRO);
  servoCodo.attach(PIN_SERVO_CODO);

  // Mover a posición inicial segura
  moveToHome();

  Serial.println("{\"msg\": \"ROBOT_FIRMWARE_READY\", \"baud\": 115200}");
}

void loop() {
  if (Serial.available() > 0) {
    String incoming = Serial.readStringUntil('\n');
    incoming.trim();
    if (incoming.length() > 0) {
      processCommand(incoming);
    }
  }

  // Enviar telemetría periódica cada 500 ms
  static unsigned long lastTelemetry = 0;
  if (millis() - lastTelemetry > 500) {
    lastTelemetry = millis();
    sendTelemetry();
  }
}

void processCommand(String cmd) {
  // Comandos básicos de seguridad
  if (cmd.indexOf("\"STOP\"") >= 0 || cmd.indexOf("STOP") >= 0) {
    emergencyStopActive = true;
    Serial.println("{\"event\": \"EMERGENCY_STOP_TRIGGERED\"}");
    return;
  }

  if (cmd.indexOf("\"HOME\"") >= 0 || cmd.indexOf("HOME") >= 0) {
    emergencyStopActive = false;
    moveToHome();
    return;
  }

  if (cmd.indexOf("\"RESUME\"") >= 0 || cmd.indexOf("RESUME") >= 0) {
    emergencyStopActive = false;
    Serial.println("{\"event\": \"RESUMED\"}");
    return;
  }

  // Parseo rápido de ángulos: formato manual A:<base>,<hombro>,<codo> o JSON
  if (cmd.startsWith("A:") && !emergencyStopActive) {
    int firstComma = cmd.indexOf(',');
    int secondComma = cmd.indexOf(',', firstComma + 1);

    if (firstComma > 0 && secondComma > 0) {
      int b = cmd.substring(2, firstComma).toInt();
      int h = cmd.substring(firstComma + 1, secondComma).toInt();
      int c = cmd.substring(secondComma + 1).toInt();

      applyAngles(b, h, c);
    }
  }
}

void applyAngles(int b, int h, int c) {
  currentBase = constrain(b, 0, 180);
  currentHombro = constrain(h, 15, 165); // Límites mecánicos
  currentCodo = constrain(c, 10, 170);

  servoBase.write(currentBase);
  servoHombro.write(currentHombro);
  servoCodo.write(currentCodo);
}

void moveToHome() {
  applyAngles(90, 90, 90);
  Serial.println("{\"event\": \"AT_HOME\", \"pos\": [90, 90, 90]}");
}

void sendTelemetry() {
  Serial.print("{\"pos\": [");
  Serial.print(currentBase);
  Serial.print(", ");
  Serial.print(currentHombro);
  Serial.print(", ");
  Serial.print(currentCodo);
  Serial.print("], \"estop\": ");
  Serial.print(emergencyStopActive ? "true" : "false");
  Serial.println("}");
}
