"""
Módulo: core/pdf_generator.py
─────────────────────────────
Responsabilidad:
    Tomar los datos filtrados del historial de asistencia y construir dinámicamente
    un documento PDF estructurado y estilizado listo para su impresión o archivo corporativo.

Relaciones:
    - Instanciado exclusivamente por `ui.admin_panel_view.py` al presionar el botón "Exportar PDF".
    - No depende directamente de la base de datos, recibe los datos ya crudos (Data Transfer Object).

Decisiones Técnicas Críticas:
    - Uso de `QThread`: La generación de un PDF mediante `reportlab` es una tarea intensiva de CPU (bloqueante). 
      Si se intentara dibujar el PDF en el hilo principal, la interfaz de administrador se congelaría 
      durante varios segundos (especialmente si hay miles de registros). Aislar esto en un QThread 
      permite que la UI muestre el texto "Generando..." y siga respondiendo a clics.
    - Framework Platypus de ReportLab: Se eligió `SimpleDocTemplate` (Platypus) sobre el dibujo en Canvas directo 
      (DrawString) porque Platypus calcula automáticamente los saltos de página y los anchos de columna dinámicos,
      garantizando que la tabla nunca se desborde del margen de la hoja Carta.
"""

import os
import logging
from datetime import datetime

from PyQt6.QtCore import QThread, pyqtSignal

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle

log = logging.getLogger(__name__)


class PDFGeneratorThread(QThread):
    """
    Subproceso asíncrono responsable del renderizado de archivos PDF.

    Atributos Internos:
        - data (list[dict]): Lista de filas a dibujar en la tabla.
        - filters_str (str): Cadena de texto humana indicando qué filtros aplicó el administrador 
                             (ej. "Materia: Matemáticas | Fecha: 2026-05-01").
    """
    
    # Señal emitida hacia la UI cuando el archivo físico ha sido guardado exitosamente en el disco duro.
    # Transporta la ruta absoluta (filepath) del archivo creado.
    finished_success = pyqtSignal(str)
    
    # Señal emitida si ocurre un fallo (ej. disco duro lleno, archivo abierto por otro programa).
    finished_error = pyqtSignal(str)

    def __init__(self, data: list[dict], filters_str: str, parent=None):
        """
        Inicializa el estado del generador pero NO comienza la escritura.
        La escritura comienza al invocar `.start()` desde el objeto padre.
        """
        super().__init__(parent)
        self.data = data
        self.filters_str = filters_str

    def run(self):
        """
        Punto de entrada automático en segundo plano. Construye el PDF pieza por pieza.
        """
        try:
            # 1. Gestión de Sistema de Archivos
            # Busca o crea una carpeta llamada 'reports' exactamente donde se esté ejecutando main.py
            reports_dir = os.path.join(os.getcwd(), "reports")
            os.makedirs(reports_dir, exist_ok=True)

            # Nombre de archivo dinámico garantizado contra colisiones (YMD_HMS)
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            filename = f"Asistencia_{timestamp}.pdf"
            filepath = os.path.join(reports_dir, filename)

            # 2. Lienzo (Canvas)
            doc = SimpleDocTemplate(
                filepath, 
                pagesize=letter,
                rightMargin=40, leftMargin=40,
                topMargin=40, bottomMargin=40
            )

            # Elementos visuales que serán inyectados al lienzo de arriba hacia abajo
            elements = []
            styles = getSampleStyleSheet()

            # 3. Tipografía: Título
            title_style = ParagraphStyle(
                'TitleStyle',
                parent=styles['Heading1'],
                alignment=1, # Centro absoluto
                spaceAfter=14
            )
            elements.append(Paragraph("Reporte de Asistencia - FaceID", title_style))

            # 4. Tipografía: Filtros y Metadatos
            filter_style = ParagraphStyle(
                'FilterStyle',
                parent=styles['Normal'],
                textColor=colors.dimgrey,
                spaceAfter=20
            )
            elements.append(Paragraph(f"<b>Filtros aplicados:</b> {self.filters_str}", filter_style))
            elements.append(Paragraph(f"<b>Fecha de emisión:</b> {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}", filter_style))
            elements.append(Spacer(1, 10))

            # 5. Generación de Tabla de Datos
            table_data = [["Fecha", "Materia", "Nombre del Alumno", "Matrícula", "Estado"]]
            
            # Mapeo de diccionarios a filas planas
            for row in self.data:
                table_data.append([
                    row.get('date', ''),
                    row.get('subject_name', ''),
                    row.get('full_name', ''),
                    row.get('id_number', ''),
                    row.get('status', '').capitalize()
                ])

            # 6. Inyección de CSS (TableStyle) a la cuadrícula de ReportLab
            t = Table(table_data, repeatRows=1) # repeatRows=1 imprime las cabeceras en todas las páginas nuevas
            t.setStyle(TableStyle([
                # Fila 0 (Cabeceras): Tema Oscuro Industrial
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#0D1117')),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
                ('ALIGN', (0, 0), (-1, 0), 'CENTER'),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, 0), 10),
                ('BOTTOMPADDING', (0, 0), (-1, 0), 12),
                
                # Fila 1 hacia adelante (Cuerpo): Cebrado Blanco/Gris Claro
                ('BACKGROUND', (0, 1), (-1, -1), colors.white),
                ('TEXTCOLOR', (0, 1), (-1, -1), colors.black),
                ('ALIGN', (0, 1), (-1, -1), 'CENTER'),
                ('FONTNAME', (0, 1), (-1, -1), 'Helvetica'),
                ('FONTSIZE', (0, 1), (-1, -1), 9),
                
                # Bordes interiores y exteriores
                ('GRID', (0, 0), (-1, -1), 1, colors.lightgrey),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.whitesmoke, colors.white])
            ]))
            
            elements.append(t)

            # 7. Compilación Binaria y Cierre
            doc.build(elements)
            
            # El archivo ya está guardado en disco. Se notifica a la UI.
            self.finished_success.emit(filepath)

        except Exception as e:
            # Captura cualquier error de permisos de escritura o librerías faltantes
            log.error(f"Error fatal durante la compilación del binario PDF: {e}")
            self.finished_error.emit(str(e))
