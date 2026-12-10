"""
Módulo: ui/admin_login_view.py
──────────────────────────────
Responsabilidad:
    Proteger el acceso al Panel de Administración y evitar brechas de seguridad por parte de 
    personal no autorizado o alumnos. 

Relaciones:
    - Es instanciada por `ui.main_window.py`. Solo si esta vista emite `login_success`, 
      la ventana principal revelará la interfaz secreta `ui.admin_panel_view.py`.

Decisiones Técnicas Críticas:
    - Verificación Bcrypt: Por mandato de seguridad, el sistema JAMÁS extrae la contraseña 
      de la base de datos para compararla. La base de datos solo envía el Hash. Este módulo 
      toma la contraseña plana ingresada, le aplica el mismo algoritmo criptográfico y compara los Hashes.
    - Protocolo "Forzar Cambio de Contraseña": Al sembrar la base de datos, se crea un 
      administrador por defecto ('admin123'). Para evitar que el sistema se quede con esta clave
      vulnerable en producción, este módulo detecta la bandera `must_change_password` y bloquea
      el acceso hasta que el operador establezca una contraseña fuerte de al menos 6 caracteres.
"""

import bcrypt
from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, 
    QPushButton, QFrame, QSpacerItem, QSizePolicy, QMessageBox
)

from sqlalchemy import select
from config.database import run_async, get_session_factory
from core.attendance_models import Administrator


class AdminLoginView(QWidget):
    """
    Vista de Autenticación de Administradores.
    Actúa como una barrera o compuerta criptográfica (Gatekeeper).
    """
    
    # Señal emitida exclusivamente tras la superación de las validaciones de Bcrypt.
    # Transporta el ID interno del administrador que acaba de iniciar sesión.
    login_success = pyqtSignal(int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._current_admin_id = None
        self._build_ui()

    def _build_ui(self):
        """Ensambla visualmente el formulario (Centrado en pantalla)."""
        main_layout = QVBoxLayout(self)
        main_layout.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # ── Contenedor Flotante (Tarjeta o Card) ──
        card = QFrame()
        card.setObjectName("login_card")
        # Inyección de QSS local para estilos estructurales específicos a esta tarjeta
        card.setStyleSheet("""
            #login_card {
                background-color: #161B22;
                border: 1px solid #30363D;
                border-radius: 12px;
                padding: 40px;
                min-width: 350px;
                max-width: 400px;
            }
        """)
        
        card_layout = QVBoxLayout(card)
        card_layout.setSpacing(20)

        # ── Cabecera de la Tarjeta ──
        title = QLabel("Acceso Administrativo")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: #E6EDF3;")
        card_layout.addWidget(title)
        
        desc = QLabel("Ingrese sus credenciales para acceder al panel de asistencia y horarios.")
        desc.setWordWrap(True)
        desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        desc.setStyleSheet("color: #8B949E; margin-bottom: 10px;")
        card_layout.addWidget(desc)

        # ── Estado A: Formulario Clásico de Login ──
        self._login_container = QWidget()
        login_layout = QVBoxLayout(self._login_container)
        login_layout.setContentsMargins(0,0,0,0)
        login_layout.setSpacing(10)

        self._input_user = QLineEdit()
        self._input_user.setPlaceholderText("Usuario")
        self._input_user.setObjectName("input_field")
        login_layout.addWidget(self._input_user)

        self._input_pass = QLineEdit()
        self._input_pass.setPlaceholderText("Contraseña")
        # Enmascarar contraseña con asteriscos/puntos negros
        self._input_pass.setEchoMode(QLineEdit.EchoMode.Password)
        self._input_pass.setObjectName("input_field")
        # UX: Permite intentar el inicio de sesión presionando "Enter"
        self._input_pass.returnPressed.connect(self._on_login)
        login_layout.addWidget(self._input_pass)

        self._btn_login = QPushButton("Ingresar")
        self._btn_login.setObjectName("btn_primary")
        self._btn_login.clicked.connect(self._on_login)
        login_layout.addWidget(self._btn_login)

        # ── Estado B: Formulario de Cambio de Contraseña Forzado ──
        # Oculto por defecto. Se muestra solo si 'must_change_password' es True.
        self._change_pass_container = QWidget()
        change_layout = QVBoxLayout(self._change_pass_container)
        change_layout.setContentsMargins(0,0,0,0)
        change_layout.setSpacing(10)
        
        lbl_change = QLabel("Requiere Cambio de Contraseña Inicial")
        lbl_change.setStyleSheet("color: #D29922; font-weight: bold;")
        change_layout.addWidget(lbl_change)

        self._input_new_pass = QLineEdit()
        self._input_new_pass.setPlaceholderText("Nueva contraseña")
        self._input_new_pass.setEchoMode(QLineEdit.EchoMode.Password)
        change_layout.addWidget(self._input_new_pass)

        self._input_new_pass2 = QLineEdit()
        self._input_new_pass2.setPlaceholderText("Confirmar nueva contraseña")
        self._input_new_pass2.setEchoMode(QLineEdit.EchoMode.Password)
        change_layout.addWidget(self._input_new_pass2)

        self._btn_save_pass = QPushButton("Actualizar Contraseña")
        self._btn_save_pass.setObjectName("btn_primary")
        self._btn_save_pass.clicked.connect(self._on_change_password)
        change_layout.addWidget(self._btn_save_pass)
        
        self._change_pass_container.setVisible(False)

        # ── Sistema de Mensajería de Errores (Feedback Visual) ──
        self._msg_label = QLabel("")
        self._msg_label.setStyleSheet("color: #F85149; font-size: 12px;")
        self._msg_label.setVisible(False)
        self._msg_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        # Empaquetar todo en la tarjeta central
        card_layout.addWidget(self._login_container)
        card_layout.addWidget(self._change_pass_container)
        card_layout.addWidget(self._msg_label)

        main_layout.addWidget(card)

    def _show_error(self, text: str) -> None:
        """Renderiza un error en rojo sin interrumpir la ejecución con ventanas molestas."""
        self._msg_label.setText(text)
        self._msg_label.setVisible(True)

    def _on_login(self) -> None:
        """Inicia el protocolo de validación al presionar el botón Ingresar."""
        user = self._input_user.text().strip()
        pwd = self._input_pass.text().strip()

        if not user or not pwd:
            self._show_error("Complete todos los campos.")
            return

        # Desactivar UI para evitar saturar el servidor con múltiples clics
        self._msg_label.setVisible(False)
        self._btn_login.setEnabled(False)
        self._btn_login.setText("Verificando...")

        # Extracción de la base de datos
        admin = run_async(self._verify_credentials(user))

        # Reactivar UI
        self._btn_login.setEnabled(True)
        self._btn_login.setText("Ingresar")

        # Seguridad: Mensajes Genéricos.
        # Si el usuario no existe, decimos "Credenciales incorrectas" en lugar de "Usuario inexistente".
        # Esto previene ataques de 'Enumeración de Usuarios'.
        if admin is None:
            self._show_error("Credenciales incorrectas.")
            return

        # ── Validación Criptográfica (Bcrypt) ──
        # Encode a UTF-8 es necesario porque bcrypt trabaja con bytes, no con Strings.
        if not bcrypt.checkpw(pwd.encode('utf-8'), admin.password_hash.encode('utf-8')):
            self._show_error("Credenciales incorrectas.")
            return

        # Credenciales Válidas: Almacenar la sesión localmente
        self._current_admin_id = admin.id

        # Verificar si la cuenta ha sido marcada para un reinicio de seguridad
        if admin.must_change_password:
            self._login_container.setVisible(False)
            self._change_pass_container.setVisible(True)
            self._show_error("") # Limpiar pantalla de error
        else:
            # Flujo Feliz: Autenticación completa
            self.login_success.emit(self._current_admin_id)
            self._reset_form()

    async def _verify_credentials(self, username: str) -> Administrator | None:
        """Contacta a PostgreSQL para extraer los metadatos y el hash del administrador."""
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(select(Administrator).where(Administrator.username == username))
            return result.scalar_one_or_none()

    def _on_change_password(self) -> None:
        """Lógica de validación para el estado B (Forzar Nueva Contraseña)."""
        p1 = self._input_new_pass.text().strip()
        p2 = self._input_new_pass2.text().strip()

        # Validaciones de Seguridad Front-End
        if not p1 or not p2:
            self._show_error("Complete ambas contraseñas.")
            return
        if p1 == self._input_pass.text().strip():
            self._show_error("La nueva contraseña debe ser diferente a la temporal.")
            return
        if p1 != p2:
            self._show_error("Las contraseñas no coinciden.")
            return
        if len(p1) < 6:
            self._show_error("La contraseña debe tener al menos 6 caracteres.")
            return

        # Actualizar en BD
        run_async(self._update_password(self._current_admin_id, p1))
        
        QMessageBox.information(self, "Actualización Exitosa", "Contraseña protegida. Bienvenido al panel de control.")
        
        # Una vez actualizada, iniciar sesión automáticamente
        self.login_success.emit(self._current_admin_id)
        self._reset_form()

    async def _update_password(self, admin_id: int, new_password: str) -> None:
        """
        Hashea la nueva contraseña en memoria y la sobreescribe en la BD.
        """
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(select(Administrator).where(Administrator.id == admin_id))
            admin = result.scalar_one()
            
            # Generación de la Sal (Salt) y del Hash definitivo
            salt = bcrypt.gensalt()
            hashed = bcrypt.hashpw(new_password.encode('utf-8'), salt).decode('utf-8')
            
            admin.password_hash = hashed
            
            # Remover la bandera para que en el próximo login pueda entrar directo
            admin.must_change_password = False
            await session.commit()

    def _reset_form(self) -> None:
        """Purga la memoria visual de las contraseñas al salir del panel."""
        self._input_user.clear()
        self._input_pass.clear()
        self._input_new_pass.clear()
        self._input_new_pass2.clear()
        self._login_container.setVisible(True)
        self._change_pass_container.setVisible(False)
        self._msg_label.setVisible(False)
        self._current_admin_id = None

    def reset(self) -> None:
        """Función pública invocada por la ventana principal cuando el admin cierra sesión."""
        self._reset_form()
