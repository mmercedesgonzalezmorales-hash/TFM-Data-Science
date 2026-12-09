"""Tests de la evaluación (efecto, placebos, bootstrap, DiD) y del frontal, con la muestra del Gold."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from zonas_tensionadas import evaluacion as E
from zonas_tensionadas import frontal
from zonas_tensionadas import modelado as M
from zonas_tensionadas.rutas import RESULTADOS


@pytest.fixture
def salida(usar_gold_muestra, tmp_path, monkeypatch):
    monkeypatch.setattr(M, "OUT", tmp_path)
    monkeypatch.setattr(E, "OUT", tmp_path)
    monkeypatch.setattr(E, "FIG", tmp_path / "figuras")
    monkeypatch.setattr(E, "B", 20)
    monkeypatch.setattr(M, "MODELOS", [M.Persistencia, M.Ridge])
    (tmp_path / "03_resultados.json").write_text(
        json.dumps({"modelo_elegido": {"log_renta": M.Ridge.nombre, "log_contratos": M.Ridge.nombre}})
    )
    return tmp_path


def test_efectos_sobre_brechas_conocidas():
    idx = [str(q) for q in pd.period_range("2024Q1", "2025Q4", freq="Q")]
    agr = pd.DataFrame({0: 0.01, 1: -0.05, 2: -0.03}, index=idx)
    ef = E.efectos(agr)
    assert ef["ola1_sin_ajustar"] == pytest.approx(-0.05)
    assert ef["ola1_ajustado_control"] == pytest.approx(-0.06)
    assert ef["ola2_ajustado_control"] == pytest.approx(-0.04)
    assert ef["ola1_ajustado_ola2"] == pytest.approx(-0.02)


def test_a_nivel():
    assert E.a_nivel("log_renta", np.log(800)) == pytest.approx(800)
    assert E.a_nivel("log_contratos", np.log1p(10)) == pytest.approx(10)


def test_evaluacion_completa_con_la_muestra(salida):
    E.cli([])
    r = json.loads((salida / "04_resultados.json").read_text())
    assert set(r) == set(M.VARIABLES)
    for v in M.VARIABLES:
        e = r[v]["efectos_pct"]["ola1_ajustado_control"]
        lo, hi = e["ic95_bootstrap"]
        assert lo <= hi
        assert len(e["placebos_pct"]) == len(M.CORTES_BACKTEST)
    pm = pd.read_csv(salida / "05_efecto_por_municipio.csv", dtype={"codigo_ine": str})
    assert pm["codigo_ine"].nunique() == 8
    assert (pm["rango_previsto_min"] <= pm["rango_previsto_max"]).all()
    ejemplo = json.loads((salida / "05_ejemplo_salida.json").read_text())
    assert ejemplo["municipio"] == "Barcelona" and ejemplo["avisos"]
    assert (salida / "figuras" / "04_real_vs_previsto_log_renta.png").exists()
    assert (salida / "04_robustez_muestra_pre.json").exists()


def test_frontal_lee_los_resultados(salida, monkeypatch):
    E.main()
    monkeypatch.setattr(frontal, "RES", salida)
    monkeypatch.setattr(frontal, "SALIDA", salida / "datos_mockup.js")
    monkeypatch.setattr(frontal, "RAIZ", salida)
    frontal.cli([])
    texto = (salida / "datos_mockup.js").read_text(encoding="utf-8")
    assert texto.startswith("window.DATOS = ")
    datos = json.loads(texto.removeprefix("window.DATOS = ").rstrip(";\n"))
    assert len(datos["municipios"]) == 8


def test_resultados_versionados_coherentes():
    """Las cifras que se presentan (results/) son las del modelo elegido y tienen sus intervalos."""
    r = json.loads((RESULTADOS / "04_resultados.json").read_text(encoding="utf-8"))
    renta = r["log_renta"]["efectos_pct"]
    assert r["log_renta"]["modelo"] == "M1 · Ridge"
    assert renta["ola1_ajustado_control"]["estimacion"] == pytest.approx(-5.87, abs=0.01)
    assert renta["ola2_ajustado_control"]["estimacion"] == pytest.approx(-6.87, abs=0.01)
    lo, hi = renta["ola1_ajustado_control"]["ic95_bootstrap"]
    assert lo < renta["ola1_ajustado_control"]["estimacion"] < hi < 0
