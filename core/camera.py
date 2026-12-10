"""
Módulo: core/camera.py
----------------------
Responsabilidad:
    Gestiona la conexión de hardware y la lectura ininterrumpida de video (frames) desde un dispositivo de captura utilizando la librería OpenCV.

Relaciones:
    - Instanciado y administrado por `ui.main_window.py`.
    - Nutre de imágenes en tiempo real a `core.inference.py` (para el análisis de IA) y a las vistas de la UI mediante el uso de señales (Signals).

Decisiones Técnicas Críticas:
    - Uso de `QThread`: La lectura de video `cv2.VideoCapture.read()` es una operación bloqueante dependiente de los tiempos del hardware. Si se ejecutara en el hilo principal de la aplicación, congelaría toda la interfaz gráfica (UI). Separarlo en un QThread es obligatorio.
    - Argumento `cv2.CAP_DSHOW`: Obliga a OpenCV a usar DirectShow en entornos Windows. Esto soluciona un bug conocido donde la inicialización de la cámara tarda varios segundos en completarse.
    - `CAP_PROP_BUFFERSIZE = 1`: Por defecto, OpenCV acumula frames no leídos en un búfer interno. Si el procesamiento de IA es ligeramente más lento que la cámara, el búfer se llena y se muestra video con "lag" (latencia acumulativa). Limitarlo a 1 asegura que siempre leamos el frame absoluto más reciente, descartando los que no pudimos procesar a tiempo.
"""

import time
from collections import deque

import cv2
import numpy as np
from PyQt6.QtCore import QThread, pyqtSignal, QMutex, QMutexLocker


class CameraThread(QThread):
    """
    Controla el ciclo de vida de la conexión a la cámara en un hilo en segundo plano.

    Responsabilidad:
        Mantener un bucle infinito ("while True") que captura el hardware de video lo más rápido posible y notifica a otros componentes de forma asíncrona (thread-safe).

    Módulos dependientes:
        - `ui/main_window.py`: Lo inicializa y controla su pausa/reanudación.
    """

    # Señales para comunicación asíncrona segura entre este hilo y el hilo de la UI.
    frame_ready = pyqtSignal(np.ndarray)
    fps_updated = pyqtSignal(float)
    error_occurred = pyqtSignal(str)

    def __init__(self, camera_index: int = 0, parent=None) -> None:
        """
        Configura el estado interno del hilo sin activar todavía el hardware.

        Args:
            camera_index: Índice del dispositivo de captura en el SO (0 = cámara principal).
            parent: Objeto Qt padre para la gestión de ciclo de vida en memoria.
        """
        super().__init__(parent)
        self._camera_index = camera_index
        self._running = False
        self._paused = False
        
        # Mutex (Exclusión Mutua): Herramienta vital de concurrencia.
        # Evita "Race Conditions" donde el hilo de la UI intente cambiar el valor 
        # de `_paused` exactamente en el mismo microsegundo en que este hilo de cámara 
        # intenta leerlo, lo cual causaría corrupción de memoria o un "Crash".
        self._mutex = QMutex()

        # Cola circular (deque) que retiene únicamente las marcas de tiempo de 
        # los últimos 30 frames. Su uso es exclusivo para el cálculo matemático de los FPS reales.
        self._frame_times: deque[float] = deque(maxlen=30)
        self._last_fps_emit = 0.0

    # -- Controles de Ejecución (Invocados por el Hilo Principal) ----------

    def stop(self) -> None:
        """
        Señaliza al bucle principal que debe terminar permanentemente.
        Efecto: El método `run()` finalizará de forma natural y la cámara será liberada para el SO.
        """
        with QMutexLocker(self._mutex):
            self._running = False

    def pause(self) -> None:
        """
        Suspende temporalmente el procesamiento de frames.
        El hardware sigue abierto, pero se ignora la imagen y se ahorra CPU.
        Útil cuando el usuario minimiza la pantalla o abre un menú secundario.
        """
        with QMutexLocker(self._mutex):
            self._paused = True

    def resume(self) -> None:
        """
        Reactiva la emisión de señales de video.
        Como el búfer de OpenCV es de tamaño 1, la imagen será instantánea (cero latencia antigua).
        """
        with QMutexLocker(self._mutex):
            self._paused = False

    @property
    def is_paused(self) -> bool:
        """
        Permite a otros objetos consultar el estado actual de pausa de manera thread-safe.
        
        Returns:
            True si el hilo está ignorando los frames actuales, False en caso contrario.
        """
        with QMutexLocker(self._mutex):
            return self._paused

    # -- Bucle de Vida (Ejecutado por el Sistema Operativo en Background) --

    def run(self) -> None:
        """
        Punto de entrada automático invocado cuando se ejecuta `.start()` sobre esta clase.
        Gestiona la inicialización de hardware, el bucle continuo y la liberación de recursos.
        
        Advertencia Crítica:
            NUNCA introducir algoritmos pesados o procesamiento lógico (ej. detección facial)
            dentro de este bucle. Hacerlo retrasaría la lectura del frame y derribaría los FPS.
        """
        
        self._running = True
        capture_device = cv2.VideoCapture(self._camera_index, cv2.CAP_DSHOW)

        # Validación inicial de hardware. Si la cámara está en uso por otro software, esto fallará.
        if not capture_device.isOpened():
            self.error_occurred.emit(
                f"Fallo de hardware: No fue posible abrir el dispositivo (índice {self._camera_index})"
            )
            return

        # Petición de resolución HD (1280x720).
        # Nota: Si la cámara física no soporta esta resolución exacta, 
        # OpenCV negociará internamente con el hardware la resolución más cercana que sí soporte.
        capture_device.set(cv2.CAP_PROP_FRAME_WIDTH, 1280)
        capture_device.set(cv2.CAP_PROP_FRAME_HEIGHT, 720)
        
        # Eliminación del lag acumulativo limitando la cola de frames del SO a 1 sola imagen.
        capture_device.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        while True:
            # Lectura de estado protegida por Mutex para decidir si seguimos corriendo
            with QMutexLocker(self._mutex):
                if not self._running:
                    break
                current_paused_state = self._paused

            if current_paused_state:
                # Si estamos pausados, liberamos el procesador cediéndole el control 30ms.
                # Si usáramos "pass" sin dormir, causaríamos un uso de CPU del 100% en un núcleo.
                self.msleep(30)
                continue

            # Invocación I/O bloqueante hacia el kernel del SO.
            success, raw_frame = capture_device.read()
            if not success:
                self.error_occurred.emit("Interrupción física detectada al intentar leer el stream de la cámara")
                self.msleep(100) # Previene un spam masivo de errores si el cable USB hace falso contacto
                continue

            # Registro de marca de tiempo (timestamp) de altísima precisión para matemáticas de FPS
            current_time = time.perf_counter()
            self._frame_times.append(current_time)

            # Corrección de orientación: La cámara entrega el frame en modo espejo (invertido
            # horizontalmente). Se aplica un flip para que la imagen se vea natural.
            # Nota: Esto NO afecta el reconocimiento facial ya que InsightFace alinea
            # internamente el rostro mediante landmarks antes de generar el embedding.
            corrected_frame = cv2.flip(raw_frame, 1)

            # Notificación a la aplicación de que existe una nueva imagen.
            # El frame es copiado hacia el hilo principal por el sistema de señales de PyQt.
            self.frame_ready.emit(corrected_frame)

            # Cálculo de rendimiento: Se ejecuta únicamente cada medio segundo para no asfixiar a la UI
            if current_time - self._last_fps_emit >= 0.5 and len(self._frame_times) >= 2:
                time_elapsed = self._frame_times[-1] - self._frame_times[0]
                if time_elapsed > 0:
                    # FPS = (Total de frames capturados) / (Segundos transcurridos en ese lapso)
                    calculated_fps = (len(self._frame_times) - 1) / time_elapsed
                    self.fps_updated.emit(round(calculated_fps, 1))
                    self._last_fps_emit = current_time

        # Liberación estricta de hardware. Si no se invoca `release()`, 
        # la cámara quedará bloqueada en el SO hasta que el usuario reinicie la computadora.
        capture_device.release()
