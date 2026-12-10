"""Tests de observabilidad: deriva frente al baseline, umbral de alerta, métricas de logs y formato de logs."""

from __future__ import annotations

import json
import logging

import numpy as np
import pandas as pd
import pytest

from zonas_tensionadas import logs
from zonas_tensionadas import monitorizacion as mon

RNG = np.random.default_rng(0)


def _referencia(x: np.ndarray) -> dict:
    cortes = np.unique(np.quantile(x, np.linspace(0, 1, 11)))
    bordes = cortes.copy()
    bordes[0], bordes[-1] = -np.inf, np.inf
    conteo, _ = np.histogram(x, bins=bordes)
    return {
        "cortes": cortes.tolist(),
        "proporciones": (conteo / conteo.sum()).tolist(),
        "media": float(x.mean()),
        "desv": float(x.std()),
    }


# --------------------------------------------------------------------------------------------- Deriva
def test_psi_misma_distribucion_es_estable():
    ref = RNG.normal(0, 1, 5000)
    r = _referencia(ref)
    assert mon.psi(r["cortes"], r["proporciones"], RNG.normal(0, 1, 5000)) < mon.UMBRAL_PSI_AVISO


def test_psi_distribucion_desplazada_dispara_alerta():
    r = _referencia(RNG.normal(0, 1, 5000))
    valor = mon.psi(r["cortes"], r["proporciones"], RNG.normal(1.0, 1, 5000))
    assert valor >= mon.UMBRAL_PSI_ALERTA
    assert mon.nivel_psi(valor) == "alerta"


@pytest.mark.parametrize(
    ("valor", "estado"),
    [(0.0, "estable"), (0.0999, "estable"), (0.10, "aviso"), (0.2499, "aviso"), (0.25, "alerta"), (3.0, "alerta")],
)
def test_umbrales_de_psi(valor, estado):
    assert mon.nivel_psi(valor) == estado


def test_deriva_global():
    ref = {"variables": {"a": _referencia(RNG.normal(0, 1, 2000)), "b": _referencia(RNG.normal(0, 1, 2000))}}
    estable = pd.DataFrame({"a": RNG.normal(0, 1, 2000), "b": RNG.normal(0, 1, 2000)})
    assert mon.deriva(ref, estable)["estado"] == "estable"
    movida = estable.assign(b=RNG.normal(2, 1, 2000))
    r = mon.deriva(ref, movida)
    assert r["estado"] == "alerta" and r["variables"]["b"]["estado"] == "alerta"
    aviso = estable.assign(a=RNG.normal(0.35, 1, 2000))
    assert mon.deriva(ref, aviso)["estado"] in {"aviso", "alerta"}


def test_monitorizar_con_la_muestra(usar_gold_muestra, registro_muestra, tmp_path, capsys):
    mon.cli(["--registro", str(registro_muestra), "--salida", str(tmp_path), "--origen", "2023Q4"])
    informe = json.loads(next(tmp_path.glob("deriva_*_2023Q4.json")).read_text())
    assert informe["origen_actual"] == "2023Q4" and set(informe["variables"]) == {
        "base_r",
        "var_anual_r",
        "pendiente_r",
        "volatilidad_r",
        "base_c",
        "var_anual_c",
        "pendiente_c",
        "volatilidad_c",
    }
    assert '"evento": "' in capsys.readouterr().out


def test_monitorizar_falla_si_hay_alerta(usar_gold_muestra, registro_muestra, tmp_path, monkeypatch):
    monkeypatch.setattr(mon, "UMBRAL_PSI_ALERTA", 0.0)
    with pytest.raises(SystemExit) as e:
        mon.cli(["--registro", str(registro_muestra), "--salida", str(tmp_path), "--fallar-si-alerta"])
    assert e.value.code == 1


# --------------------------------------------------------------------------------------------- Métricas de logs
def _escribir_logs(f, latencias, invalidas=0):
    with open(f, "w", encoding="utf-8") as h:
        for i, lat in enumerate(latencias):
            h.write(
                json.dumps({"evento": "prediccion", "nivel": "INFO", "latencia_ms": lat, "renta_prevista": 900 + i})
                + "\n"
            )
        for _ in range(invalidas):
            h.write(json.dumps({"evento": "peticion_invalida", "nivel": "WARNING"}) + "\n")
        h.write("esto no es json\n")


def test_metricas_de_logs(tmp_path):
    f = tmp_path / "api.jsonl"
    _escribir_logs(f, [5.0] * 95 + [20.0] * 5, invalidas=2)
    m = mon.metricas_logs(mon.leer_logs(f))
    assert m["predicciones"] == 100 and m["peticiones_invalidas"] == 2
    assert m["latencia_ms"]["p50"] == 5.0 and m["latencia_ms"]["max"] == 20.0
    assert m["por_evento"]["linea_no_json"] == 1
    assert m["estado"] == "ok" and m["renta_prevista_eur_mes"]["p50"] > 900


def test_alerta_por_latencia(tmp_path):
    f = tmp_path / "api.jsonl"
    _escribir_logs(f, [mon.UMBRAL_LATENCIA_P95_MS + 50] * 20)
    m = mon.metricas_logs(mon.leer_logs(f))
    assert m["estado"] == "alerta" and "latencia" in m["alertas"][0]


def test_alerta_por_peticiones_invalidas(tmp_path):
    f = tmp_path / "api.jsonl"
    _escribir_logs(f, [5.0] * 5, invalidas=5)
    m = mon.metricas_logs(mon.leer_logs(f))
    assert m["estado"] == "alerta" and "inválidas" in m["alertas"][0]


def test_logs_vacios(tmp_path):
    f = tmp_path / "vacio.jsonl"
    f.write_text("")
    assert mon.metricas_logs(mon.leer_logs(f))["estado"] == "sin_datos"


def test_cli_metricas_logs(tmp_path):
    f = tmp_path / "api.jsonl"
    _escribir_logs(f, [5.0] * 10)
    mon.cli_logs([str(f), "--salida", str(tmp_path / "m.json")])
    assert json.loads((tmp_path / "m.json").read_text())["estado"] == "ok"
    _escribir_logs(f, [999.0] * 10)
    with pytest.raises(SystemExit):
        mon.cli_logs([str(f), "--salida", str(tmp_path / "m.json"), "--fallar-si-alerta"])


# --------------------------------------------------------------------------------------------- Formato de logs
def test_formato_json_parseable(tmp_path):
    f = tmp_path / "x.jsonl"
    logs.configurar(nivel="DEBUG", fichero=f)
    log = logs.get_logger("prueba")
    log.info("hola", extra={"evento": "saludo", "n": 3})
    try:
        raise ValueError("fallo")
    except ValueError:
        log.exception("con excepción")
    lineas = [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()]
    assert lineas[0]["evento"] == "saludo" and lineas[0]["n"] == 3 and lineas[0]["nivel"] == "INFO"
    assert lineas[0]["logger"] == "zonas_tensionadas.prueba" and "ts" in lineas[0]
    assert lineas[1]["nivel"] == "ERROR" and "ValueError" in lineas[1]["excepcion"]
    logs.configurar(fichero=None)
    assert logging.getLogger("zonas_tensionadas").level == logging.INFO
