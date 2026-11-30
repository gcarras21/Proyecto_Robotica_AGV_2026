import os
import sys
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Image, Table, TableStyle, PageBreak, KeepTogether, HRFlowable
)
from reportlab.pdfgen import canvas

PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

class NumberedCanvas(canvas.Canvas):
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
            self.draw_page_decorations(num_pages)
            super().showPage()
        super().save()

    def draw_page_decorations(self, page_count):
        if self._pageNumber == 1:
            # En la portada no dibujar encabezado ni pie estándar
            return

        self.saveState()
        self.setFont("Helvetica", 8)
        self.setFillColor(colors.HexColor("#64748B"))

        # Encabezado
        self.drawString(40, 755, "PROYECTO ROBÓTICA AGV + MANIPULADOR 6-DOF | REPORTE TÉCNICO DE ARQUITECTURA")
        self.setStrokeColor(colors.HexColor("#CBD5E1"))
        self.setLineWidth(0.5)
        self.line(40, 748, 572, 748)

        # Pie de página
        self.line(40, 45, 572, 45)
        self.drawString(40, 32, "IMEC4410 - Robótica Avanzada | Base Mecanum 360° + Brazo NEMA17/AS5600 + Suite PyQt6")
        page_str = f"Página {self._pageNumber} de {page_count}"
        self.drawRightString(572, 32, page_str)
        self.restoreState()


def build_pdf():
    pdf_path = os.path.join(PROJECT_ROOT, "README_REPORTE_ROBOTICA_AGV_2026.pdf")
    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=letter,
        leftMargin=40,
        rightMargin=40,
        topMargin=55,
        bottomMargin=55
    )

    styles = getSampleStyleSheet()

    # Estilos Personalizados
    c_primary = colors.HexColor("#0F172A")    # Deep Navy Slate
    c_orange = colors.HexColor("#EA580C")     # Sunset Orange
    c_amber = colors.HexColor("#D97706")      # Amber Gold
    c_dark = colors.HexColor("#1E293B")
    c_muted = colors.HexColor("#475569")
    c_bg_box = colors.HexColor("#F8FAFC")
    c_border = colors.HexColor("#E2E8F0")

    style_title = ParagraphStyle(
        'CoverTitle',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=24,
        leading=28,
        textColor=c_primary,
        alignment=1, # Centrado
        spaceAfter=10
    )

    style_subtitle = ParagraphStyle(
        'CoverSubTitle',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=12,
        leading=16,
        textColor=c_orange,
        alignment=1,
        spaceAfter=25
    )

    style_h1 = ParagraphStyle(
        'SectionH1',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=16,
        leading=20,
        textColor=c_primary,
        spaceBefore=14,
        spaceAfter=8,
        keepWithNext=True
    )

    style_h2 = ParagraphStyle(
        'SectionH2',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=12,
        leading=16,
        textColor=c_orange,
        spaceBefore=10,
        spaceAfter=5,
        keepWithNext=True
    )

    style_h3 = ParagraphStyle(
        'SectionH3',
        parent=styles['Normal'],
        fontName='Helvetica-Bold',
        fontSize=10,
        leading=14,
        textColor=c_amber,
        spaceBefore=8,
        spaceAfter=3,
        keepWithNext=True
    )

    style_body = ParagraphStyle(
        'CustomBody',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=9,
        leading=13,
        textColor=c_dark,
        spaceAfter=6
    )

    style_bullet = ParagraphStyle(
        'CustomBullet',
        parent=styles['Normal'],
        fontName='Helvetica',
        fontSize=8.5,
        leading=12,
        textColor=c_dark,
        leftIndent=15,
        spaceAfter=3
    )

    style_code = ParagraphStyle(
        'CodeSnippet',
        parent=styles['Normal'],
        fontName='Courier',
        fontSize=8,
        leading=11,
        textColor=colors.HexColor("#0F172A")
    )

    style_caption = ParagraphStyle(
        'ImgCaption',
        parent=styles['Normal'],
        fontName='Helvetica-Oblique',
        fontSize=8,
        leading=11,
        textColor=c_muted,
        alignment=1,
        spaceBefore=4,
        spaceAfter=10
    )

    story = []

    # =========================================================================
    # PORTADA
    # =========================================================================
    story.append(Spacer(1, 40))
    story.append(Paragraph("UNIVERSIDAD ANÁHUAC MÉXICO", ParagraphStyle('Univ', fontName='Helvetica-Bold', fontSize=12, leading=14, alignment=1, textColor=c_muted)))
    story.append(Paragraph("FACULTAD DE INGENIERÍA — IMEC4410 ROBÓTICA AVANZADA", ParagraphStyle('Fac', fontName='Helvetica', fontSize=10, leading=12, alignment=1, textColor=c_muted)))
    story.append(Spacer(1, 20))
    story.append(HRFlowable(width="100%", thickness=3, color=c_orange, spaceBefore=5, spaceAfter=20))

    story.append(Paragraph("REPORTE TÉCNICO Y MANUAL DE ARQUITECTURA ROBÓTICA", style_title))
    story.append(Paragraph("Plataforma Móvil AGV Omnidireccional Mecanum 4WD + Brazo Articulado 6-DOF con Lazo Cerrado AS5600, Visión Artificial y Suite HMI GPU", style_subtitle))
    
    story.append(Spacer(1, 20))

    # Tarjeta de Datos de la Portada
    meta_data = [
        [Paragraph("<b>Proyecto:</b>", style_body), Paragraph("Robótica Móvil SAR (Search & Rescue) - Examen Final 2026", style_body)],
        [Paragraph("<b>Arquitectura:</b>", style_body), Paragraph("Base Mecanum 45° 4WD + Manipulador 5/6-DOF (2x Stepper + 4x Servos)", style_body)],
        [Paragraph("<b>Controladores:</b>", style_body), Paragraph("ESP32_A (Chasis/ESP-NOW/UART) + ESP32_B (Brazo/AS5600/PWM) + Dongle Maestro", style_body)],
        [Paragraph("<b>Software y GUI:</b>", style_body), Paragraph("Suite PyQt6 @ 60 FPS (OpenGL Shaders), OpenCV 4.8+, Multithread XInput", style_body)],
        [Paragraph("<b>Autores:</b>", style_body), Paragraph("Gabriel Carrasquilla & Michelle Rogel Garcia", style_body)],
        [Paragraph("<b>Fecha de Compilación:</b>", style_body), Paragraph("Noviembre 2026 | Versión Oficial Sincronizada", style_body)],
    ]
    t_meta = Table(meta_data, colWidths=[130, 390])
    t_meta.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), c_bg_box),
        ('BOX', (0,0), (-1,-1), 1, c_border),
        ('INNERGRID', (0,0), (-1,-1), 0.5, c_border),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 10),
        ('RIGHTPADDING', (0,0), (-1,-1), 10),
    ]))
    story.append(t_meta)

    story.append(Spacer(1, 35))

    # Resumen Ejecutivo
    story.append(Paragraph("<b>Resumen Ejecutivo</b>", style_h2))
    story.append(Paragraph(
        "El presente documento técnico compila de manera exhaustiva la fundamentación matemática, cinemática, "
        "electrónica embebida y desarrollo de software que conforman la plataforma robótica integral desarrollada "
        "para la misión de búsqueda y rescate (SAR) en arena de 2.0 m × 2.0 m. El sistema se compone de una base móvil "
        "autónoma omnidireccional con cuatro ruedas Mecanum impulsadas por dos puentes H TB6612FNG, un manipulador "
        "antropomórfico articulado de 5/6 grados de libertad accionado por motores paso a paso NEMA 17 y servomotores de "
        "alto torque con lazo cerrado de sensor magnético absoluto AS5600, un subsistema de visión computacional monocular "
        "con corrección de homografía y segmentación HSV/ArUco, y una suite gráfica industrial (Teach Pendant) en PyQt6 "
        "con gemelo digital 3D acelerado por GPU a 60 FPS, telemetría bidireccional inalámbrica por ESP-NOW y control multihilo dual.",
        style_body
    ))

    story.append(PageBreak())

    # =========================================================================
    # PARTE 1: CINEMÁTICA, CONTROL Y TRAYECTORIAS
    # =========================================================================
    story.append(Paragraph("PARTE 1: CINEMÁTICA, CONTROL Y TRAYECTORIAS", style_h1))
    story.append(HRFlowable(width="100%", thickness=1.5, color=c_orange, spaceBefore=2, spaceAfter=12))

    story.append(Paragraph("1.1 Modelado Cinemático del Manipulador Articulado (DH)", style_h2))
    story.append(Paragraph(
        "El manipulador robótico cuenta con una configuración híbrida de 5 grados de libertad activos más pinza mecánica (Gripper). "
        "Las medidas geométricas reales del eslabonamiento han sido rigurosamente calibradas en banco físico:",
        style_body
    ))
    story.append(Paragraph("• <b>L1 = 60.0 mm:</b> Altura desde el plano base de la tornamesa NEMA 17 al eje transversal de rotación del hombro.", style_bullet))
    story.append(Paragraph("• <b>Geometría Acodada en L a 90° del Hombro (L2):</b> El eslabón proximal del hombro se conforma por dos tramos ortogonales: "
                           "un tramo horizontal L2_a = 60.0 mm hacia un vértice rígido a 90°, y un tramo ascendente L2_b = 120.0 mm hacia el eje del codo. "
                           "La hipotenusa cinemática efectiva es <b>L2 = √(60² + 120²) ≈ 134.164 mm</b> con un desfase angular intrínseco <b>φ0 = atan2(120, 60) ≈ 63.435°</b>.", style_bullet))
    story.append(Paragraph("• <b>L3 = 122.0 mm:</b> Distancia desde el eje del servomotor del codo (35 kg·cm) al centro de la muñeca esférica.", style_bullet))
    story.append(Paragraph("• <b>L4 = 0.0 mm:</b> Desacoplamiento concéntrico de los ejes de orientación de la muñeca (Pitch y Roll).", style_bullet))
    story.append(Paragraph("• <b>L5 = 110.0 mm:</b> Distancia axial desde el centro de la muñeca esférica a la punta de agarre del TCP (Tool Center Point).", style_bullet))

    story.append(Spacer(1, 6))

    # Tabla de Parámetros DH
    dh_table_data = [
        [Paragraph("<b>Eslabón i</b>", style_body), Paragraph("<b>θi (grados)</b>", style_body), Paragraph("<b>di (mm)</b>", style_body), Paragraph("<b>ai (mm)</b>", style_body), Paragraph("<b>αi (grados)</b>", style_body)],
        [Paragraph("1 (Base NEMA 17)", style_body), Paragraph("θ1 (Yaw Base)", style_body), Paragraph("60.0", style_body), Paragraph("0.0", style_body), Paragraph("90.0°", style_body)],
        [Paragraph("2 (Hombro en L 90°)", style_body), Paragraph("θ2 + φ0", style_body), Paragraph("0.0", style_body), Paragraph("134.16", style_body), Paragraph("0.0°", style_body)],
        [Paragraph("3 (Codo 35 kg)", style_body), Paragraph("θ3", style_body), Paragraph("0.0", style_body), Paragraph("122.0", style_body), Paragraph("0.0°", style_body)],
        [Paragraph("4 (Muñeca Pitch)", style_body), Paragraph("θ4", style_body), Paragraph("0.0", style_body), Paragraph("0.0", style_body), Paragraph("-90.0°", style_body)],
        [Paragraph("5 (Muñeca Roll / TCP)", style_body), Paragraph("θ5", style_body), Paragraph("110.0", style_body), Paragraph("0.0", style_body), Paragraph("0.0°", style_body)],
    ]
    t_dh = Table(dh_table_data, colWidths=[120, 100, 80, 80, 90])
    t_dh.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), c_orange),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('BACKGROUND', (0,1), (-1,-1), c_bg_box),
        ('BOX', (0,0), (-1,-1), 1, c_border),
        ('INNERGRID', (0,0), (-1,-1), 0.5, c_border),
        ('ALIGN', (1,0), (-1,-1), 'CENTER'),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(t_dh)
    story.append(Paragraph("Tabla 1: Parámetros cinemáticos Denavit-Hartenberg (DH Estándar) del manipulador 6-DOF.", style_caption))

    story.append(Paragraph("1.2 Cinemática Directa (FK) e Inversa Numérica Amortiguada (DLS)", style_h2))
    story.append(Paragraph(
        "La cinemática directa evalúa la multiplicación encadenada de matrices homogéneas <b>T05 = A1 · A2 · A3 · A4 · A5</b> "
        "para determinar la posición espacial [X, Y, Z] y matriz de orientación [R] del efector final. "
        "Para la cinemática inversa (IK), el sistema implementa una resolución numérica robusta de Mínimos Cuadrados Amortiguados "
        "(Damped Least Squares - DLS) combinada con inicialización trigonométrica desacoplada:",
        style_body
    ))
    story.append(Paragraph("• <b>Ecuación DLS:</b> Δq = Jᵀ · (J · Jᵀ + λ² · I)⁻¹ · e, con factor de amortiguamiento λ = 0.01.", style_bullet))
    story.append(Paragraph("• <b>Manejo de Singularidades:</b> Cuando el brazo alcanza su envolvente exterior máxima o el codo se alinea rígidamente "
                           "con el antebrazo, el valor singular mínimo σ_min decae; el término λ previene velocidades articulares divergentes.", style_bullet))
    story.append(Paragraph("• <b>Monitoreo de Riesgo Postural:</b> La suite calcula dinámicamente un índice de riesgo (0% a 100%) "
                           "evaluando la distancia angular de cada junta respecto a sus topes físicos mecánicos (JOINT_LIMITS).", style_bullet))

    story.append(Spacer(1, 4))
    story.append(Paragraph("1.3 Planificación de Trayectorias y Evasión de Obstáculos (RRT)", style_h2))
    story.append(Paragraph(
        "En el archivo <code>src/core/path_planner.py</code> se implementa el algoritmo <b>RRT (Rapidly-exploring Random Trees)</b> "
        "para encontrar trayectorias sin colisiones en el espacio de configuración C-space de 4 grados de libertad principales [B, H, C, P]. "
        "El motor analítico de colisiones <code>CollisionEngine</code> modela la mesa, el suelo de la arena, los bloques B1-B3 y "
        "el pórtico GATE-1 como cajas envolventes 3D orientadas (OBB). La búsqueda incorpora un sesgo del 15% hacia el objetivo final "
        "(Goal Bias) y verificación continua de aristas por interpolación dinámica paso a paso.",
        style_body
    ))

    story.append(Spacer(1, 4))
    story.append(Paragraph("1.4 Cinemática Omnidireccional del AGV (Mecanum 4WD)", style_h2))
    story.append(Paragraph(
        "La base móvil AGV emplea 4 ruedas Mecanum de 60 mm de diámetro con rodillos inclinados a 45°. "
        "Esta configuración confiere holonomía completa en el plano (traslación longitudinal vx, traslación lateral vy / strafe, y rotación ωz):",
        style_body
    ))

    # Caja con fórmula Mecanum
    mecanum_eq = [
        [Paragraph(
            "<b>Ecuaciones Cinemáticas Inversas Mecanum 45°:</b><br/>"
            "&nbsp;&nbsp;• ω_FL = (1/r) · [ vx - vy - (lx + ly) · ωz ]<br/>"
            "&nbsp;&nbsp;• ω_FR = (1/r) · [ vx + vy + (lx + ly) · ωz ]<br/>"
            "&nbsp;&nbsp;• ω_RL = (1/r) · [ vx + vy - (lx + ly) · ωz ]<br/>"
            "&nbsp;&nbsp;• ω_RR = (1/r) · [ vx - vy + (lx + ly) · ωz ]<br/>"
            "<i>Donde r = 30.0 mm, lx = 80.0 mm (semidistancia entre ejes) y ly = 90.0 mm (semiancho de vía).</i>",
            style_body
        )]
    ]
    t_mec = Table(mecanum_eq, colWidths=[520])
    t_mec.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,-1), c_bg_box),
        ('BOX', (0,0), (-1,-1), 1, c_orange),
        ('TOPPADDING', (0,0), (-1,-1), 6),
        ('BOTTOMPADDING', (0,0), (-1,-1), 6),
        ('LEFTPADDING', (0,0), (-1,-1), 12),
    ]))
    story.append(t_mec)
    story.append(Spacer(1, 6))

    story.append(Paragraph("1.5 Firmware Embebido ESP32, Lazo Cerrado AS5600 y Red ESP-NOW", style_h2))
    story.append(Paragraph(
        "La arquitectura física de procesamiento del robot está distribuida entre dos microcontroladores ESP32 interconectados:",
        style_body
    ))
    story.append(Paragraph("• <b>ESP32_A (Chasis AGV):</b> Actúa como receptor inalámbrico ESP-NOW principal en Canal 1 de 2.4 GHz. "
                           "Gestiona los 2 drivers TB6612FNG (4 canales PWM independientes) con compensación de polaridad por software "
                           "y retransmite comandos transparentemente mediante puente serie UART2 (GPIO 16 RX / GPIO 17 TX a 115200 baud).", style_bullet))
    story.append(Paragraph("• <b>ESP32_B (Brazo Robótico):</b> Controla los drivers A4988/DRV8825 de los steppers NEMA 17 (Base y Hombro) "
                           "y 4 servomotores PWM con ESP32Servo. El eje del hombro integra un <b>sensor magnético absoluto AS5600</b> por bus I2C "
                           "(Wire1: GPIO 19 SDA / GPIO 23 SCL a 100 kHz). Posee filtrado triple (mediana circular + filtro EMA adaptativo), "
                           "algoritmo de histéresis antidesbocamiento y persistencia en memoria flash no volátil (NVS) para mantener el Home físico (90°) "
                           "incluso tras pérdida total de energía.", style_bullet))
    story.append(Paragraph("• <b>Dongle Maestro ESP-NOW:</b> Módulo ESP32 conectado por USB a la PC que traduce la consola serie a tramas "
                           "binarias de radio con CRC y acuse de recibo en menos de 2.5 ms.", style_bullet))

    story.append(PageBreak())

    # =========================================================================
    # PARTE 2: PERCEPCIÓN, GUI Y SOFTWARE
    # =========================================================================
    story.append(Paragraph("PARTE 2: PERCEPCIÓN, GUI Y SOFTWARE", style_h1))
    story.append(HRFlowable(width="100%", thickness=1.5, color=c_orange, spaceBefore=2, spaceAfter=12))

    story.append(Paragraph("2.1 Sistema de Percepción y Visión Artificial (OpenCV)", style_h2))
    story.append(Paragraph(
        "El módulo <code>src/vision/</code> implementa un pipeline de percepción monocular optimizado para la identificación "
        "y localización de objetos de interés en el escenario de rescate:",
        style_body
    ))
    story.append(Paragraph("• <b>Detección de Marcadores ArUco:</b> Emplea el diccionario <code>DICT_4X4_50</code>. El marcador <b>ID 5</b> "
                           "identifica la cápsula víctima cilíndrica (D = 40 mm, H = 60 mm), mientras que los IDs 0 a 3 se utilizan como referencias "
                           "perimetrales de geolocalización en la arena.", style_bullet))
    story.append(Paragraph("• <b>Segmentación de Color en Espacio HSV:</b> Filtrado de color adaptativo con umbrales morfológicos "
                           "(erosión de 5x5 y dilatación doble) para aislar cubos y obstáculos en colores Naranja, Verde, Azul y Amarillo.", style_bullet))
    story.append(Paragraph("• <b>Proyección por Homografía (3×3):</b> Mediante calibración previa de cuatro puntos coplanares conocidos, "
                           "la matriz de homografía proyecta píxeles del plano de imagen [u, v] a coordenadas cartesianas milimétricas del robot [X_rob, Y_rob].", style_bullet))
    story.append(Paragraph("• <b>Compensación de Paralaje Cenital:</b> Corrige la distorsión geométrica debida a la elevación física de la cámara "
                           "(CAMERA_Z = 180 mm) y la altura del objeto (BLOCK_HEIGHT = 20 mm), garantizando un agarre certero en el centroide.", style_bullet))

    story.append(Spacer(1, 6))
    story.append(Paragraph("2.2 Arquitectura de Software Multihilo y Suite Industrial PyQt6", style_h2))
    story.append(Paragraph(
        "La interfaz <code>main_qt.py</code> / <code>src/ui/qt/main_window.py</code> está construida sobre una arquitectura multihilo desacoplada "
        "para garantizar un rendimiento en tiempo real libre de congelamientos:",
        style_body
    ))
    story.append(Paragraph("• <b>Hilo Gráfico Principal (Main GUI Thread @ 60 FPS):</b> Gestiona los eventos de ventana, sliders analógicos, "
                           "cálculo de cinemática directa y el renderizado acelerado por GPU nativa en OpenGL (QSurfaceFormat con antialiasing 4x MSAA y V-Sync).", style_bullet))
    story.append(Paragraph("• <b>Worker Multihilo de Mandos Xbox (GamepadWorker @ 60 Hz):</b> Hilo independiente <code>QThread</code> que "
                           "sondea continuamente las APIs XInput de Windows con zonas muertas de filtrado analógico (trigger: 0.08, stick: 0.18) "
                           "y emite señales Qt protegidas por mutex hacia la ventana principal.", style_bullet))
    story.append(Paragraph("• <b>Esquema de Operador Dual con Hombre Muerto:</b> Mando 1 (Maestro/AGV) y Mando 2 (Subordinado/Brazo). "
                           "El operador del brazo solo puede mover los actuadores si el operador maestro mantiene habilitada la compuerta de seguridad lógica.", style_bullet))
    story.append(Paragraph("• <b>Tema Visual Sunset Amber Aesthetic:</b> Paleta industrial moderna en QSS (fondos oscuros #141211, acentos "
                           "naranja neón #FF7A00, ámbar cálido #FFA940, gradientes en barras de progreso y tipografía Segoe UI / Consolas).", style_bullet))

    story.append(Spacer(1, 8))
    story.append(Paragraph("2.3 Galería y Explicación de la Interfaz Gráfica (Teach Pendant)", style_h2))

    # Imagen 1: Tab 0 Gemelo Digital 3D
    img_tab0 = os.path.join(PROJECT_ROOT, "docs", "images", "tab0_gemelo_3d.png")
    if os.path.exists(img_tab0):
        story.append(KeepTogether([
            Paragraph("<b>Pestaña 1: Gemelo Digital 3D Acelerado por GPU</b>", style_h3),
            Paragraph("Renderizado volumétrico interactivo a 60 FPS del chasis AGV y manipulador articulado. "
                      "Incluye rastro tridimensional de odometría, garra mecánica animada con apertura real, "
                      "pista perimetral con iluminación difusa cálida y barra flotante de cámaras orbitales (Isométrica, Planta, Frontal, Lateral y Reset).", style_body),
            Image(img_tab0, width=500, height=275),
            Paragraph("Figura 1: Pestaña 1 — Gemelo Digital 3D en GPU con telemetría HUD en tiempo real.", style_caption),
            Spacer(1, 8)
        ]))

    # Imagen 2: Tab 1 Mando Dual
    img_tab1 = os.path.join(PROJECT_ROOT, "docs", "images", "tab1_mando_dual.png")
    if os.path.exists(img_tab1):
        story.append(KeepTogether([
            Paragraph("<b>Pestaña 2: Centro de Control por Mando Dual Xbox</b>", style_h3),
            Paragraph("Supervisión del protocolo dual de operadores. Exhibe el estado de conexión de los mandos en slots XInput 0 y 1, "
                      "indicadores de gatillos analógicos R2 (Avanzar) y L2 (Reversa), sticks cartesianos y botones de vibración háptica de confirmación.", style_body),
            Image(img_tab1, width=500, height=275),
            Paragraph("Figura 2: Pestaña 2 — Centro de control y telemetría de mandos Xbox para dos operadores simultáneos.", style_caption),
            Spacer(1, 8)
        ]))

    story.append(PageBreak())

    # Imagen 3: Tab 2 Cinemática DH
    img_tab2 = os.path.join(PROJECT_ROOT, "docs", "images", "tab2_cinematica_dh.png")
    if os.path.exists(img_tab2):
        story.append(KeepTogether([
            Paragraph("<b>Pestaña 3: Motor Matemático y Parámetros Denavit-Hartenberg</b>", style_h3),
            Paragraph("Presenta la pose cartesiana instantánea del efector final [X, Y, Z, Pitch, Yaw] calculada por cinemática directa, "
                      "junto con la tabla dinámica industrial de parámetros DH evaluados y matriz de transformación homogénea.", style_body),
            Image(img_tab2, width=500, height=275),
            Paragraph("Figura 3: Pestaña 3 — Motor matemático de cinemática directa, inversa y tabla Denavit-Hartenberg.", style_caption),
            Spacer(1, 8)
        ]))

    # Imagen 4: Tab 3 Visión Artificial
    img_tab3 = os.path.join(PROJECT_ROOT, "docs", "images", "tab3_vision.png")
    if os.path.exists(img_tab3):
        story.append(KeepTogether([
            Paragraph("<b>Pestaña 4: Subsistema de Visión Artificial y Homografía</b>", style_h3),
            Paragraph("Panel de transmisión en vivo de la cámara USB con relación de aspecto 16:9. Integra los botones para iniciar/detener streaming, "
                      "ejecutar la calibración homográfica en 4 puntos y ordenar la rutina autónoma de Pick & Place.", style_body),
            Image(img_tab3, width=500, height=275),
            Paragraph("Figura 4: Pestaña 4 — Visor de cámara USB para seguimiento de marcas ArUco y segmentación de cubos.", style_caption),
            Spacer(1, 8)
        ]))

    story.append(PageBreak())

    # Imagen 5: Tab 4 AGV Arena Radar
    img_tab4 = os.path.join(PROJECT_ROOT, "docs", "images", "tab4_agv_arena.png")
    if os.path.exists(img_tab4):
        story.append(KeepTogether([
            Paragraph("<b>Pestaña 5: Radar 2D de la Arena y Navegación AGV</b>", style_h3),
            Paragraph("Plano oficial de la pista de examen SAR (2.0 m × 2.0 m). Ilustra la zona verde de despliegue (DEPLOY: 250, 250, 90°), "
                      "zona roja de extracción (EXTRACT), los tres bloques de mampostería B1, B2 y B3, el pórtico GATE-1 (Z=310 mm), las tres ubicaciones "
                      "posibles de la víctima con pedestal y el rastro de odometría en tiempo real del chasis Mecanum.", style_body),
            Image(img_tab4, width=500, height=275),
            Paragraph("Figura 5: Pestaña 5 — Mapa de odometría y navegación 2D en la pista oficial SAR 2.0 × 2.0 m.", style_caption),
            Spacer(1, 8)
        ]))

    # Conclusiones y Resumen de Especificaciones
    story.append(Paragraph("2.4 Cuadro Resumen de Especificaciones Técnicas del Robot", style_h2))
    specs_data = [
        [Paragraph("<b>Subsistema</b>", style_body), Paragraph("<b>Especificación / Componente</b>", style_body), Paragraph("<b>Parámetro Clave</b>", style_body)],
        [Paragraph("Chasis Móvil AGV", style_body), Paragraph("4x Ruedas Mecanum 60 mm + 2x TB6612FNG", style_body), Paragraph("V_max = 280 mm/s, omnidireccional 360°", style_body)],
        [Paragraph("Brazo Articulado", style_body), Paragraph("2x NEMA17 (Base/Hombro) + 4x Servos (Codo/Muñeca)", style_body), Paragraph("Alcance R_max ≈ 366 mm, Payload 200 g", style_body)],
        [Paragraph("Sensor de Hombro", style_body), Paragraph("Sensor Magnético AS5600 de 12 bits", style_body), Paragraph("Resolución 0.087° (4096 pts), Lazo Cerrado", style_body)],
        [Paragraph("Radioenlace", style_body), Paragraph("Red ESP-NOW en 2.4 GHz + UART2 interna", style_body), Paragraph("Latencia < 2.5 ms, Rango hasta 50 m", style_body)],
        [Paragraph("Visión por Computador", style_body), Paragraph("Cámara USB Monocular + OpenCV 4.8", style_body), Paragraph("ArUco Dict 4x4_50 ID 5, Homografía 3x3", style_body)],
        [Paragraph("Interfaz HMI", style_body), Paragraph("Suite PyQt6 Industrial Dark Orange Aesthetic", style_body), Paragraph("GPU OpenGL Shaders @ 60 FPS, XInput 60 Hz", style_body)],
    ]
    t_specs = Table(specs_data, colWidths=[120, 210, 190])
    t_specs.setStyle(TableStyle([
        ('BACKGROUND', (0,0), (-1,0), c_primary),
        ('TEXTCOLOR', (0,0), (-1,0), colors.white),
        ('BACKGROUND', (0,1), (-1,-1), c_bg_box),
        ('BOX', (0,0), (-1,-1), 1, c_border),
        ('INNERGRID', (0,0), (-1,-1), 0.5, c_border),
        ('TOPPADDING', (0,0), (-1,-1), 4),
        ('BOTTOMPADDING', (0,0), (-1,-1), 4),
    ]))
    story.append(t_specs)
    story.append(Spacer(1, 15))

    story.append(Paragraph("<b>Conclusión de la Arquitectura:</b> El diseño modular y desacoplado del sistema permite un control "
                           "preciso y simultáneo de la base móvil y el brazo robótico, cumpliendo con los estándares de seguridad industrial "
                           "y los requerimientos cinemáticos del perfil de misión de Búsqueda y Rescate.", style_body))

    doc.build(story, canvasmaker=NumberedCanvas)
    print(f"[✓] Documento PDF generado con éxito en: {pdf_path}")
    print(f"    Tamaño del archivo: {os.path.getsize(pdf_path)} bytes")

if __name__ == "__main__":
    build_pdf()
