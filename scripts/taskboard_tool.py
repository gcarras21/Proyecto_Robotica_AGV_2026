#!/usr/bin/env python3
"""
Taskboard Tool for Antigravity Multi-Agent Collaboration
Permite verificar, bloquear (claim) y liberar (release) archivos en TASKBOARD.md
para prevenir colisiones de codigo entre desarrolladores y agentes de IA.
"""

import sys
import os
import argparse
from datetime import datetime

# Garantizar compatibilidad UTF-8 en Windows
if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

TASKBOARD_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "TASKBOARD.md")

def read_taskboard():
    if not os.path.exists(TASKBOARD_PATH):
        print(f"Error: No se encontro TASKBOARD.md en {TASKBOARD_PATH}")
        sys.exit(1)
    with open(TASKBOARD_PATH, "r", encoding="utf-8") as f:
        return f.read()

def write_taskboard(content):
    with open(TASKBOARD_PATH, "w", encoding="utf-8") as f:
        f.write(content)

def parse_tables(content):
    lines = content.splitlines()
    in_progress = []
    completed = []
    
    current_section = None
    for line in lines:
        if "## 🟡 IN PROGRESS" in line:
            current_section = "in_progress"
            continue
        elif "## 🟢 COMPLETED" in line:
            current_section = "completed"
            continue
        elif "## 📌 BACKLOG" in line:
            current_section = "backlog"
            continue

        if current_section == "in_progress" and line.strip().startswith("|") and not line.strip().startswith("| :---"):
            parts = [p.strip() for p in line.split("|")[1:-1]]
            if len(parts) >= 4 and parts[0] != "Desarrollador":
                in_progress.append({
                    "dev": parts[0],
                    "task": parts[1],
                    "files": parts[2],
                    "time": parts[3],
                    "raw": line
                })
        elif current_section == "completed" and line.strip().startswith("|") and not line.strip().startswith("| :---"):
            parts = [p.strip() for p in line.split("|")[1:-1]]
            if len(parts) >= 4 and parts[0] != "Desarrollador":
                completed.append({
                    "dev": parts[0],
                    "task": parts[1],
                    "files": parts[2],
                    "time": parts[3],
                    "raw": line
                })

    return in_progress, completed

def cmd_status(args):
    content = read_taskboard()
    in_progress, completed = parse_tables(content)
    
    print("=" * 60)
    print("ESTADO ACTUAL DEL TASKBOARD")
    print("=" * 60)
    if not in_progress:
        print("[✓] Ningun archivo esta bloqueado actualmente. Todo el codigo esta LIBRE.")
    else:
        print("[!] TAREAS Y ARCHIVOS EN PROGRESO (BLOQUEADOS):")
        for item in in_progress:
            print(f"  - Desarrollador: {item['dev']}")
            print(f"    Tarea:         {item['task']}")
            print(f"    Archivos:      {item['files']}")
            print(f"    Inicio:        {item['time']}")
            print("-" * 40)
    print("=" * 60)

def cmd_check(args):
    target_file = args.file.lower().replace("\\", "/")
    content = read_taskboard()
    in_progress, _ = parse_tables(content)
    
    for item in in_progress:
        files = [f.strip().lower().replace("\\", "/") for f in item["files"].split(",")]
        for f in files:
            if target_file in f or f in target_file:
                print(f"[BLOQUEADO] El archivo '{args.file}' esta siendo modificado por {item['dev']} ({item['task']}).")
                sys.exit(2)
                
    print(f"[LIBRE] El archivo '{args.file}' esta disponible para modificar.")

def cmd_claim(args):
    content = read_taskboard()
    lines = content.splitlines()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    new_row = f"| {args.dev} | {args.task} | {args.files} | {timestamp} |"
    
    output_lines = []
    in_section = False
    added = False
    
    for line in lines:
        output_lines.append(line)
        if "## 🟡 IN PROGRESS" in line:
            in_section = True
            continue
        if in_section and line.strip().startswith("| :---"):
            output_lines.append(new_row)
            added = True
            in_section = False
            
    if not added:
        print("Error: No se pudo localizar la tabla IN PROGRESS en TASKBOARD.md")
        sys.exit(1)
        
    write_taskboard("\n".join(output_lines))
    print(f"[BLOQUEADO EXITOSAMENTE] Tarea registrada para {args.dev}: {args.files}")

def cmd_release(args):
    content = read_taskboard()
    lines = content.splitlines()
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    
    in_section_progress = False
    in_section_completed = False
    
    released_rows = []
    output_lines = []
    
    # 1. Quitar de IN PROGRESS
    for line in lines:
        if "## 🟡 IN PROGRESS" in line:
            in_section_progress = True
            output_lines.append(line)
            continue
        if in_section_progress and line.startswith("## 🟢 COMPLETED"):
            in_section_progress = False
            
        if in_section_progress and line.strip().startswith("|") and not line.strip().startswith("| :---") and not line.strip().startswith("| Desarrollador"):
            parts = [p.strip() for p in line.split("|")[1:-1]]
            if len(parts) >= 4 and parts[0].lower() == args.dev.lower():
                released_rows.append(parts)
                continue # remover esta linea de in_progress
        output_lines.append(line)
        
    if not released_rows:
        print(f"Aviso: No se encontraron tareas activas para {args.dev} en IN PROGRESS.")
        return

    # 2. Agregar a COMPLETED
    final_lines = []
    for line in output_lines:
        final_lines.append(line)
        if "## 🟢 COMPLETED" in line:
            in_section_completed = True
            continue
        if in_section_completed and line.strip().startswith("| :---"):
            for row in released_rows:
                done_row = f"| {row[0]} | {row[1]} | {row[2]} | {timestamp} |"
                final_lines.append(done_row)
            in_section_completed = False

    write_taskboard("\n".join(final_lines))
    print(f"[LIBERADO EXITOSAMENTE] Se liberaron {len(released_rows)} tarea(s) de {args.dev} y se movieron a DONE.")

def main():
    parser = argparse.ArgumentParser(description="Taskboard Tool para Antigravity")
    subparsers = parser.add_subparsers(dest="command")

    # status
    subparsers.add_parser("status", help="Muestra el estado actual de bloqueos")

    # check
    check_p = subparsers.add_parser("check", help="Verifica si un archivo especifico esta bloqueado")
    check_p.add_argument("--file", required=True, help="Ruta o nombre del archivo a comprobar")

    # claim
    claim_p = subparsers.add_parser("claim", help="Reclama y bloquea archivos para una tarea")
    claim_p.add_argument("--dev", required=True, help="Nombre del desarrollador (ej: Gabriel o Compañera)")
    claim_p.add_argument("--task", required=True, help="Descripcion breve de la tarea")
    claim_p.add_argument("--files", required=True, help="Archivos que se van a modificar (separados por coma)")

    # release
    release_p = subparsers.add_parser("release", help="Libera los archivos bloqueados y los marca como DONE")
    release_p.add_argument("--dev", required=True, help="Nombre del desarrollador")

    args = parser.parse_args()
    if not args.command:
        parser.print_help()
        sys.exit(1)

    if args.command == "status":
        cmd_status(args)
    elif args.command == "check":
        cmd_check(args)
    elif args.command == "claim":
        cmd_claim(args)
    elif args.command == "release":
        cmd_release(args)

if __name__ == "__main__":
    main()
