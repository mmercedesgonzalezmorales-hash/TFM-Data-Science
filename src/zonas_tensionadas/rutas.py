"""Rutas del proyecto.

Todo se resuelve desde la raíz de trabajo: la variable de entorno ``ZT_DIR`` o, si no existe, el directorio
actual. Así el mismo código funciona en el repositorio, dentro de la imagen de Docker y en Kubernetes.
"""

from __future__ import annotations

import os
from pathlib import Path

RAIZ = Path(os.environ.get("ZT_DIR", Path.cwd())).resolve()
DATOS = RAIZ / "data"
RESULTADOS = RAIZ / "results"
MODELOS = RAIZ / "models"
REGISTRO = MODELOS / "registry"
PREDICCIONES = RAIZ / "predictions"
INFORMES = RAIZ / "reports"
LOGS = RAIZ / "logs"
