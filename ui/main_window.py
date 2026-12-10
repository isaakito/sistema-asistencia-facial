"""
Módulo: ui/main_window.py
-------------------------
Responsabilidad:
    Ser la ventana raíz (Root Window) del sistema. Actúa como el orquestador principal
    de la interfaz gráfica, manejando la barra lateral (Sidebar) y alternando entre las
    distintas vistas internas sin cerrar nunca la aplicación.

Relaciones:
    - Es instanciada y lanzada directamente por `main.py`.
    - Contiene e instancia todas las demás vistas (`RegistrationView`, `RecognitionView`, 
      `AdminLoginView`, `AdminPanelView`).
    - Recibe el hilo de la cámara (`CameraThread`) y el motor de IA (`FaceDetector`) 
      para repartirlos entre las sub-vistas.

Decisiones Técnicas Críticas:
    - Uso de `QStackedWidget`: En lugar de abrir múltiples ventanas flotantes (lo cual 
      confunde al usuario y consume memoria), todas las pantallas existen una encima 
      de la otra en un "Stack". Cambiar de pantalla es simplemente hacer invisible 
      una capa y hacer visible otra, garantizando transiciones instantáneas.
    - Patrón Observador (Signals & Slots): La ventana no llama métodos directos 
      de la cámara. Se suscribe a la señal `frame_ready` y cuando la cámara dispara, 
      la ventana distribuye la imagen a la vista que esté activa.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import numpy as np
from PyQt6.QtCore import Qt, QSize
from PyQt6.QtGui import QIcon, QFont
from PyQt6.QtWidgets import (
    QMainWindow,
    QWidget,
    QHBoxLayout,
    QVBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QStatusBar,
    QFrame,
    QSizePolicy,
)

from ui.registration_view import RegistrationView
from ui.recognition_view import RecognitionView
from ui.admin_login_view import AdminLoginView
from ui.admin_panel_view import AdminPanelView
from ui.styles import DARK_STYLESHEET

from core.inference import InferenceThread
from core.attendance_manager import AttendanceManager

# Importación exclusiva para linter estático, evitando bucles de dependencias.
if TYPE_CHECKING:
    from core.camera import CameraThread
    from core.detector import FaceDetector
    from core.encryption import AESCipher
    from core.faiss_index import FaissIndex

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    """
    Controlador Global de la Interfaz Gráfica.
    Maneja el ciclo de vida de los hilos de fondo y la navegación visual.
    """

    def __init__(
        self,
        camera: "CameraThread",
        detector: "FaceDetector",
        cipher: "AESCipher",
        faiss_idx: "FaissIndex",
    ) -> None:
        super().__init__()
        
        # -- Inyección de Dependencias --
        self._camera = camera
        self._detector = detector
        self._cipher = cipher
        self._faiss_idx = faiss_idx

        # -- Arranque de Gestores en Segundo Plano --
        
        # Gestor Lógico de Auditorías
        self._attendance_manager = AttendanceManager(self)
        self._attendance_manager.attendance_registered.connect(self._on_attendance_registered)

        # Hilo Maestro de IA (Orquestador de Inferencias)
        self._inference_thread = InferenceThread(detector, faiss_idx, self._attendance_manager)
        self._inference_thread.start()

        # Estado de Navegación
        self._current_mode = "recognition"
        self._nav_buttons: dict[str, QPushButton] = {}

        # -- Ciclo de Construcción Gráfica --
        self._setup_window()
        self._build_ui()
        self._connect_signals()

        # Forzar inicio en la pantalla de guardia
        self._switch_mode("recognition")

    # -- Configuración Estructural (Boilerplate Qt) ---------------------------

    def _setup_window(self) -> None:
        """Propiedades maestras de la ventana a nivel Sistema Operativo."""
        self.setWindowTitle("FaceID — Sistema de Reconocimiento Facial Industrial")
        # Previene que la ventana se haga tan pequeña que se deformen las gráficas
        self.setMinimumSize(1280, 720)
        # Tamaño inicial recomendado para Full HD (1080p)
        self.resize(1440, 810)
        # Inyección del archivo central de diseño (QSS)
        self.setStyleSheet(DARK_STYLESHEET)

    # -- Ensamblaje de Componentes (Widgets) ----------------------------------

    def _build_ui(self) -> None:
        """Construye la partición de la pantalla: Barra Lateral (Izq) y Contenido (Der)."""
        central = QWidget()
        self.setCentralWidget(central)
        
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # -- 1. Barra Lateral de Navegación (Sidebar) --
        sidebar = QWidget()
        sidebar.setObjectName("sidebar")
        sidebar_layout = QVBoxLayout(sidebar)
        sidebar_layout.setContentsMargins(0, 0, 0, 0)
        sidebar_layout.setSpacing(0)

        # Identidad Corporativa
        title = QLabel("FACEID")
        title.setObjectName("sidebar_title")
        sidebar_layout.addWidget(title)

        subtitle = QLabel("RECONOCIMIENTO FACIAL")
        subtitle.setObjectName("sidebar_subtitle")
        sidebar_layout.addWidget(subtitle)

        sep1 = QFrame()
        sep1.setObjectName("separator")
        sep1.setFrameShape(QFrame.Shape.HLine)
        sidebar_layout.addWidget(sep1)
        sidebar_layout.addSpacing(8)

        # Botonera Principal
        btn_recognition = self._create_nav_button(
            "Reconocimiento", "recognition"
        )
        sidebar_layout.addWidget(btn_recognition)

        btn_registration = self._create_nav_button(
            "Registro", "registration"
        )
        sidebar_layout.addWidget(btn_registration)

        sidebar_layout.addSpacing(16)
        
        btn_admin = self._create_nav_button(
            "Administrador", "admin_login"
        )
        sidebar_layout.addWidget(btn_admin)

        sidebar_layout.addStretch()

        # Telemetría de Sistema (Métricas Inferiores)
        sep2 = QFrame()
        sep2.setObjectName("separator")
        sep2.setFrameShape(QFrame.Shape.HLine)
        sidebar_layout.addWidget(sep2)

        self._lbl_provider = QLabel("... Configurando motor neuronal...")
        self._lbl_provider.setObjectName("status_label")
        self._lbl_provider.setWordWrap(True)
        sidebar_layout.addWidget(self._lbl_provider)

        self._lbl_db_status = QLabel("PostgreSQL: Conectado")
        self._lbl_db_status.setObjectName("status_label")
        sidebar_layout.addWidget(self._lbl_db_status)

        self._lbl_registered_sidebar = QLabel("Identidades en RAM: 0")
        self._lbl_registered_sidebar.setObjectName("status_label")
        sidebar_layout.addWidget(self._lbl_registered_sidebar)

        sidebar_layout.addSpacing(8)
        main_layout.addWidget(sidebar)

        # -- 2. Contenedor de Vistas (QStackedWidget) --
        self._stack = QStackedWidget()
        self._stack.setStyleSheet("background-color: #0D1117;")

        # A. Lienzo de Reconocimiento (Default)
        self._recognition_view = RecognitionView(
            faiss_idx=self._faiss_idx,
        )
        self._stack.addWidget(self._recognition_view)

        # B. Formulario de Alta de Usuarios
        self._registration_view = RegistrationView(
            detector=self._detector,
            cipher=self._cipher,
            faiss_idx=self._faiss_idx,
            attendance_manager=self._attendance_manager,
        )
        self._stack.addWidget(self._registration_view)

        # C. Compuerta de Seguridad (Login)
        self._admin_login_view = AdminLoginView()
        self._admin_login_view.login_success.connect(self._on_admin_login_success)
        self._stack.addWidget(self._admin_login_view)

        # D. Panel Maestro
        self._admin_panel_view = AdminPanelView(
            attendance_manager=self._attendance_manager,
            faiss_idx=self._faiss_idx
        )
        self._admin_panel_view.logout_requested.connect(lambda: self._switch_mode("admin_login"))
        self._stack.addWidget(self._admin_panel_view)

        main_layout.addWidget(self._stack, stretch=1)

        # -- 3. Barra de Estado (Pie de Ventana) --
        self._status_bar = QStatusBar()
        self.setStatusBar(self._status_bar)

        self._status_gpu = QLabel()
        self._status_bar.addWidget(self._status_gpu)

        self._status_camera = QLabel("Sensor Óptico: Despertando...")
        self._status_bar.addWidget(self._status_camera)

        self._update_provider_status()

    def _create_nav_button(self, text: str, mode: str) -> QPushButton:
        """Fabrica botones de barra lateral con manejo interno de estados (Active/Inactive)."""
        btn = QPushButton(text)
        btn.setObjectName("nav_button")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        
        # Propiedad dinámica para aplicar estilos QSS condicionales
        btn.setProperty("active", False)
        
        btn.clicked.connect(lambda: self._switch_mode(mode))
        self._nav_buttons[mode] = btn
        return btn

    # -- Lógica de Navegación (Router Mínimo) ---------------------------------

    def _switch_mode(self, mode: str) -> None:
        """
        Intercambiador de Vistas.
        Maneja el ruteo interno y el forzado de actualizaciones estéticas.
        """
        self._current_mode = mode

        # 1. Repintar botones de la barra lateral para indicar cuál está activo
        for m, btn in self._nav_buttons.items():
            btn.setProperty("active", m == mode)
            # Truco de Qt: Obligar al motor a leer el archivo QSS de nuevo para esta propiedad
            btn.style().unpolish(btn)
            btn.style().polish(btn)

        # 2. Transición Física y Preparación de Módulos
        if mode == "recognition":
            self._stack.setCurrentWidget(self._recognition_view)
            self._recognition_view.update_registered_count()
            self._inference_thread.refresh_cache()
            
        elif mode == "registration":
            self._stack.setCurrentWidget(self._registration_view)
            
        elif mode == "admin_login":
            # Forzar limpieza de inputs de clave para seguridad
            self._admin_login_view.reset()
            self._stack.setCurrentWidget(self._admin_login_view)
            
        elif mode == "admin_panel":
            # Inyectar el ID de sesión del login hacia el panel maestro
            self._admin_panel_view.set_current_admin(self._admin_login_view._current_admin_id)
            self._stack.setCurrentWidget(self._admin_panel_view)
            
            # Recarga dura de información desde Base de Datos
            self._admin_panel_view._load_initial_data()
            self._admin_panel_view._refresh_dashboard()
            
            # Forzar botón activo en "Administrador" (Ya que admin_login y admin_panel comparten botón)
            self._nav_buttons["admin_login"].setProperty("active", True)
            self._nav_buttons["admin_login"].style().unpolish(self._nav_buttons["admin_login"])
            self._nav_buttons["admin_login"].style().polish(self._nav_buttons["admin_login"])

        # Refrescar métrica global
        self._update_registered_count()

    # -- Mapeo de Eventos Concurrentes (Signals) ------------------------------

    def _connect_signals(self) -> None:
        """Suscripciones a hilos de segundo plano."""
        # Bifurcación del flujo de video: 
        # A) Enviar a la pantalla para que el humano vea
        self._camera.frame_ready.connect(self._on_frame)
        # B) Enviar al hilo de Inferencia para que la máquina "piense"
        self._camera.frame_ready.connect(self._inference_thread.process_frame)
        
        # Conectar salida de IA con pantalla de Reconocimiento
        self._inference_thread.inference_ready.connect(self._recognition_view.on_inference_ready)
        
        # Alertas críticas
        self._camera.error_occurred.connect(self._on_camera_error)

    def _on_frame(self, frame: np.ndarray) -> None:
        """
        Enrutador (Multiplexor) de video.
        Envía los frames solo a la pantalla que el usuario esté mirando actualmente 
        para ahorrar recursos de repintado de UI (Ahorro de CPU).
        """
        if self._current_mode == "recognition":
            self._recognition_view.process_frame(frame)
        elif self._current_mode == "registration":
            self._registration_view.update_frame(frame)

    def _on_camera_error(self, error: str) -> None:
        """Aviso de fallo de hardware."""
        self._status_camera.setText(f"Hardware Óptico (Fallo): {error}")
        log.error(f"Falla crítica en CameraThread: {error}")

    def _on_attendance_registered(self, data: dict) -> None:
        """
        Receptor de la notificación de "Asistencia Exitosamente Guardada" emitida por AttendanceManager.
        Cruza la información hacia el Panel de Administrador si está abierto.
        """
        # 1. Enviar el renglón de texto a la vista 'En Vivo' del panel admin
        self._admin_panel_view.add_live_attendance(data)
        
        # 2. Si el alumno tiene "retardo", notificar activamente al operador
        if data["status"] == "retardo":
            import PyQt6.QtWidgets as QtWidgets
            QtWidgets.QMessageBox.information(
                self, 
                "Notificación de Retardo Automática", 
                f"El empleado/alumno {data['user_name']} acaba de marcar {data['status']} en la ventana de {data['subject_name']} ({data['delay_mins']} min después del límite)."
            )

    def _on_admin_login_success(self, admin_id: int):
        """El Gatekeeper aprobó la llave criptográfica. Iniciar transferencia al panel interno."""
        self._attendance_manager.log_admin_event("LOGIN", "Auditoría: Ingreso Exitoso", admin_id)
        self._switch_mode("admin_panel")

    # -- Actualizadores Telemetricos ------------------------------------------

    def _update_provider_status(self) -> None:
        """Notifica si el sistema tiene ventajas de Tarjeta de Video (CUDA/DirectML) o no."""
        provider = self._detector.provider
        if "GPU" in provider:
            status = "Hardware Dedicado Activo"
            self._status_gpu.setText(f"IA: {provider}")
            self._status_gpu.setStyleSheet("color: #3FB950;") # Verde
        else:
            status = "Modo CPU Lento"
            self._status_gpu.setText(f"IA: {provider}")
            self._status_gpu.setStyleSheet("color: #D29922;") # Amarillo/Naranja

        self._lbl_provider.setText(f"Red Neuronal: {provider} [{status}]")
        self._status_camera.setText("Hardware Óptico: En Línea")

    def _update_registered_count(self) -> None:
        """Obtiene la densidad actual de la memoria FAISS."""
        count = self._faiss_idx.total
        self._lbl_registered_sidebar.setText(f"Expedientes en RAM: {count}")

    # -- Ciclo de Vida y Autodestrucción --------------------------------------

    def closeEvent(self, event) -> None:
        """
        El usuario hizo click en la 'X' de la ventana.
        No se puede cerrar de golpe o la cámara y los hilos dejarán referencias corruptas en RAM.
        """
        log.info("Interrupción iniciada. Apagando el Motor FaceID...")
        
        # 1. Enviar señal de terminación cortés a los hilos eternos (while True)
        self._camera.stop()
        self._inference_thread.stop()
        
        # 2. Esperar como máximo 3 segundos a que terminen sus bucles
        self._camera.wait(3000)
        self._inference_thread.wait(3000)
        
        # 3. Permitir que el Sistema Operativo cierre la ventana
        event.accept()
