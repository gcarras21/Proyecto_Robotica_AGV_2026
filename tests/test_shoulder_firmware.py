"""Ejecuta el filtro C++ real, sin placa conectada ni firmware simulado en Python."""
import importlib.util
import os
from pathlib import Path
import shutil
import subprocess
import sys

import pytest


def test_cpp_filter_and_fault_recovery(tmp_path):
    compiler = os.environ.get('CXX') or shutil.which('g++') or shutil.which('clang++')
    if compiler:
        command = [compiler]
    elif importlib.util.find_spec('ziglang'):
        package = importlib.util.find_spec('ziglang')
        binary = Path(package.origin).parent / ('zig.exe' if os.name == 'nt' else 'zig')
        # El filtro no usa STL, excepciones ni RTTI. Evitar construir libc++
        # completo en la primera ejecución de un compilador Zig en Windows.
        command = [str(binary), 'c++', '-fno-exceptions', '-fno-rtti', '-nostdlib++']
    else:
        pytest.skip('Filtro C++: requiere g++, clang++ o ziglang para ejecución nativa')
    root = Path(__file__).resolve().parents[1]
    program = tmp_path / ('shoulder_test.exe' if os.name == 'nt' else 'shoulder_test')
    subprocess.run(command + ['-std=c++17', '-O2', '-I', str(root/'codigos esp32 temporales'/'Pruebas_Brazo'),
                   str(root/'tests'/'firmware'/'test_shoulder_feedback.cpp'), '-o', str(program)],
                   check=True, capture_output=True, text=True, timeout=240)
    result = subprocess.run([str(program)], check=True, capture_output=True, text=True, timeout=10)
    assert 'C++ shoulder feedback checks passed' in result.stdout
    print(result.stdout)
