"""Pruebas unitarias para el sistema de diagnóstico del Brazo (NEMA 17 + AS5600 + Servos)."""
import csv
import os
from pathlib import Path
import pytest

from src.diagnostics.arm_diagnostics import (
    parse_arm_diagnostic,
    ArmDiagnostics,
    ArmDiagnosticWriter,
    write_report,
    plot_session
)


def test_parse_arm_diagnostic_full():
    line = "TEL:ARM:BOOT:1a2b3c4d:RST:9:H:92.5:T:90.0:RAW:2104.2:M:1:FAULT:None:STP:1500:EN:1:C:1520:P:1480:Y:1600:G:1200"
    parsed = parse_arm_diagnostic(line)
    assert parsed is not None
    assert parsed['boot_id'] == "1a2b3c4d"
    assert parsed['reset_reason'] == 9
    assert parsed['actual_h'] == pytest.approx(92.5)
    assert parsed['target_h'] == pytest.approx(90.0)
    assert parsed['raw_sensor'] == pytest.approx(2104.2)
    assert parsed['mag_status'] == 1
    assert parsed['fault'] == "None"
    assert parsed['step_position'] == 1500
    assert parsed['stepper_en'] == 1
    assert parsed['servo_c_us'] == 1520
    assert parsed['servo_p_us'] == 1480
    assert parsed['servo_y_us'] == 1600
    assert parsed['servo_g_us'] == 1200


def test_parse_arm_diagnostic_legacy_tel_h():
    line = "TEL:H:88.4:T:90.0:M:1"
    parsed = parse_arm_diagnostic(line)
    assert parsed is not None
    assert parsed['boot_id'] == "LEGACY"
    assert parsed['actual_h'] == pytest.approx(88.4)
    assert parsed['target_h'] == pytest.approx(90.0)
    assert parsed['mag_status'] == 1


def test_parse_arm_diagnostic_invalid():
    assert parse_arm_diagnostic("TEL:AGV:D2:C:1,100,55,0,0,0,1000,0,0,0,0,1") is None
    assert parse_arm_diagnostic("RANDOM_LOG_LINE") is None
    assert parse_arm_diagnostic("") is None


def test_arm_diagnostics_session(tmp_path, monkeypatch):
    diag = ArmDiagnostics(log_dir=tmp_path)
    folder = diag.start_session()
    assert folder.exists()
    assert (folder / "muestras.csv").exists()
    assert (folder / "eventos.csv").exists()

    diag.observe_intent(target_h=90.0, source='UI', target_c=45.0, target_p=90.0, target_y=90.0, target_g=35.0)

    # Feed normal sample
    line1 = "TEL:ARM:BOOT:A01:RST:1:H:89.8:T:90.0:RAW:2045:M:1:FAULT:None:STP:1200:EN:1:C:1500:P:1500:Y:1500:G:1200"
    s1 = diag.observe_line(line1)
    assert s1 is not None
    assert s1['error_h'] == pytest.approx(0.2, abs=0.01)
    assert diag.brownout_resets == 0

    # Mark an event
    diag.mark_event("Inicio movimiento de hombro")

    # Feed sample with Brownout reset (RST:9)
    line2 = "TEL:ARM:BOOT:B02:RST:9:H:75.0:T:90.0:RAW:1700:M:1:FAULT:None:STP:1000:EN:0:C:1500:P:1500:Y:1500:G:1200"
    s2 = diag.observe_line(line2)
    assert s2 is not None
    assert diag.brownout_resets == 1

    # Feed sample with fault
    line3 = "TEL:ARM:BOOT:B02:RST:9:H:60.0:T:90.0:RAW:1300:M:0:FAULT:Divergence:STP:1000:EN:0:C:1500:P:1500:Y:1500:G:1200"
    s3 = diag.observe_line(line3)
    assert s3 is not None
    assert diag.fault_events == 1

    out_folder = diag.stop_session()
    assert out_folder == folder
    assert (folder / "informe.md").exists()
    assert (folder / "graficas.png").exists()

    # Verify samples.csv content
    with (folder / "muestras.csv").open(encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
        assert len(reader) >= 3
        assert reader[0]['boot_id'] == "A01"
        assert reader[1]['reset_reason'] == "9"
        assert reader[2]['fault'] == "Divergence"

    # Verify events.csv content
    with (folder / "eventos.csv").open(encoding="utf-8") as f:
        reader = list(csv.DictReader(f))
        labels = [r['label'] for r in reader]
        assert "Inicio movimiento de hombro" in labels
        assert any("BROWNOUT" in l for l in labels)
        assert any("FALLA" in l for l in labels)


def test_firmware_sources_contain_required_features():
    arm_firmware = Path("codigos esp32 temporales/Pruebas_Brazo/Pruebas_Brazo.ino").read_text(encoding="utf-8", errors="ignore")
    agv_firmware = Path("codigos esp32 temporales/AGV_ESPNow/AGV_ESPNow.ino").read_text(encoding="utf-8", errors="ignore")

    # Arm firmware requirements
    assert "SERVO_SPEED" in arm_firmware
    assert "updateServoSlew" in arm_firmware
    assert "esp_reset_reason()" in arm_firmware
    assert "TEL:ARM:" in arm_firmware
    assert "servoSpeedDegPerSec" in arm_firmware

    # AGV firmware bridge requirements
    assert "Serial.println(cmd)" in agv_firmware or "Serial.println(armUartBuf)" in agv_firmware
