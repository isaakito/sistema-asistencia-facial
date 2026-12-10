"""
Módulo: ui/admin_logs_view.py
─────────────────────────────
Responsabilidad:
    Proporcionar una interfaz de solo lectura para auditar las acciones críticas del sistema.
    Permite a RRHH o auditores informáticos revisar "quién hizo qué y a qué hora".

Relaciones:
    - Es incrustada como una pestaña secundaria dentro de `ui.admin_panel_view.py`.
    - Consume el modelo `AdminLog` y se nutre indirectamente por `core.attendance_manager.py`.

Decisiones Técnicas Críticas:
    - Left Outer Join (SQL): Un log puede ser disparado por un humano (ej. "Admin123 borró un usuario") o
      por el sistema automáticamente (ej. "Cierre de clase"). Cuando lo hace el sistema, `admin_id` es NULL. 
      Si usáramos un INNER JOIN estándar, las acciones del sistema desaparecerían del registro visual.
      Usar `outerjoin()` previene esta fuga de información crítica.
"""

from datetime import datetime, date

from PyQt6.QtCore import Qt, QDate
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, 
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton,
    QDateEdit, QComboBox
)

from sqlalchemy import select, func

from config.database import run_async, get_session_factory
from core.attendance_models import AdminLog, Administrator


class AdminLogsView(QWidget):
    """
    Vista de Auditoría de Seguridad.
    
    Características:
        - Interfaz bloqueada (NoEditTriggers) para evitar manipulación de la bitácora.
        - Filtros por fecha exacta y por cuenta de Administrador.
    """

    def __init__(self, parent=None):
        super().__init__(parent)
        self._build_ui()

    def _build_ui(self):
        """Ensambla los widgets de PyQt6."""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        # ── Controles de Filtrado (Cabecera) ──
        filters_layout = QHBoxLayout()
        
        # QDateEdit con calendario emergente
        self.filter_date = QDateEdit(QDate.currentDate())
        self.filter_date.setCalendarPopup(True)
        filters_layout.addWidget(QLabel("Fecha:"))
        filters_layout.addWidget(self.filter_date)

        # QComboBox para filtrar a un culpable en específico
        self.filter_admin = QComboBox()
        self.filter_admin.addItem("Todos los administradores", None)
        filters_layout.addWidget(QLabel("Admin:"))
        filters_layout.addWidget(self.filter_admin)

        btn_search = QPushButton("Buscar")
        btn_search.setObjectName("btn_secondary")
        btn_search.clicked.connect(self.load_logs)
        filters_layout.addWidget(btn_search)
        
        filters_layout.addStretch()
        layout.addLayout(filters_layout)

        # ── Matriz de Datos (Tabla) ──
        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Fecha y Hora", "Administrador", "Tipo de Evento", "Descripción"])
        
        # Comportamiento elástico: La descripción (índice 3) absorbe todo el espacio sobrante de la pantalla.
        self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.Stretch)
        # Las primeras tres columnas se ajustan al ancho de su propio texto
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        
        # Seguridad UI: Impide hacer doble clic y alterar un log
        self.table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        # UX: Al hacer clic, se selecciona toda la fila, no solo una celda
        self.table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        
        layout.addWidget(self.table)

    def load_initial_data(self):
        """
        Gatillo invocado por la ventana principal al entrar a la pestaña.
        Rellena la lista de administradores activos y carga los eventos de 'Hoy'.
        """
        admins = run_async(self._async_load_admins())
        
        self.filter_admin.clear()
        self.filter_admin.addItem("Todos los administradores", None)
        
        # Inserción de administradores (Texto Visible, Valor Oculto)
        for admin_obj in admins:
            self.filter_admin.addItem(admin_obj.username, admin_obj.id)
            
        self.filter_date.setDate(QDate.currentDate())
        self.load_logs()

    def load_logs(self):
        """Captura los filtros visuales, solicita a PostgreSQL y dibuja la tabla."""
        query_date = self.filter_date.date().toPyDate()
        query_admin_id = self.filter_admin.currentData()

        # Llamada bloqueante a la DB (Es aceptable aquí porque el administrador hizo clic manual)
        data = run_async(self._async_search_logs(query_date, query_admin_id))

        # Purgado de la tabla vieja
        self.table.setRowCount(0)
        
        for row, (log_entry, admin_username) in enumerate(data):
            self.table.insertRow(row)
            
            # Formateo ISO 8601 a string humano
            dt_str = log_entry.timestamp.strftime("%Y-%m-%d %H:%M:%S")
            
            # Si `admin_username` es None, significa que la acción fue ejecutada por el QTimer interno
            admin_name = admin_username if admin_username else "Sistema"
            
            self.table.setItem(row, 0, QTableWidgetItem(dt_str))
            self.table.setItem(row, 1, QTableWidgetItem(admin_name))
            self.table.setItem(row, 2, QTableWidgetItem(log_entry.event_type))
            self.table.setItem(row, 3, QTableWidgetItem(log_entry.description))

    # ── Transacciones Asíncronas con Base de Datos ────────────────────────

    async def _async_load_admins(self) -> list[Administrator]:
        """Obtiene la lista plana de cuentas administrativas."""
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(select(Administrator))
            return list(result.scalars().all())

    async def _async_search_logs(self, query_date: date, query_admin_id: int | None) -> list[tuple[AdminLog, str | None]]:
        """
        Realiza la búsqueda filtrada de la bitácora.
        
        Returns:
            Lista de tuplas donde el elemento [0] es el objeto modelo (AdminLog)
            y el [1] es el nombre de usuario opcional (str).
        """
        factory = get_session_factory()
        async with factory() as session:
            # SQLAlchemy: select(A, B.nombre).outerjoin(B) asegura que las filas de A sobrevivan
            # aunque B no exista para esa fila en específico.
            stmt = select(AdminLog, Administrator.username)\
                   .outerjoin(Administrator, AdminLog.admin_id == Administrator.id)\
                   .where(func.date(AdminLog.timestamp) == query_date)\
                   .order_by(AdminLog.timestamp.desc())
            
            if query_admin_id:
                stmt = stmt.where(AdminLog.admin_id == query_admin_id)
            
            result = await session.execute(stmt)
            # Devuelve una lista plana de lo que se extrajo
            return list(result.all())
