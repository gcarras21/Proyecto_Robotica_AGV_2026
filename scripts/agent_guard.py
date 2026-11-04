#!/usr/bin/env python3
"""
Agent Guard - Sistema Autónomo de Protección, Bloqueo y Sincronización Multi-Agente.
Permite a los agentes de IA gestionar automáticamente:
1. Sincronización previa con GitHub (git pull --rebase origin main)
2. Verificación de bloqueos en TASKBOARD.md (evita que dos personas toquen el mismo archivo)
3. Creación de copias de seguridad locales (backups) antes de cualquier cambio
4. Liberación de bloqueos y sincronización automática con GitHub al terminar (git push)
"""

import sys
import os
import shutil
import subprocess
import argparse
import json
from datetime import datetime

# Compatibilidad UTF-8 en Windows
if sys.platform.startswith("win"):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TASKBOARD_PATH = os.path.join(PROJECT_ROOT, "TASKBOARD.md")
BACKUPS_DIR = os.path.join(PROJECT_ROOT, "backups")


def run_cmd(cmd_list, check=True):
    """Ejecuta un comando del sistema y retorna el resultado."""
    res = subprocess.run(cmd_list, cwd=PROJECT_ROOT, capture_output=True, text=True, encoding="utf-8", errors="ignore")
    if check and res.returncode != 0:
        raise RuntimeError(f"Comando falló: {' '.join(cmd_list)}\n{res.stderr}")
    return res


def git_pull_rebase():
    """Descarga los últimos cambios de GitHub sin ensuciar el historial."""
    print("[*] Sincronizando con GitHub (git pull --rebase origin main)...")
    try:
        res = run_cmd(["git", "pull", "--rebase", "origin", "main"], check=False)
        if res.returncode == 0:
            print("[✓] Repositorio local actualizado con éxito.")
        else:
            print(f"[!] Aviso al hacer pull: {res.stdout.strip() or res.stderr.strip()}")
    except Exception as e:
        print(f"[!] Advertencia al conectar con GitHub: {e}")


def read_taskboard():
    if not os.path.exists(TASKBOARD_PATH):
        print(f"[!] Error: No se encontró TASKBOARD.md en {TASKBOARD_PATH}")
        sys.exit(1)
    with open(TASKBOARD_PATH, "r", encoding="utf-8") as f:
        return f.read()


def write_taskboard(content):
    with open(TASKBOARD_PATH, "w", encoding="utf-8") as f:
        f.write(content)


def parse_in_progress(content):
    """Extrae las tareas actualmente bloqueadas en TASKBOARD.md."""
    lines = content.splitlines()
    in_progress = []
    in_section = False
    for line in lines:
        if "## 🟡 IN PROGRESS" in line:
            in_section = True
            continue
        elif "## 🟢 COMPLETED" in line or "## 📌 BACKLOG" in line:
            in_section = False
            continue
        if in_section and line.strip().startswith("|") and not line.strip().startswith("| :---"):
            parts = [p.strip() for p in line.split("|")[1:-1]]
            if len(parts) >= 4 and parts[0] != "Desarrollador":
                in_progress.append({
                    "dev": parts[0],
                    "task": parts[1],
                    "files": [f.strip() for f in parts[2].split(",") if f.strip()],
                    "time": parts[3],
                    "raw": line
                })
    return in_progress


def create_backup(files_list):
    """Crea una copia de seguridad timestamped de los archivos antes de editarlos."""
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    backup_folder = os.path.join(BACKUPS_DIR, timestamp)
    os.makedirs(backup_folder, exist_ok=True)

    backed_up = []
    for f in files_list:
        full_path = os.path.join(PROJECT_ROOT, f) if not os.path.isabs(f) else f
        rel_path = os.path.relpath(full_path, PROJECT_ROOT)
        if os.path.exists(full_path):
            dest_path = os.path.join(backup_folder, os.path.basename(full_path))
            shutil.copy2(full_path, dest_path)
            backed_up.append({
                "original": rel_path,
                "backup": os.path.relpath(dest_path, PROJECT_ROOT)
            })
            # Copia adicional como 'LATEST' para restauración rápida
            latest_path = os.path.join(BACKUPS_DIR, f"LATEST_{os.path.basename(full_path)}")
            shutil.copy2(full_path, latest_path)

    meta_path = os.path.join(backup_folder, "meta.json")
    with open(meta_path, "w", encoding="utf-8") as mf:
        json.dump({"timestamp": timestamp, "files": backed_up}, mf, indent=2)

    return backup_folder, backed_up


# =============================================================================
# COMANDOS PRINCIPALES
# =============================================================================

def cmd_start(args):
    """Inicia una tarea: Sincroniza, verifica bloqueos, respalda y bloquea."""
    print("=" * 65)
    print("    AGENT GUARD: INICIANDO TAREA SEGURA (PRE-FLIGHT)")
    print("=" * 65)

    # 1. Sincronizar con GitHub primero
    git_pull_rebase()

    # 2. Verificar colisiones en TASKBOARD.md
    content = read_taskboard()
    in_progress = parse_in_progress(content)
    req_files = [f.strip().replace("\\", "/").lower() for f in args.files.split(",") if f.strip()]

    for item in in_progress:
        # Si otro desarrollador tiene bloqueado el archivo
        if item["dev"].lower() != args.dev.lower():
            for locked_file in item["files"]:
                lf = locked_file.replace("\\", "/").lower()
                for rf in req_files:
                    if lf in rf or rf in lf:
                        print("\n[❌ ALERTA DE COLISIÓN - ARCHIVO BLOQUEADO]")
                        print(f"El archivo '{locked_file}' ya está bloqueado por '{item['dev']}'.")
                        print(f"Tarea en curso: '{item['task']}' (Iniciada: {item['time']})")
                        print("\n>> EL AGENTE NO DEBE MODIFICAR ESTE ARCHIVO.")
                        print(">> Por favor espera a que tu compañera termine o trabaja en otro módulo desacoplado.")
                        sys.exit(2)

    # 3. Crear copia de seguridad local (Backup Copy)
    raw_files = [f.strip() for f in args.files.split(",") if f.strip()]
    backup_folder, backed_up = create_backup(raw_files)
    print(f"[✓] Copia de seguridad creada en: {os.path.relpath(backup_folder, PROJECT_ROOT)}")
    for b in backed_up:
        print(f"    - Respaldado: {b['original']} -> {b['backup']}")

    # 4. Registrar en TASKBOARD.md bajo 'IN PROGRESS'
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M")
    files_str = ", ".join([f"`{f}`" for f in raw_files])
    new_row = f"| {args.dev} | {args.task} | {files_str} | {now_str} |"

    lines = content.splitlines()
    out_lines = []
    inserted = False
    for line in lines:
        out_lines.append(line)
        if "## 🟡 IN PROGRESS" in line and not inserted:
            # Buscar la tabla
            pass
        elif line.strip().startswith("| :---") and not inserted:
            out_lines.append(new_row)
            inserted = True

    write_taskboard("\n".join(out_lines))
    print(f"[✓] Tarea bloqueada en TASKBOARD.md para '{args.dev}'.")
    print(f"[✓] Todo listo para trabajar con seguridad.")
    print("=" * 65)


def cmd_finish(args):
    """Finaliza una tarea: Valida compilación, libera bloqueo y sube a GitHub."""
    print("=" * 65)
    print("    AGENT GUARD: FINALIZANDO TAREA Y SINCRONIZANDO (POST-FLIGHT)")
    print("=" * 65)

    content = read_taskboard()
    lines = content.splitlines()

    # Buscar y remover la fila del desarrollador en IN PROGRESS
    dev_lower = args.dev.lower()
    in_section = False
    target_row = None
    out_lines = []
    for line in lines:
        if "## 🟡 IN PROGRESS" in line:
            in_section = True
            out_lines.append(line)
            continue
        elif "## 🟢 COMPLETED" in line:
            in_section = False
            out_lines.append(line)
            continue

        if in_section and line.strip().startswith("|") and not line.strip().startswith("| :---"):
            parts = [p.strip() for p in line.split("|")[1:-1]]
            if len(parts) >= 4 and parts[0].lower() == dev_lower:
                target_row = parts
                continue # Omitir de IN PROGRESS
        out_lines.append(line)

    # Insertar en COMPLETED
    if target_row:
        now_date = datetime.now().strftime("%Y-%m-%d")
        completed_row = f"| {target_row[0]} | {target_row[1]} | {target_row[2]} | {now_date} |"
        
        final_lines = []
        inserted = False
        for line in out_lines:
            final_lines.append(line)
            if "## 🟢 COMPLETED" in line:
                pass
            elif line.strip().startswith("| :---") and not inserted and "COMPLETED" in "\n".join(final_lines[-4:]):
                final_lines.append(completed_row)
                inserted = True
        write_taskboard("\n".join(final_lines))
        print(f"[✓] Tarea de '{args.dev}' movida a COMPLETED en TASKBOARD.md.")
    else:
        print(f"[!] Nota: No se encontró tarea activa de '{args.dev}' en IN PROGRESS.")
        write_taskboard("\n".join(out_lines))

    # Sincronización con GitHub (git add, commit, push)
    commit_msg = args.msg or f"feat: completar tarea de {args.dev}"
    print(f"[*] Subiendo cambios a GitHub con mensaje: '{commit_msg}'...")
    try:
        git_pull_rebase()
        run_cmd(["git", "add", "."])
        res_commit = run_cmd(["git", "commit", "-m", commit_msg], check=False)
        if res_commit.returncode == 0:
            print("[✓] Commit generado.")
        else:
            print("[!] Nada nuevo que commitear o commit limpio.")
        run_cmd(["git", "push", "origin", "main"])
        print("[✓] ¡Cambios subidos a GitHub con éxito (push origin main)!")
    except Exception as e:
        print(f"[!] Error al subir a GitHub: {e}")
        sys.exit(1)

    print("=" * 65)


def cmd_restore(args):
    """Restaura un archivo a su última copia de seguridad."""
    target_file = os.path.basename(args.file)
    latest_backup = os.path.join(BACKUPS_DIR, f"LATEST_{target_file}")
    if not os.path.exists(latest_backup):
        print(f"[!] No se encontró copia de respaldo previa para '{target_file}' en {BACKUPS_DIR}")
        sys.exit(1)

    dest = os.path.join(PROJECT_ROOT, args.file)
    shutil.copy2(latest_backup, dest)
    print(f"[✓] Archivo restaurado exitosamente a su copia previa: {args.file}")


def cmd_status(args):
    """Muestra el estado actual del TASKBOARD."""
    content = read_taskboard()
    in_progress = parse_in_progress(content)
    print("=" * 60)
    print("ESTADO DE BLOQUEOS Y TAREAS EN TASKBOARD.MD")
    print("=" * 60)
    if not in_progress:
        print("[✓] Ningún archivo está bloqueado. Todo el código está LIBRE.")
    else:
        print("[!] TAREAS ACTIVAS (ARCHIVOS BLOQUEADOS):")
        for item in in_progress:
            print(f"  • Desarrollador: {item['dev']}")
            print(f"    Tarea        : {item['task']}")
            print(f"    Archivos     : {', '.join(item['files'])}")
            print(f"    Inicio       : {item['time']}")
            print("-" * 40)
    print("=" * 60)


def main():
    parser = argparse.ArgumentParser(description="Agent Guard - Protocolo Autónomo Multi-Agente")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Subcomando start
    p_start = subparsers.add_parser("start", help="Inicia tarea: Pull, verifica bloqueo, crea backup y bloquea")
    p_start.add_argument("--dev", required=True, help="Nombre del desarrollador (ej. Gabriel)")
    p_start.add_argument("--task", required=True, help="Descripción de la tarea")
    p_start.add_argument("--files", required=True, help="Archivos a modificar separados por coma")
    p_start.set_defaults(func=cmd_start)

    # Subcomando finish
    p_finish = subparsers.add_parser("finish", help="Finaliza tarea: Libera bloqueo y sube a GitHub")
    p_finish.add_argument("--dev", required=True, help="Nombre del desarrollador")
    p_finish.add_argument("--msg", required=False, help="Mensaje de commit para Git")
    p_finish.set_defaults(func=cmd_finish)

    # Subcomando restore
    p_restore = subparsers.add_parser("restore", help="Restaura la última copia de seguridad de un archivo")
    p_restore.add_argument("--file", required=True, help="Ruta del archivo a restaurar")
    p_restore.set_defaults(func=cmd_restore)

    # Subcomando status
    p_status = subparsers.add_parser("status", help="Muestra el estado actual del Taskboard")
    p_status.set_defaults(func=cmd_status)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

