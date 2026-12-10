"""
Módulo: ui/admin_panel_view.py
──────────────────────────────
Responsabilidad:
    Proveer la interfaz maestra para el control del sistema por parte del personal autorizado (Administradores).
    Actúa como un contenedor de múltiples submódulos visuales (Tabs) delegando responsabilidades 
    a componentes especializados como el Dashboard o la bitácora de logs.

Relaciones:
    - Es instanciado por `ui.main_window.py` cuando un administrador pasa el control de seguridad (`admin_login_view.py`).
    - Integra directamente `ui.dashboard_view.py` y `ui.admin_logs_view.py`.
    - Comunica borrados masivos a `core.faiss_index.py` y genera logs en `core.attendance_manager.py`.

Decisiones Técnicas Críticas:
    - Borrado Nuclear (Zona de Peligro): En lugar de truncar toda la base de datos (lo cual destruiría los horarios 
      y cuentas de los administradores), el comando `Limpiar Sistema` hace operaciones DELETE sobre tablas específicas
      (User, Attendance, AccessLog). Además, sincroniza la limpieza física forzando a FAISS a vaciar la memoria RAM
      (`self._faiss_idx.reset()`) para evitar que la IA siga reconociendo a personas borradas.
"""

from datetime import datetime, time, date

from PyQt6.QtCore import Qt, QDate, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QTabWidget, QLabel, 
    QTableWidget, QTableWidgetItem, QHeaderView, QPushButton,
    QDateEdit, QComboBox, QLineEdit, QFormLayout, QTimeEdit, QMessageBox, QFrame
)

from sqlalchemy import select, delete

from config.database import run_async, get_session_factory, User, AccessLog
from core.attendance_models import Schedule, Attendance, Administrator
from core.pdf_generator import PDFGeneratorThread

from ui.dashboard_view import DashboardView
from ui.admin_logs_view import AdminLogsView


class AdminPanelView(QWidget):
    """
    Controlador Visual del Panel de Administración.
    Gestiona la navegación entre pestañas y las operaciones CRUD de horarios y usuarios.
    """
    
    # Señal enviada a MainWindow para destruir esta vista y volver al modo Cámara
    logout_requested = pyqtSignal()

    def __init__(self, attendance_manager=None, faiss_idx=None, parent=None):
        super().__init__(parent)
        # Inyección de dependencias para operaciones cruzadas
        self._attendance_manager = attendance_manager
        self._faiss_idx = faiss_idx
        
        # Rastreo de la sesión actual para inyectarlo en los registros de auditoría
        self._current_admin_id = None
        
        self._build_ui()
        self._load_initial_data()

    def set_current_admin(self, admin_id: int):
        """
        Invocado por MainWindow inmediatamente después de un Login exitoso.
        Vincula todas las acciones destructivas a este ID de administrador.
        """
        self._current_admin_id = admin_id

    def _build_ui(self):
        """Estructura general de la pantalla usando QTabWidget."""
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(20, 20, 20, 20)

        # ── Cabecera (Header) ──
        header_layout = QHBoxLayout()
        header = QLabel("Panel de Administrador")
        header.setObjectName("section_title")
        header_layout.addWidget(header)
        header_layout.addStretch()
        
        btn_logout = QPushButton("Cerrar Sesión")
        btn_logout.setObjectName("btn_secondary")
        btn_logout.clicked.connect(self._on_logout)
        header_layout.addWidget(btn_logout)
        
        main_layout.addLayout(header_layout)

        # ── Pestañas (Tabs) ──
        self.tabs = QTabWidget()
        self.tabs.setObjectName("admin_tabs")
        
        # Construcción lógica de cada sección
        self.tab_live = QWidget()
        self.tab_history = QWidget()
        self.tab_schedules = QWidget()
        
        # Inyección de módulos externos complejos
        self.tab_dashboard = DashboardView()
        self.tab_logs = AdminLogsView()

        self.tabs.addTab(self.tab_live, "En Vivo")
        self.tabs.addTab(self.tab_history, "Historial de Asistencia")
        self.tabs.addTab(self.tab_schedules, "Gestión de Horarios")
        self.tabs.addTab(self.tab_dashboard, "Dashboard")
        self.tabs.addTab(self.tab_logs, "Historial de Accesos")

        # Construcción interna de pestañas simples
        self._build_tab_live()
        self._build_tab_history()
        self._build_tab_schedules()

        main_layout.addWidget(self.tabs)
        
    def _on_logout(self):
        """Cierra la sesión y deja un registro de auditoría irrevocable."""
        if self._attendance_manager:
            self._attendance_manager.log_admin_event(
                "LOGOUT", "Cierre de sesión manual", self._current_admin_id
            )
        self.logout_requested.emit()

    # ── TAB 1: Monitoreo En Vivo ──────────────────────────────────────────────

    def _build_tab_live(self):
        """Pantalla diseñada para secretarias/guardias. Muestra el flujo en tiempo real."""
        layout = QVBoxLayout(self.tab_live)
        
        desc = QLabel("Asistencias registradas en el día de hoy.")
        desc.setObjectName("section_desc")
        layout.addWidget(desc)

        self.table_live = QTableWidget(0, 4)
        self.table_live.setHorizontalHeaderLabels(["Hora", "Alumno", "Materia", "Estado"])
        self.table_live.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table_live.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table_live)

    def add_live_attendance(self, data: dict):
        """
        Receptor de la señal `attendance_registered` desde el Gestor de Asistencias.
        Evita que el administrador tenga que refrescar la pantalla manualmente.
        """
        row = self.table_live.rowCount()
        self.table_live.insertRow(row)
        
        self.table_live.setItem(row, 0, QTableWidgetItem(data["time_str"]))
        self.table_live.setItem(row, 1, QTableWidgetItem(data["user_name"]))
        self.table_live.setItem(row, 2, QTableWidgetItem(data["subject_name"]))
        
        status_item = QTableWidgetItem(data["status"].capitalize())
        
        # Feedback visual semáforo usando Qt Global Colors
        if data["status"] == "puntual":
            status_item.setForeground(Qt.GlobalColor.green)
        elif data["status"] == "retardo":
            status_item.setForeground(Qt.GlobalColor.darkYellow)
        else:
            status_item.setForeground(Qt.GlobalColor.red)
            
        self.table_live.setItem(row, 3, status_item)

    # ── TAB 2: Historial y Búsquedas ──────────────────────────────────────────

    def _build_tab_history(self):
        """Buscador relacional avanzado para reportes históricos."""
        layout = QVBoxLayout(self.tab_history)

        # ── Controles de Búsqueda ──
        filters_layout = QHBoxLayout()
        
        self.filter_date = QDateEdit(QDate.currentDate())
        self.filter_date.setCalendarPopup(True)
        filters_layout.addWidget(QLabel("Fecha:"))
        filters_layout.addWidget(self.filter_date)

        self.filter_subject = QComboBox()
        self.filter_subject.addItem("Todas las materias", None)
        filters_layout.addWidget(QLabel("Materia:"))
        filters_layout.addWidget(self.filter_subject)

        # Permite buscar alumnos usando la cláusula SQL "LIKE %texto%" de forma nativa
        self.filter_student = QLineEdit()
        self.filter_student.setPlaceholderText("Nombre del alumno...")
        filters_layout.addWidget(QLabel("Alumno:"))
        filters_layout.addWidget(self.filter_student)

        btn_search = QPushButton("Buscar")
        btn_search.setObjectName("btn_secondary")
        btn_search.clicked.connect(self._search_history)
        filters_layout.addWidget(btn_search)

        self.btn_export = QPushButton("Exportar PDF")
        self.btn_export.setObjectName("btn_primary")
        self.btn_export.clicked.connect(self._export_pdf)
        filters_layout.addWidget(self.btn_export)

        layout.addLayout(filters_layout)

        # ── Matriz de Resultados ──
        self.table_history = QTableWidget(0, 5)
        self.table_history.setHorizontalHeaderLabels(["Fecha", "Materia", "Alumno", "Matrícula", "Estado"])
        self.table_history.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table_history.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self.table_history)
        
        # Caché temporal para no tener que consultar a BD al momento de exportar el PDF
        self._current_history_data = []

    def _search_history(self):
        """Ejecuta la minería de datos y actualiza la tabla."""
        q_date = self.filter_date.date().toPyDate()
        q_subj_id = self.filter_subject.currentData()
        q_student = self.filter_student.text().strip().lower()

        data = run_async(self._async_search_history(q_date, q_subj_id, q_student))
        self._current_history_data = data

        self.table_history.setRowCount(0)
        for row, item in enumerate(data):
            self.table_history.insertRow(row)
            self.table_history.setItem(row, 0, QTableWidgetItem(str(item['date'])))
            self.table_history.setItem(row, 1, QTableWidgetItem(item['subject_name']))
            self.table_history.setItem(row, 2, QTableWidgetItem(item['full_name']))
            self.table_history.setItem(row, 3, QTableWidgetItem(item['id_number']))
            self.table_history.setItem(row, 4, QTableWidgetItem(item['status'].capitalize()))

    async def _async_search_history(self, q_date: date, q_subj_id: int, q_student: str) -> list[dict]:
        """Triple INNER JOIN (Asistencias -> Usuarios -> Horarios) optimizado."""
        factory = get_session_factory()
        async with factory() as session:
            stmt = select(Attendance, User, Schedule).join(User, Attendance.user_id == User.id).join(Schedule, Attendance.schedule_id == Schedule.id)
            
            # Filtro duro por fecha
            stmt = stmt.where(Attendance.date == q_date)
            # Filtro dinámico por materia
            if q_subj_id:
                stmt = stmt.where(Attendance.schedule_id == q_subj_id)
            
            result = await session.execute(stmt)
            rows = result.all()

            data = []
            for att, user, sch in rows:
                # Filtro dinámico por nombre (Ejecutado en memoria de Python para admitir variaciones sutiles)
                if q_student and q_student not in user.full_name.lower():
                    continue
                data.append({
                    "date": att.date,
                    "subject_name": sch.subject_name,
                    "full_name": user.full_name,
                    "id_number": user.id_number,
                    "status": att.status
                })
            return data

    def _export_pdf(self):
        """Inicia el QThread de ReportLab."""
        if not self._current_history_data:
            QMessageBox.warning(self, "Atención", "No hay datos para exportar. Realice una búsqueda primero.")
            return

        filters = f"Fecha: {self.filter_date.date().toString('yyyy-MM-dd')} | Materia: {self.filter_subject.currentText()} | Alumno: {self.filter_student.text() or 'Todos'}"
        
        # Bloquear botón para evitar 10 exportaciones simultáneas
        self.btn_export.setEnabled(False)
        self.btn_export.setText("Generando...")

        self.pdf_thread = PDFGeneratorThread(self._current_history_data, filters)
        self.pdf_thread.finished_success.connect(self._on_pdf_success)
        self.pdf_thread.finished_error.connect(self._on_pdf_error)
        self.pdf_thread.start()

    def _on_pdf_success(self, filepath: str):
        self.btn_export.setEnabled(True)
        self.btn_export.setText("Exportar PDF")
        QMessageBox.information(self, "PDF Generado", f"El reporte ha sido guardado exitosamente en:\n{filepath}")

    def _on_pdf_error(self, error: str):
        self.btn_export.setEnabled(True)
        self.btn_export.setText("Exportar PDF")
        QMessageBox.critical(self, "Error", f"Ocurrió un error al generar el PDF:\n{error}")

    # ── TAB 3: Gestión de Horarios y Zona de Peligro ──────────────────────────

    def _build_tab_schedules(self):
        """Control del esqueleto del calendario escolar e inyección de botones críticos."""
        layout = QVBoxLayout(self.tab_schedules)

        # ── Listado Actual ──
        self.table_sched = QTableWidget(0, 6)
        self.table_sched.setHorizontalHeaderLabels(["Materia", "Código", "Día", "Inicio", "Fin", "Salón"])
        self.table_sched.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table_sched.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        layout.addWidget(self.table_sched)

        btn_delete = QPushButton("Eliminar Horario Seleccionado")
        btn_delete.setObjectName("btn_secondary")
        btn_delete.clicked.connect(self._delete_schedule)
        layout.addWidget(btn_delete)

        # ── Formulario de Alta ──
        form_layout = QFormLayout()
        
        self.f_subject = QLineEdit()
        self.f_code = QLineEdit()
        self.f_teacher = QLineEdit()
        
        self.f_day = QComboBox()
        self.f_day.addItems(["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"])
        
        self.f_start = QTimeEdit()
        self.f_end = QTimeEdit()
        self.f_room = QLineEdit()

        form_layout.addRow("Nombre de la Materia:", self.f_subject)
        form_layout.addRow("Código:", self.f_code)
        form_layout.addRow("Maestro:", self.f_teacher)
        form_layout.addRow("Día de la semana:", self.f_day)
        form_layout.addRow("Hora de Inicio:", self.f_start)
        form_layout.addRow("Hora de Fin:", self.f_end)
        form_layout.addRow("Salón:", self.f_room)

        layout.addLayout(form_layout)

        btn_add = QPushButton("Agregar Horario")
        btn_add.setObjectName("btn_primary")
        btn_add.clicked.connect(self._add_schedule)
        layout.addWidget(btn_add)
        
        # ── ZONA DE PELIGRO (Reseteos) ──
        danger_layout = QVBoxLayout()
        danger_layout.setContentsMargins(0, 20, 0, 0)
        
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet("background-color: #F85149; max-height: 2px;")
        danger_layout.addWidget(sep)
        
        danger_lbl = QLabel("Zona de Configuración Crítica")
        danger_lbl.setStyleSheet("color: #F85149; font-weight: bold; font-size: 14px;")
        danger_layout.addWidget(danger_lbl)
        
        btn_reset = QPushButton("Limpiar Sistema")
        btn_reset.setStyleSheet("background-color: #DA3633; color: white; font-weight: bold;")
        btn_reset.clicked.connect(self._on_reset_system)
        danger_layout.addWidget(btn_reset)
        
        layout.addLayout(danger_layout)

    def _load_initial_data(self):
        """Rellena datos a través de todas las pestañas al entrar."""
        schedules = run_async(self._async_load_schedules())
        
        self.table_sched.setRowCount(0)
        self.filter_subject.clear()
        self.filter_subject.addItem("Todas las materias", None)

        days = ["Lunes", "Martes", "Miércoles", "Jueves", "Viernes", "Sábado", "Domingo"]

        for row, sch in enumerate(schedules):
            self.table_sched.insertRow(row)
            self.table_sched.setItem(row, 0, QTableWidgetItem(sch.subject_name))
            self.table_sched.setItem(row, 1, QTableWidgetItem(sch.subject_code))
            self.table_sched.setItem(row, 2, QTableWidgetItem(days[sch.day_of_week]))
            self.table_sched.setItem(row, 3, QTableWidgetItem(sch.start_time.strftime("%H:%M")))
            self.table_sched.setItem(row, 4, QTableWidgetItem(sch.end_time.strftime("%H:%M")))
            self.table_sched.setItem(row, 5, QTableWidgetItem(sch.room_name))
            
            # Persistir la ID real en la memoria de la tabla de Qt (UserRole) para borrados posteriores
            self.table_sched.item(row, 0).setData(Qt.ItemDataRole.UserRole, sch.id)

            self.filter_subject.addItem(sch.subject_name, sch.id)
            
        self.tab_logs.load_initial_data()

    def _refresh_dashboard(self):
        """Propaga actualización al componente hijo."""
        self.tab_dashboard.refresh_data()

    async def _async_load_schedules(self) -> list[Schedule]:
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(select(Schedule).where(Schedule.is_active == True))
            return list(result.scalars().all())

    def _add_schedule(self):
        """Validación de front-end y delegación a backend."""
        sub = self.f_subject.text().strip()
        code = self.f_code.text().strip()
        teacher = self.f_teacher.text().strip()
        room = self.f_room.text().strip()
        
        if not all([sub, code, teacher, room]):
            QMessageBox.warning(self, "Error", "Complete todos los campos requeridos para evitar inconsistencias.")
            return

        day = self.f_day.currentIndex()
        st = self.f_start.time().toPyTime()
        et = self.f_end.time().toPyTime()

        run_async(self._async_add_schedule(sub, code, teacher, day, st, et, room))
        
        # Auditoría Obligatoria
        if self._attendance_manager:
            self._attendance_manager.log_admin_event(
                "SCHEDULE_ADD", f"Agregó horario: {sub}", self._current_admin_id
            )
        
        # Limpieza UX
        self.f_subject.clear()
        self.f_code.clear()
        self.f_teacher.clear()
        self.f_room.clear()
        
        self._load_initial_data()
        QMessageBox.information(self, "Éxito", "El calendario del motor de Asistencias ha sido actualizado.")

    async def _async_add_schedule(self, sub, code, teacher, day, st, et, room):
        factory = get_session_factory()
        async with factory() as session:
            sch = Schedule(
                subject_name=sub, subject_code=code, teacher_name=teacher,
                day_of_week=day, start_time=st, end_time=et, room_name=room
            )
            session.add(sch)
            await session.commit()

    def _delete_schedule(self):
        """
        Borrado duro. Nota: En sistemas futuros, si los horarios tienen dependencias en cascada con 
        asistencias antiguas, esto debería cambiarse a un 'Soft Delete' (`is_active=False`).
        """
        row = self.table_sched.currentRow()
        if row < 0:
            return
            
        sch_id = self.table_sched.item(row, 0).data(Qt.ItemDataRole.UserRole)
        sch_name = self.table_sched.item(row, 0).text()
        
        reply = QMessageBox.question(
            self, "Confirmar", 
            f"¿Destruir permanentemente la malla curricular de {sch_name}?", 
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No
        )
        if reply == QMessageBox.StandardButton.Yes:
            run_async(self._async_delete_schedule(sch_id))
            
            if self._attendance_manager:
                self._attendance_manager.log_admin_event(
                    "SCHEDULE_DELETE", f"Eliminó horario: {sch_name}", self._current_admin_id
                )
            self._load_initial_data()

    async def _async_delete_schedule(self, sch_id: int):
        factory = get_session_factory()
        async with factory() as session:
            await session.execute(delete(Schedule).where(Schedule.id == sch_id))
            await session.commit()
            
    def _on_reset_system(self):
        """
        Protocolo de Limpieza Total.
        Cubre la limpieza del Disco Duro (Base de Datos) y de la RAM (FAISS).
        """
        msg = ("ADVERTENCIA CRÍTICA:\n\n"
               "Esta acción eliminará permanentemente TODOS los alumnos registrados, "
               "incluyendo sus fotos comprimidas, vectores matemáticos, historiales de asistencia "
               "y registros de acceso (logs).\n\n"
               "La estructura de horarios y cuentas de administrador no se borrarán.\n\n"
               "Esta acción NO SE PUEDE DESHACER. ¿Desea continuar de todos modos?")
        reply = QMessageBox.warning(
            self, 
            "Confirmación de Reseteo Total", 
            msg, 
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            QMessageBox.StandardButton.No
        )
        
        if reply == QMessageBox.StandardButton.Yes:
            # 1. Limpieza de Disco (Postgres)
            run_async(self._async_reset_system())
            
            # 2. Limpieza de RAM (Previene que la cámara siga reconociendo a los eliminados)
            if self._faiss_idx:
                self._faiss_idx.reset()
            
            # 3. Registro permanente del cataclismo
            if self._attendance_manager:
                self._attendance_manager.log_admin_event(
                    "TOTAL_RESET", "Se ejecutó limpieza completa del sistema a cero.", self._current_admin_id
                )
                
            self._load_initial_data()
            self._refresh_dashboard()
            QMessageBox.information(self, "Sistema Limpio", "Todos los alumnos y registros han sido eliminados de la persistencia y la memoria en vivo.")
            
    async def _async_reset_system(self):
        """
        Ejecución directa de Queries SQL de borrado.
        El orden (Attendance -> AccessLog -> User) evita violaciones de llaves foráneas (Foreign Key Restraints).
        """
        factory = get_session_factory()
        async with factory() as session:
            await session.execute(delete(Attendance))
            await session.execute(delete(AccessLog))
            await session.execute(delete(User))
            await session.commit()
