"""Compila y ejecuta el control C++ que usa el receptor, y lo compara con Python."""
import importlib.util
import os
import sys
from pathlib import Path
import shutil
import subprocess

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

import pytest

from src.rover.differential_drive import mix_mecanum_percent, WHEEL_ORDER


def run_cpp(tmp_path, name):
    compiler = os.environ.get('CXX') or shutil.which('g++') or shutil.which('clang++')
    if compiler:
        command = [compiler]
    elif importlib.util.find_spec('ziglang'):
        package = importlib.util.find_spec('ziglang')
        binary = Path(package.origin).parent / ('zig.exe' if os.name == 'nt' else 'zig')
        command = [str(binary), 'c++', '-fno-exceptions', '-fno-rtti', '-nostdlib++']
    else:
        pytest.skip('Control C++: requiere g++, clang++ o ziglang')
    root = Path(__file__).resolve().parents[1]
    program = tmp_path / (name + ('.exe' if os.name == 'nt' else ''))
    subprocess.run(command + ['-std=c++17', '-O2', '-UNDEBUG', '-I', str(root/'codigos esp32 temporales'/'AGV_ESPNow'),
                   str(root/'tests'/'firmware'/(name + '.cpp')), '-o', str(program)],
                   check=True, capture_output=True, text=True, timeout=240)
    result = subprocess.run([str(program)], capture_output=True, text=True, timeout=10)
    assert result.returncode == 0, result.stdout + result.stderr
    return result.stdout


def test_cpp_mecanum_control_matches_simulation(tmp_path):
    output = run_cpp(tmp_path, 'test_mecanum_control')
    assert 'C++ mecanum control checks passed' in output
    rows = [line.split(',')[1:] for line in output.splitlines() if line.startswith('MIX,')]
    assert len(rows) == 343
    for row in rows:
        vx, vy, w, *actual = map(float, row)
        expected = mix_mecanum_percent(vx, vy, w)
        assert actual == pytest.approx([expected[name] for name in WHEEL_ORDER], abs=2e-5)


def test_cpp_diagnostics_is_passive_and_packets_fit_transport(tmp_path):
    output = run_cpp(tmp_path, 'test_agv_diagnostics')
    assert 'C++ passive AGV diagnostics checks passed' in output
    from src.diagnostics.agv_diagnostics import parse_diagnostic_part
    frames = [parse_diagnostic_part(line) for line in output.splitlines() if line.startswith('TEL:AGV:D3:')]
    assert len(frames) == 4
    assert {frame[2]["boot_id"] for frame in frames} == {0xffffffff}
    assert frames[0][2]['command_id'] == 4294967291
    assert frames[2][2]['pulses'] == [5, 3, 0, 0]
    assert frames[3][2]['applied_ceiling'] == 153
    assert frames[3][2]['requested_pwm'][0] == 196


def test_cpp_pwm_ceiling_trim_ramp_and_wheel_test(tmp_path):
    output = run_cpp(tmp_path, 'test_agv_pwm')
    assert 'C++ AGV PWM checks passed' in output


if __name__ == '__main__':
    pytest.main([__file__])
