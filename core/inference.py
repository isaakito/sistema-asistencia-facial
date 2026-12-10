"""
Módulo: core/inference.py
-------------------------
Responsabilidad:
    Es el "Cerebro Central" en tiempo real del sistema. Orquesta la comunicación entre la cámara, 
    la Inteligencia Artificial (Detector y Embedder), la memoria RAM rápida (FAISS) y la Base de Datos (PostgreSQL),
    sin bloquear nunca la interfaz visual del usuario.

Relaciones:
    - Instanciado por `ui.main_window.py`.
    - Consume los frames emitidos por `core.camera.py`.
    - Envía los resultados procesados hacia `ui.recognition_view.py` para dibujarlos en pantalla.
    - Delega el registro de asistencias automáticas a `core.attendance_manager.py`.

Decisiones Técnicas Críticas:
    - Hilo Independiente (QThread): La red neuronal ONNX puede tardar entre 15ms (GPU) y 150ms (CPU) en procesar un rostro. 
      Si esto ocurriera en el hilo principal de PyQt6, la aplicación parpadearía y diría "No Responde" en Windows.
    - Descarte de Frames (`has_new_frame`): Si la cámara arroja 30 imágenes por segundo (FPS) pero la CPU solo puede procesar 10,
      este hilo sobrescribirá su variable interna `_latest_frame` con la imagen más nueva e ignorará las antiguas.
      Esto garantiza Cero Lag (la pantalla siempre mostrará lo que ocurre "ahora mismo", sacrificando fotogramas intermedios).
    - Throttling de Logs (`_LOG_THROTTLE_SEC`): Evita inundar la base de datos de PostgreSQL con un registro por cada frame. 
      Si una persona se queda parada frente a la cámara durante 1 minuto a 30 FPS, en lugar de guardar 1,800 logs idénticos,
      el sistema solo guarda un log cada 5 segundos.
"""

import time
import logging
from typing import Optional

import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal, QMutex, QMutexLocker
from sqlalchemy import select

from config.database import User, AccessLog, get_session_factory, run_async
from core.embedder import FaceEmbedder
from ui.styles import BBOX_COLORS_BGR

log = logging.getLogger(__name__)


class InferenceThread(QThread):
    """
    Motor concurrente que fusiona visión por computadora con bases de datos relacionales.

    Módulos que inyecta (Dependencias por Inversión de Control):
        - detector: Objeto `FaceDetector` para ubicar rostros.
        - faiss_idx: Memoria `FaissIndex` para identificar vectores al instante.
        - attendance_manager: Gestor de retardos/faltas `AttendanceManager`.
    """

    # Señal emitida hacia la UI conteniendo exclusivamente información de dibujo.
    # No envía la imagen en sí, solo envía "qué pintar" y "dónde pintarlo".
    inference_ready = pyqtSignal(list)

    def __init__(self, detector, faiss_idx, attendance_manager, parent=None):
        super().__init__(parent)
        self._detector = detector
        self._faiss_idx = faiss_idx
        self._attendance_manager = attendance_manager

        self._running = False
        
        # Mutex para proteger la variable `_latest_frame` de "Race Conditions"
        # entre el hilo de la cámara (que escribe) y este hilo (que lee).
        self._mutex = QMutex()
        self._latest_frame: Optional[np.ndarray] = None
        self._new_frame = False

        # Caché L1 en memoria para evitar saturar a PostgreSQL con consultas repetidas (SELECT)
        # por la misma persona segundo a segundo.
        self._user_cache: dict[int, dict] = {}
        
        # Control de saturación (Throttling) para el registro de auditorías en DB.
        self._last_log_times: dict[int, float] = {}
        self._LOG_THROTTLE_SEC = 5.0

    def process_frame(self, frame: np.ndarray) -> None:
        """
        Punto de entrada de datos. Conectado a la señal `frame_ready` del CameraThread.
        Copiar el frame bajo exclusión mutua asegura que no se modifique mientras lo leemos.
        """
        with QMutexLocker(self._mutex):
            self._latest_frame = frame.copy()
            self._new_frame = True

    def stop(self) -> None:
        """Detiene permanentemente el bucle de inferencia."""
        with QMutexLocker(self._mutex):
            self._running = False

    def refresh_cache(self) -> None:
        """
        Obliga al sistema a limpiar la caché en RAM y consultar nuevamente a la Base de Datos.
        Se usa cuando el Administrador borra a un usuario o hace un Reseteo Total.
        """
        self._user_cache.clear()

    def run(self) -> None:
        """
        Ciclo vital asíncrono. Monitorea la llegada de nuevos frames.
        """
        self._running = True

        while True:
            # Extracción atómica del frame a procesar
            with QMutexLocker(self._mutex):
                if not self._running:
                    break
                has_new_frame = self._new_frame
                if has_new_frame:
                    frame = self._latest_frame
                    self._new_frame = False

            if not has_new_frame:
                # Si la cámara aún no envía foto, dormimos el hilo 10ms para ahorrar CPU.
                self.msleep(10)
                continue

            try:
                # Todo el peso computacional ocurre aquí
                self._run_inference(frame)
            except Exception as e:
                log.error(f"Caída silenciosa en el hilo de inferencia evitada: {e}")

    def _run_inference(self, frame: np.ndarray) -> None:
        """
        Secuencia algorítmica:
        1. Detección de rostros en la imagen.
        2. Extracción de firma biométrica (Embedding).
        3. Búsqueda ultra-rápida (FAISS).
        4. Cruce de datos (PostgreSQL).
        5. Lógica de Negocio (Asistencias y Logs).
        6. Empaquetado visual para la UI.
        """
        faces = self._detector.detect(frame)
        results_to_draw = []

        for face in faces:
            # 1 & 2: Normalización del rostro encontrado
            embedding = FaceEmbedder.get_embedding(face)
            x1, y1, x2, y2 = face.bbox

            # 3: Búsqueda KNN (Memoria RAM FAISS)
            if embedding is not None:
                result = self._faiss_idx.search(embedding)
            else:
                result = None

            if result is not None:
                user_id, score = result
                confidence = score * 100

                # 4: Traducción de ID de memoria a datos del alumno (Caché/Postgres)
                user_data = self._get_user_data(user_id)

                if user_data:
                    name = user_data["full_name"]
                    id_number = user_data["id_number"]
                    access = user_data["access_level"]

                    # 5: Lógica de Negocio (Asistencias / Permisos)
                    if access == "permitido":
                        color = BBOX_COLORS_BGR["granted"]
                        status = "ACCESO PERMITIDO"
                        log_result = "granted"
                        
                        # Dispara el chequeo de "Retardo" o "Puntual" en segundo plano
                        self._attendance_manager.register_check_in(user_id)
                    else:
                        color = BBOX_COLORS_BGR["denied"]
                        status = "ACCESO DENEGADO"
                        log_result = "denied"

                    lines = [name, f"ID: {id_number}", status, f"Confianza: {confidence:.1f}%"]
                    
                    # Registro espaciado de logs
                    self._throttled_log(user_id, log_result, confidence)
                else:
                    color = BBOX_COLORS_BGR["unknown"]
                    lines = ["No registrado"]
            else:
                # Impostor o similitud menor al umbral (0.6)
                color = BBOX_COLORS_BGR["unknown"]
                lines = ["No registrado"]

            # 6: Empaquetado de instrucciones de dibujo para PyQt6
            results_to_draw.append({
                "bbox": (int(x1), int(y1), int(x2), int(y2)),
                "color": color,
                "lines": lines
            })

        # Envío del paquete a través de la tubería de señales hacia el hilo visual
        self.inference_ready.emit(results_to_draw)

    def _get_user_data(self, user_id: int) -> dict | None:
        """
        Consulta optimizada. Primero revisa la RAM (dict); si falla, acude al disco (PostgreSQL).
        """
        if user_id in self._user_cache:
            return self._user_cache[user_id]
        
        # `run_async` congela este hilo momentáneamente mientras PostgreSQL responde
        data = run_async(self._fetch_user(user_id))
        
        if data:
            self._user_cache[user_id] = data
        return data

    async def _fetch_user(self, user_id: int) -> dict | None:
        """Consulta directa a base de datos usando SQLAlchemy Async."""
        factory = get_session_factory()
        async with factory() as session:
            result = await session.execute(select(User).where(User.id == user_id))
            user = result.scalar_one_or_none()
            if user:
                return {
                    "full_name": user.full_name,
                    "id_number": user.id_number,
                    "access_level": user.access_level,
                }
            return None

    def _throttled_log(self, user_id: int, result: str, confidence: float) -> None:
        """
        Filtro de saturación. Solo permite guardar un registro en PostgreSQL 
        si han pasado más de `_LOG_THROTTLE_SEC` segundos desde el último registro de esa persona.
        """
        now = time.time()
        last = self._last_log_times.get(user_id, 0.0)
        
        if now - last < self._LOG_THROTTLE_SEC:
            return
            
        self._last_log_times[user_id] = now
        run_async(self._insert_log(user_id, result, confidence))

    async def _insert_log(self, user_id: int, result: str, confidence: float) -> None:
        """Inserción de un acceso detectado a la bitácora (`AccessLog`)."""
        factory = get_session_factory()
        async with factory() as session:
            log_entry = AccessLog(user_id=user_id, result=result, confidence=round(confidence, 2))
            session.add(log_entry)
            await session.commit()
