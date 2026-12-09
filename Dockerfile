# Imagen del proyecto: API de inferencia (por defecto) y pasos por lotes del pipeline.
#
#   docker build -t tfm-zonas-tensionadas:1.0.0 .
#   docker run -p 8000:8000 tfm-zonas-tensionadas:1.0.0                       # API (zt-api)
#   docker run tfm-zonas-tensionadas:1.0.0 sh -c "zt-preparar && zt-predecir && zt-monitorizar"   # lote
#
# La imagen lleva el código instalado como paquete, el registro de modelos (models/) y la instantánea
# versionada de datos (data/snapshots/), así que el lote funciona sin conexión.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    ZT_DIR=/app \
    ZT_MODELO=champion

# libgomp1: la necesita LightGBM (paralelismo OpenMP)
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 zt

WORKDIR /app

# Dependencias con todas las versiones fijadas (capa cacheable)
COPY requirements.lock ./
RUN pip install -r requirements.lock

# Paquete
COPY pyproject.toml README.md LICENSE ./
COPY src ./src
RUN pip install --no-deps . && rm -rf build src/*.egg-info

# Modelo registrado y datos versionados
COPY models ./models
COPY data/snapshots ./data/snapshots
COPY data/referencia ./data/referencia
COPY data/sample ./data/sample
RUN mkdir -p data/raw data/silver data/gold predictions reports logs && chown -R zt:zt /app

USER zt
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import sys, urllib.request; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"

CMD ["zt-api"]
