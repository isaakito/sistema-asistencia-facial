# FaceID — Sistema de Reconocimiento Facial Industrial

Sistema completo de reconocimiento facial en tiempo real construido con Python 3.11.9, InsightFace (ArcFace/SCRFD), PostgreSQL 16 + pgvector, cifrado AES-256-GCM y búsqueda FAISS, con interfaz profesional PyQt6.

---

## 📋 Tabla de Contenidos

1. [Prerrequisitos](#prerrequisitos)
2. [Instalación de pgvector en PostgreSQL 16 (Windows)](#instalación-de-pgvector-en-postgresql-16-windows)
3. [Configuración de CUDA 12](#configuración-de-cuda-12)
4. [Instalación del Proyecto](#instalación-del-proyecto)
5. [Configuración del Archivo .env](#configuración-del-archivo-env)
6. [Creación de la Base de Datos](#creación-de-la-base-de-datos)
7. [Ejecución del Sistema](#ejecución-del-sistema)
8. [Arquitectura del Proyecto](#arquitectura-del-proyecto)
9. [Uso del Sistema](#uso-del-sistema)

---

## Prerrequisitos

Antes de instalar el proyecto, asegúrate de tener lo siguiente:

| Componente | Versión | Descarga |
|---|---|---|
| Python | 3.11.9 | [python.org](https://www.python.org/downloads/release/python-3119/) |
| PostgreSQL | 16.x | [postgresql.org](https://www.postgresql.org/download/windows/) |
| NVIDIA Driver | >= 528.xx | [nvidia.com](https://www.nvidia.com/drivers) |
| CUDA Toolkit | 12.x | [developer.nvidia.com](https://developer.nvidia.com/cuda-downloads) |
| Visual Studio Build Tools | 2019 o 2022 | [visualstudio.microsoft.com](https://visualstudio.microsoft.com/visual-cpp-build-tools/) |
| Git | Cualquier versión | [git-scm.com](https://git-scm.com/download/win) |

> **Nota sobre CUDA:** El sistema incluye un fallback automático. Si CUDA no está disponible o hay algún problema con el driver/VRAM, el sistema correrá en CPU automáticamente sin errores.

---

## Instalación de pgvector en PostgreSQL 16 (Windows)

pgvector es la extensión que permite almacenar y buscar vectores directamente en PostgreSQL.

### Paso 1: Instalar Visual Studio Build Tools

1. Descarga e instala [Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/)
2. En el instalador, selecciona la carga de trabajo **"Desarrollo para el escritorio con C++"**
3. Asegúrate de que estén marcados:
   - MSVC v143 (o la versión más reciente)
   - Windows SDK
4. Completa la instalación

### Paso 2: Compilar e instalar pgvector

Abre **"x64 Native Tools Command Prompt for VS 2022"** (búscalo en el menú Inicio) como **Administrador** y ejecuta:

```cmd
:: Establecer la ruta de PostgreSQL
set "PGROOT=C:\Program Files\PostgreSQL\16"

:: Clonar el repositorio
cd %TEMP%
git clone --branch v0.8.0 https://github.com/pgvector/pgvector.git
cd pgvector

:: Compilar e instalar
nmake /F Makefile.win
nmake /F Makefile.win install
```

### Paso 3: Verificar la instalación

Abre **pgAdmin** o **psql** y ejecuta:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

Si no da error, pgvector está instalado correctamente.

> **Importante:** Si tu PostgreSQL está instalado en una ruta diferente, ajusta `PGROOT` con la ruta correcta.

---

## Configuración de CUDA 12

### Verificar instalación de CUDA

Abre una terminal y ejecuta:

```cmd
nvidia-smi
```

Debes ver tu GPU (GeForce RTX 4050) y la versión del driver. La versión de CUDA compatible aparece en la esquina superior derecha.

```cmd
nvcc --version
```

Esto muestra la versión del CUDA Toolkit instalado. Debe ser 12.x.

### Variables de entorno de CUDA

Verifica que estas rutas estén en tu `PATH` de Windows:

```
C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.x\bin
C:\Program Files\NVIDIA GPU Computing Toolkit\CUDA\v12.x\libnvvp
```

### ONNX Runtime y CUDA

InsightFace usa ONNX Runtime para inferencia. Al instalar `onnxruntime-gpu` via pip, este paquete ya trae las dependencias de CUDA necesarias. **No necesitas una instalación perfecta de CUDA Toolkit** — el driver de NVIDIA es lo más importante.

Para verificar que ONNX Runtime detecta tu GPU:

```python
import onnxruntime as ort
print(ort.get_available_providers())
# Debe incluir: 'CUDAExecutionProvider'
```

---

## Instalación del Proyecto

### Paso 1: Clonar o abrir el directorio del proyecto

```cmd
cd C:\ruta\a\FACEIDNUEVO
```

### Paso 2: Crear entorno virtual

```cmd
python -m venv .venv
.venv\Scripts\activate
```

### Paso 3: Instalar dependencias

```cmd
pip install --upgrade pip
pip install -r requirements.txt
```

> **Nota:** La primera vez que ejecutes InsightFace, descargará automáticamente el modelo `buffalo_l` (~300 MB). Esto solo ocurre una vez.

---

## Configuración del Archivo .env

### Paso 1: Copiar la plantilla

```cmd
copy .env.example .env
```

### Paso 2: Generar la clave AES-256

Ejecuta este comando en Python para generar una clave segura de 256 bits:

```cmd
python -c "import os, base64; print(base64.b64encode(os.urandom(32)).decode())"
```

Copia el resultado (una cadena base64 de ~44 caracteres).

### Paso 3: Editar el archivo .env

Abre `.env` con cualquier editor de texto y rellena los valores:

```env
# PostgreSQL — ajusta usuario, contraseña y nombre de base de datos
DATABASE_URL=postgresql+asyncpg://postgres:tu_contraseña@localhost:5432/faceid_db

# Pega aquí la clave que generaste en el paso anterior
AES_SECRET_KEY=tu_clave_base64_aqui

# Índice de la cámara (0 = cámara integrada del laptop)
CAMERA_INDEX=0

# Umbral de similitud (0.6 = 60% mínimo para reconocer)
SIMILARITY_THRESHOLD=0.6
```

> **⚠️ NUNCA** subas el archivo `.env` a un repositorio. Ya está incluido en `.gitignore`.

---

## Creación de la Base de Datos

### Paso 1: Crear la base de datos

Abre **pgAdmin** o **psql** y ejecuta:

```sql
CREATE DATABASE faceid_db;
```

### Paso 2: Habilitar pgvector

Conéctate a la base de datos `faceid_db` y ejecuta:

```sql
\c faceid_db
CREATE EXTENSION IF NOT EXISTS vector;
```

> **Nota:** Las tablas (`users` y `access_logs`) se crean automáticamente al iniciar el sistema por primera vez.

---

## Ejecución del Sistema

Con el entorno virtual activado:

```cmd
python main.py
```

Al arrancar verás en la consola:

```
════════════════════════════════════════════════════════════
  FaceID — Sistema de Reconocimiento Facial Industrial
════════════════════════════════════════════════════════════
Cargando configuración...
Conectando a PostgreSQL...
  ✓ Base de datos inicializada
Inicializando cifrado AES-256...
  ✓ Cifrado AES-256-GCM listo
Cargando modelo InsightFace (buffalo_l)...
  ✓ Detector listo — Provider: GPU (CUDA)
Construyendo índice FAISS...
  ✓ Índice FAISS construido con 0 vectores
Iniciando interfaz gráfica...
  ✓ Cámara iniciada
════════════════════════════════════════════════════════════
  Sistema FaceID corriendo. Cierre la ventana para salir.
════════════════════════════════════════════════════════════
```

Si ves `Provider: CPU` en lugar de `GPU (CUDA)`, significa que el sistema cayó al fallback de CPU automáticamente. Esto se muestra también en la barra de estado de la interfaz.

---

## Arquitectura del Proyecto

```
FACEIDNUEVO/
├── .env.example          # Plantilla de variables de entorno
├── .env                  # Variables reales (NO en git)
├── .gitignore            # Archivos excluidos de git
├── README.md             # Este archivo
├── requirements.txt      # Dependencias de Python
├── main.py               # Punto de entrada del sistema
│
├── config/
│   ├── __init__.py
│   ├── settings.py       # Carga de .env y constantes
│   └── database.py       # SQLAlchemy async + modelos ORM
│
├── core/
│   ├── __init__.py
│   ├── camera.py         # Captura de video (QThread)
│   ├── detector.py       # Detección facial (InsightFace GPU/CPU)
│   ├── embedder.py       # Embeddings ArcFace (512 dims)
│   ├── faiss_index.py    # Índice FAISS en memoria
│   └── encryption.py     # Cifrado AES-256-GCM
│
└── ui/
    ├── __init__.py
    ├── styles.py          # Tema oscuro industrial (QSS)
    ├── main_window.py     # Ventana principal + navegación
    ├── registration_view.py  # Vista de registro
    └── recognition_view.py   # Vista de reconocimiento
```

### Flujo del sistema

1. **Arranque:** Carga config → Conecta BD → Inicializa cifrado → Carga modelo (GPU/CPU) → Construye índice FAISS → Inicia cámara → Abre GUI
2. **Registro:** Captura foto → Detecta rostro → Genera embedding (ArcFace 512D) → Cifra (AES-256) → Guarda en PostgreSQL → Actualiza FAISS
3. **Reconocimiento:** Frame → Detecta rostro → Genera embedding → Busca en FAISS → Si score ≥ 0.6 muestra identidad → Registra log de acceso

---

## Uso del Sistema

### Modo Reconocimiento (predeterminado)
- El feed de la cámara muestra bounding boxes alrededor de rostros detectados
- **Verde:** Persona reconocida con acceso permitido
- **Rojo:** Persona reconocida con acceso denegado
- **Amarillo:** Persona no registrada
- FPS en la esquina superior derecha
- Conteo de personas registradas en la esquina inferior izquierda

### Modo Registro
1. Selecciona "📋 Registro" en la barra lateral
2. Rellena nombre completo y número de identificación
3. Selecciona el nivel de acceso (Permitido/Denegado)
4. Posiciona el rostro frente a la cámara y presiona "Capturar Foto"
5. Verifica la foto capturada en el preview
6. Presiona "Guardar Registro"
7. El sistema confirma el registro y actualiza el índice FAISS automáticamente

---

## Solución de Problemas

| Problema | Solución |
|---|---|
| `CUDAExecutionProvider` no disponible | Verifica driver NVIDIA con `nvidia-smi`. Reinstala `onnxruntime-gpu`. |
| Error de conexión a PostgreSQL | Verifica que el servicio PostgreSQL esté corriendo y la URL en `.env` sea correcta. |
| `AES_SECRET_KEY inválida` | Regenera la clave con el comando de Python indicado arriba. |
| Cámara no se abre | Verifica que ninguna otra app esté usando la cámara. Cambia `CAMERA_INDEX` en `.env`. |
| pgvector no se instala | Asegúrate de usar "x64 Native Tools Command Prompt" y que `PGROOT` apunte a tu instalación. |
