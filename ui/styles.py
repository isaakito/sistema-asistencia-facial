"""
Módulo: ui/styles.py
────────────────────
Responsabilidad:
    Centralizar toda la identidad visual y estética (UI/UX) de la aplicación.
    Funciona como un "Design System" o "Tokens de Diseño", garantizando consistencia
    visual a través de todas las pantallas y ventanas.

Relaciones:
    - Es importado por `main.py` y `ui.main_window.py` para inyectar la hoja de estilos global a PyQt6.
    - Es consultado por `core.inference.py` y `ui.recognition_view.py` para obtener los colores exactos 
      de las cajas delimitadoras (Bounding Boxes).

Decisiones Técnicas Críticas:
    - Uso de Qt Style Sheets (QSS): QSS es el equivalente de CSS para aplicaciones de escritorio en C++/Python.
      Al separar los estilos del código lógico, si la empresa decide cambiar su paleta corporativa mañana, 
      solo se modifica este archivo sin riesgo de romper la lógica de base de datos o Inteligencia Artificial.
    - Variables de Color Centralizadas: En lugar de esparcir colores quemados ("hardcoded") por docenas de archivos,
      el diccionario `COLORS` dicta la paleta estricta.
"""

# ── Sistema de Tokens de Color (Paleta Industrial) ────────────────────────
# Esta paleta está diseñada para reducir la fatiga visual en guardias de seguridad
# y administradores que vigilan la pantalla durante turnos de 8 horas.
COLORS = {
    "bg_primary":    "#0D1117",  # Fondo absoluto (Main Window)
    "bg_secondary":  "#161B22",  # Fondo de contenedores secundarios (Sidebar)
    "bg_surface":    "#21262D",  # Fondo de tarjetas y paneles elevados
    "bg_hover":      "#292E36",  # Feedback visual al pasar el mouse
    "bg_input":      "#0D1117",  # Cajas de texto
    "border":        "#30363D",  # Separadores sutiles
    "border_focus":  "#58A6FF",  # Anillo de enfoque azul eléctrico (Accesibilidad)
    "text_primary":  "#E6EDF3",  # Texto principal altamente legible
    "text_secondary":"#8B949E",  # Texto de soporte o menús
    "text_muted":    "#484F58",  # Texto desactivado
    "accent":        "#58A6FF",  # Azul corporativo (Botones principales)
    "accent_hover":  "#79C0FF",
    "success":       "#3FB950",  # Verde Semáforo (Puntual/Permitido)
    "success_bg":    "#1B3A2D",
    "danger":        "#F85149",  # Rojo Semáforo (Falta/Denegado)
    "danger_bg":     "#3D1A1A",
    "warning":       "#D29922",  # Amarillo Semáforo (Retardo/Desconocido)
    "warning_bg":    "#3D2E00",
}

# ── Colores Específicos para Inteligencia Artificial (OpenCV) ─────────────
# OpenCV no usa el formato RGB ni Hexadecimal de la Web; utiliza BGR (Blue, Green, Red) puro.
# Estos colores coinciden matemáticamente con los colores Hexadecimales de arriba.
BBOX_COLORS_BGR = {
    "granted":  (80, 185, 63),    # Equivalente en BGR a #3FB950
    "denied":   (73, 81, 248),    # Equivalente en BGR a #F85149
    "unknown":  (34, 153, 210),   # Equivalente en BGR a #D29922
}

# ── Hoja de Estilos Global (QSS) ──────────────────────────────────────────
# Esta cadena se inyecta directamente al motor gráfico de PyQt6.
DARK_STYLESHEET = """
/* ═══════════════════════════════════════════════════════════
   FaceID — Tema Oscuro Industrial (Dark Mode)
   ═══════════════════════════════════════════════════════════ */

/* Regla Universal: Reseteo de tipografía */
* {
    font-family: "Segoe UI", "Arial", sans-serif;
    font-size: 13px;
    color: #E6EDF3;
}

QMainWindow {
    background-color: #0D1117;
}

/* ── Panel de Navegación Lateral (Sidebar) ──────────────── */
#sidebar {
    background-color: #0D1117;
    border-right: 1px solid #30363D;
    min-width: 220px;
    max-width: 220px;
}

#sidebar_title {
    font-size: 16px;
    font-weight: bold;
    color: #58A6FF;
    padding: 20px 16px 8px 16px;
    letter-spacing: 1px;
}

#sidebar_subtitle {
    font-size: 10px;
    color: #8B949E;
    padding: 0px 16px 20px 16px;
    letter-spacing: 0.5px;
}

/* ── Menú de Botones Dinámicos ──────────────────────────── */
QPushButton#nav_button {
    background-color: transparent;
    border: none;
    border-radius: 8px;
    padding: 12px 16px;
    text-align: left;
    font-size: 13px;
    font-weight: 500;
    color: #8B949E;
    margin: 2px 8px;
}

QPushButton#nav_button:hover {
    background-color: #21262D;
    color: #E6EDF3;
}

QPushButton#nav_button[active="true"] {
    background-color: #21262D;
    color: #58A6FF;
    border-left: 3px solid #58A6FF;
}

/* ── Elementos de Formulario (Entradas de Texto) ────────── */
QLineEdit {
    background-color: #0D1117;
    border: 1px solid #30363D;
    border-radius: 6px;
    padding: 10px 14px;
    font-size: 13px;
    color: #E6EDF3;
    selection-background-color: #58A6FF;
}

QLineEdit:focus {
    border-color: #58A6FF;
}

QLineEdit:disabled {
    background-color: #161B22;
    color: #484F58;
}

/* ── Elementos de Formulario (Listas Desplegables) ──────── */
QComboBox {
    background-color: #0D1117;
    border: 1px solid #30363D;
    border-radius: 6px;
    padding: 10px 14px;
    font-size: 13px;
    color: #E6EDF3;
    min-height: 20px;
}

QComboBox:focus {
    border-color: #58A6FF;
}

QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 30px;
    border-left: 1px solid #30363D;
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
}

QComboBox::down-arrow {
    width: 12px;
    height: 12px;
}

QComboBox QAbstractItemView {
    background-color: #161B22;
    border: 1px solid #30363D;
    selection-background-color: #21262D;
    color: #E6EDF3;
    padding: 4px;
}

/* ── Botones de Acción Principal (Llamadas a la Acción) ─── */
QPushButton#btn_primary {
    background-color: #238636;
    border: 1px solid #2EA043;
    border-radius: 8px;
    padding: 10px 24px;
    font-size: 14px;
    font-weight: 600;
    color: #FFFFFF;
    min-height: 20px;
}

QPushButton#btn_primary:hover {
    background-color: #2EA043;
    border-color: #3FB950;
}

QPushButton#btn_primary:pressed {
    background-color: #238636;
}

QPushButton#btn_primary:disabled {
    background-color: #21262D;
    border-color: #30363D;
    color: #484F58;
}

/* ── Botones de Acción Secundaria (Cancelar / Atrás) ────── */
QPushButton#btn_secondary {
    background-color: #21262D;
    border: 1px solid #30363D;
    border-radius: 8px;
    padding: 10px 24px;
    font-size: 13px;
    font-weight: 500;
    color: #E6EDF3;
    min-height: 20px;
}

QPushButton#btn_secondary:hover {
    background-color: #292E36;
    border-color: #58A6FF;
}

QPushButton#btn_secondary:pressed {
    background-color: #21262D;
}

/* ── Botón Especial de Captura Biométrica ───────────────── */
QPushButton#btn_capture {
    background-color: #1F2A48;
    border: 2px solid #58A6FF;
    border-radius: 8px;
    padding: 10px 24px;
    font-size: 14px;
    font-weight: 600;
    color: #58A6FF;
    min-height: 20px;
}

QPushButton#btn_capture:hover {
    background-color: #263355;
    color: #79C0FF;
    border-color: #79C0FF;
}

/* ── Jerarquía Tipográfica (Etiquetas) ──────────────────── */
QLabel#form_label {
    font-size: 12px;
    font-weight: 600;
    color: #8B949E;
    padding-bottom: 4px;
    letter-spacing: 0.5px;
    text-transform: uppercase;
}

QLabel#section_title {
    font-size: 18px;
    font-weight: 700;
    color: #E6EDF3;
    padding-bottom: 4px;
}

QLabel#section_desc {
    font-size: 12px;
    color: #8B949E;
    padding-bottom: 16px;
}

QLabel#status_label {
    font-size: 11px;
    color: #8B949E;
    padding: 6px 12px;
}

/* Zona de dibujo donde irá la cámara si no hay señal */
QLabel#camera_placeholder {
    background-color: #161B22;
    border: 2px dashed #30363D;
    border-radius: 12px;
    color: #484F58;
    font-size: 14px;
    qproperty-alignment: AlignCenter;
}

/* ── Barra Inferior (Pie de Página) ─────────────────────── */
QStatusBar {
    background-color: #161B22;
    border-top: 1px solid #30363D;
    color: #8B949E;
    font-size: 11px;
    padding: 2px 8px;
}

QStatusBar QLabel {
    font-size: 11px;
    color: #8B949E;
    padding: 2px 12px;
}

/* ── Barras de Desplazamiento (Scrollbars) Personalizadas ─ */
QScrollArea {
    border: none;
    background-color: transparent;
}

QScrollBar:vertical {
    background: #0D1117;
    width: 8px;
    margin: 0;
}

QScrollBar::handle:vertical {
    background: #30363D;
    border-radius: 4px;
    min-height: 40px;
}

QScrollBar::handle:vertical:hover {
    background: #484F58;
}

QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}

/* ── Alertas y Notificaciones ───────────────────────────── */
QLabel#msg_success {
    background-color: #1B3A2D;
    border: 1px solid #3FB950;
    border-radius: 8px;
    color: #3FB950;
    padding: 10px 16px;
    font-size: 13px;
    font-weight: 500;
}

QLabel#msg_error {
    background-color: #3D1A1A;
    border: 1px solid #F85149;
    border-radius: 8px;
    color: #F85149;
    padding: 10px 16px;
    font-size: 13px;
    font-weight: 500;
}

QLabel#msg_warning {
    background-color: #3D2E00;
    border: 1px solid #D29922;
    border-radius: 8px;
    color: #D29922;
    padding: 10px 16px;
    font-size: 13px;
    font-weight: 500;
}

/* ── Líneas de Separación ───────────────────────────────── */
QFrame#separator {
    background-color: #30363D;
    max-height: 1px;
    margin: 8px 0px;
}

/* ── Cuadros Flotantes (Overlays) sobre el Video ────────── */
/* Estos overlays fueron ocultados de la vista principal por petición del usuario
   para dar una estética más limpia, pero los estilos se conservan aquí por si 
   se requieren habilitar en una vista de 'Modo Depuración'. */
QLabel#overlay_fps {
    background-color: rgba(13, 17, 23, 180);
    border: 1px solid #30363D;
    border-radius: 6px;
    color: #3FB950;
    font-size: 13px;
    font-weight: 700;
    padding: 6px 12px;
    font-family: "Consolas", "Courier New", monospace;
}

QLabel#overlay_count {
    background-color: rgba(13, 17, 23, 180);
    border: 1px solid #30363D;
    border-radius: 6px;
    color: #58A6FF;
    font-size: 12px;
    font-weight: 600;
    padding: 6px 12px;
}
"""
