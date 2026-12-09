"""Fixtures comunes.

Los tests son herméticos: escriben en carpetas temporales y usan la muestra del Gold versionada en el repo
(data/sample/gold_muestra.csv: 8 municipios de los tres grupos). Los que necesitan el Gold completo llevan la
marca ``datos_completos`` y se saltan si no existe data/gold/ (en CI se genera antes con ``zt-preparar``).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from zonas_tensionadas import datos, logs, promocion
from zonas_tensionadas import modelado as M
from zonas_tensionadas.rutas import RAIZ

GOLD_COMPLETO = RAIZ / "data" / "gold" / "panel_municipio_trimestre.parquet"


@pytest.fixture(autouse=True)
def _logs_limpios():
    """Cada test empieza con el logger del paquete configurado a stdout en JSON."""
    logs.configurar(nivel="INFO", fichero=None)
    yield


@pytest.fixture(scope="session")
def gold_muestra(tmp_path_factory) -> Path:
    return datos.gold_desde_muestra(tmp_path_factory.mktemp("gold") / "panel_municipio_trimestre.parquet")


@pytest.fixture
def usar_gold_muestra(gold_muestra, monkeypatch) -> Path:
    """Hace que modelado.cargar() lea la muestra del Gold."""
    monkeypatch.setattr(M, "GOLD", gold_muestra)
    return gold_muestra


@pytest.fixture(scope="session")
def registro_muestra(tmp_path_factory, gold_muestra) -> Path:
    """Registro temporal con baseline (B0) y Ridge (M1) entrenados con la muestra; Ridge en champion."""
    from zonas_tensionadas import entrenamiento

    raiz = tmp_path_factory.mktemp("registro")
    original = M.GOLD
    M.GOLD = gold_muestra
    try:
        entrenamiento.entrenar(["B0"], raiz)
        promocion.promocionar(raiz)
        entrenamiento.entrenar(["M1"], raiz)
        promocion.promocionar(raiz)
    finally:
        M.GOLD = original
    return raiz


def pytest_collection_modifyitems(config, items):
    if GOLD_COMPLETO.exists():
        return
    saltar = pytest.mark.skip(reason="falta el Gold completo: ejecuta zt-preparar")
    for item in items:
        if "datos_completos" in item.keywords:
            item.add_marker(saltar)
