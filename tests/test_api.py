"""Tests de la API: salud, predicción, contrato (rechaza entradas inválidas), latencia y logs."""

from __future__ import annotations

import json
import time

import numpy as np
import pytest
from fastapi.testclient import TestClient

from zonas_tensionadas import api, logs

EJEMPLO = {
    "provincia": "08",
    "historia_renta": [944.4, 968.9, 990.2, 1001.5, 1010.0, 1032.1, 1050.7, 1068.3],
    "historia_contratos": [12832, 12467, 13010, 11950, 12100, 12350, 12780, 11900],
    "horizonte": 4,
}

LATENCIA_MAX_P95_MS = 100.0


@pytest.fixture
def cliente(tmp_path, monkeypatch):
    fichero = tmp_path / "api.jsonl"
    monkeypatch.setenv("ZT_LOG_FILE", str(fichero))
    with TestClient(api.app) as c:
        c.fichero_logs = fichero
        yield c
    logs.configurar(fichero=None)


def test_health(cliente):
    r = cliente.get("/health")
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["estado"] == "ok" and cuerpo["alias"] == "champion" and cuerpo["modelo_version"]


def test_health_sin_modelo_devuelve_503():
    api.ESTADO.clear()
    assert TestClient(api.app).get("/health").status_code == 503


def test_info_del_modelo(cliente):
    r = cliente.get("/modelo").json()
    assert r["algoritmo"] == "M1 · Ridge" and r["corte_entrenamiento"] == "2023Q4"
    assert r["version_datos"]["sha256_bronze"]


def test_predict_con_ejemplo(cliente):
    r = cliente.post("/predict", json=EJEMPLO)
    assert r.status_code == 200
    cuerpo = r.json()
    assert cuerpo["periodo_objetivo"] == "2024Q4"
    assert cuerpo["renta_prevista_sin_ley_eur_mes"] > 0 and cuerpo["contratos_previstos_sin_ley"] > 0


@pytest.mark.parametrize(
    "cambio",
    [
        {"provincia": "28"},
        {"historia_renta": [900.0] * 7},
        {"historia_contratos": [10.0] * 9},
        {"horizonte": 0},
        {"horizonte": 11},
        {"horizonte": "cuatro"},
        {"historia_renta": [900.0] * 7 + [-5.0]},
        {"historia_contratos": [10.0] * 7 + [-1.0]},
        {"historia_renta": [None, None, None, 900.0, 900.0, 900.0, 900.0, 900.0]},
        {"campo_extra": 1},
    ],
)
def test_contrato_rechaza_entradas_invalidas(cliente, cambio):
    r = cliente.post("/predict", json={**EJEMPLO, **cambio})
    assert r.status_code == 422
    assert r.json()["detalle"] == "petición inválida"


def test_rechaza_cuerpo_vacio(cliente):
    assert cliente.post("/predict", json={}).status_code == 422


def test_rechazo_desde_la_capa_de_inferencia(cliente, monkeypatch):
    def falla(modelo, p):
        raise api.inferencia.PeticionInvalida("motivo de prueba")

    monkeypatch.setattr(api.inferencia, "predecir_peticion", falla)
    r = cliente.post("/predict", json=EJEMPLO)
    assert r.status_code == 422 and r.json()["detail"] == "motivo de prueba"


def test_latencia_acotada(cliente):
    cliente.post("/predict", json=EJEMPLO)  # calentamiento
    tiempos = []
    for h in range(1, 11):
        for _ in range(5):
            t0 = time.perf_counter()
            assert cliente.post("/predict", json={**EJEMPLO, "horizonte": h}).status_code == 200
            tiempos.append((time.perf_counter() - t0) * 1000)
    assert np.percentile(tiempos, 95) < LATENCIA_MAX_P95_MS


def test_la_inferencia_produce_logs_json(cliente):
    cliente.post("/predict", json=EJEMPLO)
    cliente.post("/predict", json={**EJEMPLO, "provincia": "99"})
    lineas = [json.loads(x) for x in cliente.fichero_logs.read_text(encoding="utf-8").splitlines()]
    eventos = [x["evento"] for x in lineas]
    assert "api_arranque" in eventos and "prediccion" in eventos and "peticion_invalida" in eventos
    pred = next(x for x in lineas if x["evento"] == "prediccion")
    assert {"ts", "nivel", "logger", "mensaje", "latencia_ms", "modelo_version", "renta_prevista"} <= set(pred)


def test_cli_arranca_uvicorn_con_host_y_puerto(monkeypatch):
    import uvicorn

    llamadas = {}
    monkeypatch.setattr(uvicorn, "run", lambda app, **kw: llamadas.update(app=app, **kw))
    monkeypatch.setenv("ZT_PUERTO_API", "8123")
    monkeypatch.setenv("ZT_API_PORT", "tcp://10.0.0.1:80")  # la inyecta Kubernetes por el Service zt-api
    api.cli()
    assert llamadas["app"] == "zonas_tensionadas.api:app" and llamadas["port"] == 8123
