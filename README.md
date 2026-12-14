<h1 align="center">FaceID — Sistema de reconocimiento facial</h1>

<p align="center">
  Reconocimiento facial en tiempo real con <b>Python</b>, <b>InsightFace</b> y <b>PostgreSQL</b>.<br>
  Detección, embeddings ArcFace de 512 dimensiones, búsqueda vectorial con FAISS y una interfaz de escritorio en PyQt6.
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11.9-000000?style=for-the-badge&logo=python&logoColor=3776AB" alt="Python" />
  <img src="https://img.shields.io/badge/InsightFace-ArcFace-000000?style=for-the-badge&logo=opencv&logoColor=5C3EE8" alt="InsightFace" />
  <img src="https://img.shields.io/badge/PostgreSQL-16-000000?style=for-the-badge&logo=postgresql&logoColor=4169E1" alt="PostgreSQL" />
  <img src="https://img.shields.io/badge/pgvector-000000?style=for-the-badge&logo=postgresql&logoColor=4169E1" alt="pgvector" />
  <img src="https://img.shields.io/badge/FAISS-000000?style=for-the-badge" alt="FAISS" />
  <img src="https://img.shields.io/badge/PyQt6-000000?style=for-the-badge&logo=qt&logoColor=41CD52" alt="PyQt6" />
  <img src="https://img.shields.io/badge/AES--256--GCM-000000?style=for-the-badge" alt="AES-256-GCM" />
</p>

<p align="center">
  <a href="https://github.com/isaakito/sistema-asistencia-facial"><img src="https://img.shields.io/badge/Repositorio-000000?style=for-the-badge&logo=github&logoColor=white" alt="Repositorio" /></a>
  <a href="https://github.com/isaakito/Proyecto_Faceidweb"><img src="https://img.shields.io/badge/Versi%C3%B3n%20web-000000?style=for-the-badge&logo=fastapi&logoColor=009688" alt="Versión web" /></a>
  <a href="https://github.com/isaakito"><img src="https://img.shields.io/badge/Perfil-000000?style=for-the-badge&logo=github&logoColor=9ECE6A" alt="Perfil" /></a>
</p>

---

## Tabla de contenidos

1. [Requisitos previos](#requisitos-previos)
2. [Instalación de pgvector en PostgreSQL 16 (Windows)](#instalación-de-pgvector-en-postgresql-16-windows)
3. [Configuración de CUDA 12](#configuración-de-cuda-12)
4. [Instalación del proyecto](#instalación-del-proyecto)
5. [Configuración del archivo .env](#configuración-del-archivo-env)
6. [Creación de la base de datos](#creación-de-la-base-de-datos)
7. [Ejecución del sistema](#ejecución-del-sistema)
8. [Arquitectura del proyecto](#arquitectura-del-proyecto)
9. [Uso del sistema](#uso-del-sistema)

---

## Requisitos previos

Antes de instalar el proyecto, asegúrate de tener lo siguiente:

| Componente | Versión | Descarga |
|---|---|---|
| Python | 3.11.9 | [python.org](https://www.python.org/downloads/release/python-3119/) |
| PostgreSQL | 16.x | [postgresql.org](https://www.postgresql.org/download/windows/) |
| NVIDIA Driver | >= 528.xx | [nvidia.com](https://www.nvidia.com/drivers) |
| CUDA Toolkit | 12.x | [developer.nvidia.com](https://developer.nvidia.com/cuda-downloads) |
| Visual Studio Build Tools | 2019 o 2022 | [visualstudio.microsoft.com](https://visualstudio.microsoft.com/visual-cpp-build-tools/) |
| Git | Cualquier versión | [git-scm.com](https://git-scm.com/download/win) |

> **Nota sobre CUDA:** el sistema incluye un fallback automático. Si CUDA no está disponible o hay algún problema con el driver o la VRAM, el sistema correrá en CPU automáticamente sin errores.

---

## Instalación de pgvector en PostgreSQL 16 (Windows)

pgvector es la extensión que permite almacenar y buscar vectores directamente en PostgreSQL.

### Paso 1: instalar Visual Studio Build Tools

1. Descarga e instala [Visual Studio Build Tools](https://visualstudio.microsoft.com/visual-cpp-build-tools/).
2. En el instalador, selecciona la carga de trabajo **"Desarrollo para el escritorio con C++"**.
3. Asegúrate de que estén marcados:
   - MSVC v143 (o la versión más reciente)
   - Windows SDK
4. Completa la instalación.

### Paso 2: compilar e instalar pgvector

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

### Paso 3: verificar la instalación

Abre **pgAdmin** o **psql** y ejecuta:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
```

Si no da error, pgvector está instalado correctamente.

> **Importante:** si tu PostgreSQL está instalado en una ruta diferente, ajusta `PGROOT` con la ruta correcta.

---

## Configuración de CUDA 12

### Verificar la instalación de CUDA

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

InsightFace usa ONNX Runtime para la inferencia. Al instalar `onnxruntime-gpu` mediante pip, este paquete ya trae las dependencias de CUDA necesarias. **No necesitas una instalación perfecta de CUDA Toolkit**; el driver de NVIDIA es lo más importante.

Para verificar que ONNX Runtime detecta tu GPU:

```python
import onnxruntime as ort
print(ort.get_available_providers())
# Debe incluir: 'CUDAExecutionProvider'
```

---

## Instalación del proyecto

### Paso 1: clonar o abrir el directorio del proyecto

```cmd
cd C:\ruta\a\sistema-asistencia-facial
```

### Paso 2: crear entorno virtual

```cmd
python -m venv .venv
.venv\Scripts\activate
```

### Paso 3: instalar dependencias

```cmd
pip install --upgrade pip
pip install -r requirements.txt
```

> **Nota:** la primera vez que ejecutes InsightFace, descargará automáticamente el modelo `buffalo_l` (~300 MB). Esto solo ocurre una vez.

---

## Configuración del archivo .env

### Paso 1: copiar la plantilla

```cmd
copy .env.example .env
```

### Paso 2: generar la clave AES-256

Ejecuta este comando en Python para generar una clave segura de 256 bits:

```cmd
python -c "import os, base64; print(base64.b64encode(os.urandom(32)).decode())"
```

Copia el resultado (una cadena base64 de ~44 caracteres).

### Paso 3: editar el archivo .env

Abre `.env` con cualquier editor de texto y rellena los valores:

```env
# PostgreSQL: ajusta usuario, contraseña y nombre de base de datos
DATABASE_URL=postgresql+asyncpg://postgres:tu_contraseña@localhost:5432/faceid_db

# Pega aquí la clave que generaste en el paso anterior
AES_SECRET_KEY=tu_clave_base64_aqui

# Índice de la cámara (0 = cámara integrada del laptop)
CAMERA_INDEX=0

# Umbral de similitud (0.6 = 60% mínimo para reconocer)
SIMILARITY_THRESHOLD=0.6
```

> **Nunca** subas el archivo `.env` a un repositorio. Ya está incluido en `.gitignore`.

---

## Creación de la base de datos

### Paso 1: crear la base de datos

Abre **pgAdmin** o **psql** y ejecuta:

```sql
CREATE DATABASE faceid_db;
```

### Paso 2: habilitar pgvector

Conéctate a la base de datos `faceid_db` y ejecuta:

```sql
\c faceid_db
CREATE EXTENSION IF NOT EXISTS vector;
```

> **Nota:** las tablas (`users` y `access_logs`) se crean automáticamente al iniciar el sistema por primera vez.

---

## Ejecución del sistema

Con el entorno virtual activado:

```cmd
python main.py
```

Al arrancar verás en la consola:

```
============================================================
  FaceID - Sistema de reconocimiento facial
============================================================
Cargando configuración...
Conectando a PostgreSQL...
  [OK] Base de datos inicializada
Inicializando cifrado AES-256...
  [OK] Cifrado AES-256-GCM listo
Cargando modelo InsightFace (buffalo_l)...
  [OK] Detector listo - Proveedor: GPU (CUDA)
Construyendo índice FAISS...
  [OK] Índice FAISS construido con 0 vectores
Iniciando interfaz gráfica...
  [OK] Cámara iniciada
============================================================
  Sistema FaceID corriendo. Cierre la ventana para salir.
============================================================
```

Si ves `Proveedor: CPU` en lugar de `GPU (CUDA)`, significa que el sistema cayó al fallback de CPU automáticamente. Esto se muestra también en la barra de estado de la interfaz.

---

## Arquitectura del proyecto

```
sistema-asistencia-facial/
  .env.example            Plantilla de variables de entorno
  .env                    Variables reales (NO en git)
  .gitignore              Archivos excluidos de git
  README.md               Este archivo
  requirements.txt        Dependencias de Python
  main.py                 Punto de entrada del sistema

  config/
    __init__.py
    settings.py           Carga de .env y constantes
    database.py           SQLAlchemy async y modelos ORM

  core/
    __init__.py
    camera.py             Captura de video (QThread)
    detector.py           Detección facial (InsightFace GPU/CPU)
    embedder.py           Embeddings ArcFace (512 dimensiones)
    faiss_index.py        Índice FAISS en memoria
    encryption.py         Cifrado AES-256-GCM

  ui/
    __init__.py
    styles.py             Tema oscuro industrial (QSS)
    main_window.py         Ventana principal y navegación
    registration_view.py  Vista de registro
    recognition_view.py   Vista de reconocimiento
```

### Flujo del sistema

1. **Arranque:** carga la configuración, conecta con la base de datos, inicializa el cifrado, carga el modelo (GPU o CPU), construye el índice FAISS, inicia la cámara y abre la interfaz.
2. **Registro:** captura una foto, detecta el rostro, genera el embedding (ArcFace de 512 dimensiones), lo cifra (AES-256), lo guarda en PostgreSQL y actualiza FAISS.
3. **Reconocimiento:** toma un frame, detecta el rostro, genera el embedding, busca en FAISS y, si la puntuación es mayor o igual a 0.6, muestra la identidad y registra el acceso.

---

## Uso del sistema

### Modo reconocimiento (predeterminado)

- El feed de la cámara muestra cuadros alrededor de los rostros detectados.
- **Verde:** persona reconocida con acceso permitido.
- **Rojo:** persona reconocida con acceso denegado.
- **Amarillo:** persona no registrada.
- FPS en la esquina superior derecha.
- Conteo de personas registradas en la esquina inferior izquierda.

### Modo registro

1. Selecciona "Registro" en la barra lateral.
2. Rellena el nombre completo y el número de identificación.
3. Selecciona el nivel de acceso (permitido o denegado).
4. Posiciona el rostro frente a la cámara y presiona "Capturar foto".
5. Verifica la foto capturada en la vista previa.
6. Presiona "Guardar registro".
7. El sistema confirma el registro y actualiza el índice FAISS automáticamente.

---

## Solución de problemas

| Problema | Solución |
|---|---|
| `CUDAExecutionProvider` no disponible | Verifica el driver de NVIDIA con `nvidia-smi` y reinstala `onnxruntime-gpu`. |
| Error de conexión a PostgreSQL | Verifica que el servicio de PostgreSQL esté corriendo y que la URL en `.env` sea correcta. |
| `AES_SECRET_KEY` inválida | Regenera la clave con el comando de Python indicado arriba. |
| La cámara no se abre | Verifica que ninguna otra aplicación esté usando la cámara y cambia `CAMERA_INDEX` en `.env`. |
| pgvector no se instala | Asegúrate de usar "x64 Native Tools Command Prompt" y que `PGROOT` apunte a tu instalación. |

---

<p align="center">
  <b>Isaac Aparicio Bravo</b><br>
  <sub>Estudiante de Ingeniería en Ciencias de la Computación</sub>
</p>

<p align="center">
  <a href="https://github.com/isaakito"><img src="https://img.shields.io/badge/GitHub-000000?style=for-the-badge&logo=github&logoColor=white" alt="GitHub" /></a>
  <a href="https://github.com/isaakito?tab=repositories"><img src="https://img.shields.io/badge/Repositorios-000000?style=for-the-badge&logo=github&logoColor=58A6FF" alt="Repositorios" /></a>
  <a href="https://github.com/isaakito/isaakito"><img src="https://img.shields.io/badge/Perfil-000000?style=for-the-badge&logo=github&logoColor=9ECE6A" alt="Perfil" /></a>
</p>
