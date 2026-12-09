"""Logging estructurado en JSON (una línea por evento).

Cada línea lleva siempre ``ts`` (UTC, ISO 8601), ``nivel``, ``logger``, ``evento`` y ``mensaje``, más los datos
relevantes del evento. Se escribe en la salida estándar y, si se indica ``ZT_LOG_FILE`` (o ``fichero``), también
en un fichero ``.jsonl`` que luego lee ``zt-metricas-logs``.

Variables de entorno:
    ZT_LOG_LEVEL  nivel mínimo (DEBUG, INFO, WARNING, ERROR). Por defecto, INFO.
    ZT_LOG_FILE   ruta del fichero .jsonl donde guardar también los logs.
"""

from __future__ import annotations

import json
import logging
import os
import sys
from datetime import UTC, datetime
from pathlib import Path

RAIZ_LOGGER = "zonas_tensionadas"
_ESTANDAR = set(vars(logging.LogRecord("", 0, "", 0, "", (), None))) | {"message", "asctime", "taskName"}


class FormatoJSON(logging.Formatter):
    """Formatea cada registro como un objeto JSON en una sola línea."""

    def format(self, record: logging.LogRecord) -> str:
        datos = {
            "ts": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "nivel": record.levelname,
            "logger": record.name,
            "evento": getattr(record, "evento", "mensaje"),
            "mensaje": record.getMessage(),
        }
        for clave, valor in record.__dict__.items():
            if clave not in _ESTANDAR and clave not in datos:
                datos[clave] = valor
        if record.exc_info:
            datos["excepcion"] = self.formatException(record.exc_info)
        return json.dumps(datos, ensure_ascii=False, default=str)


class SalidaEstandar(logging.StreamHandler):
    """Escribe siempre en el ``sys.stdout`` vigente (también cuando lo redirigen las pruebas o un servidor)."""

    def __init__(self) -> None:
        super().__init__(sys.stdout)

    @property
    def stream(self):
        return sys.stdout

    @stream.setter
    def stream(self, _valor) -> None:
        pass


def configurar(nivel: str | None = None, fichero: str | os.PathLike | None = None) -> logging.Logger:
    """Configura el logger del paquete: JSON en stdout y, opcionalmente, en un fichero .jsonl."""
    nivel = (nivel or os.environ.get("ZT_LOG_LEVEL", "INFO")).upper()
    fichero = fichero or os.environ.get("ZT_LOG_FILE")
    raiz = logging.getLogger(RAIZ_LOGGER)
    for h in list(raiz.handlers):
        raiz.removeHandler(h)
        h.close()
    raiz.setLevel(nivel)
    raiz.propagate = False
    salida = SalidaEstandar()
    salida.setFormatter(FormatoJSON())
    raiz.addHandler(salida)
    if fichero:
        Path(fichero).parent.mkdir(parents=True, exist_ok=True)
        f = logging.FileHandler(fichero, encoding="utf-8")
        f.setFormatter(FormatoJSON())
        raiz.addHandler(f)
    return raiz


def get_logger(nombre: str) -> logging.Logger:
    """Logger hijo del paquete (``zonas_tensionadas.<nombre>``)."""
    return logging.getLogger(f"{RAIZ_LOGGER}.{nombre}")
