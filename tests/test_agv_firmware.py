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


def test_cpp_mecanum_control_matches_simulation(tmp_path):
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
    program = tmp_path / ('mecanum_test.exe' if os.name == 'nt' else 'mecanum_test')
    subprocess.run(command + ['-std=c++17', '-O2', '-I', str(root/'codigos esp32 temporales'/'AGV_ESPNow'),
                   str(root/'tests'/'firmware'/'test_mecanum_control.cpp'), '-o', str(program)],
                   check=True, capture_output=True, text=True, timeout=240)
    result = subprocess.run([str(program)], check=True, capture_output=True, text=True, timeout=10)
    assert 'C++ mecanum control checks passed' in result.stdout
    rows = [line.split(',')[1:] for line in result.stdout.splitlines() if line.startswith('MIX,')]
    assert len(rows) == 343
    for row in rows:
        vx, vy, w, *actual = map(float, row)
        expected = mix_mecanum_percent(vx, vy, w)
        assert actual == pytest.approx([expected[name] for name in WHEEL_ORDER], abs=2e-5)


if __name__ == '__main__':
    pytest.main([__file__])
