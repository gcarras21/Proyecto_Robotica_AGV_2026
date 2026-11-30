# Informe de Diagnóstico: Brazo Robótico (Hombro NEMA + AS5600 + Servos)

- **Total de muestras registradas**: 1358
- **Fecha de análisis**: 2026-11-30 15:05:44

## 1. Hallazgos Principales de Diagnóstico Físico

> [!CAUTION] **SE DETECTARON 1 REINICIOS DEL ESP32 (BROWNOUT)**.
> El microcontrolador se apagó y volvió a encender durante la sesión. Esto ocurre típicamente cuando los servomotores (Codo 35kg o Pitch) demandan un pico de corriente que hace colapsar el regulador de 5V por debajo de 2.8V. Al reiniciarse, el firmware desenergiza los steppers en `setup()`, provocando que el hombro se desmaye inmediatamente.

> [!IMPORTANT] **EL SENSOR AS5600 REGISTRÓ 1358 MUESTRAS CON IMÁN DÉBIL O PERDIDO**.
> Revisa la distancia física entre el imán diametral y el chip AS5600 (debe ser entre 0.5 mm y 1.5 mm).

- **Error angular máximo observado**: `8.15°`

## 2. Marcas del Operador en Vivo

Sin marcas de operador registradas.

## 3. Gráficas Temporales de Comportamiento

![Gráficas del Brazo](graficas.png)