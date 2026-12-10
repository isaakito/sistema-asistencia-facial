"""
Módulo: core/attendance_manager.py
----------------------------------
Responsabilidad:
    Ejecutar las reglas de negocio de la institución sobre el tiempo y la asistencia.
    Decide automáticamente si un alumno está a tiempo, tiene un retardo o amerita una falta,
    eliminando la necesidad de que los profesores pasen lista manualmente.

Relaciones:
    - Instanciado una única vez por `ui.main_window.py`.
    - Invocado por `core.inference.py` cada vez que se reconoce un rostro válido (Puntualidad/Retardo).
    - Mantiene un temporizador autónomo (`QTimer`) que consulta la base de datos sin intervención humana (Faltas).

Decisiones Técnicas Críticas:
    - Desacoplamiento del Reconocimiento Facial: La inteligencia artificial (`inference.py`) no sabe qué es un "retardo" ni qué hora es; 
      solo sabe a "quién" acaba de ver. Este módulo recibe el ID y se encarga del resto. Si la institución cambia 
      sus políticas de retardo mañana, el motor de IA no se toca en absoluto.
    - Manejo Asíncrono (`run_async`): Todas las consultas a la base de datos se envían a un hilo de fondo. 
      Si la base de datos se ralentiza, la cámara y el reconocimiento seguirán funcionando a 30 FPS.
"""

import logging
from datetime import datetime, date, time, timedelta

from sqlalchemy import select, and_
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from config.database import run_async, get_session_factory, User
from core.attendance_models import Schedule, Attendance, AdminLog

log = logging.getLogger(__name__)


class AttendanceManager(QObject):
    """
    Controlador central de la lógica de tiempo y asistencia.

    Módulos que lo usan:
        - `core/inference.py`: Para notificar que un alumno acaba de pasar frente a la cámara.
        - `ui/admin_panel_view.py`: Para registrar las acciones críticas de los administradores en la bitácora.

    Atributos importantes:
        - _timer (QTimer): Reloj interno de PyQt6 que despierta cada 60 segundos para ejecutar `_check_missing_students`.
    """
    
    # Señal enviada a la UI (específicamente a la pestaña "En Vivo") 
    # para actualizar la tabla inmediatamente después de insertar el registro en la BD.
    attendance_registered = pyqtSignal(dict)

    def __init__(self, parent=None):
        """
        Inicializa el gestor y enciende el temporizador de faltas automáticas.
        """
        super().__init__(parent)
        
        # Este temporizador es el responsable de las "Faltas" (Ausencias).
        # Cada 60,000 milisegundos (1 minuto) evalúa si alguna clase acaba de terminar.
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._check_missing_students)
        self._timer.start(60000)

    # -- Reglas de Llegada (Puntual / Retardo) -----------------------------

    def register_check_in(self, user_id: int) -> None:
        """
        Punto de entrada síncrono. Dispara la evaluación de asistencia en segundo plano.
        
        Args:
            user_id: El identificador único del alumno reconocido por la IA.
        """
        now = datetime.now()
        current_time = now.time()
        current_date = now.date()
        # En Python, 0 = Lunes, 6 = Domingo. Coincide exactamente con la BD.
        day_of_week = now.weekday()

        # Delegamos el trabajo a un hilo asíncrono para liberar a la cámara inmediatamente.
        run_async(self._async_register(user_id, current_date, current_time, day_of_week))

    async def _async_register(self, user_id: int, current_date: date, current_time: time, day_of_week: int) -> None:
        """
        Cuerpo principal de la regla de negocio para registro presencial.
        
        Flujo de Decisión:
            1. ¿Hay alguna clase asignada a este día y hora?
            2. Si la hay, ¿El alumno ya se registró hoy para esta clase? (Evita duplicados si se queda parado en la cámara).
            3. Si no se ha registrado, ¿Cuántos minutos han pasado desde el inicio de la clase?
            4. Si pasaron <= 10 mins: Es "puntual". Si pasaron > 10 mins: Es "retardo".
        """
        factory = get_session_factory()
        async with factory() as session:
            # 1. Búsqueda de clases activas para el día de hoy
            stmt = select(Schedule).where(
                and_(
                    Schedule.day_of_week == day_of_week,
                    Schedule.is_active == True
                )
            )
            result = await session.execute(stmt)
            schedules = result.scalars().all()

            active_schedule = None
            for sch in schedules:
                start_dt = datetime.combine(current_date, sch.start_time)
                
                # Regla: Se permite registrar asistencia desde 15 minutos ANTES de que empiece la clase.
                # Consecuencia: Si un alumno llega 20 mins antes, no se registrará hasta que falten 15 mins.
                checkin_start = (start_dt - timedelta(minutes=15)).time()
                
                if checkin_start <= current_time <= sch.end_time:
                    active_schedule = sch
                    break

            # Si son vacaciones o no hay clases en este horario, no se hace nada.
            if not active_schedule:
                return

            # 2. Protección contra Spam (Doble Check-in)
            stmt = select(Attendance).where(
                and_(
                    Attendance.user_id == user_id,
                    Attendance.schedule_id == active_schedule.id,
                    Attendance.date == current_date
                )
            )
            existing = await session.execute(stmt)
            if existing.scalar_one_or_none() is not None:
                # El alumno ya registró su asistencia hoy, silenciamos el evento.
                return

            # 3. Matemáticas de Tiempo
            start_dt = datetime.combine(current_date, active_schedule.start_time)
            curr_dt = datetime.combine(current_date, current_time)
            
            diff_mins = (curr_dt - start_dt).total_seconds() / 60.0
            
            # 4. Clasificación: Modificar este número cambia la política de la empresa/escuela.
            if diff_mins <= 10:
                status = "puntual"
                delay_mins = 0
            else:
                status = "retardo"
                delay_mins = int(diff_mins)

            # Obtención del nombre para mostrarlo en la interfaz en vivo
            user_res = await session.execute(select(User).where(User.id == user_id))
            user = user_res.scalar_one_or_none()
            if not user or user.access_level != "permitido":
                return

            # Inserción definitiva en PostgreSQL
            att = Attendance(
                user_id=user_id,
                schedule_id=active_schedule.id,
                date=current_date,
                check_in_time=current_time,
                status=status
            )
            session.add(att)
            await session.commit()

            # Disparo de actualización a la Interfaz de Usuario
            self.attendance_registered.emit({
                "user_name": user.full_name,
                "subject_name": active_schedule.subject_name,
                "status": status,
                "delay_mins": delay_mins,
                "time_str": current_time.strftime("%H:%M:%S")
            })
            log.info(f"Asistencia validada: {user.full_name} en {active_schedule.subject_name} [{status}]")

    # -- Reglas de Ausentismo (Faltas) -------------------------------------

    def _check_missing_students(self) -> None:
        """
        Disparado por el QTimer interno cada minuto.
        Evalúa si el sistema debe cerrar una clase y penalizar a los ausentes.
        """
        now = datetime.now()
        run_async(self._async_check_missing(now.date(), now.time(), now.weekday()))

    async def _async_check_missing(self, current_date: date, current_time: time, day_of_week: int) -> None:
        """
        Logica de cierre de clase.

        Mecánica:
            Revisa todas las clases del día. Si encuentra una clase cuya hora de fin (`end_time`) 
            acaba de ser rebasada (hace menos de 60 segundos), asume que la clase terminó en este instante.
            Luego, cruza la lista de TODO el alumnado contra la lista de quienes tienen un registro 
            hoy en esa clase. Quien no aparezca, recibe una "falta".
        """
        factory = get_session_factory()
        async with factory() as session:
            stmt = select(Schedule).where(
                and_(
                    Schedule.day_of_week == day_of_week,
                    Schedule.is_active == True
                )
            )
            result = await session.execute(stmt)
            schedules = result.scalars().all()

            for sch in schedules:
                end_dt = datetime.combine(current_date, sch.end_time)
                curr_dt = datetime.combine(current_date, current_time)
                
                diff_secs = (curr_dt - end_dt).total_seconds()
                
                # Ventana de disparo: Solo ejecuta el castigo si la clase terminó hace entre 0 y 59 segundos.
                # Si el sistema se apaga durante el fin de una clase, este bloque no penalizará retroactivamente al encender,
                # previniendo alteraciones masivas accidentales.
                if 0 <= diff_secs < 60:
                    log.info(f"Monitor: La clase {sch.subject_name} ha concluido. Auditando asistencias...")
                    
                    # 1. Obtención del padrón completo de alumnos con acceso
                    users_res = await session.execute(select(User).where(User.access_level == "permitido"))
                    users = users_res.scalars().all()
                    
                    # 2. Padrón de asistentes a esta clase específica el día de hoy
                    att_res = await session.execute(
                        select(Attendance.user_id).where(
                            and_(
                                Attendance.schedule_id == sch.id,
                                Attendance.date == current_date
                            )
                        )
                    )
                    # Convertimos a un Set de Python (Hash Set) para que la búsqueda sea O(1) y no O(N)
                    present_user_ids = {row for row in att_res.scalars()}
                    
                    # 3. Penalización algorítmica
                    missing_count = 0
                    for u in users:
                        if u.id not in present_user_ids:
                            # Inserción de la falta en BD. `check_in_time` se fuerza a NULL.
                            falta = Attendance(
                                user_id=u.id,
                                schedule_id=sch.id,
                                date=current_date,
                                check_in_time=None,
                                status="falta"
                            )
                            session.add(falta)
                            missing_count += 1
                            
                    await session.commit()
                    log.info(f"Cierre de clase {sch.subject_name}: Se aplicaron {missing_count} faltas automáticas.")

    # -- Utilidades de Auditoría (Bitácora) --------------------------------

    def log_admin_event(self, event_type: str, description: str, admin_id: int | None = None) -> None:
        """
        Punto de entrada síncrono para el registro de auditoría de seguridad.
        """
        run_async(self._async_log_event(event_type, description, admin_id))

    async def _async_log_event(self, event_type: str, description: str, admin_id: int | None) -> None:
        """
        Inserta de forma inmutable un evento administrativo crítico en la base de datos.
        Ejemplos: Inicio de sesión, reseteo del sistema, eliminación de horarios.
        
        Si `admin_id` es None, se asume que el evento fue ejecutado por el propio Sistema.
        """
        factory = get_session_factory()
        async with factory() as session:
            new_log = AdminLog(
                admin_id=admin_id,
                event_type=event_type,
                description=description
            )
            session.add(new_log)
            await session.commit()
