"""
Módulo: main.py
---------------
Responsabilidad:
    Es el punto de entrada maestro de la aplicación (Entry Point).
    Se encarga de levantar y conectar (Dependency Injection) todos los subsistemas en el orden correcto
    antes de cederle el control al Bucle de Eventos de la Interfaz Gráfica (PyQt6 Event Loop).

Orden de Arranque Crítico:
    1. Variables de Entorno (.env)
    2. Base de Datos (PostgreSQL asíncrono)
    3. Motor Criptográfico (AES-256)
    4. Motor de IA (InsightFace / ONNX)
    5. Carga de Memoria Biométrica (FAISS)
    6. Hardware de Captura (OpenCV Camera)
    7. Interfaz Gráfica (PyQt6 UI)
"""

import sys
import logging

# -- Configuración Global de Auditoría (Logging) -----------------------
# Define el formato estándar de todos los mensajes impresos en la consola.
# Útil para que los administradores de sistemas rastreen fallos usando herramientas como 'grep'.
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    datefmt="%H:%M:%S",
)
log = logging.getLogger("FaceID")


def main() -> int:
    """
    Función principal de ensamblaje.
    Retorna el código de salida del sistema operativo (0 = Éxito, 1+ = Error fatal).
    """
    log.info("=" * 60)
    log.info("  FaceID — Sistema de Reconocimiento Facial Industrial")
    log.info("=" * 60)

    # -- 1. Cargar configuración (.env) ----------------------------------
    log.info("Evaluando integridad del archivo de configuración (.env)...")
    try:
        from config.settings import (
            DATABASE_URL,
            AES_KEY,
            CAMERA_INDEX,
            SIMILARITY_THRESHOLD,
            EMBEDDING_DIM,
            DET_SIZE,
            MIN_DET_SCORE,
        )
        log.info(f"  Cámara Asignada: Índice {CAMERA_INDEX}")
        log.info(f"  Tolerancia Biométrica (Umbral): {SIMILARITY_THRESHOLD}")
        log.info(f"  Densidad Vectorial: {EMBEDDING_DIM} dims")
    except SystemExit:
        # Si config/settings.py falla, ya imprimió el motivo. Simplemente salimos de forma segura.
        return 1

    # -- 2. Inicializar base de datos ------------------------------------
    log.info("Estableciendo Pool de Conexiones con PostgreSQL...")
    try:
        # Aquí arranca el hilo de fondo asíncrono que evitará que la UI se congele más adelante.
        from config.database import init_db, run_async, get_session_factory, User
        run_async(init_db())
        log.info("  OK Arquitectura Relacional (PostgreSQL) validada e inicializada")
    except Exception as e:
        log.error(f"  X Falla crítica al contactar con la Base de Datos: {e}")
        log.error("    Verifique si el servicio de PostgreSQL está ejecutándose.")
        return 1

    # -- 3. Inicializar Motor Criptográfico ------------------------------
    log.info("Inicializando módulo de seguridad militar AES-256-GCM...")
    from core.encryption import AESCipher
    cipher = AESCipher(AES_KEY)
    log.info("  OK Cerrajero criptográfico listo")

    # -- 4. Levantar Redes Neuronales (IA) -------------------------------
    log.info("Cargando pesos matemáticos de InsightFace (Familia buffalo_l)...")
    from core.detector import FaceDetector
    detector = FaceDetector(
        det_size=DET_SIZE,
        min_det_score=MIN_DET_SCORE,
    )
    # Reporta si logró usar la Tarjeta Gráfica (GPU) o si usará el Procesador Central (CPU).
    log.info(f"  OK Motor de IA activo — Aceleración por: {detector.provider}")

    # -- 5. Poblado de la Memoria RAM (FAISS) ----------------------------
    log.info("Construyendo índice de alta velocidad (FAISS)...")
    from core.faiss_index import FaissIndex
    faiss_idx = FaissIndex(dimension=EMBEDDING_DIM)

    try:
        import numpy as np
        from sqlalchemy import select

        async def load_embeddings():
            """
            Extrae de PostgreSQL todos los rostros registrados,
            los descifra usando la clave AES y los prepara para RAM.
            """
            factory = get_session_factory()
            async with factory() as session:
                result = await session.execute(select(User))
                users = result.scalars().all()

                embeddings = []
                user_ids = []

                for user in users:
                    try:
                        emb = cipher.decrypt_embedding(user.embedding_encrypted)
                        
                        # Filtro de Calidad: Re-normalización de vectores recuperados de disco.
                        norm = np.linalg.norm(emb)
                        if norm > 1e-10:
                            emb = emb / norm
                            embeddings.append(emb)
                            user_ids.append(user.id)
                    except Exception as e:
                        # Si cambiaron la clave en el archivo .env, esto fallará para proteger la privacidad.
                        log.warning(
                            f"  ! Alerta de Seguridad: Falló el descifrado del usuario {user.id}. ¿Clave AES modificada? Error: {e}"
                        )

                return embeddings, user_ids

        embeddings, user_ids = run_async(load_embeddings())
        faiss_idx.build_index(embeddings, user_ids)
        log.info(f"  OK {faiss_idx.total} rostros desencriptados y cargados exitosamente en RAM")

    except Exception as e:
        log.warning(f"  Fallo inesperado poblando FAISS: {e}")
        log.info("  -> El motor de reconocimiento arrancará en blanco (Sin usuarios).")

    # -- 6. Encendido de Hardware Óptico ---------------------------------
    log.info(f"Secuestrando dispositivo de video (Índice OS {CAMERA_INDEX})...")
    from core.camera import CameraThread
    camera = CameraThread(camera_index=CAMERA_INDEX)

    # -- 7. Acoplamiento de UI y Arranque --------------------------------
    log.info("Instanciando Lienzo Gráfico (PyQt6)...")
    from PyQt6.QtWidgets import QApplication
    from PyQt6.QtCore import Qt

    # QApplication toma el control absoluto del hilo principal (Main Thread).
    app = QApplication(sys.argv)
    app.setApplicationName("FaceID")
    app.setOrganizationName("FaceID Industrial")

    # Estilo base. Todos los colores y bordes específicos están en `ui/styles.py`
    app.setStyle("Fusion")

    from ui.main_window import MainWindow

    # Inyección de Dependencias (Dependency Injection):
    # La interfaz no sabe cómo crear la cámara ni la IA; 
    # solo las recibe como regalos del `main.py` y las usa.
    window = MainWindow(
        camera=camera,
        detector=detector,
        cipher=cipher,
        faiss_idx=faiss_idx,
    )
    window.show()

    # Comienza la emisión real de video
    camera.start()
    log.info("  OK Flujo de video transmitiendo")

    log.info("=" * 60)
    log.info("  Sistema FaceID Activo y Protegiendo. Cierre la ventana visual para abortar.")
    log.info("=" * 60)

    # Bloqueo total: Aquí Python pausa este archivo. 
    # Todo el control lo tiene el usuario moviendo el mouse y haciendo clics.
    exit_code = app.exec()

    # -- Rutina de Apagado (Teardown) ------------------------------------
    log.info("Señal de Interrupción recibida. Ejecutando protocolo de limpieza de memoria...")
    try:
        from config.database import dispose_engine
        run_async(dispose_engine())
    except Exception:
        pass

    log.info("Limpieza terminada. Hasta la próxima.")
    return exit_code


if __name__ == "__main__":
    # Salida estandarizada al Sistema Operativo
    sys.exit(main())
