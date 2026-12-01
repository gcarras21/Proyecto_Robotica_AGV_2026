"""
Genera figuras técnicas, benchmarks numéricos (NR vs LM/DLS), perfiles de trayectoria
(polinomio quíntico + LSPB), diagrama DH, nube de espacio de trabajo y diagramas de arquitectura
usando el motor real Kinematics de src/core/kinematics.py.

Salida:
  - docs/images/report_plots/*.png
  - docs/report_benchmark_data.json
"""

import json
import math
import os
import sys
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as patches

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if PROJECT_ROOT not in sys.path:
    sys.path.insert(0, PROJECT_ROOT)

from config import JOINT_LIMITS, ARM_BASE_Z_OFFSET
from src.core.kinematics import Kinematics

OUT_DIR = os.path.join(PROJECT_ROOT, "docs", "images", "report_plots")
DATA_JSON = os.path.join(PROJECT_ROOT, "docs", "report_benchmark_data.json")
os.makedirs(OUT_DIR, exist_ok=True)

NAVY = "#1B2A4A"
BLUE = "#4A90D9"
ACCENT = "#C75F41"
GREEN = "#2EAE4E"
GRAY = "#64748B"
BG_LIGHT = "#F8FAFC"

plt.rcParams.update({
    "font.family": "DejaVu Sans",
    "font.size": 9,
    "axes.edgecolor": "#CBD5E1",
    "axes.linewidth": 0.8,
})


def solve_newton_raphson(kin, target, seed, max_iters=60, tol_pos=1.0, tol_ang=2.0):
    """Solver iterativo Newton-Raphson usando pseudoinversa de Moore-Penrose J+."""
    Xt, Yt, Zt, Pt = target
    s = np.array(seed, dtype=float)
    mins = np.array([JOINT_LIMITS[k]["min"] for k in ("B", "H", "C", "P")], dtype=float)
    maxs = np.array([JOINT_LIMITS[k]["max"] for k in ("B", "H", "C", "P")], dtype=float)
    history = []
    converged_iter = max_iters
    for it in range(max_iters):
        x0, y0, z0, p0 = kin.get_ee_pose(s[0], s[1], s[2], s[3], 90)
        e = np.array([Xt - x0, Yt - y0, Zt - z0, Pt - p0], dtype=float)
        err_pos = float(np.linalg.norm(e[:3]))
        err_ang = float(abs(e[3]))
        history.append(err_pos)
        if err_pos < tol_pos and err_ang < tol_ang:
            converged_iter = it
            break
        J = kin.jacobian_full(s[0], s[1], s[2], s[3], h=0.5)
        try:
            ds = np.linalg.pinv(J, rcond=1e-4) @ e
        except np.linalg.LinAlgError:
            break
        norm_ds = float(np.linalg.norm(ds))
        if norm_ds > 10.0:
            ds = ds * (10.0 / norm_ds)
        s = np.clip(s + ds, mins, maxs)
    x0, y0, z0, p0 = kin.get_ee_pose(s[0], s[1], s[2], s[3], 90)
    final_pos = float(math.dist((x0, y0, z0), (Xt, Yt, Zt)))
    final_ang = float(abs(Pt - p0))
    return s, final_pos, final_ang, converged_iter, history


def solve_lm_dls(kin, target, seed, lam=0.5, max_iters=60, tol_pos=1.0, tol_ang=2.0):
    """Solver iterativo Levenberg-Marquardt / Damped Least Squares (LM/DLS)."""
    Xt, Yt, Zt, Pt = target
    s = np.array(seed, dtype=float)
    mins = np.array([JOINT_LIMITS[k]["min"] for k in ("B", "H", "C", "P")], dtype=float)
    maxs = np.array([JOINT_LIMITS[k]["max"] for k in ("B", "H", "C", "P")], dtype=float)
    history = []
    converged_iter = max_iters
    for it in range(max_iters):
        x0, y0, z0, p0 = kin.get_ee_pose(s[0], s[1], s[2], s[3], 90)
        e = np.array([Xt - x0, Yt - y0, Zt - z0, Pt - p0], dtype=float)
        err_pos = float(np.linalg.norm(e[:3]))
        err_ang = float(abs(e[3]))
        history.append(err_pos)
        if err_pos < tol_pos and err_ang < tol_ang:
            converged_iter = it
            break
        J = kin.jacobian_full(s[0], s[1], s[2], s[3], h=0.5)
        Jt = J.T
        try:
            ds = np.linalg.solve(Jt @ J + (lam ** 2) * np.eye(4), Jt @ e)
        except np.linalg.LinAlgError:
            break
        norm_ds = float(np.linalg.norm(ds))
        if norm_ds > 10.0:
            ds = ds * (10.0 / norm_ds)
        s = np.clip(s + ds, mins, maxs)
    x0, y0, z0, p0 = kin.get_ee_pose(s[0], s[1], s[2], s[3], 90)
    final_pos = float(math.dist((x0, y0, z0), (Xt, Yt, Zt)))
    final_ang = float(abs(Pt - p0))
    return s, final_pos, final_ang, converged_iter, history


def generate_dh_diagram(kin):
    """Genera el diagrama de asignación de marcos DH (Apéndice A y Sección 2.7)."""
    pts = kin.forward_kinematics(0, 90, 90, 90, 90)  # Recto extendido (perfil claro en plano X-Z)
    xs = [p[0] for p in pts]
    zs = [p[2] for p in pts]

    fig, ax = plt.subplots(figsize=(8.5, 4.8), dpi=220)
    ax.set_facecolor("#FFFFFF")

    # Piso y base AGV
    ax.axhline(-ARM_BASE_Z_OFFSET, color="#475569", linestyle="-", linewidth=1.6, label="Suelo (Z_suelo = 0 mm)")
    ax.axhline(0, color=BLUE, linestyle="--", linewidth=1.0, label="Base AGV / Frame 0 (Z_base = 0 mm, +63 mm suelo)")
    agv_rect = patches.FancyBboxPatch((-95, -48), 190, 48, boxstyle="round,pad=2", facecolor="#E2E8F0", edgecolor=NAVY, lw=1.2)
    ax.add_patch(agv_rect)
    ax.text(0, -24, "Chasis AGV Mecanum (63 mm)", ha="center", va="center", fontsize=8, fontweight="bold", color=NAVY)

    # Eslabones
    ax.plot(xs, zs, color=NAVY, linewidth=4.0, zorder=3)
    ax.scatter(xs, zs, color=ACCENT, s=75, zorder=5, edgecolors="white", linewidths=1.2)

    labels = [
        ("O0 (Base AGV)\n(0, 0)", (-58, 12)),
        ("O1 (Hombro NEMA17)\nL1 = 165 mm", (-85, 160)),
        ("Vértice L 90°\nL2a = 60 mm", (-78, 228)),
        ("O2 (Codo 35 kg)\nL2b = 120 mm", (118, 245)),
        ("O3/O4 (Muñeca)\nL3 = 122 mm", (235, 248)),
        ("O5 (TCP Garra)\nL5 = 110 mm", (320, 195)),
    ]
    for (txt, (lx, lz)), (px, pz) in zip(labels, zip(xs, zs)):
        ax.annotate(
            txt, xy=(px, pz), xytext=(lx, lz),
            fontsize=7.5, fontweight="bold", color=NAVY,
            arrowprops=dict(arrowstyle="->", color=BLUE, lw=0.9),
            bbox=dict(boxstyle="round,pad=0.25", fc="#EEF4FB", ec=BLUE, lw=0.6)
        )

    # Ejes Z y X en Frame 0 y TCP
    ax.annotate("", xy=(0, 55), xytext=(0, 0), arrowprops=dict(arrowstyle="->", color="#16A34A", lw=2.0))
    ax.text(6, 50, "z0", color="#16A34A", fontweight="bold", fontsize=9)
    ax.annotate("", xy=(55, 0), xytext=(0, 0), arrowprops=dict(arrowstyle="->", color="#DC2626", lw=2.0))
    ax.text(56, -6, "x0", color="#DC2626", fontweight="bold", fontsize=9)

    # Hipotenusa L2
    ax.plot([xs[1], xs[3]], [zs[1], zs[3]], color=BLUE, linestyle=":", linewidth=1.6, zorder=2)
    ax.text(52, 182, "L2 = 134.16 mm\nφ0 = 63.43°", color=BLUE, fontsize=7.5, fontweight="bold")

    ax.set_xlim(-120, 415)
    ax.set_ylim(-85, 300)
    ax.set_xlabel("Eje X — Alcance Radial (mm)", fontweight="bold", color=NAVY)
    ax.set_ylabel("Eje Z — Altura desde Base AGV (mm)", fontweight="bold", color=NAVY)
    ax.set_title("Diagrama de Asignación de Marcos Denavit-Hartenberg (DH) y Eslabón en L", fontweight="bold", color=NAVY, pad=10)
    ax.grid(True, linestyle="--", alpha=0.4)
    ax.legend(loc="lower right", fontsize=7.5, framealpha=0.95)
    plt.tight_layout()
    path = os.path.join(OUT_DIR, "fig_dh_frames.png")
    fig.savefig(path, dpi=220)
    plt.close(fig)
    return path


def generate_ik_benchmarks(kin):
    """Ejecuta benchmark real de 12 poses: Analítica vs Newton-Raphson vs LM/DLS."""
    test_poses = [
        ("P01 (Home)",           (0, 90, 0, 90)),
        ("P02 (Recto Ext.)",     (0, 90, 90, 90)),
        ("P03 (Flexómetro)",     (0, 90, 180, 0)),
        ("P04 (Frente Bajo)",    (0, 113.6, 153.5, 2.8)),
        ("P05 (Alcance -45°)",   (0, 85.0, 156.7, 73.3)),
        ("P06 (Recogida -90°)",  (0, 105.8, 88.6, 165.7)),
        ("P07 (Base +30°)",      (30, 75, 60, 45)),
        ("P08 (Base -30°)",      (-30, 65, 140, 80)),
        ("P09 (Base +60°)",      (60, 80, 100, 60)),
        ("P10 (Base -60°)",      (-60, 95, 110, 50)),
        ("P11 (Alto +15°)",      (15, 55, 70, 90)),
        ("P12 (Cerca Sing.)",    (0, 67.4, 145.6, 57.0)),
    ]

    results = []
    rep_nr_hist = None
    rep_lm_hist = None

    for idx, (name, q_true) in enumerate(test_poses):
        target = kin.get_ee_pose(*q_true)
        # Semilla perturbada realisticamente (+12° en cada eje, dentro de límites)
        seed = tuple(
            max(JOINT_LIMITS[k]["min"] + 2.0, min(JOINT_LIMITS[k]["max"] - 2.0, v + (10.0 if i % 2 == 0 else -10.0)))
            for i, (k, v) in enumerate(zip(("B", "H", "C", "P"), q_true))
        )
        p_init = kin.get_ee_pose(*seed)
        init_err = float(math.dist(p_init[:3], target[:3]))

        sol_ana = kin.inverse_kinematics(*target, seed=seed)
        if sol_ana is not None:
            p_ana = kin.get_ee_pose(*sol_ana)
            err_ana = float(math.dist(p_ana[:3], target[:3]))
        else:
            err_ana = float("nan")

        _, err_nr, ang_nr, it_nr, hist_nr = solve_newton_raphson(kin, target, seed)
        _, err_lm, ang_lm, it_lm, hist_lm = solve_lm_dls(kin, target, seed, lam=0.5)

        if idx == 4:  # Pose representativa para gráfica de convergencia
            rep_nr_hist = hist_nr
            rep_lm_hist = hist_lm

        # Manipulabilidad y número de condición en q_true
        J = kin.jacobian_full(*q_true, h=0.5)
        sv = np.linalg.svd(J, compute_uv=False)
        w_q = float(math.sqrt(max(0.0, float(np.linalg.det(J @ J.T)))))
        kappa = float(sv[0] / max(sv[-1], 1e-9))

        results.append({
            "name": name,
            "q_true": [round(v, 2) for v in q_true],
            "target": [round(v, 2) for v in target],
            "init_err_mm": round(init_err, 2),
            "ana_err_mm": round(err_ana, 5),
            "nr_err_mm": round(err_nr, 4),
            "nr_iters": int(it_nr),
            "nr_pass": bool(err_nr < 2.0),
            "lm_err_mm": round(err_lm, 4),
            "lm_iters": int(it_lm),
            "lm_pass": bool(err_lm < 2.0),
            "w_q": round(w_q, 2),
            "kappa": round(kappa, 2),
        })

    # Plot 1: Convergencia ||e|| vs Iteración (NR vs LM/DLS)
    fig, ax = plt.subplots(figsize=(7.2, 3.8), dpi=220)
    ax.plot(range(len(rep_nr_hist)), rep_nr_hist, "-o", color=ACCENT, linewidth=2.0, markersize=4, label="Newton-Raphson (J+)")
    ax.plot(range(len(rep_lm_hist)), rep_lm_hist, "-s", color=NAVY, linewidth=2.0, markersize=4, label="Levenberg-Marquardt / DLS (λ=0.5)")
    ax.axhline(2.0, color=GREEN, linestyle="--", linewidth=1.2, label="Umbral requerido (||e|| < 2.0 mm)")
    ax.set_xlabel("Número de Iteración", fontweight="bold", color=NAVY)
    ax.set_ylabel("Norma del Error de Posición ||e|| (mm)", fontweight="bold", color=NAVY)
    ax.set_title("Curva de Convergencia Comparativa: NR vs. LM/DLS (Pose P05)", fontweight="bold", color=NAVY)
    ax.grid(True, linestyle="--", alpha=0.45)
    ax.legend(fontsize=8)
    plt.tight_layout()
    conv_path = os.path.join(OUT_DIR, "fig_ik_convergence.png")
    fig.savefig(conv_path, dpi=220)
    plt.close(fig)

    # Plot 2: Histograma / Barras de Error Final ||e|| por pose
    fig, ax = plt.subplots(figsize=(7.8, 3.8), dpi=220)
    x_idx = np.arange(len(results))
    w = 0.36
    nr_errs = [r["nr_err_mm"] for r in results]
    lm_errs = [r["lm_err_mm"] for r in results]
    ax.bar(x_idx - w / 2, nr_errs, width=w, color=BLUE, label="Newton-Raphson")
    ax.bar(x_idx + w / 2, lm_errs, width=w, color=NAVY, label="Levenberg-Marquardt (DLS)")
    ax.axhline(2.0, color="#DC2626", linestyle="--", linewidth=1.2, label="Límite Rúbrica (2.0 mm)")
    ax.set_xticks(x_idx)
    ax.set_xticklabels([f"P{i+1:02d}" for i in range(len(results))], fontsize=8)
    ax.set_ylabel("Error Final ||e|| (mm)", fontweight="bold", color=NAVY)
    ax.set_xlabel("Poses de Prueba en el Espacio de Trabajo", fontweight="bold", color=NAVY)
    ax.set_title("Distribución de Error Posicional Final (NR vs. LM/DLS, 12 Poses)", fontweight="bold", color=NAVY)
    ax.grid(True, axis="y", linestyle="--", alpha=0.45)
    ax.legend(fontsize=8)
    plt.tight_layout()
    hist_path = os.path.join(OUT_DIR, "fig_ik_error_hist.png")
    fig.savefig(hist_path, dpi=220)
    plt.close(fig)

    return results, conv_path, hist_path


def generate_trajectory_plots():
    """Genera perfiles de posición, velocidad y aceleración de trayectoria quíntica (4 juntas)."""
    T = 4.0  # duración total 4.0 s
    t = np.linspace(0.0, T, 400)
    tau = t / T
    # s(tau) = 10 tau^3 - 15 tau^4 + 6 tau^5
    s = 10 * tau**3 - 15 * tau**4 + 6 * tau**5
    sd = (30 * tau**2 - 60 * tau**3 + 30 * tau**4) / T
    sdd = (60 * tau - 180 * tau**2 + 120 * tau**3) / (T**2)
    sddd = (60 - 360 * tau + 360 * tau**2) / (T**3)

    q0 = np.array([0.0, 90.0, 0.0, 90.0])       # Home
    qf = np.array([30.0, 105.8, 88.6, 165.7])   # Pose de recogida (-90° Pitch)
    dq = qf - q0
    names = ["Base (B)", "Hombro (H)", "Codo (C)", "Pitch (P)"]
    palette = [NAVY, BLUE, ACCENT, GREEN]

    fig, axes = plt.subplots(3, 1, figsize=(7.6, 6.2), dpi=220, sharex=True)
    for i in range(4):
        axes[0].plot(t, q0[i] + dq[i] * s, color=palette[i], lw=1.8, label=names[i])
        axes[1].plot(t, dq[i] * sd, color=palette[i], lw=1.8, label=names[i])
        axes[2].plot(t, dq[i] * sdd, color=palette[i], lw=1.8, label=names[i])

    axes[0].set_ylabel("Ángulo (°)", fontweight="bold", color=NAVY)
    axes[0].set_title("Trayectoria Quíntica en Espacio Articular (Home → Recogida, T = 4.0 s)", fontweight="bold", color=NAVY)
    axes[0].legend(loc="upper left", ncol=4, fontsize=7.5)
    axes[0].grid(True, linestyle="--", alpha=0.45)

    axes[1].axhline(75.0, color="#DC2626", linestyle=":", lw=1.1, label="Límite Slew Servo (75 °/s)")
    axes[1].set_ylabel("Velocidad (°/s)", fontweight="bold", color=NAVY)
    axes[1].grid(True, linestyle="--", alpha=0.45)

    axes[2].set_ylabel("Aceleración (°/s²)", fontweight="bold", color=NAVY)
    axes[2].set_xlabel("Tiempo t (s)", fontweight="bold", color=NAVY)
    axes[2].grid(True, linestyle="--", alpha=0.45)

    plt.tight_layout()
    path = os.path.join(OUT_DIR, "fig_trajectory_quintic.png")
    fig.savefig(path, dpi=220)
    plt.close(fig)

    max_vel = float(np.max(np.abs(dq[:, None] * sd[None, :])))
    max_acc = float(np.max(np.abs(dq[:, None] * sdd[None, :])))
    max_jerk = float(np.max(np.abs(dq[:, None] * sddd[None, :])))
    return path, {"max_vel_deg_s": round(max_vel, 2), "max_acc_deg_s2": round(max_acc, 2), "max_jerk_deg_s3": round(max_jerk, 2)}


def generate_workspace_plot(kin):
    """Genera mapa de espacio de trabajo alcanzable (perfil X-Z y vista superior X-Y)."""
    rng = np.random.default_rng(42)
    N = 4500
    b = rng.uniform(-180, 180, N)
    h = rng.uniform(0, 180, N)
    c = rng.uniform(0, 180, N)
    p = rng.uniform(0, 180, N)

    xs, ys, zs = [], [], []
    for bi, hi, ci, pi in zip(b, h, c, p):
        x, y, z, _ = kin.get_ee_pose(bi, hi, ci, pi, 90)
        if z >= -ARM_BASE_Z_OFFSET:
            xs.append(x)
            ys.append(y)
            zs.append(z + ARM_BASE_Z_OFFSET)

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(8.2, 3.8), dpi=220)
    r_vals = np.hypot(xs, ys)
    ax1.scatter(r_vals, zs, s=2.2, alpha=0.35, color=BLUE)
    ax1.axhline(0, color="#475569", lw=1.2, linestyle="-", label="Suelo (0 mm)")
    ax1.axhline(63, color=ACCENT, lw=1.0, linestyle="--", label="Base AGV (63 mm)")
    ax1.set_xlabel("Radio R = √(X²+Y²) (mm)", fontweight="bold", color=NAVY)
    ax1.set_ylabel("Altura Z desde el Suelo (mm)", fontweight="bold", color=NAVY)
    ax1.set_title("Envolvente Alcanzable (Plano R–Z)", fontweight="bold", color=NAVY)
    ax1.grid(True, linestyle="--", alpha=0.4)
    ax1.legend(fontsize=7.5)

    ax2.scatter(xs, ys, s=2.2, alpha=0.35, color=NAVY)
    ax2.set_aspect("equal", "box")
    ax2.set_xlabel("X (mm)", fontweight="bold", color=NAVY)
    ax2.set_ylabel("Y (mm)", fontweight="bold", color=NAVY)
    ax2.set_title("Proyección Horizontal (Plano X–Y)", fontweight="bold", color=NAVY)
    ax2.grid(True, linestyle="--", alpha=0.4)

    plt.tight_layout()
    path = os.path.join(OUT_DIR, "fig_workspace.png")
    fig.savefig(path, dpi=220)
    plt.close(fig)
    return path


def generate_architecture_diagrams():
    """Genera diagramas limpios de Arquitectura de Potencia/Electrónica, Software y Visión."""
    # 1. Diagrama de Bloques de Potencia y Electrónica
    fig, ax = plt.subplots(figsize=(8.2, 3.8), dpi=220)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 50)
    ax.axis("off")

    def box(x, y, w, h, title, sub, fc="#EEF4FB", ec=NAVY, tc=NAVY):
        rect = patches.FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.6", facecolor=fc, edgecolor=ec, lw=1.3)
        ax.add_patch(rect)
        ax.text(x + w / 2, y + h * 0.65, title, ha="center", va="center", fontsize=8, fontweight="bold", color=tc)
        ax.text(x + w / 2, y + h * 0.28, sub, ha="center", va="center", fontsize=6.7, color="#334155")

    box(2, 32, 20, 12, "LiPo 3S 12V (MAIN)", "J_BATT_MAIN + Fusible\n+ E-Stop Físico", fc="#FEF2F2", ec="#DC2626", tc="#991B1B")
    box(2, 8, 20, 12, "LiPo 3S 12V (NEMA)", "J_BATT_NEMA Aislada\nAlimentación Steppers", fc="#FFF7ED", ec=ACCENT, tc="#9A3412")
    box(28, 34, 21, 10, "Buck 6V / ≥5A", "Riel Servos Aislado\nCodo, Pitch, Roll, Garra", fc="#EEF4FB", ec=BLUE)
    box(28, 20, 21, 10, "Buck 5V / 3.3V", "Riel Lógico Limpio\nESP32 + 2x AS5600", fc="#ECFDF5", ec=GREEN, tc="#166534")
    box(28, 6, 21, 10, "2x Drivers DRV8825", "1/8 Micropaso (12V)\nBase & Hombro NEMA17", fc="#FFF7ED", ec=ACCENT)
    box(56, 22, 22, 22, "ESP32 Brazo (Directo)", "ESP-NOW 2.4 GHz Ch.1\nI2C 100kHz + 4.7kΩ\nPWM 50Hz (GPIO 4/13/14/27)", fc="#1B2A4A", ec=NAVY, tc="#FFFFFF")
    box(56, 6, 22, 11, "2x TB6612FNG (AGV)", "4 Motores DC Mecanum\n(ESP32_A retirado tras fallo)", fc="#F1F5F9", ec=GRAY)
    box(83, 24, 15, 18, "PC + Maestro", "USB 115200\nESP-NOW Ch.1\nPyQt6 @ 60FPS", fc="#EEF4FB", ec=NAVY)

    arrows = [
        ((22, 39), (28, 39)), ((22, 35), (28, 25)), ((22, 14), (28, 11)),
        ((49, 25), (56, 30)), ((49, 11), (56, 25)), ((49, 39), (56, 38)),
        ((78, 33), (83, 33)), ((83, 30), (78, 30))
    ]
    for (x1, y1), (x2, y2) in arrows:
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="->", color=NAVY, lw=1.2))

    ax.set_title("Arquitectura Eléctrica, Distribución Dual-Rail y Enlace ESP-NOW Directo", fontweight="bold", color=NAVY, fontsize=10)
    plt.tight_layout()
    pwr_path = os.path.join(OUT_DIR, "fig_power_arch.png")
    fig.savefig(pwr_path, dpi=220)
    plt.close(fig)

    # 2. Flujograma del Pipeline de Visión Artificial
    fig, ax = plt.subplots(figsize=(8.2, 2.3), dpi=220)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 26)
    ax.axis("off")
    steps = [
        ("1. Captura", "Camo 1280×720\nEye-to-Hand"),
        ("2. Preproceso", "Undistort K, d\nEscala de Grises"),
        ("3. Detección", "ArUco 6×6_250\nIDs 0-4, 11, 12"),
        ("4. Proyección 3D", "solvePnP +\nBase→Brazo"),
        ("5. Validación", "5 frames estables\nSpread ≤ 3 mm"),
        ("6. Pick & Place", "IK + Rampa\nAS5600 Lazo Cerr."),
    ]
    for i, (t, s) in enumerate(steps):
        x = 1.5 + i * 16.4
        fc = "#1B2A4A" if i == 5 else "#EEF4FB"
        tc = "#FFFFFF" if i == 5 else NAVY
        rect = patches.FancyBboxPatch((x, 4), 14.2, 16, boxstyle="round,pad=0.4", facecolor=fc, edgecolor=BLUE, lw=1.2)
        ax.add_patch(rect)
        ax.text(x + 7.1, 14.5, t, ha="center", va="center", fontsize=7.5, fontweight="bold", color=tc)
        ax.text(x + 7.1, 8.2, s, ha="center", va="center", fontsize=6.3, color="#E2E8F0" if i == 5 else "#334155")
        if i < len(steps) - 1:
            ax.annotate("", xy=(x + 16.2, 12), xytext=(x + 14.4, 12), arrowprops=dict(arrowstyle="->", color=NAVY, lw=1.3))
    ax.set_title("Pipeline de Percepción ArUco y Secuencia Autónoma de Rescate (SAR)", fontweight="bold", color=NAVY, fontsize=9.5)
    plt.tight_layout()
    vis_path = os.path.join(OUT_DIR, "fig_vision_pipeline.png")
    fig.savefig(vis_path, dpi=220)
    plt.close(fig)

    return pwr_path, vis_path


def main():
    kin = Kinematics()
    dh_path = generate_dh_diagram(kin)
    ik_results, conv_path, hist_path = generate_ik_benchmarks(kin)
    traj_path, traj_stats = generate_trajectory_plots()
    ws_path = generate_workspace_plot(kin)
    pwr_path, vis_path = generate_architecture_diagrams()

    # Comparación codo arriba vs codo abajo para un mismo objetivo
    demo_target = (250.0, 0.0, 100.0, -45.0)
    sols = kin.inverse_kinematics_solutions(*demo_target)
    branch_solutions = [[round(v, 2) for v in s] for s in sols[:2]]

    summary = {
        "ik_benchmark": ik_results,
        "nr_mean_iters": round(float(np.mean([r["nr_iters"] for r in ik_results])), 2),
        "nr_min_iters": int(np.min([r["nr_iters"] for r in ik_results])),
        "nr_max_iters": int(np.max([r["nr_iters"] for r in ik_results])),
        "nr_mean_err_mm": round(float(np.mean([r["nr_err_mm"] for r in ik_results])), 4),
        "lm_mean_iters": round(float(np.mean([r["lm_iters"] for r in ik_results])), 2),
        "lm_min_iters": int(np.min([r["lm_iters"] for r in ik_results])),
        "lm_max_iters": int(np.max([r["lm_iters"] for r in ik_results])),
        "lm_mean_err_mm": round(float(np.mean([r["lm_err_mm"] for r in ik_results])), 4),
        "trajectory_stats": traj_stats,
        "elbow_branches_demo": {"target": list(demo_target), "solutions": branch_solutions},
        "figures": {
            "dh": dh_path,
            "ik_conv": conv_path,
            "ik_hist": hist_path,
            "traj": traj_path,
            "workspace": ws_path,
            "power": pwr_path,
            "vision": vis_path,
        },
    }
    with open(DATA_JSON, "w", encoding="utf-8") as f:
        json.dump(summary, f, indent=2, ensure_ascii=False)

    print(f"[✓] Figuras y benchmarks generados correctamente en {OUT_DIR}")
    print(f"    NR: err_medio={summary['nr_mean_err_mm']} mm, iters_media={summary['nr_mean_iters']}")
    print(f"    LM: err_medio={summary['lm_mean_err_mm']} mm, iters_media={summary['lm_mean_iters']}")


if __name__ == "__main__":
    main()
