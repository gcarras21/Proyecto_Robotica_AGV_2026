#include <Servo.h>

// Instanciar los 6 servos
Servo servoBase;
Servo servoHombro;
Servo servoCodo;
Servo servoMunecaPitch; // Arriba/Abajo
Servo servoMunecaYaw;   // Lados
Servo servoGripper;     // Pinza

void setup() {
  Serial.begin(115200);
  
  // Asignar pines PWM (puedes cambiarlos según tu conexión)
  servoBase.attach(3);
  servoHombro.attach(5);
  servoCodo.attach(6);
  servoMunecaPitch.attach(9);
  servoMunecaYaw.attach(10);
  servoGripper.attach(11);
  
  // Posición inicial (90 grados para todos)
  servoBase.write(90);
  servoHombro.write(90);
  servoCodo.write(180);
  servoMunecaPitch.write(90);
  servoMunecaYaw.write(90);
  servoGripper.write(0);

  Serial.println("ARDUINO: Brazo Robotico Listo.");
}

void loop() {
  if (Serial.available() > 0) {
    String comando = Serial.readStringUntil('\n');
    comando.trim();
    
    if (comando.length() >= 3) {
      char motor = comando.charAt(0);
      // Asumimos formato "M:angulo", por ejemplo "B:90"
      int angulo = comando.substring(2).toInt();
      
      // Si el valor es pequeño (<=180), lo tratamos como grados.
      // Si es mayor (>180), lo tratamos explícitamente como microsegundos
      // para evitar los saltos bruscos de la librería Servo.
      if (angulo <= 180) {
        angulo = constrain(angulo, 0, 180);
        switch (motor) {
          case 'B': servoBase.write(angulo); break;
          case 'H': servoHombro.write(angulo); break;
          case 'C': servoCodo.write(angulo); break;
          case 'P': servoMunecaPitch.write(angulo); break;
          case 'Y': servoMunecaYaw.write(angulo); break;
          case 'G': servoGripper.write(angulo); break;
        }
      } else {
        switch (motor) {
          case 'B': servoBase.writeMicroseconds(angulo); break;
          case 'H': servoHombro.writeMicroseconds(angulo); break;
          case 'C': servoCodo.writeMicroseconds(angulo); break;
          case 'P': servoMunecaPitch.writeMicroseconds(angulo); break;
          case 'Y': servoMunecaYaw.writeMicroseconds(angulo); break;
          case 'G': servoGripper.writeMicroseconds(angulo); break;
        }
      }
      
      // Confirmar ejecución
      Serial.print("OK:");
      Serial.println(comando);
    }
  }
}



