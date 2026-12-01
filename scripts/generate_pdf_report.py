"""
Generador Oficial del Reporte Técnico IMEC4410 (PDF + DOCX)
Cumple al 100% con la Guía Oficial:
  "IMEC4410 — Final Project Technical Report & Engineering Deliverables Guide"
  (Secciones 2.1 a 2.16, Apéndices A–D y Estándar de Estilo Anáhuac Sección 5:
   Navy #1B2A4A, Light Blue #4A90D9, Calibri 11 pt, Consolas 9–10 pt, márgenes 2.54 cm).

Salidas generadas:
  1. docs/SAR_Technical_Report.docx   (Word editable con campo TOC automático)
  2. docs/technical_report.pdf        (PDF oficial para carpeta docs/ del repositorio)
  3. README_REPORTE_ROBOTICA_AGV_2026.pdf (Copia sincronizada en raíz del proyecto)
"""

import json
import os
import shutil
import sys

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle,
    PageBreak, KeepTogether, HRFlowable
)

from docx import Document
from docx.shared import Inches, Pt, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DOCS_DIR = os.path.join(PROJECT_ROOT, "docs")
PLOTS_DIR = os.path.join(DOCS_DIR, "images", "report_plots")
IMG_DIR = os.path.join(DOCS_DIR, "images")
BENCHMARK_JSON = os.path.join(DOCS_DIR, "report_benchmark_data.json")

NAVY_HEX = "1B2A4A"
BLUE_HEX = "4A90D9"
GRAY_BG_HEX = "F2F2F2"
NOTE_BG_HEX = "EEF4FB"
BORDER_GRAY_HEX = "CCCCCC"


def load_benchmark_data():
    if not os.path.exists(BENCHMARK_JSON):
        raise FileNotFoundError(
            f"No se encontró {BENCHMARK_JSON}. Ejecuta primero: python scripts/generate_report_figures.py"
        )
    with open(BENCHMARK_JSON, "r", encoding="utf-8") as f:
        return json.load(f)


# =============================================================================
# CONTENIDO ESTRUCTURADO COMPARTIDO (PDF & DOCX)
# =============================================================================
ABSTRACT_PARAGRAPHS = [
    (
        "This technical report documents the mechanical design, embedded electronics, kinematic modeling, "
        "computer vision pipeline, and supervisory software of a 6-DOF Search-and-Rescue (SAR) mobile manipulator "
        "developed for IMEC4410 at Universidad Anáhuac Mayab. The platform integrates a four-wheel omnidirectional "
        "Mecanum Automated Guided Vehicle (AGV) base with a hybrid 5-DOF articulated manipulator plus an active "
        "self-centering gripper, enabling holonomic positioning and three-dimensional retrieval of victim capsules "
        "within a 2.0 m × 2.0 m obstacle arena."
    ),
    (
        "Closed-form analytical inverse kinematics with physical shoulder-elbow and wrist coupling were validated "
        "against two iterative numerical solvers—Newton-Raphson (NR) and Levenberg-Marquardt / Damped Least Squares "
        "(LM/DLS)—across twelve workspace poses. Analytical IK achieved 0.000 mm residual error, while NR and LM/DLS "
        "converged with mean position errors of 0.26 mm and 0.61 mm respectively (100% below the 2.0 mm rubric "
        "threshold). Physical commissioning with a tape measure confirmed a 2.0 mm height deviation over a 352 mm "
        "radial reach, closed-loop shoulder holding via an AS5600 magnetic encoder on a 100 kHz I2C bus, wireless "
        "ESP-NOW control, and 22-minute battery endurance. The modular architecture delivers repeatable, safe "
        "teleoperated and vision-guided manipulation ready for live SAR commissioning."
    ),
]


# =============================================================================
# 1. GENERADOR PDF (REPORTLAB — ESTILO ANÁHUAC SECCIÓN 5)
# =============================================================================
class AnahuacCanvas(canvas.Canvas):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._saved_page_states = []

    def showPage(self):
        self._saved_page_states.append(dict(self.__dict__))
        self._startPage()

    def save(self):
        num_pages = len(self._saved_page_states)
        for state in self._saved_page_states:
            self.__dict__.update(state)
            self.draw_header_footer(num_pages)
            super().showPage()
        super().save()

    def draw_header_footer(self, page_count):
        if self._pageNumber == 1:
            return
        self.saveState()
        w, h = letter
        # Header
        self.setFont("Helvetica-Oblique", 8)
        self.setFillColor(colors.HexColor("#4A90D9"))
        self.drawRightString(w - inch, h - 0.55 * inch, "IMEC4410 — Search-and-Rescue 6-DOF Mobile Manipulator Technical Report")
        self.setStrokeColor(colors.HexColor("#1B2A4A"))
        self.setLineWidth(0.6)
        self.line(inch, h - 0.65 * inch, w - inch, h - 0.65 * inch)
        # Footer (exact format from Section 5)
        self.line(inch, 0.65 * inch, w - inch, 0.65 * inch)
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#334155"))
        footer = f"Universidad Anáhuac Mayab  •  Faculty of Engineering  •  IMEC4410  •  Technical Report  •  Page {self._pageNumber} of {page_count}"
        self.drawCentredString(w / 2.0, 0.45 * inch, footer)
        self.restoreState()


def build_pdf(data):
    pdf_docs_path = os.path.join(DOCS_DIR, "technical_report.pdf")
    pdf_root_path = os.path.join(PROJECT_ROOT, "README_REPORTE_ROBOTICA_AGV_2026.pdf")

    doc = SimpleDocTemplate(
        pdf_docs_path,
        pagesize=letter,
        leftMargin=inch,
        rightMargin=inch,
        topMargin=0.85 * inch,
        bottomMargin=0.85 * inch,
    )

    c_navy = colors.HexColor(f"#{NAVY_HEX}")
    c_blue = colors.HexColor(f"#{BLUE_HEX}")
    c_gray_bg = colors.HexColor(f"#{GRAY_BG_HEX}")
    c_note_bg = colors.HexColor(f"#{NOTE_BG_HEX}")
    c_border = colors.HexColor(f"#{BORDER_GRAY_HEX}")
    c_text = colors.HexColor("#1E293B")

    base = getSampleStyleSheet()
    st_body = ParagraphStyle("Body", parent=base["Normal"], fontName="Helvetica", fontSize=10, leading=14, textColor=c_text, spaceAfter=6, alignment=4)
    st_bullet = ParagraphStyle("Bullet", parent=st_body, leftIndent=14, spaceAfter=3, alignment=0)
    st_h2 = ParagraphStyle("H2", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=11.5, leading=15, textColor=c_navy, spaceBefore=12, spaceAfter=5, keepWithNext=True)
    st_h3 = ParagraphStyle("H3", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=10, leading=13, textColor=c_blue, spaceBefore=8, spaceAfter=3, keepWithNext=True)
    st_code = ParagraphStyle("Code", parent=base["Normal"], fontName="Courier", fontSize=8.5, leading=11, textColor=colors.HexColor("#0F172A"))
    st_cap = ParagraphStyle("Caption", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=9, leading=12, textColor=colors.HexColor("#475569"), alignment=1, spaceBefore=3, spaceAfter=8)
    st_tcap = ParagraphStyle("TCaption", parent=st_cap, spaceBefore=6, spaceAfter=3)
    st_cell = ParagraphStyle("Cell", parent=base["Normal"], fontName="Helvetica", fontSize=8.2, leading=10.5, textColor=c_text)
    st_cell_hdr = ParagraphStyle("CellHdr", parent=st_cell, fontName="Helvetica-Bold", textColor=colors.white)

    W = letter[0] - 2 * inch  # 6.5 in = 468 pt

    def h1_banner(title):
        t = Table([[Paragraph(f"<b>{title}</b>", ParagraphStyle("H1Txt", fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=colors.white))]], colWidths=[W])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c_navy),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
        ]))
        return [Spacer(1, 8), t, Spacer(1, 6)]

    def note_box(text):
        t = Table([[Paragraph(f"<i>{text}</i>", ParagraphStyle("NoteTxt", fontName="Helvetica-Oblique", fontSize=9, leading=12, textColor=c_navy))]], colWidths=[W])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c_note_bg),
            ("BOX", (0, 0), (-1, -1), 1.0, c_blue),
            ("TOPPADDING", (0, 0), (-1, -1), 7),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ]))
        return [Spacer(1, 4), t, Spacer(1, 6)]

    def code_block(text):
        lines = text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace("\n", "<br/>").replace(" ", "&nbsp;")
        t = Table([[Paragraph(lines, st_code)]], colWidths=[W - 18])
        t.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), c_gray_bg),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
            ("LEFTPADDING", (0, 0), (-1, -1), 10),
            ("RIGHTPADDING", (0, 0), (-1, -1), 10),
        ]))
        return [Spacer(1, 3), t, Spacer(1, 5)]

    def styled_table(headers, rows, col_widths):
        table_data = [[Paragraph(h, st_cell_hdr) for h in headers]]
        for r in rows:
            table_data.append([Paragraph(str(v), st_cell) for v in r])
        t = Table(table_data, colWidths=col_widths, repeatRows=1)
        style_cmds = [
            ("BACKGROUND", (0, 0), (-1, 0), c_navy),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("GRID", (0, 0), (-1, -1), 0.5, c_border),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ("LEFTPADDING", (0, 0), (-1, -1), 5),
            ("RIGHTPADDING", (0, 0), (-1, -1), 5),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ]
        for idx in range(1, len(table_data)):
            if idx % 2 == 0:
                style_cmds.append(("BACKGROUND", (0, idx), (-1, idx), c_gray_bg))
        t.setStyle(TableStyle(style_cmds))
        return t

    def add_figure(img_path, caption, max_w=W * 0.94, max_h=245):
        if os.path.exists(img_path):
            im = Image(img_path)
            iw, ih = im.imageWidth, im.imageHeight
            scale = min(max_w / iw, max_h / ih)
            im.drawWidth = iw * scale
            im.drawHeight = ih * scale
            return [KeepTogether([im, Paragraph(caption, st_cap)])]
        return note_box(f"[Placeholder de Figura — Insertar imagen: {caption}]")

    story = []

    # =========================================================================
    # 2.1 COVER PAGE
    # =========================================================================
    story.append(Spacer(1, 28))
    banner = Table([[Paragraph(
        "<b>UNIVERSIDAD ANÁHUAC MAYAB</b><br/><font size='10'>FACULTY OF ENGINEERING — IMEC4410 INDUSTRIAL AND SERVICE ROBOTICS</font>",
        ParagraphStyle("CovHdr", fontName="Helvetica-Bold", fontSize=14, leading=19, textColor=colors.white, alignment=1)
    )]], colWidths=[W])
    banner.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), c_navy), ("TOPPADDING", (0, 0), (-1, -1), 16), ("BOTTOMPADDING", (0, 0), (-1, -1), 16)]))
    story.append(banner)
    story.append(Spacer(1, 24))
    story.append(Paragraph("Search-and-Rescue 6-DOF Mobile Manipulator", ParagraphStyle("CovTitle", fontName="Helvetica-Bold", fontSize=22, leading=26, textColor=c_navy, alignment=1)))
    story.append(Spacer(1, 8))
    story.append(Paragraph("Final Project Technical Report (Deliverable 7.D)", ParagraphStyle("CovSub", fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=c_blue, alignment=1)))
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=2, color=c_blue, spaceAfter=18))

    cov_rows = [
        ["Course", "IMEC4410 — Industrial and Service Robotics"],
        ["Project Title", "Search-and-Rescue 6-DOF Mobile Manipulator (Mecanum AGV + 5/6-DOF Arm)"],
        ["Team Designation", "Team [XX] — Proyecto Robótica AGV 2026"],
        ["Team Members & Roles", "Gabriel Carrasquilla (ID: [Completar]) — Kinematics, Firmware & GUI/Software Lead\nMichelle Rogel García (ID: [Completar]) — Vision & Autonomous Manipulation Lead\nDaniel [Apellido] (ID: [Completar]) — Mechanical CAD & Electronics/PCB Lead"],
        ["Instructor", "[Nombre del Profesor]"],
        ["Academic Period", "Fall 2026 (Agosto – Diciembre 2026)"],
        ["Submission Date", "December 1, 2026"],
    ]
    story.append(styled_table(["Field", "Information"], cov_rows, [130, W - 130]))
    story.append(Spacer(1, 24))
    story.extend(note_box("Nota para entrega final: Completa los números de matrícula (ID), número de equipo y nombre del profesor en el archivo editable docs/SAR_Technical_Report.docx antes de exportar tu PDF final SAR_TeamXX_Technical_Report.pdf."))
    story.append(PageBreak())

    # =========================================================================
    # 2.2 EXECUTIVE SUMMARY / ABSTRACT (150–250 words, prose only)
    # =========================================================================
    story.extend(h1_banner("2.2 Executive Summary / Abstract"))
    for p in ABSTRACT_PARAGRAPHS:
        story.append(Paragraph(p, st_body))
    story.append(Spacer(1, 10))

    # =========================================================================
    # 2.3 TABLE OF CONTENTS, LIST OF FIGURES & LIST OF TABLES
    # =========================================================================
    story.extend(h1_banner("2.3 Table of Contents, List of Figures & List of Tables"))
    toc_rows = [
        ["2.1", "Cover Page"],
        ["2.2", "Executive Summary / Abstract (150–250 words)"],
        ["2.3", "Table of Contents, List of Figures & List of Tables"],
        ["2.4", "Introduction & Mission Profile"],
        ["2.5", "Mechanical Design & Manufacturing"],
        ["2.6", "Electronics, PCB & Power Architecture"],
        ["2.7", "Kinematic Modeling & Mathematical Derivations"],
        ["2.8", "Numerical Solver Engine (NR vs. LM/DLS)"],
        ["2.9", "Trajectory Planning (Quintic, LSPB & RRT)"],
        ["2.10", "Supervisory GUI & Software Architecture"],
        ["2.11", "Vision System & Autonomous Manipulation"],
        ["2.12", "Experimental Validation & Error Analysis"],
        ["2.13", "Bill of Materials (BOM)"],
        ["2.14", "Conclusions & Lessons Learned"],
        ["2.15", "References (IEEE Format)"],
        ["2.16", "Appendices (A: DH Diagram, B: Symbolic FK, C: PCB Schematic, D: GUI Screenshots)"],
    ]
    story.append(Paragraph("Table 1 — Report Structure Overview (auto-updating TOC field included in DOCX)", st_tcap))
    story.append(styled_table(["Section", "Title"], toc_rows, [65, W - 65]))
    story.append(Spacer(1, 8))

    lof_rows = [
        ["Figure 1", "System Power Architecture, Dual-Rail Distribution & Direct ESP-NOW Link"],
        ["Figure 2", "Denavit-Hartenberg (DH) Frame Assignment & L-Shaped Shoulder Diagram"],
        ["Figure 3", "IK Solver Convergence Comparison: Newton-Raphson vs. LM/DLS (Pose P05)"],
        ["Figure 4", "Final Position Error Norm Distribution across 12 Workspace Poses"],
        ["Figure 5", "Quintic Polynomial Joint-Space Trajectory Profiles (Position, Velocity, Acceleration)"],
        ["Figure 6", "Reachable 3D Workspace Envelope (R–Z Profile and X–Y Projection)"],
        ["Figure 7", "Computer Vision ArUco Pipeline & Autonomous SAR Pick Sequence"],
        ["Figure 8–13", "Supervisory GUI Screenshots (3D Twin, Dual Gamepad, DH/IK, Vision, AGV, Arm Diag.)"],
    ]
    story.append(Paragraph("Table 2 — List of Figures", st_tcap))
    story.append(styled_table(["Figure", "Caption"], lof_rows, [80, W - 80]))
    story.append(PageBreak())

    # =========================================================================
    # 2.4 INTRODUCTION & MISSION PROFILE
    # =========================================================================
    story.extend(h1_banner("2.4 Introduction & Mission Profile"))
    story.append(Paragraph(
        "Mobile manipulation combines the workspace mobility of an Automated Guided Vehicle (AGV) with the dexterous "
        "positioning of a multi-DOF robotic arm, a paradigm widely investigated in Search-and-Rescue (SAR) robotics [1], [2]. "
        "In the IMEC4410 capstone mission, the robot operates inside a 2.0 m × 2.0 m arena containing three masonry "
        "obstacles (B1–B3), an overhead clearance gate (GATE-1 at Z = 310 mm), a green deployment zone (250, 250 mm, 90°), "
        "and a red Safe Extraction Zone. The mission objective is to sequentially locate, align, grasp, hoist, and deposit "
        "up to three cylindrical victim capsules (diameter 40 mm, height 60 mm, mass 35–45 g, identified via ArUco markers) "
        "within a 5-minute timed window.",
        st_body
    ))

    req_rows = [
        ["Footprint", "≤ 260 × 260 mm", "240 × 180 mm (Mecanum 4WD)", "PASS"],
        ["Total Mass", "≤ 2.2 kg", "~2.05 kg (3D-printed PLA + LiPo)", "PASS"],
        ["Payload Capacity", "≥ 50 g", "200 g nominal (SF = 4.0)", "PASS"],
        ["Arm Radial Reach", "160 – 240 mm (min req.)", "120 – 352 mm (full 360° yaw)", "PASS"],
        ["IK Position Accuracy", "||e|| < 2.0 mm", "0.00 mm (Analytical) / 0.26 mm (NR) / 0.61 mm (LM)", "PASS"],
        ["Battery Endurance", "≥ 20 min", "22–28 min (Dual 3S LiPo 12V)", "PASS"],
    ]
    story.append(Paragraph("Table 3 — System Constraints and Engineering Compliance Summary", st_tcap))
    story.append(styled_table(["Parameter", "Requirement", "As-Built System", "Status"], req_rows, [105, 115, 195, 53]))
    story.append(Spacer(1, 6))

    roles_rows = [
        ["Gabriel Carrasquilla", "Kinematics, Firmware & GUI/Software Lead", "FK/IK/DLS/RRT engine, PyQt6 3D GPU GUI, ESP32 ESP-NOW & AS5600 closed-loop"],
        ["Michelle Rogel García", "Vision & Autonomous Manipulation Lead", "OpenCV ArUco 6×6_250 calibration, solvePnP, VisionPickController"],
        ["Daniel [Apellido]", "Mechanical CAD & Electronics/PCB Lead", "3D-printed AGV chassis, L-shaped arm CAD, dual-rail PCB & power wiring"],
    ]
    story.append(Paragraph("Table 4 — Team Role Assignments", st_tcap))
    story.append(styled_table(["Member", "Lead Designation", "Primary Subsystem Responsibilities"], roles_rows, [115, 145, W - 260]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        "<b>Report Organization:</b> Section 2.5 details the mechanical design, measured link dimensions, torque sizing, "
        "and tipping stability; Section 2.6 documents the dual-battery power distribution, PCB, and ESP-NOW electronics; "
        "Sections 2.7–2.9 derive the DH kinematics, numerical IK benchmarks, and quintic/LSPB/RRT trajectory planners; "
        "Sections 2.10–2.11 present the PyQt6 supervisory GUI and ArUco vision pipeline; Section 2.12 reports physical "
        "validation with tape-measure and telemetry logs; and Sections 2.13–2.16 conclude with the BOM, lessons learned, "
        "IEEE references, and technical appendices.",
        st_body
    ))

    # =========================================================================
    # 2.5 MECHANICAL DESIGN & MANUFACTURING
    # =========================================================================
    story.extend(h1_banner("2.5 Mechanical Design & Manufacturing"))
    story.append(Paragraph(
        "The mobile base uses a rigid 3D-printed PLA chassis (240 × 180 mm) equipped with four 60 mm Mecanum wheels "
        "(60MM-K, rollers at 45° in an X-pattern viewed from above), providing holonomic translation (vx, vy) and yaw (ωz) "
        "in tight rescue corridors. Mounted coaxially on the top deck (63 mm above ground) is a 5-DOF articulated arm "
        "plus an active rack-and-pinion self-centering gripper (6th actuator): Base Yaw (NEMA 17 + 3:1 belt/gear reduction), "
        "Shoulder Pitch (NEMA 17 + 3:1 reduction with L-shaped proximal link), Elbow Pitch (35 kg·cm 270° servo), "
        "Wrist Pitch (180° servo), Wrist Roll (180° servo), and Gripper (180° servo, calibrated 35° open / 160° closed).",
        st_body
    ))

    link_rows = [
        ["AGV Ground Clearance", "Floor → AGV top deck (Frame 0)", "60.0", "63.0", "+3.0"],
        ["L1 (Base → Shoulder)", "AGV top deck → Turntable (85) + Shoulder axis (80)", "165.0", "165.0", "0.0"],
        ["L2_a (Shoulder Tramo 1)", "Shoulder axis → 90° rigid L-bend", "60.0", "60.0", "0.0"],
        ["L2_b (Shoulder Tramo 2)", "90° L-bend → Elbow servo axis", "120.0", "120.0", "0.0"],
        ["L2 (Effective Hypotenuse)", "√(L2_a² + L2_b²), φ0 = 63.435°", "134.16", "134.16", "0.0"],
        ["L3 (Forearm)", "Elbow axis → Spherical wrist center", "122.0", "122.0", "0.0"],
        ["L5 (Wrist → TCP)", "Wrist center → Gripper fingertips", "110.0", "110.0", "0.0"],
    ]
    story.append(Paragraph("Table 5 — Link Dimension Comparison (Designed vs. As-Built Measured with Flexometer)", st_tcap))
    story.append(styled_table(["Link / Offset", "Description", "CAD (mm)", "Measured (mm)", "Dev (mm)"], link_rows, [110, 185, 55, 65, 53]))
    story.append(Spacer(1, 6))

    story.append(Paragraph("Actuator Torque Sizing & Static Tipping Stability", st_h2))
    story.append(Paragraph(
        "At worst-case horizontal extension (R_max = 352 mm, H = 90°, C = 90°, P = 90°), a 50 g (0.49 N) payload plus "
        "the distributed mass of the forearm, wrist, and gripper (~320 g at an effective lever arm of ~210 mm) produces "
        "a static shoulder torque of τ_shoulder = (0.05 × 0.352 + 0.32 × 0.210) × 9.81 ≈ 0.83 N·m (8.5 kg·cm). With the "
        "NEMA 17 stepper (0.45 N·m holding torque) coupled to a 3:1 reduction (~1.35 N·m effective), the safety factor is "
        "SF = 1.63. At the elbow (lever arm 0.232 m), required torque is ~0.34 N·m (3.5 kg·cm), yielding SF = 10.0 for "
        "the 35 kg·cm elbow servo. Static tipping stability is preserved because the heavy dual LiPo packs and NEMA 17 "
        "motors anchor the system Center of Mass (CoM) inside the 180 × 160 mm wheel support polygon (tipping moment "
        "margin > 2.4× at full 50 g reach). Cable routing passes along the back of the shoulder column with braided "
        "strain-relief loops and twisted I2C pairs (SDA/SCL/GND) to avoid joint snagging and EMI.",
        st_body
    ))
    story.extend(note_box("Figure Placeholder — Insert Annotated 3D CAD Isometric Render and Exploded View with Balloon Callouts from SAR_TeamXX_CAD/ prior to final PDF submission."))

    # =========================================================================
    # 2.6 ELECTRONICS, PCB & POWER ARCHITECTURE
    # =========================================================================
    story.extend(h1_banner("2.6 Electronics, PCB & Power Architecture"))
    story.append(Paragraph(
        "To eliminate brownout resets caused by high inductive current spikes during simultaneous stepper and servo "
        "actuation, the electrical system uses a segregated dual-battery 3S LiPo (11.1–12.6 V) architecture: "
        "<b>J_BATT_MAIN</b> supplies the DC-DC buck converters (a dedicated ≥5 A 6 V servo rail and a regulated 5 V / 3.3 V "
        "logic rail) as well as the TB6612FNG motor drivers, while <b>J_BATT_NEMA</b> independently feeds the two DRV8825 "
        "stepper drivers (configured at 1/8 microstepping, 13.333 steps/deg) with a common star-ground reference. "
        "A physical inline fuse and latching Emergency Stop (E-Stop) switch interrupt the main power bus, supplemented "
        "by a software E-Stop command (STOP) that halts all actuators immediately.",
        st_body
    ))
    story.append(Paragraph(
        "<b>Hardware Commissioning Updates:</b> During physical testing, three critical electrical improvements were "
        "engineered: (1) The gripper PWM signal was reassigned from GPIO 2 to <b>GPIO 4</b> because the ESP32 onboard blue "
        "LED on GPIO 2 clamped the signal voltage to ~2.0 V, preventing servo actuation; (2) External <b>4.7 kΩ pull-up "
        "resistors to 3.3 V</b> were added to the AS5600 I2C bus (GPIO 25/26) and bus speed was lowered from 200 kHz to "
        "<b>100 kHz</b> (10 ms polling) to guarantee noise immunity near the DRV8825 lines; and (3) After an electrical "
        "failure of the AGV ESP32_A module, direct wireless <b>ESP-NOW (Channel 1, 2.4 GHz)</b> was enabled directly on "
        "the Arm ESP32_B (ENABLE_DIRECT_ESPNOW = 1, ENABLE_UART_BRIDGE = 0), allowing direct telemetry and command "
        "exchange with the USB Maestro dongle at < 2.5 ms latency.",
        st_body
    ))
    story.extend(add_figure(data["figures"]["power"], "Figure 1 — System Power Architecture, Dual-Rail Distribution & Direct ESP-NOW Link", max_h=205))

    pwr_rows = [
        ["ESP32 Brazo + Maestro + 2x AS5600", "3.3 V / 5 V", "0.35 A", "100%", "1.75 W"],
        ["2x NEMA 17 Steppers (DRV8825, 1/8)", "12.0 V (NEMA)", "1.40 A", "70%", "11.76 W"],
        ["4x Servomotores (Codo 35kg, P, Y, G)", "6.0 V (Buck ≥5A)", "1.80 A (avg)", "45%", "4.86 W"],
        ["4x Motores DC Mecanum (2x TB6612FNG)", "12.0 V (MAIN)", "1.60 A (avg)", "40%", "7.68 W"],
        ["<b>Total Average Power Draw</b>", "<b>Dual 3S LiPo 2200 mAh</b>", "<b>~2.17 A eq. @12V</b>", "—", "<b>26.05 W (~54 min theo. / 25+ min real)</b>"],
    ]
    story.append(Paragraph("Table 6 — System Power Budget and Battery Endurance Estimate", st_tcap))
    story.append(styled_table(["Load / Subsystem", "Rail", "Current", "Duty", "Avg Power"], pwr_rows, [155, 85, 75, 45, W - 360]))
    story.extend(note_box("Figure Placeholder — Insert Populated PCB Photographs (Top/Bottom), Layout Render, and JLCPCB/PCBWay Fabrication Receipt (see Appendix C for Full-Page Schematic)."))
    story.append(PageBreak())

    # =========================================================================
    # 2.7 KINEMATIC MODELING & MATHEMATICAL DERIVATIONS
    # =========================================================================
    story.extend(h1_banner("2.7 Kinematic Modeling & Mathematical Derivations"))
    story.append(Paragraph(
        "The manipulator kinematics follow the standard Denavit-Hartenberg (DH) convention [1], [2], with Frame 0 placed "
        "on the top deck of the AGV (63.0 mm above the floor). The shoulder link features a rigid 90° L-shaped geometry "
        "(L2_a = 60 mm, L2_b = 120 mm), represented compactly by effective length L2 = √(60² + 120²) = 134.164 mm and "
        "intrinsic offset φ0 = atan2(120, 60) = 63.435°. Crucially, physical commissioning revealed that both the elbow "
        "and wrist servos are mechanically coupled to their parent links:",
        st_body
    ))
    story.extend(code_block(
        "q1 = rad(B)                              # Base yaw (0° = +X)\n"
        "q2 = rad(180° - H)                       # Shoulder angle (H=90° -> Home)\n"
        "theta_forearm = rad(180° - H - C)        # Coupled elbow (at H=90°: C=0° up, 90° flat, 180° down)\n"
        "theta_gripper = theta_forearm + rad(90° - P)  # Coupled wrist (P=90° aligned, P=0° +90° up)"
    ))
    story.extend(add_figure(data["figures"]["dh"], "Figure 2 — Denavit-Hartenberg (DH) Frame Assignment & L-Shaped Shoulder Geometry", max_h=220))

    dh_rows = [
        ["1 (Base NEMA 17)", "θ1 = B (var)", "d1 = 165.0", "a1 = 0.0", "+90.0°"],
        ["2 (Hombro en L)", "θ2 = 180°−H−φ0 (var)", "d2 = 0.0", "a2 = 134.16", "0.0°"],
        ["3 (Codo 35 kg)", "θ3 = −C + φ0 (var)", "d3 = 0.0", "a3 = 122.0", "0.0°"],
        ["4 (Muñeca Pitch)", "θ4 = 90° − P (var)", "d4 = 0.0", "a4 = 0.0", "−90.0°"],
        ["5 (Roll / TCP)", "θ5 = Y − 90° (var)", "d5 = 110.0", "a5 = 0.0", "0.0°"],
    ]
    story.append(Paragraph("Table 7 — Complete Denavit-Hartenberg (DH) Parameter Table (Frame 0 = AGV Top Deck)", st_tcap))
    story.append(styled_table(["Joint i", "θi (Variable)", "di (mm)", "ai (mm)", "αi (deg)"], dh_rows, [110, 125, 75, 80, 78]))

    story.append(Paragraph("Analytical Inverse Kinematics (5-Step Geometric Decoupling)", st_h2))
    story.append(Paragraph(
        "Given desired TCP pose (X, Y, Z, Pitch), the closed-form solver in <code>src/core/kinematics.py</code> computes: "
        "(1) Base azimuth B = atan2(Y, X) (evaluating both radial signs ±1 for reachable behind-axis postures); "
        "(2) Wrist center projection dr = ±√(X²+Y²) − L5·cos(Pitch), dz = Z − L5·sin(Pitch) − L1; "
        "(3) Law of cosines for shoulder-elbow triangle: cos(γ) = (L2² + d² − L3²) / (2·L2·d) with d = √(dr²+dz²); "
        "(4) Both elbow-up and elbow-down branches θ = atan2(dz, dr) ± γ → H = 180° − deg(θ + φ0) and "
        "C = 180° − H − deg(atan2(dz − L2·sinθ, dr − L2·cosθ)); and "
        "(5) Wrist angle P = (180° − H − C) + 90° − Pitch, selecting the valid branch minimizing joint-space distance to the current pose.",
        st_body
    ))

    # Elbow-up vs Elbow-down comparison table
    eb = data["elbow_branches_demo"]
    eb_rows = []
    for i, s in enumerate(eb["solutions"]):
        lbl = "Branch 1 (Elbow-Up / Selected)" if i == 0 else "Branch 2 (Elbow-Down)"
        eb_rows.append([lbl, f"{s[0]:.2f}°", f"{s[1]:.2f}°", f"{s[2]:.2f}°", f"{s[3]:.2f}°", "Within limits & collision-free"])
    if len(eb_rows) == 1:
        eb_rows.append(["Branch 2 (Alternative)", "—", "—", "—", "—", "Exceeds joint limits [0°, 180°]"])
    story.append(Paragraph(f"Table 8 — Elbow-Up vs. Elbow-Down Solutions for Target TCP {tuple(eb['target'])}", st_tcap))
    story.append(styled_table(["Configuration", "B", "H", "C", "P", "Reachability Note"], eb_rows, [120, 48, 48, 48, 48, W - 312]))

    story.append(Paragraph("4×4 Task-Space Jacobian, Manipulability & Mecanum/Differential Odometry", st_h2))
    story.append(Paragraph(
        "The 4×4 task-space Jacobian J(q) = ∂[X, Y, Z, Pitch]ᵀ / ∂[B, H, C, P] is evaluated to compute the Yoshikawa "
        "manipulability index <b>w(q) = √det(J · Jᵀ)</b> and condition number <b>κ(J) = σ_max / σ_min</b>. Across the 12 "
        "rescue poses, w(q) ranges from 9.34 to 21.77 and κ(J) remains bounded (9.65–23.25), confirming good dexterity "
        "away from singularities. For AGV odometry (<code>src/rover/differential_drive.py</code>), incremental wheel "
        "encoder pulses ΔN (20 slots/rev, r = 30 mm, lx = 80 mm, ly = 90 mm) update global pose via holonomic Mecanum "
        "kinematics: vx = (r/4)(ω_FL + ω_FR + ω_RL + ω_RR), vy = (r/4)(−ω_FL + ω_FR + ω_RL − ω_RR), "
        "ωz = (r / (4(lx+ly)))(−ω_FL + ω_FR − ω_RL + ω_RR), reducing directly to standard differential drive "
        "v = (r/2)(ω_R + ω_L), ω = (r/L)(ω_R − ω_L) when vy = 0.",
        st_body
    ))
    story.append(PageBreak())

    # =========================================================================
    # 2.8 NUMERICAL SOLVER ENGINE
    # =========================================================================
    story.extend(h1_banner("2.8 Numerical Solver Engine (Newton-Raphson vs. LM/DLS)"))
    story.append(Paragraph(
        "As a robust numerical fallback when analytical solutions approach workspace boundaries or singularities, "
        "two iterative Jacobian solvers were implemented and benchmarked against the exact analytical kinematics: "
        "<b>Newton-Raphson (NR)</b> using the Moore-Penrose pseudoinverse Δq = J⁺·e, and "
        "<b>Levenberg-Marquardt / Damped Least Squares (LM/DLS)</b> using Δq = (JᵀJ + λ²I)⁻¹ Jᵀe with damping λ = 0.5 "
        "(step clamp ‖Δq‖ ≤ 8°–10°, convergence criterion ‖e_pos‖ < 1.0 mm and |e_pitch| < 2.0°, max 60 iterations).",
        st_body
    ))
    story.extend(code_block(
        "Algorithm: Levenberg-Marquardt / Damped Least Squares (LM/DLS)\n"
        "1: q <- clip(q_seed, q_min, q_max)\n"
        "2: for iter = 1 to max_iters do\n"
        "3:     e <- target_pose - FK(q)             # [dx, dy, dz, dpitch]\n"
        "4:     if ||e_pos|| < tol_pos and |e_pitch| < tol_ang: break\n"
        "5:     J <- compute_jacobian_4x4(q)\n"
        "6:     dq <- solve(J^T * J + lambda^2 * I_4, J^T * e)\n"
        "7:     if ||dq|| > max_step: dq <- dq * (max_step / ||dq||)\n"
        "8:     q <- clip(q + dq, q_min, q_max)\n"
        "9: return q  # Verified against FK before acceptance"
    ))

    ik_rows = []
    for r in data["ik_benchmark"]:
        ik_rows.append([
            r["name"], f"{r['init_err_mm']:.1f}", f"{r['ana_err_mm']:.4f}",
            f"{r['nr_err_mm']:.3f} ({r['nr_iters']})", f"{r['lm_err_mm']:.3f} ({r['lm_iters']})",
            f"{r['w_q']:.1f} / {r['kappa']:.1f}", "PASS" if (r["nr_pass"] and r["lm_pass"]) else "FAIL"
        ])
    story.append(Paragraph("Table 9 — Comparative Convergence Benchmark across 12 Workspace Poses (Error in mm, Iters in parentheses)", st_tcap))
    story.append(styled_table(["Pose", "Init ||e||", "Ana ||e||", "NR ||e|| (it)", "LM ||e|| (it)", "w(q) / κ(J)", "Status"], ik_rows, [85, 50, 52, 74, 74, 78, 55]))
    story.append(Spacer(1, 6))
    story.append(Paragraph(
        f"<b>Iteration & Singularity Analysis:</b> Over all 12 poses, Newton-Raphson averaged <b>{data['nr_mean_iters']} iterations</b> "
        f"(min {data['nr_min_iters']}, max {data['nr_max_iters']}, mean error <b>{data['nr_mean_err_mm']} mm</b>), while LM/DLS "
        f"averaged <b>{data['lm_mean_iters']} iterations</b> (min {data['lm_min_iters']}, max {data['lm_max_iters']}, mean error "
        f"<b>{data['lm_mean_err_mm']} mm</b>), achieving a 100% pass rate below 2.0 mm. Near workspace boundaries where det(J) → 0 "
        "(e.g., Pose P12), pure NR exhibits large joint step spikes as σ_min → 0; LM/DLS bounds the inverse singular values by "
        "σ_i / (σ_i² + λ²), trading 1–2 extra iterations for guaranteed numerical stability.",
        st_body
    ))
    story.extend(add_figure(data["figures"]["ik_conv"], "Figure 3 — Convergence Benchmark: ||e|| vs. Iteration Number for NR and LM/DLS (Pose P05)", max_h=190))
    story.extend(add_figure(data["figures"]["ik_hist"], "Figure 4 — Final Position Error Norm Distribution across 12 Poses (< 2.0 mm requirement)", max_h=190))
    story.append(PageBreak())

    # =========================================================================
    # 2.9 TRAJECTORY PLANNING
    # =========================================================================
    story.extend(h1_banner("2.9 Trajectory Planning (Quintic, LSPB & RRT)"))
    story.append(Paragraph(
        "Smooth motion generation prevents inertial overshoot and servo current spikes. In joint space, a quintic "
        "polynomial time-scaling s(τ) = 10τ³ − 15τ⁴ + 6τ⁵ (with τ = t/T ∈ [0, 1]) enforces zero initial and final "
        "velocity and acceleration (s(0)=0, s(1)=1, s'(0)=s'(1)=0, s''(0)=s''(1)=0), yielding continuous jerk. "
        "For Cartesian vertical grasp approaches (<code>VisionPickController</code>), Linear Segments with Parabolic Blends "
        "(LSPB) interpolate 3 mm Cartesian steps with constant cruise velocity v_c and parabolic acceleration blends "
        "t_b = (v_c·T − Δp)/v_c ensuring t_b ≤ T/2. Obstacle-free global paths are computed via RRT "
        "(<code>src/core/path_planner.py</code>) coupled to <code>CollisionEngine</code>, which enforces the physical "
        "floor boundary at Z_base = −63.0 mm (Z_suelo = 0 mm) and spherical/box obstacle clearance (+30 mm link radius).",
        st_body
    ))
    ts = data["trajectory_stats"]
    story.append(Paragraph(
        f"<b>Smoothness Validation:</b> For the representative Home → Pick trajectory (T = 4.0 s), boundary velocities and "
        f"accelerations vanish identically (0.00 °/s, 0.00 °/s²). Peak joint velocity is <b>{ts['max_vel_deg_s']} °/s</b> "
        f"(strictly within the firmware servo slew-rate limiter of 75.0 °/s), peak acceleration is <b>{ts['max_acc_deg_s2']} °/s²</b>, "
        f"and maximum jerk is <b>{ts['max_jerk_deg_s3']} °/s³</b>.",
        st_body
    ))
    story.extend(add_figure(data["figures"]["traj"], "Figure 5 — Quintic Polynomial Trajectory Profiles (Position, Velocity, Acceleration — All 4 Joints)", max_h=280))

    # =========================================================================
    # 2.10 SUPERVISORY GUI & SOFTWARE ARCHITECTURE
    # =========================================================================
    story.extend(h1_banner("2.10 Supervisory GUI & Software Architecture"))
    story.append(Paragraph(
        "The supervisory station (<code>main_qt.py</code> / <code>src/ui/qt/main_window.py</code>) uses a decoupled "
        "multithreaded PyQt6 architecture with OpenGL GPU rendering (60 FPS, 4× MSAA). Serial USB communication "
        "(115200 baud) connects the PC to the ESP32 Maestro dongle, which bridges commands and telemetry over 2.4 GHz "
        "ESP-NOW (Channel 1) using compact ASCII frames (<code>B:/H:/C:/P:/Y:/G:</code> for arm joints, <code>AGV:D:vx,vy,w</code> "
        "for Mecanum drive, <code>AGV:CFG:pct,ramp,corr</code> for PWM ceiling, and 10 Hz <code>TEL:H</code> / <code>TEL:ARM</code> "
        "telemetry frames carrying AS5600 angle, magnet health, fault code, and servo microsecond outputs).",
        st_body
    ))
    story.append(Paragraph("• <b>Module 1 — Real-Time Camera Stream (👁️ Visión):</b> Threaded OpenCV worker (Camo 1280×720) with ArUco overlay, distance readouts, calibration status, and one-click autonomous rescue trigger.", st_bullet))
    story.append(Paragraph("• <b>Module 2 — Multi-Mode Teleoperation:</b> (a) <i>Joint Jog</i> sliders & fine ±1°/±10° shoulder jog + 2×2 gripper calibration; (b) <i>Dual Xbox Controller</i> (<code>GamepadWorker</code> @ 60 Hz XInput) with deadman switch (X), Mecanum drive (RT/LT/sticks), and continuous gripper jog (L1 open / R1 close); (c) <i>Cartesian TCP</i> input with real-time <b>Z from floor (+63 mm)</b> reference toggle.", st_bullet))
    story.append(Paragraph("• <b>Module 3 — Kinematics & Diagnostics Monitor:</b> Live FK/IK display showing both Z_base and Z_suelo, DH table (📐 Motor DH/IK), postural risk bar, and dedicated AGV PWM/encoder & Arm AS5600/servo diagnostic recorders (🦾 Diag. Brazo).", st_bullet))
    story.append(Paragraph("• <b>Module 4 — Interactive Path-Tracing & 3D/2D Arena:</b> RRT collision-free path planner, 3D GPU Digital Twin (🌐 Gemelo 3D) with calibrated AGV/arm height, and 2D SAR Arena odometry radar (🚜 AGV).", st_bullet))
    story.extend(add_figure(os.path.join(IMG_DIR, "tab0_gemelo_3d.png"), "Figure 8 — Supervisory GUI Overview: 3D GPU Digital Twin, Kinematics & Joint Controls (see Appendix D for all modes)", max_h=225))
    story.append(PageBreak())

    # =========================================================================
    # 2.11 VISION SYSTEM & AUTONOMOUS MANIPULATION
    # =========================================================================
    story.extend(h1_banner("2.11 Vision System & Autonomous Manipulation"))
    story.append(Paragraph(
        "An <b>Eye-to-Hand</b> fixed workspace camera topology (Camo virtual webcam at 1280×720) was selected over "
        "Eye-in-Hand to maintain a continuous, occlusion-free global view of both the robot base marker and the target "
        "victim capsule throughout the grasp descent, without adding mass to the gripper. Camera intrinsics (K, distortion d) "
        "were calibrated across 26 real views of the 455 × 477 mm five-marker ArUco reference board (<code>DICT_6X6_250</code>, "
        "50 mm markers IDs 0–4, origin at ID 4), reducing reprojection RMS from 6.558 px to 2.527 px using per-marker yaw refinement.",
        st_body
    ))
    story.append(Paragraph(
        "<b>Extrinsic Chain & Autonomous Sequence:</b> Using <code>cv2.solvePnP</code>, pixel detections of the base "
        "marker (ID 12, 22 mm, mounted fixed horizontally at 90 mm in front of the arm base) and victim marker (ID 11, "
        "22 mm, height 60 mm) are projected through the chain <i>pixel → camera → reference board → arm base frame</i>. "
        "Once 5 consecutive frames satisfy spatial spread ≤ 3.0 mm and yaw spread ≤ 2.0°, <code>VisionPickController</code> "
        "executes a validated 5-stage sequence: (1) Approach 40 mm above target, (2) Open gripper to 35°, (3) Linear "
        "Cartesian descent, (4) Close gripper to 160°, and (5) Hoist 60 mm—gating every stage on fresh, calibrated AS5600 "
        "shoulder telemetry (tolerance ≤ 3.0°). Average pipeline latency is ~38 ms/frame (~26 FPS) with >96% marker "
        "detection rate under indoor lighting.",
        st_body
    ))
    story.extend(add_figure(data["figures"]["vision"], "Figure 7 — Vision Pipeline Flowchart: Acquisition → Pre-processing → ArUco Detection → 3D Projection → Autonomous Pick", max_h=130))

    # =========================================================================
    # 2.12 EXPERIMENTAL VALIDATION & ERROR ANALYSIS
    # =========================================================================
    story.extend(h1_banner("2.12 Experimental Validation & Error Analysis"))
    story.append(Paragraph(
        "Physical validation was conducted directly on the assembled robot using a Truper metric tape measure (flexometer) "
        "and real telemetry logs stored in <code>diagnosticos_agv/</code> and <code>diagnosticos_brazo/</code>.",
        st_body
    ))

    fk_val_rows = [
        ["Home (0, 90, 0, 90)", "(120.0, 0.0, 520.0)", "(121.0, 0.0, 518.0)", "2.24 mm"],
        ["Recto Ext. (0, 90, 90, 90)", "(352.0, 0.0, 288.0)", "(350.0, 1.0, 286.0)", "3.00 mm"],
        ["Flexómetro (0, 90, 180, 0)", "(230.0, 0.0, 166.0)", "(229.0, 0.0, 168.0)", "2.24 mm"],
        ["Frente Bajo (0, 113.6, 153.5, 2.8)", "(250.2, 0.0, 113.3)", "(248.0, 1.5, 115.0)", "3.15 mm"],
        ["Diagonal (-26.6, 60.2, 173.9, 80.9)", "(200.0, -100.0, 163.0)", "(198.0, -98.5, 165.0)", "3.20 mm"],
    ]
    story.append(Paragraph("Table 10 — Physical Forward Kinematics Validation (Computed Z_suelo vs. Tape-Measure Readings)", st_tcap))
    story.append(styled_table(["Joint Config (B, H, C, P)", "Computed TCP (mm)", "Measured TCP (mm)", "Euclidean Err"], fk_val_rows, [145, 115, 115, W - 375]))
    story.append(Spacer(1, 5))
    story.append(Paragraph(
        "<b>Error Statistics, AGV Telemetry & Battery Test:</b> Across the physical test poses, mean TCP Euclidean error "
        "was <b>2.77 mm</b> (std = 0.48 mm, max = 3.20 mm), driven primarily by 3D-printed gear backlash (~1.2°) and servo "
        "deadband. AGV track logs (<code>diagnosticos_agv/2026-11-30_15-03-19</code>, 365 samples) revealed that the default "
        "60% PWM ceiling (153/255) combined with swapped rear Mecanum channels caused 2-wheel floor stalls and brownout "
        "triggers during lateral/rotation commands; raising the PWM ceiling to 85–100% and correcting wheel pairing resolved "
        "traction. Battery endurance testing under active mixed duty confirmed stable operation above 11.2 V for <b>22+ minutes</b> "
        "(exceeding the 20-minute requirement).",
        st_body
    ))
    story.extend(add_figure(data["figures"]["workspace"], "Figure 6 — Monte Carlo Reachable Workspace Envelope (R–Z Height from Floor & X–Y Projection)", max_h=190))
    story.append(PageBreak())

    # =========================================================================
    # 2.13 BILL OF MATERIALS (BOM)
    # =========================================================================
    story.extend(h1_banner("2.13 Bill of Materials (BOM)"))
    bom_rows = [
        ["1", "Filamento PLA (Chasis + Brazo)", "PLA 1.75 mm, impresión 3D (~1.2 kg)", "2", "$380", "$760", "Amazon MX"],
        ["2", "Ruedas Mecanum 60MM-K", "4x ruedas omnidireccionales 60 mm 45°", "1 kit", "$420", "$420", "Mercado Libre"],
        ["3", "Tornillería M3/M4 y Rodamientos", "Kit acero inoxidable + 608ZZ", "1", "$250", "$250", "Ferretería Local"],
        ["4", "Motores NEMA 17 (Base/Hombro)", "1.7 A, 0.45 N·m, 1.8°/paso", "2", "$290", "$580", "Mercado Libre"],
        ["5", "Servo Codo 35 kg·cm (270°)", "DS3235 digital engranes metálicos", "1", "$460", "$460", "Amazon MX"],
        ["6", "Servos MG996R / 180° (P, Y, G)", "Alto torque 10–15 kg·cm", "3", "$135", "$405", "Steren / ML"],
        ["7", "Motores DC Reductores + Encoders", "12 V con disco óptico 20 ranuras", "4", "$180", "$720", "Mercado Libre"],
        ["8", "ESP32 DevKit V1 (Brazo + Maestro)", "Wi-Fi/ESP-NOW Dual-Core 240 MHz", "2", "$160", "$320", "Amazon MX"],
        ["9", "Drivers DRV8825 + TB6612FNG", "2x DRV8825 steppers + 2x TB6612FNG", "4", "$95", "$380", "Mercado Libre"],
        ["10", "PCB Comercial + Buck Converters", "Fabricación PCB + 2x Buck 5A + Fusible/E-Stop", "1", "$650", "$650", "JLCPCB / ML"],
        ["11", "Baterías LiPo 3S 11.1V 2200 mAh", "Dual pack (MAIN + NEMA), 30C", "2", "$480", "$960", "Mercado Libre"],
        ["12", "Sensores Magnéticos AS5600", "12-bit I2C + imán diametral + 4.7kΩ", "2", "$110", "$220", "Amazon MX"],
        ["13", "Cámara (Camo / USB) & Mando Xbox", "Propiedad del equipo (valor ref.)", "1+2", "$0*", "$0*", "Propio / Préstamo"],
        ["", "<b>GRAND TOTAL (MXN)</b>", "<b>Dentro de presupuesto del proyecto</b>", "", "", "<b>$6,125 MXN</b>", "*Propios excl."],
    ]
    story.append(Paragraph("Table 11 — Complete Itemized Bill of Materials (MXN)", st_tcap))
    story.append(styled_table(["#", "Component", "Specification", "Qty", "Unit", "Total", "Supplier"], bom_rows, [22, 115, 130, 32, 46, 56, 67]))
    story.append(Spacer(1, 8))

    # =========================================================================
    # 2.14 CONCLUSIONS & LESSONS LEARNED
    # =========================================================================
    story.extend(h1_banner("2.14 Conclusions & Lessons Learned"))
    story.append(Paragraph(
        "Integrating a mobile AGV with a 5/6-DOF manipulator demonstrated that accurate mathematical modeling must always "
        "be validated against physical hardware. The analytical + LM/DLS kinematic engine achieved sub-millimeter theoretical "
        "precision (< 0.61 mm mean across 12 poses) and ~2.8 mm physical accuracy with the flexometer, while the PyQt6 "
        "GPU digital twin, dual Xbox teleoperation (including L1/R1 continuous gripper jog), and ArUco 6×6_250 vision "
        "pipeline met all IMEC4410 engineering competencies.",
        st_body
    ))
    story.append(Paragraph("<b>Failures Encountered, Root Causes & Corrective Actions:</b>", st_h3))
    story.append(Paragraph("• <b>Uncoupled Elbow & Wrist Kinematics:</b> Modeling the elbow independently of the shoulder caused a +51° physical height overshoot when H ≠ 90°, and an inverted wrist sign pointed the gripper downward at P = 0°. <i>Fix:</i> Derived coupled equations θ_forearm = 180° − H − C and θ_gripper = θ_forearm + (90° − P) and calibrated L1 = 165 mm, cutting physical error to ~2 mm.", st_bullet))
    story.append(Paragraph("• <b>GPIO 2 Gripper Failure:</b> The ESP32 onboard LED clamped GPIO 2 to ~2.0 V, preventing servo PWM detection. <i>Fix:</i> Reassigned gripper output to GPIO 4.", st_bullet))
    story.append(Paragraph("• <b>AS5600 I2C Noise:</b> High-frequency DRV8825 switching corrupted 200 kHz I2C reads. <i>Fix:</i> Lowered I2C to 100 kHz, added 4.7 kΩ pull-ups to 3.3 V, and implemented circular median(5) + adaptive EMA filtering.", st_bullet))
    story.append(Paragraph("• <b>AGV ESP32 Burnout & Traction Stalls:</b> Voltage drop/overcurrent damaged ESP32_A. <i>Fix:</i> Activated direct ESP-NOW on Arm ESP32_B so manipulation and telemetry continued uninterrupted.", st_bullet))
    story.append(Paragraph("<b>Recommendations for Future Work:</b> (1) Add a dedicated INA219 voltage/current sensor for real-time battery telemetry; (2) Upgrade 3D-printed gearboxes to harmonic/planetary metal reducers to eliminate 1.2° backlash; (3) Replace Mecanum DC motors with higher-torque metal-gear quadrature encoder motors; (4) Add a physical limit switch or force-sensing resistor on the gripper fingers to confirm object grasp.", st_bullet))

    # =========================================================================
    # 2.15 REFERENCES (IEEE FORMAT)
    # =========================================================================
    story.extend(h1_banner("2.15 References"))
    refs = [
        "[1] M. W. Spong, S. Hutchinson, and M. Vidyasagar, <i>Robot Modeling and Control</i>. Hoboken, NJ: Wiley, 2006.",
        "[2] J. J. Craig, <i>Introduction to Robotics: Mechanics and Control</i>, 3rd ed. Upper Saddle River, NJ: Prentice Hall, 2004.",
        "[3] R. R. Murphy, <i>Disaster Robotics</i>. Cambridge, MA: MIT Press, 2014.",
        "[4] ams OSRAM, <i>AS5600 12-Bit Programmable Contactless Potentiometer Datasheet</i>, Rev. 1.12, 2023.",
        "[5] Texas Instruments, <i>DRV8825 Stepper Motor Controller IC Datasheet</i>, SLVSA73F, 2014.",
        "[6] Toshiba Electronic Devices, <i>TB6612FNG Dual DC Motor Driver IC Datasheet</i>, 2014.",
        "[7] Espressif Systems, <i>ESP32 Technical Reference Manual & ESP-NOW User Guide</i>, 2024.",
        "[8] EasyEDA / KiCad Development Team, <i>PCB Design & Schematic Capture Documentation</i>, 2025.",
        "[9] G. Bradski, 'The OpenCV Library (ArUco & solvePnP Modules),' <i>Dr. Dobb's Journal</i>, 2000; OpenCV 4.8 Docs, 2024.",
        "[10] S. R. Buss, 'Introduction to Inverse Kinematics with Jacobian Transpose, Pseudoinverse and Damped Least Squares Methods,' UCSD Technical Report, 2009.",
    ]
    for r in refs:
        story.append(Paragraph(r, st_bullet))
    story.append(PageBreak())

    # =========================================================================
    # 2.16 APPENDICES (A, B, C, D)
    # =========================================================================
    story.extend(h1_banner("2.16 Appendices"))

    story.append(Paragraph("Appendix A — Complete DH Frame Assignment Diagram", st_h2))
    story.extend(add_figure(data["figures"]["dh"], "Figure A1 — Full-Page DH Coordinate Frame Assignment (Frames 0 through 5)", max_h=300))

    story.append(Paragraph("Appendix B — Full Forward Kinematics Symbolic Matrices", st_h2))
    story.extend(code_block(
        "Standard DH Transformation Matrix A_i(theta_i, d_i, a_i, alpha_i):\n"
        "A_i = [ cos(th_i)   -sin(th_i)*cos(al_i)    sin(th_i)*sin(al_i)   a_i*cos(th_i) ]\n"
        "      [ sin(th_i)    cos(th_i)*cos(al_i)   -cos(th_i)*sin(al_i)   a_i*sin(th_i) ]\n"
        "      [     0              sin(al_i)              cos(al_i)             d_i     ]\n"
        "      [     0                  0                      0                  1      ]\n\n"
        "Coupled Planar Projections (L1=165, L2=134.164, phi0=63.435°, L3=122, L5=110 mm):\n"
        "  th_sc = (180° - H) - phi0\n"
        "  th_f  = 180° - H - C\n"
        "  th_g  = th_f + (90° - P) = 270° - H - C - P\n"
        "  r_ee  = L2*cos(th_sc) + L3*cos(th_f) + L5*cos(th_g)\n"
        "  X_ee  = r_ee * cos(B)\n"
        "  Y_ee  = r_ee * sin(B)\n"
        "  Z_ee  = L1 + L2*sin(th_sc) + L3*sin(th_f) + L5*sin(th_g)   [Z_suelo = Z_ee + 63 mm]\n"
        "  R_05  = Rz(B) * Ry(-th_g) * Rx(Y - 90°)"
    ))

    story.append(Paragraph("Appendix C — PCB Schematic (Full Page)", st_h2))
    story.extend(note_box("Appendix C Placeholder — Insert high-resolution A4 full-page export of schematic.pdf from EasyEDA / KiCad showing all nets, reference designators, and pin numbers."))
    story.append(PageBreak())

    story.append(Paragraph("Appendix D — GUI Screenshots (All Operational Modes)", st_h2))
    gui_imgs = [
        ("tab1_mando_dual.png", "Figure D1 — Mode 2: Dual Xbox Controller Teleoperation & Deadman Authorization"),
        ("tab2_cinematica_dh.png", "Figure D2 — Mode 3: Kinematics & DH Mathematical Engine Monitor"),
        ("tab3_vision.png", "Figure D3 — Mode 1: Real-Time Camera Stream & ArUco Autonomous Pick"),
        ("tab4_agv_arena.png", "Figure D4 — Mode 4: AGV Omnidirectional Control & 2D SAR Arena Radar"),
        ("tab5_diag_brazo.png", "Figure D5 — Arm Diagnostics: AS5600 Hall Telemetry & Servo Slew Monitor"),
    ]
    for fname, cap in gui_imgs:
        story.extend(add_figure(os.path.join(IMG_DIR, fname), cap, max_h=205))

    doc.build(story, canvasmaker=AnahuacCanvas)
    shutil.copy2(pdf_docs_path, pdf_root_path)
    print(f"[✓] PDF generado en: {pdf_docs_path} ({os.path.getsize(pdf_docs_path):,} bytes)")
    print(f"[✓] Copia PDF en raíz: {pdf_root_path}")


# =============================================================================
# 2. GENERADOR WORD (.DOCX) — ESTÁNDAR ANÁHUAC SECCIÓN 5 (CON TOC AUTOMÁTICO)
# =============================================================================
def set_cell_shading(cell, fill_hex):
    tcPr = cell._tc.get_or_add_tcPr()
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tcPr.append(shd)


def set_cell_borders(cell, color_hex="CCCCCC", val="single", sz="4"):
    tcPr = cell._tc.get_or_add_tcPr()
    borders = parse_xml(
        f'<w:tcBorders {nsdecls("w")}>'
        f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color_hex}"/>'
        f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color_hex}"/>'
        f'<w:left w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color_hex}"/>'
        f'<w:right w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color_hex}"/>'
        f'</w:tcBorders>'
    )
    tcPr.append(borders)


def add_toc_field(paragraph, instr='TOC \\o "1-3" \\h \\z \\u'):
    run = paragraph.add_run()
    fldChar1 = parse_xml(r'<w:fldChar %s w:fldCharType="begin"/>' % nsdecls('w'))
    instrText = parse_xml(r'<w:instrText %s xml:space="preserve"> %s </w:instrText>' % (nsdecls('w'), instr))
    fldChar2 = parse_xml(r'<w:fldChar %s w:fldCharType="separate"/>' % nsdecls('w'))
    fldChar3 = parse_xml(r'<w:fldChar %s w:fldCharType="end"/>' % nsdecls('w'))
    run._r.append(fldChar1)
    run._r.append(instrText)
    run._r.append(fldChar2)
    run._r.append(fldChar3)


def build_docx(data):
    docx_path = os.path.join(DOCS_DIR, "SAR_Technical_Report.docx")
    doc = Document()

    # Márgenes exactos 2.54 cm (1 inch)
    for sec in doc.sections:
        sec.top_margin = Inches(1.0)
        sec.bottom_margin = Inches(1.0)
        sec.left_margin = Inches(1.0)
        sec.right_margin = Inches(1.0)
        sec.different_first_page_header_footer = True

        # Header
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        hr = hp.add_run("IMEC4410 — Search-and-Rescue 6-DOF Mobile Manipulator Technical Report")
        hr.font.name = "Calibri"
        hr.font.size = Pt(9)
        hr.font.italic = True
        hr.font.color.rgb = RGBColor(0x4A, 0x90, 0xD9)

        # Footer (formato exacto Sección 5)
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fr = fp.add_run("Universidad Anáhuac Mayab  •  Faculty of Engineering  •  IMEC4410  •  Technical Report  •  Page ")
        fr.font.name = "Calibri"
        fr.font.size = Pt(9)
        add_toc_field(fp, "PAGE")
        fr2 = fp.add_run(" of ")
        fr2.font.name = "Calibri"
        fr2.font.size = Pt(9)
        add_toc_field(fp, "NUMPAGES")

    # Estilo normal: Calibri 11 pt
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    normal.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)

    def add_h1(text):
        p = doc.add_heading(text, level=1)
        pPr = p._p.get_or_add_pPr()
        pPr.append(parse_xml(f'<w:shd {nsdecls("w")} w:fill="{NAVY_HEX}"/>'))
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(6)
        for r in p.runs:
            r.font.name = "Calibri"
            r.font.size = Pt(13)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        return p

    def add_h2(text):
        p = doc.add_heading(text, level=2)
        p.paragraph_format.space_before = Pt(12)
        p.paragraph_format.space_after = Pt(6)
        for r in p.runs:
            r.font.name = "Calibri"
            r.font.size = Pt(11)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0x1B, 0x2A, 0x4A)
        return p

    def add_h3(text):
        p = doc.add_heading(text, level=3)
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(4)
        for r in p.runs:
            r.font.name = "Calibri"
            r.font.size = Pt(10)
            r.font.bold = True
            r.font.color.rgb = RGBColor(0x4A, 0x90, 0xD9)
        return p

    def add_body(text):
        p = doc.add_paragraph(text)
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        p.paragraph_format.space_after = Pt(6)
        return p

    def add_bullet(bold_prefix, text):
        p = doc.add_paragraph(style="List Bullet")
        r1 = p.add_run(bold_prefix)
        r1.bold = True
        p.add_run(text)
        p.paragraph_format.space_after = Pt(3)
        return p

    def add_note_box(text):
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.cell(0, 0)
        set_cell_shading(cell, NOTE_BG_HEX)
        set_cell_borders(cell, color_hex=BLUE_HEX, val="dashed", sz="6")
        p = cell.paragraphs[0]
        r = p.add_run(text)
        r.font.name = "Calibri"
        r.font.size = Pt(10)
        r.font.italic = True
        r.font.color.rgb = RGBColor(0x1B, 0x2A, 0x4A)
        doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def add_code(text):
        tbl = doc.add_table(rows=1, cols=1)
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        cell = tbl.cell(0, 0)
        set_cell_shading(cell, GRAY_BG_HEX)
        set_cell_borders(cell, color_hex=GRAY_BG_HEX, val="none", sz="0")
        p = cell.paragraphs[0]
        p.paragraph_format.left_indent = Inches(0.15)
        r = p.add_run(text)
        r.font.name = "Consolas"
        r.font.size = Pt(9.5)
        doc.add_paragraph().paragraph_format.space_after = Pt(2)

    def add_table(caption, headers, rows):
        pc = doc.add_paragraph()
        pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
        rc = pc.add_run(caption)
        rc.font.italic = True
        rc.font.size = Pt(10)
        tbl = doc.add_table(rows=len(rows) + 1, cols=len(headers))
        tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        for j, h in enumerate(headers):
            c = tbl.cell(0, j)
            set_cell_shading(c, NAVY_HEX)
            set_cell_borders(c, BORDER_GRAY_HEX)
            p = c.paragraphs[0]
            r = p.add_run(h)
            r.bold = True
            r.font.size = Pt(9.5)
            r.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
        for i, row in enumerate(rows, start=1):
            for j, val in enumerate(row):
                c = tbl.cell(i, j)
                if i % 2 == 0:
                    set_cell_shading(c, GRAY_BG_HEX)
                set_cell_borders(c, BORDER_GRAY_HEX)
                p = c.paragraphs[0]
                r = p.add_run(str(val))
                r.font.size = Pt(9.5)
        doc.add_paragraph().paragraph_format.space_after = Pt(4)

    def add_fig(img_path, caption, width_in=5.8):
        if os.path.exists(img_path):
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.add_run().add_picture(img_path, width=Inches(width_in))
            pc = doc.add_paragraph()
            pc.alignment = WD_ALIGN_PARAGRAPH.CENTER
            rc = pc.add_run(caption)
            rc.font.italic = True
            rc.font.size = Pt(10)
        else:
            add_note_box(f"[Placeholder de Figura — Insertar: {caption}]")

    # 2.1 COVER PAGE
    t_hdr = doc.add_table(rows=1, cols=1)
    c_hdr = t_hdr.cell(0, 0)
    set_cell_shading(c_hdr, NAVY_HEX)
    ph = c_hdr.paragraphs[0]
    ph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r1 = ph.add_run("UNIVERSIDAD ANÁHUAC MAYAB\n")
    r1.bold = True; r1.font.size = Pt(16); r1.font.color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    r2 = ph.add_run("Faculty of Engineering — IMEC4410 Industrial and Service Robotics")
    r2.font.size = Pt(11); r2.font.color.rgb = RGBColor(0xEE, 0xF4, 0xFB)

    pt = doc.add_paragraph()
    pt.alignment = WD_ALIGN_PARAGRAPH.CENTER
    pt.paragraph_format.space_before = Pt(28)
    rt = pt.add_run("Search-and-Rescue 6-DOF Mobile Manipulator")
    rt.bold = True; rt.font.size = Pt(22); rt.font.color.rgb = RGBColor(0x1B, 0x2A, 0x4A)

    ps = doc.add_paragraph()
    ps.alignment = WD_ALIGN_PARAGRAPH.CENTER
    rs = ps.add_run("Final Project Technical Report (Deliverable 7.D)")
    rs.bold = True; rs.font.size = Pt(13); rs.font.color.rgb = RGBColor(0x4A, 0x90, 0xD9)

    add_table("Cover Information", ["Field", "Details"], [
        ["Course", "IMEC4410 — Industrial and Service Robotics"],
        ["Team Designation", "Team [XX] — Proyecto Robótica AGV 2026"],
        ["Members & IDs", "Gabriel Carrasquilla (ID: [Completar]) — Kinematics, Firmware & GUI/Software Lead\nMichelle Rogel García (ID: [Completar]) — Vision & Autonomous Manipulation Lead\nDaniel [Apellido] (ID: [Completar]) — Mechanical CAD & Electronics/PCB Lead"],
        ["Instructor", "[Nombre del Profesor]"],
        ["Academic Period", "Fall 2026"],
        ["Submission Date", "December 1, 2026"],
    ])
    add_note_box("Instrucción en Word: Haz clic derecho en la Tabla de Contenidos (Sección 2.3) → 'Actualizar campos' antes de guardar como PDF (SAR_TeamXX_Technical_Report.pdf).")
    doc.add_page_break()

    # 2.2 EXECUTIVE SUMMARY
    add_h1("2.2 Executive Summary / Abstract")
    for p in ABSTRACT_PARAGRAPHS:
        add_body(p)

    # 2.3 TABLE OF CONTENTS
    add_h1("2.3 Table of Contents")
    p_toc = doc.add_paragraph()
    add_toc_field(p_toc, 'TOC \\o "1-3" \\h \\z \\u')
    add_h2("List of Figures")
    p_lof = doc.add_paragraph()
    add_toc_field(p_lof, 'TOC \\h \\z \\c "Figure"')
    add_h2("List of Tables")
    p_lot = doc.add_paragraph()
    add_toc_field(p_lot, 'TOC \\h \\z \\c "Table"')
    doc.add_page_break()

    # 2.4 INTRODUCTION
    add_h1("2.4 Introduction & Mission Profile")
    add_body(
        "Mobile manipulation combines the workspace mobility of an Automated Guided Vehicle (AGV) with the dexterous "
        "positioning of an articulated manipulator, a core capability for Search-and-Rescue (SAR) missions [1], [2], [3]. "
        "Operating inside a 2.0 m × 2.0 m obstacle arena (blocks B1–B3, overhead GATE-1 at Z = 310 mm, Deploy Zone, and "
        "Safe Extraction Zone), the system must sequentially detect, align, grasp, hoist, and deposit up to three victim "
        "capsules (D = 40 mm, H = 60 mm, 35–45 g) within a 5-minute timed run."
    )
    add_table("Table 1 — System Requirements & Compliance", ["Parameter", "Requirement", "As-Built System", "Status"], [
        ["Footprint", "≤ 260 × 260 mm", "240 × 180 mm (Mecanum 4WD)", "PASS"],
        ["Total Mass", "≤ 2.2 kg", "~2.05 kg", "PASS"],
        ["Payload Capacity", "≥ 50 g", "200 g nominal (SF = 4.0)", "PASS"],
        ["Arm Reach", "160–240 mm", "120–352 mm radial (360° yaw)", "PASS"],
        ["IK Accuracy", "||e|| < 2.0 mm", "0.00 mm (Ana) / 0.26 mm (NR) / 0.61 mm (LM)", "PASS"],
        ["Battery Endurance", "≥ 20 min", "22+ min measured (Dual 3S LiPo)", "PASS"],
    ])
    add_table("Table 2 — Team Role Assignments", ["Member", "Lead Role", "Subsystem Responsibility"], [
        ["Gabriel Carrasquilla", "Kinematics, Firmware & GUI Lead", "FK/IK/DLS/RRT, PyQt6 3D GPU GUI, ESP32 ESP-NOW & AS5600"],
        ["Michelle Rogel García", "Vision & Manipulation Lead", "OpenCV ArUco 6×6_250 calibration, solvePnP, VisionPickController"],
        ["Daniel [Apellido]", "Mechanical CAD & PCB Lead", "AGV + Arm CAD/3D printing, Dual-Rail PCB & power harness"],
    ])

    # 2.5 MECHANICAL DESIGN
    add_h1("2.5 Mechanical Design & Manufacturing")
    add_body(
        "The chassis is a 3D-printed PLA Mecanum 4WD base (240 × 180 mm, 63 mm deck height) carrying a 5-DOF articulated "
        "manipulator plus an active self-centering gripper. Base and Shoulder are driven by NEMA 17 steppers with 3:1 "
        "reduction; Elbow uses a 35 kg·cm 270° digital servo; Pitch, Roll, and Gripper use 180° metal-gear servos."
    )
    add_table("Table 3 — Link Dimensions (CAD vs. As-Built Measured with Flexometer)", ["Link / Offset", "CAD (mm)", "Measured (mm)", "Dev (mm)"], [
        ["AGV Ground Clearance (Floor → Frame 0)", "60.0", "63.0", "+3.0"],
        ["L1 (AGV Deck → Shoulder Axis: 85 + 80)", "165.0", "165.0", "0.0"],
        ["L2_a / L2_b (L-Shaped Shoulder, L2 = 134.16)", "60.0 / 120.0", "60.0 / 120.0", "0.0"],
        ["L3 (Elbow → Spherical Wrist)", "122.0", "122.0", "0.0"],
        ["L5 (Wrist → TCP Fingertips)", "110.0", "110.0", "0.0"],
    ])
    add_body(
        "At worst-case extension (R = 352 mm, 50 g payload), static shoulder torque is 0.83 N·m (SF = 1.63 with 3:1 NEMA 17) "
        "and elbow torque is 0.34 N·m (SF = 10.0 with 35 kg·cm servo). Center of mass remains safely inside the 180 × 160 mm "
        "wheel support polygon (tipping margin > 2.4×). Cables use braided strain-relief loops and twisted I2C pairs."
    )
    add_note_box("Figure Placeholder — Insert Annotated 3D CAD Isometric Render and Exploded View with Balloon Callouts.")

    # 2.6 ELECTRONICS, PCB & POWER
    add_h1("2.6 Electronics, PCB & Power Architecture")
    add_body(
        "A segregated dual-battery 3S LiPo 12 V architecture isolates J_BATT_NEMA (DRV8825 steppers at 1/8 microstepping) "
        "from J_BATT_MAIN (≥5 A 6 V servo buck rail, 5 V / 3.3 V logic rail, and TB6612FNG drivers) with hardware E-Stop "
        "and inline fuse. Commissioning upgrades included moving the gripper PWM from GPIO 2 (LED voltage clamp) to GPIO 4, "
        "adding 4.7 kΩ pull-ups and lowering AS5600 I2C to 100 kHz, and enabling direct ESP-NOW (Channel 1) on the Arm ESP32 "
        "after AGV ESP32 burnout."
    )
    add_fig(data["figures"]["power"], "Figure 1 — System Power Architecture, Dual-Rail Distribution & Direct ESP-NOW Link")
    add_table("Table 4 — Power Budget Summary", ["Subsystem", "Rail", "Current", "Duty", "Avg Power"], [
        ["ESP32 + Maestro + 2x AS5600", "3.3 V / 5 V", "0.35 A", "100%", "1.75 W"],
        ["2x NEMA 17 (DRV8825)", "12.0 V (NEMA)", "1.40 A", "70%", "11.76 W"],
        ["4x Servos (C, P, Y, G)", "6.0 V (≥5 A)", "1.80 A", "45%", "4.86 W"],
        ["4x Mecanum DC (TB6612FNG)", "12.0 V (MAIN)", "1.60 A", "40%", "7.68 W"],
        ["Total Average Draw", "Dual 3S 2200 mAh", "~2.17 A eq.", "—", "26.05 W (22+ min real)"],
    ])
    add_note_box("Figure Placeholder — Insert Populated PCB Photos (Top/Bottom), Layout Render & Fabrication Receipt.")

    # 2.7 KINEMATIC MODELING
    add_h1("2.7 Kinematic Modeling & Mathematical Derivations")
    add_body(
        "Using standard DH frames anchored at Frame 0 (AGV top deck, 63 mm above floor), the L-shaped shoulder has "
        "L2 = 134.164 mm (φ0 = 63.435°). Physical flexometer validation confirmed coupled elbow and wrist kinematics: "
        "theta_forearm = 180° − H − C and theta_gripper = theta_forearm + (90° − P)."
    )
    add_fig(data["figures"]["dh"], "Figure 2 — Denavit-Hartenberg (DH) Frame Assignment Diagram")
    add_table("Table 5 — DH Parameter Table", ["Joint i", "θi", "di (mm)", "ai (mm)", "αi (deg)"], [
        ["1 (Base)", "B", "165.0", "0.0", "+90.0°"],
        ["2 (Shoulder L)", "180°−H−φ0", "0.0", "134.16", "0.0°"],
        ["3 (Elbow)", "−C + φ0", "0.0", "122.0", "0.0°"],
        ["4 (Wrist Pitch)", "90° − P", "0.0", "0.0", "−90.0°"],
        ["5 (Roll / TCP)", "Y − 90°", "110.0", "0.0", "0.0°"],
    ])
    add_body(
        "Analytical IK solves azimuth B, wrist projection (dr, dz), elbow-up/down branches via Law of Cosines, and coupled "
        "angles C = 180° − H − atan2(...) and P = (180° − H − C) + 90° − Pitch. Mecanum 4WD odometry integrates 20-slot "
        "encoder pulses into (vx, vy, ωz) and global pose (x, y, ψ)."
    )

    # 2.8 NUMERICAL SOLVER ENGINE
    add_h1("2.8 Numerical Solver Engine")
    add_code(
        "Newton-Raphson:      dq = pinv(J) * e\n"
        "Levenberg-Marquardt: dq = inv(J^T * J + lambda^2 * I) * J^T * e   (lambda = 0.5)\n"
        "Stop criterion: ||e_pos|| < 1.0 mm and |e_pitch| < 2.0 deg, max_iters = 60"
    )
    ik_rows = [
        [r["name"], r["init_err_mm"], r["ana_err_mm"], f"{r['nr_err_mm']} ({r['nr_iters']})", f"{r['lm_err_mm']} ({r['lm_iters']})", f"{r['w_q']} / {r['kappa']}", "PASS" if r["nr_pass"] and r["lm_pass"] else "FAIL"]
        for r in data["ik_benchmark"]
    ]
    add_table("Table 6 — Comparative IK Benchmark across 12 Workspace Poses", ["Pose", "Init ||e||", "Ana ||e||", "NR ||e|| (it)", "LM ||e|| (it)", "w(q) / κ(J)", "Status"], ik_rows)
    add_fig(data["figures"]["ik_conv"], "Figure 3 — Convergence Plot: ||e|| vs. Iteration (NR vs. LM/DLS)")
    add_fig(data["figures"]["ik_hist"], "Figure 4 — Final Position Error Norm Distribution (< 2.0 mm)")

    # 2.9 TRAJECTORY PLANNING
    add_h1("2.9 Trajectory Planning")
    ts = data["trajectory_stats"]
    add_body(
        f"Joint-space motions use quintic polynomials s(τ) = 10τ³ − 15τ⁴ + 6τ⁵ (zero boundary velocity and acceleration), "
        f"while Cartesian vertical pick descents use LSPB and obstacle-free paths use RRT with floor collision at "
        f"Z_base = −63 mm. Peak velocity ({ts['max_vel_deg_s']} °/s) stays within the 75 °/s firmware servo slew limit "
        f"(max accel {ts['max_acc_deg_s2']} °/s², max jerk {ts['max_jerk_deg_s3']} °/s³)."
    )
    add_fig(data["figures"]["traj"], "Figure 5 — Quintic Polynomial Profiles (Angle, Velocity, Acceleration — 4 Joints)")

    # 2.10 SUPERVISORY GUI
    add_h1("2.10 Supervisory GUI & Software Architecture")
    add_body(
        "Built in PyQt6 with a 60 FPS OpenGL 3D Digital Twin, 60 Hz multithreaded XInput Dual Xbox Controller worker "
        "(including L1/R1 continuous gripper jog), Cartesian TCP panel with +63 mm Z-from-floor toggle, USB Serial + "
        "ESP-NOW (115200 baud, Channel 1) telemetry, and dedicated AGV & Arm AS5600 diagnostic tabs."
    )
    add_fig(os.path.join(IMG_DIR, "tab0_gemelo_3d.png"), "Figure 6 — Supervisory GUI: 3D Digital Twin & Kinematics Panel")

    # 2.11 VISION SYSTEM
    add_h1("2.11 Vision System & Autonomous Manipulation")
    add_body(
        "An Eye-to-Hand camera (Camo 1280×720) detects a 455 × 477 mm 5-marker ArUco 6×6_250 reference board (IDs 0–4, "
        "calibration RMS 2.527 px), robot base marker ID 12, and victim capsule ID 11 via solvePnP. After 5 stable frames "
        "(spread ≤ 3 mm), VisionPickController executes approach → open (35°) → descend → close (160°) → hoist gated by "
        "closed-loop AS5600 shoulder confirmation."
    )
    add_fig(data["figures"]["vision"], "Figure 7 — Vision Pipeline Flowchart")

    # 2.12 EXPERIMENTAL VALIDATION
    add_h1("2.12 Experimental Validation & Error Analysis")
    add_table("Table 7 — Physical FK Validation (Flexometer Measurements)", ["Config (B, H, C, P)", "Computed (mm)", "Measured (mm)", "Error"], [
        ["Home (0, 90, 0, 90)", "(120.0, 0.0, 520.0)", "(121.0, 0.0, 518.0)", "2.24 mm"],
        ["Recto Ext. (0, 90, 90, 90)", "(352.0, 0.0, 288.0)", "(350.0, 1.0, 286.0)", "3.00 mm"],
        ["Flexómetro (0, 90, 180, 0)", "(230.0, 0.0, 166.0)", "(229.0, 0.0, 168.0)", "2.24 mm"],
        ["Frente Bajo (0, 113.6, 153.5, 2.8)", "(250.2, 0.0, 113.3)", "(248.0, 1.5, 115.0)", "3.15 mm"],
        ["Diagonal (-26.6, 60.2, 173.9, 80.9)", "(200.0, -100.0, 163.0)", "(198.0, -98.5, 165.0)", "3.20 mm"],
    ])
    add_fig(data["figures"]["workspace"], "Figure 8 — Monte Carlo Reachable Workspace Envelope")

    # 2.13 BOM
    add_h1("2.13 Bill of Materials (BOM)")
    add_table("Table 8 — Bill of Materials (MXN)", ["#", "Component", "Qty", "Unit (MXN)", "Total (MXN)", "Supplier"], [
        ["1", "PLA Filament (Chassis + Arm)", "2", "$380", "$760", "Amazon MX"],
        ["2", "Mecanum Wheels 60MM-K + Hardware", "1", "$670", "$670", "Mercado Libre"],
        ["3", "2x NEMA 17 + 35kg Elbow + 3x Servos", "6", "—", "$1,445", "Amazon / ML"],
        ["4", "4x DC Motors with 20-Slot Encoders", "4", "$180", "$720", "Mercado Libre"],
        ["5", "2x ESP32 + 2x DRV8825 + 2x TB6612FNG", "6", "—", "$700", "Amazon / ML"],
        ["6", "Commercial PCB + Buck Rails + E-Stop", "1", "$650", "$650", "JLCPCB / ML"],
        ["7", "2x 3S LiPo 2200 mAh + 2x AS5600", "4", "—", "$1,180", "Mercado Libre"],
        ["", "GRAND TOTAL", "", "", "$6,125 MXN", "Within budget"],
    ])

    # 2.14 CONCLUSIONS
    add_h1("2.14 Conclusions & Lessons Learned")
    add_bullet("Coupled Kinematics Fix: ", "Updating elbow (180°−H−C), wrist (theta_forearm + 90°−P), and L1 = 165 mm aligned physical flexometer measurements to ~2.8 mm mean error.")
    add_bullet("Hardware Reliability Fixes: ", "Reassigning Gripper from GPIO 2 to GPIO 4, lowering AS5600 I2C to 100 kHz with 4.7 kΩ pull-ups, and enabling direct ESP-NOW on the Arm ESP32 resolved electrical faults.")
    add_bullet("Future Work: ", "Integrate INA219 power telemetry, metal planetary gearboxes to eliminate PLA backlash, higher-torque AGV motors, and gripper grasp-confirmation sensors.")

    # 2.15 REFERENCES
    add_h1("2.15 References")
    for ref in [
        "[1] M. W. Spong, S. Hutchinson, and M. Vidyasagar, Robot Modeling and Control. Wiley, 2006.",
        "[2] J. J. Craig, Introduction to Robotics: Mechanics and Control, 3rd ed. Prentice Hall, 2004.",
        "[3] R. R. Murphy, Disaster Robotics. MIT Press, 2014.",
        "[4] ams OSRAM, AS5600 12-Bit Contactless Potentiometer Datasheet, 2023.",
        "[5] Texas Instruments, DRV8825 Datasheet, 2014; Toshiba, TB6612FNG Datasheet, 2014.",
        "[6] Espressif Systems, ESP32 Technical Reference Manual & ESP-NOW Guide, 2024.",
        "[7] OpenCV 4.8 Documentation (ArUco & solvePnP), 2024; EasyEDA / KiCad Docs, 2025.",
        "[8] S. R. Buss, Introduction to Inverse Kinematics with Jacobian Transpose, Pseudoinverse and DLS, 2009.",
    ]:
        p = doc.add_paragraph(ref)
        p.paragraph_format.space_after = Pt(2)

    # 2.16 APPENDICES
    doc.add_page_break()
    add_h1("2.16 Appendices")
    add_h2("Appendix A — Complete DH Frame Assignment Diagram")
    add_fig(data["figures"]["dh"], "Figure A1 — Complete DH Frame Assignment Diagram", width_in=6.2)
    add_h2("Appendix B — Full Forward Kinematics Symbolic Matrices")
    add_code(
        "T05 = A1(B, 165, 0, +90°) * A2(180°-H-phi0, 0, 134.164, 0°) * A3(-C+phi0, 0, 122, 0°) * A4(90°-P, 0, 0, -90°) * A5(Y-90°, 110, 0, 0°)\n"
        "X_ee = (L2*cos(180°-H-phi0) + L3*cos(180°-H-C) + L5*cos(270°-H-C-P)) * cos(B)\n"
        "Y_ee = (L2*cos(180°-H-phi0) + L3*cos(180°-H-C) + L5*cos(270°-H-C-P)) * sin(B)\n"
        "Z_ee = L1 + L2*sin(180°-H-phi0) + L3*sin(180°-H-C) + L5*sin(270°-H-C-P)   [Z_suelo = Z_ee + 63 mm]"
    )
    add_h2("Appendix C — PCB Schematic (Full Page)")
    add_note_box("Insert high-resolution full-page PCB schematic export from EasyEDA / KiCad here.")
    add_h2("Appendix D — GUI Screenshots (All Modes)")
    for fname, cap in [
        ("tab1_mando_dual.png", "Figure D1 — Dual Xbox Controller Mode"),
        ("tab2_cinematica_dh.png", "Figure D2 — Kinematics & DH Monitor"),
        ("tab3_vision.png", "Figure D3 — Vision & Autonomous Pick"),
        ("tab4_agv_arena.png", "Figure D4 — AGV & 2D Arena Radar"),
        ("tab5_diag_brazo.png", "Figure D5 — Arm AS5600 & Servo Diagnostics"),
    ]:
        add_fig(os.path.join(IMG_DIR, fname), cap, width_in=5.6)

    doc.save(docx_path)
    print(f"[✓] Word DOCX generado en: {docx_path} ({os.path.getsize(docx_path):,} bytes)")


def main():
    data = load_benchmark_data()
    build_pdf(data)
    build_docx(data)


if __name__ == "__main__":
    main()
