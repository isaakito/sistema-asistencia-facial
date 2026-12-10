"""
Módulo: ui/registration_view.py
-------------------------------
Responsabilidad:
    Facilitar la recolección de datos biométricos e identidades de nuevos usuarios 
    (Alumnos o Empleados) e inyectarlos de forma segura en la base de datos y la memoria.

Relaciones:
    - Es instanciado por `ui.main_window.py` como una pestaña de la vista principal.
    - Depende estructuralmente de `core.detector.py` para aislar el rostro del fondo.
    - Depende matemáticamente de `core.embedder.py` para calcular el vector del rostro aislado.
    - Depende criptográficamente de `core.encryption.py` para asegurar dicho vector.
    - Comunica directamente con el índice RAM (`FaissIndex`) para que el usuario sea reconocido inmediatamente 
      sin necesidad de reiniciar el sistema.

Decisiones Técnicas Críticas:
    - Verificación de Unicidad de Matrícula: Antes de guardar, se consulta la base de datos asíncronamente para 
      garantizar que la Matrícula/ID no exista. Esto evita registros duplicados accidentales o suplantaciones.
    - Persistencia Dual (Base de datos y RAM): El registro no termina cuando se inserta en PostgreSQL. 
      Inmediatamente después, el vector desencriptado se inyecta "en caliente" al índice FAISS.
    - Compresión Fotográfica (JPEG_QUALITY=90): La foto original (resolución HD de cámara) pesaría varios megabytes
      en la base de datos si se guardara en crudo. Antes de guardarla, OpenCV la comprime con un 10% de pérdida (imperceptible)
      para reducir drásticamente el peso de la base de datos.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import cv2
import numpy as np
from PyQt6.QtCore import Qt, QTimer
from PyQt6.QtGui import QImage, QPixmap
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QComboBox,
    QPushButton,
    QFrame,
    QSizePolicy,
    QSpacerItem,
)

from sqlalchemy import select

from config.database import User, get_session_factory, run_async
from core.embedder import FaceEmbedder

# Evita ciclos de importación circular en tiempo de ejecución.
# Solo importa la clase para el tipado estático del linter.
if TYPE_CHECKING:
    from core.detector import FaceDetector
    from core.encryption import AESCipher
    from core.faiss_index import FaissIndex

log = logging.getLogger(__name__)


class RegistrationView(QWidget):
    """
    Controlador Visual para el Alta de Identidades.
    Integra una vista previa en vivo y un formulario de captura de datos relacionales.
    """

    def __init__(
        self,
        detector: "FaceDetector",
        cipher: "AESCipher",
        faiss_idx: "FaissIndex",
        attendance_manager=None,
        parent=None,
    ) -> None:
        super().__init__(parent)
        
        # Inyección de dependencias pesadas
        self._detector = detector
        self._cipher = cipher
        self._faiss_idx = faiss_idx
        self._attendance_manager = attendance_manager

        # Memorias caché locales para retener datos entre el click de "Capturar" y el de "Guardar"
        self._current_frame: np.ndarray | None = None
        self._captured_frame: np.ndarray | None = None
        self._captured_embedding: np.ndarray | None = None

        self._build_ui()

    # -- Construcción Estructural (Interfaz Gráfica) --------------------------

    def _build_ui(self) -> None:
        main_layout = QHBoxLayout(self)
        main_layout.setContentsMargins(24, 24, 24, 24)
        main_layout.setSpacing(24)

        # -- Columna Izquierda: Visor Óptico --
        camera_panel = QVBoxLayout()
        camera_panel.setSpacing(12)

        cam_title = QLabel("Vista Previa de Cámara")
        cam_title.setObjectName("section_title")
        camera_panel.addWidget(cam_title)

        cam_desc = QLabel("Posicione el rostro frente a la lente y presione Capturar.")
        cam_desc.setObjectName("section_desc")
        camera_panel.addWidget(cam_desc)

        # Lienzo en vivo (Se alimenta continuamente desde MainWindow)
        self._camera_label = QLabel("Esperando señal de Hardware...")
        self._camera_label.setObjectName("camera_placeholder")
        self._camera_label.setMinimumSize(640, 480)
        self._camera_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._camera_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        camera_panel.addWidget(self._camera_label, stretch=1)

        # Botón de disparo fotográfico
        self._btn_capture = QPushButton("Capturar Biométrica")
        self._btn_capture.setObjectName("btn_capture")
        self._btn_capture.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_capture.clicked.connect(self._on_capture)
        camera_panel.addWidget(self._btn_capture)

        main_layout.addLayout(camera_panel, stretch=3)

        # -- Separador Vertical Estético --
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.VLine)
        sep.setStyleSheet("background-color: #30363D; max-width: 1px;")
        main_layout.addWidget(sep)

        # -- Columna Derecha: Formulario Relacional --
        form_panel = QVBoxLayout()
        form_panel.setSpacing(8)

        form_title = QLabel("Registro de Nueva Identidad")
        form_title.setObjectName("section_title")
        form_panel.addWidget(form_title)

        form_desc = QLabel("Complete todos los campos del expediente y adjunte la fotografía verificada.")
        form_desc.setObjectName("section_desc")
        form_panel.addWidget(form_desc)

        lbl_name = QLabel("NOMBRE COMPLETO")
        lbl_name.setObjectName("form_label")
        form_panel.addWidget(lbl_name)
        self._input_name = QLineEdit()
        self._input_name.setPlaceholderText("Ej. Juan Pérez López")
        form_panel.addWidget(self._input_name)

        form_panel.addSpacerItem(QSpacerItem(0, 8))

        lbl_id = QLabel("NÚMERO DE IDENTIFICACIÓN (MATRÍCULA/NSS)")
        lbl_id.setObjectName("form_label")
        form_panel.addWidget(lbl_id)
        self._input_id = QLineEdit()
        self._input_id.setPlaceholderText("Debe ser un identificador único...")
        form_panel.addWidget(self._input_id)

        form_panel.addSpacerItem(QSpacerItem(0, 8))

        lbl_access = QLabel("NIVEL DE ACCESO")
        lbl_access.setObjectName("form_label")
        form_panel.addWidget(lbl_access)
        self._combo_access = QComboBox()
        self._combo_access.addItems(["Permitido", "Denegado"])
        form_panel.addWidget(self._combo_access)

        form_panel.addSpacerItem(QSpacerItem(0, 16))

        # Cuadro de confirmación visual (Miniatura del rostro capturado)
        lbl_preview = QLabel("VERIFICACIÓN FOTOGRÁFICA")
        lbl_preview.setObjectName("form_label")
        form_panel.addWidget(lbl_preview)

        self._preview_label = QLabel("Pendiente de Captura")
        self._preview_label.setObjectName("camera_placeholder")
        self._preview_label.setFixedSize(280, 210)
        self._preview_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        form_panel.addWidget(self._preview_label)

        # Porcentaje de Confianza de la captura
        self._status_capture = QLabel("")
        self._status_capture.setObjectName("status_label")
        self._status_capture.setWordWrap(True)
        form_panel.addWidget(self._status_capture)

        form_panel.addSpacerItem(QSpacerItem(0, 8))

        # -- Botonera de Envío --
        btn_row = QHBoxLayout()

        self._btn_reset = QPushButton("Limpiar Formulario")
        self._btn_reset.setObjectName("btn_secondary")
        self._btn_reset.setCursor(Qt.CursorShape.PointingHandCursor)
        self._btn_reset.clicked.connect(self._on_reset)
        btn_row.addWidget(self._btn_reset)

        self._btn_save = QPushButton("Archivar Identidad")
        self._btn_save.setObjectName("btn_primary")
        self._btn_save.setCursor(Qt.CursorShape.PointingHandCursor)
        # Permanece desactivado obligando al operador a tomar la foto primero
        self._btn_save.setEnabled(False) 
        self._btn_save.clicked.connect(self._on_save)
        btn_row.addWidget(self._btn_save)

        form_panel.addLayout(btn_row)

        # -- Contenedor Dinámico para Notificaciones (Toasts) --
        self._msg_label = QLabel("")
        self._msg_label.setWordWrap(True)
        self._msg_label.setVisible(False)
        form_panel.addWidget(self._msg_label)

        form_panel.addStretch()
        main_layout.addLayout(form_panel, stretch=2)

    # -- Renderizado y Sincronización Óptica ----------------------------------

    def update_frame(self, frame: np.ndarray) -> None:
        """
        Invocada constantemente por `MainWindow`.
        Muestra la señal pura (sin rectángulos verdes) para no estorbar visualmente durante el registro.
        """
        self._current_frame = frame.copy()
        self._show_frame(self._current_frame, self._camera_label)

    def _show_frame(self, frame: np.ndarray, label: QLabel) -> None:
        """Helper centralizado para la conversión de matrices BGR a píxeles RGB en Qt."""
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        h, w, ch = rgb.shape
        bytes_per_line = ch * w
        img = QImage(rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)

        pix = QPixmap.fromImage(img).scaled(
            label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        label.setPixmap(pix)

    # -- Protocolo de Captura y Alta ------------------------------------------

    def _on_capture(self) -> None:
        """
        Pausa el tiempo. Toma el frame actual, evalúa matemáticamente si existe 
        un rostro humano válido, y si es así, extrae el cálculo matemático (Embedding).
        """
        if self._current_frame is None:
            self._show_message("Hardware óptico desconectado o sin señal.", "error")
            return

        frame = self._current_frame.copy()
        
        # 1. Detección Estricta (Aislamiento de la Cabeza)
        faces = self._detector.detect(frame)

        if not faces:
            self._show_message("No se identificó ningún patrón facial. Asegúrese de tener buena iluminación.", "error")
            return

        # Restricción Arquitectónica: No se permite inscribir a varias personas en el mismo expediente
        if len(faces) > 1:
            self._show_message(
                "Múltiples rostros en la lente. Despeje el área trasera.",
                "warning",
            )
            return

        face = faces[0]
        
        # 2. Extracción de Vectores (Traducción matemática de las proporciones del rostro)
        embedding = FaceEmbedder.get_embedding(face)

        if embedding is None:
            self._show_message("El rostro fue detectado pero falló la generación de vectores biométricos.", "error")
            return

        # 3. Retención de Memoria Local (Caché a la espera de "Guardar")
        self._captured_frame = frame
        self._captured_embedding = embedding

        # 4. Feedback Visual Inmediato (Dibujar rectángulo y porcentaje de certidumbre)
        preview = frame.copy()
        x1, y1, x2, y2 = face.bbox
        cv2.rectangle(preview, (x1, y1), (x2, y2), (80, 185, 63), 3)

        cv2.putText(
            preview,
            f"Escaneo Valido: {face.det_score:.0%}",
            (x1, y1 - 10),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.6,
            (80, 185, 63),
            2,
        )

        self._show_frame(preview, self._preview_label)
        self._status_capture.setText(
            f"Firma Biométrica Aprobada. Nivel de Confianza: {face.det_score:.1%}"
        )
        self._status_capture.setStyleSheet("color: #3FB950;")
        
        # Desbloqueo del ciclo: Habilitar botón guardar
        self._btn_save.setEnabled(True)
        self._show_message("Captura bloqueada en memoria. Complete los datos y proceda al archivo.", "success")

    def _on_save(self) -> None:
        """
        Validador final antes de ejecutar las transacciones en Base de Datos y RAM.
        Incluye cifrado AES estricto en tiempo real.
        """
        name = self._input_name.text().strip()
        id_number = self._input_id.text().strip()
        access = self._combo_access.currentText().lower()

        # Prevención de Expedientes Huérfanos
        if not name:
            self._show_message("No se permite crear expedientes sin nombre.", "error")
            return
        if not id_number:
            self._show_message("No se permite omitir la Matrícula/ID Institucional.", "error")
            return
        if self._captured_embedding is None or self._captured_frame is None:
            self._show_message("Infracción de Proceso: No se capturó fotografía inicial.", "error")
            return

        # Prevención de doble clic (Throttle)
        self._btn_save.setEnabled(False)
        self._btn_save.setText("Cifrando...")

        try:
            # 1. Criptografía de Datos Personales (Protección de Privacidad por Ley)
            encrypted = self._cipher.encrypt_embedding(self._captured_embedding)

            # 2. Compresión Inteligente de Archivos Gráficos (Ahorro de espacio en Base de Datos)
            # Retorna una ráfaga binaria (bytes) que Postgres almacena en una columna de tipo LargeBinary.
            _, jpeg_buf = cv2.imencode(
                ".jpg", self._captured_frame, [cv2.IMWRITE_JPEG_QUALITY, 90]
            )
            photo_bytes = jpeg_buf.tobytes()

            # 3. Transacción Física (PostgreSQL - Almacenamiento Permanente)
            user_id = run_async(
                self._save_to_db(name, id_number, access, encrypted, photo_bytes)
            )

            # Si el método retornó None, significa que la Matrícula chocó (Ya existía). Salida anticipada.
            if user_id is None:
                self._btn_save.setEnabled(True)
                self._btn_save.setText("Archivar Identidad")
                return

            # 4. Transacción Volátil (Índice FAISS en RAM - Uso Inmediato)
            self._faiss_idx.add(self._captured_embedding, user_id)

            # 5. Bitácora de Auditoría si un administrador está logueado realizando la acción
            if self._attendance_manager:
                self._attendance_manager.log_admin_event("USER_ADD", f"Registró alumno/empleado: {name}", None)

            # Éxito Total
            self._show_message(
                f"Expediente '{name}' creado y securizado. Matrícula Interna: {user_id}",
                "success",
            )
            log.info(f"Nuevo Nodo de Identidad Registrado: {name} (ID: {user_id})")
            
            # Reset automático para la siguiente persona de la fila
            self._on_reset()

        except Exception as e:
            log.error(f"Pánico durante el archivado de identidad: {e}")
            self._show_message(f"Abortado por excepción interna: {e}", "error")
        finally:
            self._btn_save.setEnabled(True)
            self._btn_save.setText("Archivar Identidad")

    async def _save_to_db(
        self,
        name: str,
        id_number: str,
        access: str,
        encrypted_embedding: bytes,
        photo: bytes,
    ) -> int | None:
        """Transacción atómica de escritura asíncrona."""
        factory = get_session_factory()
        async with factory() as session:
            # Comprobador de Choques de Integridad (Evita crasheos fatales de SQLAlchemy)
            existing = await session.execute(
                select(User).where(User.id_number == id_number)
            )
            if existing.scalar_one_or_none() is not None:
                self._show_message(
                    f"Conflicto de Base de Datos: La matrícula/ID '{id_number}' ya pertenece a otra persona.",
                    "error",
                )
                return None

            user = User(
                full_name=name,
                id_number=id_number,
                access_level=access,
                embedding_encrypted=encrypted_embedding,
                photo=photo,
            )
            session.add(user)
            await session.commit()
            
            # Refresh recupera el ID autoincremental asignado por Postgres tras el Commit
            await session.refresh(user)
            return user.id

    def _on_reset(self) -> None:
        """Limpieza higiénica del formulario y memorias caché."""
        self._input_name.clear()
        self._input_id.clear()
        self._combo_access.setCurrentIndex(0)
        self._captured_frame = None
        self._captured_embedding = None
        self._preview_label.clear()
        self._preview_label.setText("Pendiente de Captura")
        self._status_capture.setText("")
        self._btn_save.setEnabled(False)
        self._msg_label.setVisible(False)

    # -- Mensajería Efímera (Toast/Snackbars) --------------------------------

    def _show_message(self, text: str, level: str = "success") -> None:
        """
        Caja de notificaciones que aparece y desaparece usando el sistema de Timers de Qt.
        Soporta 3 severidades: success (verde), error (rojo), warning (naranja).
        """
        obj_names = {
            "success": "msg_success",
            "error": "msg_error",
            "warning": "msg_warning",
        }
        
        # Al inyectar un nuevo ObjectName a la etiqueta, hay que "despulir" (unpolish) 
        # y "volver a pulir" (polish) para que PyQt re-evalúe la Hoja de Estilos Dinámica.
        self._msg_label.setObjectName(obj_names.get(level, "msg_success"))
        self._msg_label.style().unpolish(self._msg_label)
        self._msg_label.style().polish(self._msg_label)
        
        self._msg_label.setText(text)
        self._msg_label.setVisible(True)

        # Destrucción automática a los 6000 milisegundos (6 segundos)
        QTimer.singleShot(6000, lambda: self._msg_label.setVisible(False))
