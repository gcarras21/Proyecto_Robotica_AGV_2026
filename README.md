# SAR_Team02 — AGV 7-DOF Search-and-Rescue Mobile Manipulator (IMEC4410)

Full-stack mobile manipulation platform developed by **Team 2 (`Proyecto_Robotica_AGV`)** for **IMEC4410 — Industrial and Service Robotics**:
- **3-DOF 4WD Mecanum AGV** (`TB6612FNG` drivers, 20-slot optical encoders, PWM ceiling & 600 ms soft-start ramp, ESP-NOW wireless link).
- **5-DOF Hybrid Robotic Arm + Parallel Gripper** (`NEMA 17` Base & Shoulder at 1/8 microstepping with dual `AS5600` magnetic encoders, 270° Elbow + Pitch + Roll + Gripper servos, NVS Home persistence).
- **Eye-to-Hand Overhead Vision** (`Camo 1280×720` + OpenCV `DICT_6X6_250` ArUco + `solvePnP` + autonomous pick sequence).
- **60 FPS PyQt6 + OpenGL Teach Pendant** with dual Xbox XInput teleoperation and real-time hardware diagnostics.

---

## 📁 Repository Structure (`SAR_Team02`)

```text
├── README.md
├── LICENSE
├── requirements.txt
├── main_qt.py                  # Primary PyQt6 Teach Pendant launcher
├── config.py                   # Joint limits, servo/stepper calibration & arena constants
├── calibracion_brazo.json      # Saved 3-pt servo & AS5600 Home calibration
├── firmware/
│   ├── src/
│   │   ├── agv_chassis/        # AGV_ESPNow.ino + Mecanum/PWM/diagnostics headers
│   │   ├── robotic_arm/        # Pruebas_Brazo.ino + AS5600 closed-loop feedback
│   │   └── espnow_master/      # Maestro_ESPNow.ino USB <-> ESP-NOW bridge
│   └── README.md
├── gui/                        # PyQt6 GUI entrypoints & module wrappers
│   ├── main.py
│   ├── camera_module.py
│   ├── teleop_module.py
│   ├── kinematics_monitor.py
│   ├── path_tracing.py
│   ├── xbox_controller.py
│   └── ui/
├── vision/                     # ArUco detection, calibration & SE(3) transforms
│   ├── aruco_detector.py
│   ├── camera_calibration.py
│   ├── coordinate_transform.py
│   └── calibration_data/       # Camo 1280x720 intrinsics, distortion & board profile
├── kinematics/                 # FK, Analytical/NR/DLS IK, Jacobian, RRT & manipulability
│   ├── forward_kinematics.py
│   ├── analytical_ik.py
│   ├── numerical_ik.py
│   ├── jacobian.py
│   ├── trajectory_planner.py
│   └── manipulability.py
├── simulation/                 # Validation benchmarks & generated CSV results
│   ├── fk_validation.py
│   ├── ik_benchmark.py
│   ├── trajectory_test.py
│   ├── workspace_analysis.py
│   └── results/
├── cad/                        # Complete 3D CAD package
│   ├── assembly/               # Ensamble_final_AGV.step
│   ├── parts_step/             # 55 individual STEP parts
│   ├── stl/                    # Printable STL notes (master STEP in parts_step/)
│   └── drawings/               # Exploded view & subsystem renders
├── pcb/                        # Custom 2-layer KiCad PCB package
│   ├── schematic/              # schematic.pdf & KiCad schematic
│   ├── layout/                 # layout.pdf, pcb_photo_top.jpg & KiCad PCB project
│   ├── gerbers/                # gerbers.zip
│   ├── bom.csv
│   ├── fab_receipt.pdf
│   └── power_budget.xlsx
├── docs/                       # Final report PDF slot (docs/technical_report.pdf) & UI images
├── src/                        # Core layered Python implementation
├── codigos esp32 temporales/   # Active Arduino IDE sketch folders
├── diagnosticos_agv/           # Logged on-track AGV telemetry sessions
└── tests/                      # Automated verification suite
```

---

## 🚀 Quick Start

### 1. Install Dependencies
```bash
python -m pip install -r requirements.txt
```

### 2. Launch the Teach Pendant GUI
```bash
python main_qt.py
# or via the deliverable entrypoint:
python gui/main.py
```

### 3. Run Simulation Benchmarks & Tests
```bash
python tests/run_tests.py
python simulation/fk_validation.py
python simulation/ik_benchmark.py
python simulation/trajectory_test.py
python simulation/workspace_analysis.py
```
