"""
Módulo: ui/dashboard_view.py
----------------------------
Responsabilidad:
    Procesar datos analíticos de la base de datos y renderizar visualizaciones gráficas
    (Dashboard de Business Intelligence) dentro de la interfaz de administrador.

Relaciones:
    - Es incrustada como una pestaña dentro de `ui.admin_panel_view.py`.
    - Consulta las tablas `Attendance`, `Schedule` y `User` usando SQLAlchemy.

Decisiones Técnicas Críticas:
    - Uso de `DashboardWorker` (QThread): Las consultas de agregación masiva (`GROUP BY`, `COUNT`) pueden 
      tardar varios segundos en una base de datos grande. Si estas consultas se ejecutaran en el hilo gráfico principal, 
      el botón "Actualizar" se quedaría pegado. Al aislar la consulta en un QThread, el usuario recibe 
      retroalimentación visual ("Cargando...") mientras el CPU trabaja en segundo plano.
    - Matplotlib embebido en PyQt6 (`FigureCanvasQTAgg`): En lugar de abrir ventanas emergentes molestas de Matplotlib, 
      usamos el backend "Agg" de Qt5/Qt6 para renderizar los gráficos nativamente como si fueran `QWidget`s normales.
"""

import calendar
from datetime import datetime

from PyQt6.QtCore import Qt, QThread, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QPushButton, QLabel, QScrollArea, QFrame, QSizePolicy
)

# Forzar a Matplotlib a usar el motor gráfico compatible con PyQt
import matplotlib
matplotlib.use('Qt5Agg')
from matplotlib.backends.backend_qt5agg import FigureCanvasQTAgg
from matplotlib.figure import Figure
import numpy as np

from sqlalchemy import select, and_, func

from config.database import run_async, get_session_factory, User
from core.attendance_models import Schedule, Attendance


class DashboardWorker(QThread):
    """
    Subproceso asíncrono que extrae y calcula estadísticas masivas desde PostgreSQL.
    """
    
    # Señal que emite un diccionario con todos los DataFrames/Listas listas para ser graficadas.
    data_ready = pyqtSignal(dict)
    
    def run(self):
        """Punto de entrada automático en segundo plano."""
        try:
            data = run_async(self._fetch_data())
            self.data_ready.emit(data)
        except Exception as e:
            print(f"[Error] Fallo en la agregación de datos del dashboard: {e}")

    async def _fetch_data(self) -> dict:
        """
        Ejecuta 3 consultas SQL complejas (Agregaciones, JOINs y Agrupamientos).
        Retorna un diccionario consolidado.
        """
        factory = get_session_factory()
        async with factory() as session:
            # -- Gráfica 1: Distribución Global de Asistencia por Materia --
            # SQL Equivalente: SELECT subject_name, status, COUNT(*) FROM attendance JOIN ... GROUP BY ...
            stmt1 = select(
                Schedule.subject_name,
                Attendance.status,
                func.count(Attendance.id)
            ).join(Attendance, Schedule.id == Attendance.schedule_id)\
             .group_by(Schedule.subject_name, Attendance.status)
            
            res1 = await session.execute(stmt1)
            attendance_by_subject = res1.all()

            # -- Gráfica 2: Ranking (Top 5) de Alumnos con Retardos (Mes Actual) --
            now = datetime.now()
            # Limpiar la fecha para obtener el primer segundo del primer día del mes actual.
            first_day = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            
            stmt2 = select(
                User.full_name,
                func.count(Attendance.id).label('retardos')
            ).join(Attendance, User.id == Attendance.user_id)\
             .where(and_(
                 Attendance.status == 'retardo',
                 Attendance.date >= first_day.date()
             ))\
             .group_by(User.full_name)\
             .order_by(func.count(Attendance.id).desc())\
             .limit(5)
            
            res2 = await session.execute(stmt2)
            top_retardos = res2.all()

            # -- Gráfica 3: Tendencia de Faltas Históricas por Día de la Semana --
            # PostgreSQL EXTRACT(DOW): 0=Domingo, 1=Lunes, ..., 6=Sábado.
            stmt3 = select(
                func.extract('dow', Attendance.date).label('day'),
                func.count(Attendance.id)
            ).where(Attendance.status == 'falta')\
             .group_by(func.extract('dow', Attendance.date))
             
            res3 = await session.execute(stmt3)
            faltas_por_dia = res3.all()

            return {
                "attendance_by_subject": attendance_by_subject,
                "top_retardos": top_retardos,
                "faltas_por_dia": faltas_por_dia
            }


class DashboardView(QWidget):
    """
    Componente visual que incrusta lienzos (Canvas) de Matplotlib dentro de PyQt6.
    """
    
    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()
        
        # Conexión del hilo de trabajo de extracción de datos
        self._worker = DashboardWorker()
        self._worker.data_ready.connect(self._on_data_ready)

    def _build_ui(self):
        """Construye el esqueleto vacío de las gráficas (Manejador de Layouts)."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        # -- Encabezado --
        header_layout = QHBoxLayout()
        title = QLabel("Dashboard de Estadísticas")
        title.setObjectName("section_title")
        header_layout.addWidget(title)

        self.btn_refresh = QPushButton("Actualizar")
        self.btn_refresh.setObjectName("btn_primary")
        self.btn_refresh.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_refresh.clicked.connect(self.refresh_data)
        
        header_layout.addStretch()
        header_layout.addWidget(self.btn_refresh)
        layout.addLayout(header_layout)

        # -- Contenedor con Scroll --
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setStyleSheet("background-color: transparent;")
        
        self.content_widget = QWidget()
        self.content_layout = QVBoxLayout(self.content_widget)
        self.content_layout.setSpacing(20)

        # Lienzo 1: Gráfica Principal Extendida (Arriba)
        # facecolor='#0D1117' asegura que el gráfico se funda con el fondo del Tema Oscuro.
        self.fig1 = Figure(figsize=(8, 4), facecolor='#0D1117')
        self.canvas1 = FigureCanvasQTAgg(self.fig1)
        self.content_layout.addWidget(self.canvas1)

        # Fila inferior subdividida (Lienzos 2 y 3)
        row2 = QHBoxLayout()
        
        self.fig2 = Figure(figsize=(4, 4), facecolor='#0D1117')
        self.canvas2 = FigureCanvasQTAgg(self.fig2)
        row2.addWidget(self.canvas2)
        
        self.fig3 = Figure(figsize=(4, 4), facecolor='#0D1117')
        self.canvas3 = FigureCanvasQTAgg(self.fig3)
        row2.addWidget(self.canvas3)

        self.content_layout.addLayout(row2)
        
        scroll.setWidget(self.content_widget)
        layout.addWidget(scroll)

    def refresh_data(self):
        """Desactiva el botón para evitar doble clics e inicia la minería de datos."""
        self.btn_refresh.setEnabled(False)
        self.btn_refresh.setText("Cargando...")
        self._worker.start()

    def _on_data_ready(self, data: dict):
        """Callback invocado por QThread cuando la base de datos responde."""
        self.btn_refresh.setEnabled(True)
        self.btn_refresh.setText("Actualizar")
        self._draw_charts(data)

    def _draw_charts(self, data: dict):
        """
        Inyecta los datos matemáticos dentro de los polígonos de Matplotlib.
        Utiliza los colores exactos del sistema de diseño (ui/styles.py) para máxima cohesión visual.
        """
        text_color = '#C9D1D9'
        
        # Helper interno para pintar los ejes y textos sin repetir código
        def setup_ax(ax, title):
            ax.clear()
            ax.set_facecolor('#0D1117')
            ax.set_title(title, color=text_color, pad=10)
            ax.tick_params(colors=text_color, which='both')
            # Pintar el marco exterior del gráfico (spines) del mismo color que los bordes QSS
            for spine in ax.spines.values():
                spine.set_color('#30363D')

        # -- Gráfica 1: Barras Múltiples (Puntual vs Retardo vs Falta) --
        ax1 = self.fig1.add_subplot(111)
        setup_ax(ax1, "Distribución de Asistencia por Materia")
        
        raw_att = data.get("attendance_by_subject", [])
        subjects = list(set([r[0] for r in raw_att]))
        
        if subjects:
            puntuales, retardos, faltas = [], [], []
            
            for sub in subjects:
                # Filtrado en memoria de la respuesta SQL
                p = sum([r[2] for r in raw_att if r[0] == sub and r[1] == 'puntual'])
                r = sum([r[2] for r in raw_att if r[0] == sub and r[1] == 'retardo'])
                f = sum([r[2] for r in raw_att if r[0] == sub and r[1] == 'falta'])
                puntuales.append(p)
                retardos.append(r)
                faltas.append(f)
                
            x = np.arange(len(subjects))
            width = 0.25 # Grosor de cada barra
            
            # Desplazamiento matemático en el eje X para colocar 3 barras juntas por cada Materia
            ax1.bar(x - width, puntuales, width, label='Puntual', color='#3FB950')
            ax1.bar(x, retardos, width, label='Retardo', color='#D29922')
            ax1.bar(x + width, faltas, width, label='Falta', color='#F85149')
            
            ax1.set_xticks(x)
            ax1.set_xticklabels(subjects)
            legend = ax1.legend(facecolor='#161B22', edgecolor='#30363D', labelcolor=text_color)
            
        self.fig1.tight_layout()
        self.canvas1.draw()

        # -- Gráfica 2: Barras Horizontales (Top Retardos) --
        ax2 = self.fig2.add_subplot(111)
        setup_ax(ax2, "Top 5 Alumnos con Retardos (Mes Actual)")
        
        top_ret = data.get("top_retardos", [])
        if top_ret:
            # Reversar la lista asegura que el mayor quede visualmente en la cima de Matplotlib.
            # Truncado de cadenas [:15] para que nombres largos no destruyan el margen izquierdo.
            names = [r[0][:15]+"..." if len(r[0])>15 else r[0] for r in reversed(top_ret)]
            counts = [r[1] for r in reversed(top_ret)]
            ax2.barh(names, counts, color='#D29922')
        else:
            ax2.text(0.5, 0.5, "Sin datos", color=text_color, ha='center', va='center')
            
        self.fig2.tight_layout()
        self.canvas2.draw()

        # -- Gráfica 3: Gráfico de Área/Línea (Faltas por Día) --
        ax3 = self.fig3.add_subplot(111)
        setup_ax(ax3, "Faltas Históricas por Día")
        
        faltas_dia = data.get("faltas_por_dia", [])
        
        # Mapeo posicional (0 a 6). Array de ceros por si un día no tiene faltas históricas.
        vals = [0] * 7
        for r in faltas_dia:
            vals[int(r[0])] = r[1]
            
        # Reordenamiento Humano: La base de datos empieza en Domingo (0), pero 
        # en entornos laborales/académicos la semana gráfica debe empezar en Lunes (1).
        dias_ordered = ["Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom"]
        vals_ordered = vals[1:] + [vals[0]]
        
        ax3.plot(dias_ordered, vals_ordered, marker='o', color='#F85149', linewidth=2)
        # Relleno semi-transparente bajo la línea para crear un gráfico de área (Area Chart)
        ax3.fill_between(dias_ordered, vals_ordered, color='#F85149', alpha=0.1)
        
        # Forzar que el gráfico empiece siempre en cero para no distorsionar visualmente la gravedad
        ax3.set_ylim(bottom=0)
        
        self.fig3.tight_layout()
        self.canvas3.draw()
