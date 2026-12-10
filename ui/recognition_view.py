"""
Módulo: ui/recognition_view.py
──────────────────────────────
Responsabilidad:
    Proyectar el flujo de video en vivo (Live Feed) de la cámara hacia la pantalla de PyQt6.
    Sobrepone gráficos vectoriales (Bounding Boxes, Nombres, Estatus) encima del video
    basándose en los resultados matemáticos entregados por el motor de inferencia (InsightFace).

Relaciones:
    - Es instanciada por `ui.main_window.py` y se muestra por defecto al arrancar el sistema.
    - Recibe dictados de `core.inference.py` a través de la función `process_frame`.

Decisiones Técnicas Críticas:
    - Desacoplamiento de Inferencia: Esta clase NO calcula reconocimiento facial, solo "dibuja"
      lo que el hilo de Inferencia le dicta (`self._latest_results`). Si el hilo de inferencia
      es lento, esta vista seguirá renderizando el video a 30/60 FPS de forma suave, repitiendo
      la última caja conocida hasta que reciba una actualización.
    - Conversión BGR a RGB: OpenCV procesa internamente los pixeles en orden Azul-Verde-Rojo (BGR).
      Qt (y todas las pantallas modernas) esperan los pixeles en orden Rojo-Verde-Azul (RGB).
      Se realiza una conversión estricta con `cv2.cvtColor` antes de pintar para evitar que las
      caras se vean azules (Efecto Pitufo).
"""

from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

import cv2
import numpy as np
from PyQt6.QtCore import Qt
from PyQt6.QtGui import QImage, QPixmap, QFont
from PyQt6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
)

from ui.styles import BBOX_COLORS_BGR

# Evita ciclos de importación circular en tiempo de ejecución.
# Solo importa la clase para el tipado estático del linter.
if TYPE_CHECKING:
    from core.faiss_index import FaissIndex

log = logging.getLogger(__name__)


class RecognitionView(QWidget):
    """
    Lienzo Principal de Reconocimiento.
    
    Toda la lógica matemática y de Inteligencia Artificial ocurre en hilos de fondo.
    Este componente se dedica puramente a las operaciones de matriz (NumPy) para 
    dibujar píxeles sobre la imagen que ve el usuario.
    """

    def __init__(
        self,
        faiss_idx: "FaissIndex",
        parent=None,
    ) -> None:
        super().__init__(parent)
        self._faiss_idx = faiss_idx

        # Almacena el último dictamen emitido por la IA para dibujarlo continuamente
        self._latest_results: list[dict] = []

        self._build_ui()

    # ── Construcción de la Interfaz ──────────────────────────────────────────

    def _build_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Contenedor absoluto donde se inyectará el video
        self._video_container = QWidget()
        self._video_container.setStyleSheet("background-color: #0D1117;")
        container_layout = QVBoxLayout(self._video_container)
        container_layout.setContentsMargins(0, 0, 0, 0)

        # Etiqueta que alojará la matriz de píxeles frame por frame.
        self._video_label = QLabel("Iniciando hardware óptico...")
        self._video_label.setObjectName("camera_placeholder")
        self._video_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._video_label.setSizePolicy(
            QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding
        )
        container_layout.addWidget(self._video_label)

        layout.addWidget(self._video_container, stretch=1)

        # Barra inferior reservada para métricas o alertas futuras
        info_bar = QHBoxLayout()
        info_bar.setContentsMargins(16, 8, 16, 8)
        info_bar.addStretch()
        layout.addLayout(info_bar)


    # ── Recepción de Datos del Backend ───────────────────────────────────────

    def update_registered_count(self) -> None:
        """
        Antiguamente actualizaba el número de rostros en memoria.
        Actualmente inactiva por motivos de estética minimalista solicitados por UX,
        pero mantenida vacía para evitar romper contratos de interfaces antiguas.
        """
        pass

    def on_inference_ready(self, results: list) -> None:
        """
        Callback Asíncrono.
        Recibe la coordenada exacta (x,y) de cada rostro detectado y su identidad.
        Se ejecuta múltiples veces por segundo impulsado por el motor de inferencia.
        """
        self._latest_results = results

    def process_frame(self, frame: np.ndarray) -> None:
        """
        Canal de inyección de video.
        Este método es bombardeado constantemente (ej. 30 veces por segundo) con matrices NumPy.
        """
        display = frame.copy()

        # Iterar sobre las detecciones almacenadas en la memoria caché local
        for res in self._latest_results:
            x1, y1, x2, y2 = res["bbox"]
            color = res["color"]
            lines = res["lines"]
            
            # Dibujo de geometría y tipografía
            self._draw_bbox(display, x1, y1, x2, y2, color)
            self._draw_info_overlay(display, x1, y1, lines, color)

        # Conversión del array resultante y muestra en pantalla
        self._show_frame(display)

    # ── Operaciones Geométricas (OpenCV) ─────────────────────────────────────

    def _draw_bbox(
        self,
        frame: np.ndarray,
        x1: int, y1: int, x2: int, y2: int,
        color: tuple[int, int, int],
    ) -> None:
        """
        Dibuja un "Bounding Box" (Caja delimitadora) en estilo Retícula Industrial.
        Tiene un cuadro interior semitransparente y bordes resaltados en las esquinas.
        """
        thickness = 2
        corner_len = 20

        # 1. Cuadro central (Baja opacidad)
        overlay = frame.copy()
        cv2.rectangle(overlay, (x1, y1), (x2, y2), color, 1)
        # Función matemática de fusión de imágenes (Alpha Blending)
        cv2.addWeighted(overlay, 0.4, frame, 0.6, 0, frame)

        # 2. Refuerzo de Esquinas (Estilo Mira de Francotirador / Sci-Fi)
        # Superior izquierda
        cv2.line(frame, (x1, y1), (x1 + corner_len, y1), color, thickness + 1)
        cv2.line(frame, (x1, y1), (x1, y1 + corner_len), color, thickness + 1)
        # Superior derecha
        cv2.line(frame, (x2, y1), (x2 - corner_len, y1), color, thickness + 1)
        cv2.line(frame, (x2, y1), (x2, y1 + corner_len), color, thickness + 1)
        # Inferior izquierda
        cv2.line(frame, (x1, y2), (x1 + corner_len, y2), color, thickness + 1)
        cv2.line(frame, (x1, y2), (x1, y2 - corner_len), color, thickness + 1)
        # Inferior derecha
        cv2.line(frame, (x2, y2), (x2 - corner_len, y2), color, thickness + 1)
        cv2.line(frame, (x2, y2), (x2, y2 - corner_len), color, thickness + 1)

    def _draw_info_overlay(
        self,
        frame: np.ndarray,
        x1: int,
        y1: int,
        lines: list[str],
        color: tuple[int, int, int],
    ) -> None:
        """
        Dibuja una placa flotante encima de la cabeza del usuario mostrando su nombre y estatus.
        """
        font = cv2.FONT_HERSHEY_SIMPLEX
        font_scale = 0.55
        thickness = 1
        line_height = 22
        padding = 8

        # Calcular dinámicamente qué tan ancha debe ser la caja oscura leyendo el texto.
        max_width = 0
        for line in lines:
            (tw, th), _ = cv2.getTextSize(line, font, font_scale, thickness)
            max_width = max(max_width, tw)

        block_h = len(lines) * line_height + padding * 2
        block_w = max_width + padding * 2

        # 1. Cálculo de Posicionamiento (Anclado a la esquina superior izquierda de la cara)
        bx = x1
        by = max(0, y1 - block_h - 4) # Evita que el texto se salga de la pantalla si la persona está muy alta

        # 2. Fondo semitransparente oscuro detrás de las letras para garantizar contraste legibilidad
        overlay = frame.copy()
        cv2.rectangle(
            overlay,
            (bx, by),
            (bx + block_w, by + block_h),
            (13, 17, 23),  # Color BGR cercano a #0D1117
            -1, # Relleno absoluto
        )
        cv2.addWeighted(overlay, 0.85, frame, 0.15, 0, frame)

        # 3. Marco de color dictado por la red neuronal (Verde, Rojo o Amarillo)
        cv2.rectangle(
            frame,
            (bx, by),
            (bx + block_w, by + block_h),
            color,
            1,
        )

        # Franja lateral izquierda (Acento visual de estilo industrial)
        cv2.line(frame, (bx, by), (bx, by + block_h), color, 3)

        # 4. Inserción Textual
        for i, line in enumerate(lines):
            text_y = by + padding + (i + 1) * line_height - 4
            cv2.putText(
                frame, line, (bx + padding + 4, text_y),
                font, font_scale, (230, 237, 243), thickness, cv2.LINE_AA,
            )

    # ── Acoplamiento Gráfico (Renderizado PyQt6) ─────────────────────────────

    def _show_frame(self, frame: np.ndarray) -> None:
        """
        Transforma la matriz NumPy de OpenCV (C++) a un objeto manejable por Qt (C++).
        """
        # Paso Crítico: OpenCV es BGR. PyQt es RGB. Si se omite, los rojos se volverán azules.
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        
        h, w, ch = rgb.shape
        bytes_per_line = ch * w
        
        # Puente de Memoria (Wrapper): Construye una imagen de Qt leyendo el bloque de memoria de NumPy
        img = QImage(rgb.data, w, h, bytes_per_line, QImage.Format.Format_RGB888)
        
        # Mantiene la relación de aspecto 16:9 o 4:3 para evitar caras "aplastadas" o "estiradas"
        pix = QPixmap.fromImage(img).scaled(
            self._video_label.size(),
            Qt.AspectRatioMode.KeepAspectRatio,
            Qt.TransformationMode.SmoothTransformation, # Algoritmo bilinear para no pixelar
        )
        self._video_label.setPixmap(pix)

    def refresh_cache(self) -> None:
        """
        Antiguamente recargaba datos locales.
        Actualmente, la Inteligencia Artificial maneja sus propias cachés (InferenceThread).
        Mantenida vacía por compatibilidad de interfaz con otros módulos.
        """
        pass
