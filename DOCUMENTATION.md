# Documentación Oficial del Sistema FaceID

## 1. Qué es este proyecto

**FaceID** es un sistema de reconocimiento facial de grado industrial diseñado para el control de acceso y asistencia en entornos educativos o corporativos. 

En términos sencillos, el sistema utiliza una cámara para detectar el rostro de una persona en tiempo real, convertir ese rostro en una "huella digital matemática" (llamada *embedding*) y buscarla en una base de datos ultrarrápida. Si la persona está registrada, el sistema determina automáticamente si llegó a tiempo a su clase o si tiene un retardo, y al final del día calcula quiénes faltaron.

El proyecto fue diseñado con **tres pilares fundamentales**:
1. **Rendimiento (Cero Lag):** El análisis de video y la inteligencia artificial corren en procesos separados (hilos) para que la interfaz gráfica nunca se congele.
2. **Seguridad Biométrica:** Las fotos y los datos faciales de las personas nunca se guardan en texto plano; se encriptan con algoritmos de alto grado para mayor seguridad (AES-256).
3. **Automatización:** Los administradores no tienen que marcar faltas manualmente; el sistema entiende los horarios y toma decisiones por sí solo.

---

## 2. Cómo funciona el reconocimiento facial (Paso a Paso)

El reconocimiento facial no es magia, es una secuencia matemática que ocurre decenas de veces por segundo. Aquí explicamos cómo funciona de principio a fin:

### A. Captura del Frame
La cámara (mediante la librería `OpenCV`) toma una fotografía de lo que está viendo. A esto se le llama un *frame*. Si la cámara corre a 30 FPS, esto ocurre 30 veces por segundo.

### B. Detección Facial (InsightFace)
El frame se envía a la librería **InsightFace**, un motor de inteligencia artificial avanzado. Su primer trabajo no es saber *quién* es la persona, sino saber *dónde* está el rostro dentro de la imagen. InsightFace dibuja un cuadro imaginario (Bounding Box) alrededor de la cara detectada.

### C. Generación del Embedding (ArcFace)
Una vez que tenemos el cuadro del rostro, entra en acción un modelo matemático llamado **ArcFace**. ArcFace analiza 512 puntos clave de la cara (la distancia entre los ojos, la forma de la mandíbula, la profundidad de los pómulos, etc.) y convierte ese rostro en una lista de 512 números decimales. 
> Esta lista de números es el **Embedding Facial**. Es como una huella dactilar; aunque la persona se ponga lentes, cambie de peinado o envejezca un poco, esos 512 números seguirán siendo matemáticamente casi idénticos.

### D. Búsqueda en Memoria (FAISS)
Para no tener que comparar esos 512 números con los de toda la base de datos uno por uno (lo cual sería lentísimo), usamos **FAISS** (creado por Meta/Facebook). FAISS es un índice en la memoria RAM que permite buscar "cuál de todas las huellas guardadas se parece más a esta nueva huella" en milisegundos.

### E. El Umbral de Similitud (0.6)
Cuando FAISS encuentra la huella más parecida, nos devuelve una calificación de similitud (Distancia del Coseno). Si la calificación es **mayor a 0.6 (60%)**, el sistema confía en que es la misma persona y concede el acceso. Si es menor a 0.6, el sistema asume que es una persona parecida pero no la misma, y deniega el acceso. Este umbral evita que personas que se parecen físicamente engañen al sistema (Falsos Positivos).

### F. Cálculo de Puntualidad (Asistencia)
Si la persona es reconocida, el sistema revisa qué hora es y qué día es. Si hoy es Lunes a las 11:05 am y la clase empieza a las 11:00 am, el sistema hace una simple resta. Como llegó dentro de los primeros 10 minutos de tolerancia, se marca como **Puntual** en la base de datos. Si llega a las 11:15 am, se marca como **Retardo**.

---

## 3. Estructura del proyecto

El proyecto está organizado en carpetas modulares para separar las diferentes responsabilidades. Ningún archivo hace el trabajo de otro.

### Archivos de Configuración (Raíz)
*   **`.env`**: Es la caja fuerte de configuración. Contiene la contraseña de la base de datos, el índice de la cámara a usar y la clave de cifrado maestro. **NUNCA debe compartirse ni subirse a internet.**
*   **`.env.example`**: Una plantilla vacía del `.env`. Sirve para que otros desarrolladores sepan qué variables necesitan crear sin exponer tus contraseñas reales.
*   **`.gitignore`**: Le dice al control de versiones (Git) qué archivos ignorar (como las fotos temporales, la carpeta `.venv` o el `.env`).
*   **`requirements.txt`**: El inventario de piezas. Lista todas las librerías externas que necesita el proyecto (como `opencv-python` o `PyQt6`). Sin correr `pip install -r requirements.txt`, el proyecto no arrancará porque le faltarán sus herramientas.
*   **`main.py`**: El motor de arranque. Es el único archivo que debes ejecutar. Su única labor es leer la configuración, encender los módulos (cámara, base de datos) y mostrar la ventana principal.
*   **`README.md`**: Una guía rápida de instalación para desarrolladores.
*   **`DOCUMENTATION.md`**: Este archivo, el manual maestro de todo el sistema.

### Carpeta `config/` (Configuraciones base)
*   **`settings.py`**: Lee el archivo `.env` y carga esas variables a la memoria del programa para que otros archivos puedan usarlas.
*   **`database.py`**: El puente hacia PostgreSQL. Aquí se define cómo conectarse a la base de datos usando "Hilos asíncronos" (para no congelar el sistema) y se inyectan los datos por defecto (como el usuario `admin`).

### Carpeta `core/` (Cerebro e Inteligencia Artificial)
*   **`attendance_manager.py`**: El reloj de arena. Decide si un alumno tiene retardo o fue puntual. Además, tiene un temporizador invisible que revisa cada minuto si una clase ya terminó para marcar **Faltas** automáticas a quienes no asistieron.
*   **`attendance_models.py`**: Los planos arquitectónicos de las tablas en PostgreSQL. Aquí se definen las columnas de `Schedules` (horarios), `Attendance` (asistencias), `Administrators` y `AdminLog` (auditoría).
*   **`camera.py`**: Controla el hardware de la cámara mediante OpenCV.
*   **`detector.py`**: Envuelve la inteligencia de InsightFace para encontrar el rostro en la foto.
*   **`embedder.py`**: Extrae los 512 números matemáticos (embedding) del rostro encontrado.
*   **`encryption.py`**: El cerrajero. Cifra y descifra los embeddings antes de guardarlos en la base de datos usando AES-256 para que si un hacker roba la base de datos, solo vea texto sin sentido.
*   **`faiss_index.py`**: La memoria RAM ultrarrápida. Mantiene los embeddings de todos los usuarios registrados listos para buscar parecidos en milisegundos.
*   **`inference.py`**: El director de orquesta. Recibe la foto de la cámara, pide a `detector` que encuentre la cara, a `embedder` que saque los números, y a `faiss_index` que busque quién es. Todo esto en un hilo separado (background) para no congelar la pantalla.
*   **`pdf_generator.py`**: Un obrero independiente que dibuja y exporta los reportes a formato PDF usando la librería `reportlab`.

### Carpeta `ui/` (Interfaz Visual)
*   **`admin_login_view.py`**: La pantalla de inicio de sesión con candado para administradores.
*   **`admin_logs_view.py`**: La tabla donde se dibuja el historial de qué administrador hizo qué cosa y a qué hora.
*   **`admin_panel_view.py`**: El contenedor central de toda el área de administración (engloba el dashboard, horarios y logs).
*   **`dashboard_view.py`**: El pintor de gráficas. Usa `matplotlib` para dibujar barras y tendencias basados en la base de datos.
*   **`main_window.py`**: El esqueleto de la ventana. Contiene la barra lateral oscura y el espacio central donde cambia entre Registro, Reconocimiento o Panel de Administrador.
*   **`recognition_view.py`**: La pantalla principal donde ves tu cara en vivo con los cuadros verdes o rojos encima.
*   **`registration_view.py`**: El formulario donde escribes tu matrícula y te tomas la primera foto para darte de alta.
*   **`styles.py`**: El CSS de Python. Define los colores, bordes y tipografías para mantener el estilo "Oscuro Industrial".

---

## 4. Módulos y sus responsabilidades

El código fue escrito con el principio de "Responsabilidad Única": un archivo solo hace una cosa y la hace bien.

*   **Módulo de Interfaz Gráfica (`ui/`)**: Su único trabajo es *dibujar cosas en pantalla* y recibir los clics del mouse. Nunca procesan inteligencia artificial ni tocan directamente la base de datos sin usar un intermediario.
*   **Módulo de Inferencia (`inference.py`)**: Es un "hilo" constante. Su trabajo es estar en un bucle infinito recibiendo fotos, procesándolas por la red neuronal y devolviendo un "Veredicto" a la interfaz visual. Esto asegura que la cámara fluya a 30 FPS.
*   **Módulo de Asistencia (`attendance_manager.py`)**: Desacopla la lógica de las fechas y horas del resto del sistema. Si el día de mañana se cambia la tolerancia de retardo de 10 minutos a 15 minutos, solo se toca este archivo, dejando intacto el reconocimiento facial.
*   **Módulo de Dashboard (`dashboard_view.py`)**: Tiene la responsabilidad de tomar datos matemáticos crudos de PostgreSQL y usar `matplotlib` para renderizarlos gráficamente dentro de los componentes de PyQt6 de forma nativa.

---

## 5. Seguridad

El sistema toma la privacidad biométrica y de administración de forma crítica:

*   **AES-256-GCM para Embeddings**: Una foto de tu rostro es un dato personal sensible. Cuando el sistema extrae tus 512 números (embedding), no los guarda así. Usa la clave maestra del archivo `.env` para cifrarlos con grado militar (AES-256). Si alguien roba la base de datos en un disco duro, no podrá reconstruir tu rostro ni saber quién eres sin el `.env` físico.
*   **Bcrypt para Contraseñas**: Las claves de los administradores no se guardan. Se guardan como un *Hash* unidireccional generado por `bcrypt` con una capa de "sal" (salt). Ni siquiera el programador original de la base de datos puede saber cuál es tu contraseña real.
*   **El archivo `.env`**: Es el talón de Aquiles intencional. Toda la seguridad del sistema recae en este archivo. Debe protegerse físicamente en el servidor de despliegue.

---

## 6. Cómo escalar este proyecto

Si en el futuro deseas que el sistema haga más cosas o soporte más usuarios, aquí tienes la ruta a seguir:

1. **Más de 10,000 personas**: El sistema usa FAISS en memoria RAM local. Para 1,000 personas es instantáneo. Si llegas a corporativos de 100,000 personas, la RAM de la computadora se llenará. Deberás desactivar `faiss-cpu` y usar la extensión `pgvector` nativa de tu PostgreSQL para que las búsquedas se hagan por el motor de la base de datos, o montar un servidor de FAISS dedicado.
2. **Uso de múltiples cámaras al mismo tiempo**: El sistema actual procesa 1 cámara (`camera.py`). Para agregar 5 cámaras, necesitarás instanciar 5 `CameraThread` y modificar `inference.py` para procesar por lotes (Batch processing en ONNX) en lugar de una foto a la vez. De lo contrario, se procesarán secuencialmente y los FPS caerán al suelo.
3. **Migración a la nube**: Si quieres mover la base de datos de tu computadora local a AWS o Azure, no toques el código. Simplemente cambia la variable `DATABASE_URL` en tu archivo `.env`. El sistema utilizará la nube automáticamente porque usa SQLAlchemy, que es agnóstico del servidor.
4. **Agregar nuevos reportes PDF**: Si quieres más formatos, duplica el archivo `pdf_generator.py` y diseña tu nueva tabla usando `reportlab`. Luego conecta el nuevo botón en `admin_panel_view.py`.
