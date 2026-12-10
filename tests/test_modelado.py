"""Tests del modelado: variables sin fuga de futuro, modelos, backtest y elección."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd
import pytest

from zonas_tensionadas import modelado as M


@pytest.fixture
def cargado(usar_gold_muestra):
    return M.cargar()


def test_cargar_muestra(cargado):
    info, series, trimestres = cargado
    assert len(info) == 8
    assert set(series) == set(M.VARIABLES)
    assert series["log_renta"].shape == (8, len(trimestres))
    assert info["peso"].gt(0).all()


def test_pendiente_ignora_huecos():
    m = np.array([[0, 1, 2, 3, np.nan, 5, 6, 7], [np.nan] * 5 + [1, 2, 3]], dtype=float)
    p = M._pendiente(m)
    assert p[0] == pytest.approx(1.0)
    assert np.isnan(p[1])  # menos de 4 datos


def test_variables_del_origen_no_miran_el_futuro(cargado):
    _, series, trimestres = cargado
    origen = M.CORTE_FINAL
    antes = M.resumen_origen(series, trimestres, origen)
    alteradas = {v: s.copy() for v, s in series.items()}
    for s in alteradas.values():
        s.loc[:, s.columns > origen] = 99.0  # cambiar todo lo posterior al origen
    despues = M.resumen_origen(alteradas, trimestres, origen)
    pd.testing.assert_frame_equal(antes, despues)


def test_conjunto_entrenamiento_respeta_el_corte(cargado):
    _, series, trimestres = cargado
    d = M.conjunto_entrenamiento(series, trimestres, "log_renta", M.CORTE_FINAL)
    assert d["periodo_objetivo"].map(lambda q: pd.Period(q, "Q")).max() <= M.CORTE_FINAL
    assert d["objetivo"].notna().all()


@pytest.mark.parametrize("Modelo", M.MODELOS)
def test_modelos_entrenan_y_predicen(cargado, Modelo):
    _, series, trimestres = cargado
    for variable in M.VARIABLES:
        d = M.conjunto_entrenamiento(series, trimestres, variable, M.CORTE_FINAL)
        prueba = M.filas(series, trimestres, M.CORTE_FINAL, variable, M.H_MAX, None)
        p = Modelo().fit(d, variable).predict(prueba)
        assert p.shape == (len(prueba),)
        assert np.isfinite(p).all()


def test_baselines():
    d = pd.DataFrame({"h": [1, 2], "pendiente_r": [0.01, np.nan], "pendiente_c": [0.0, 0.0]})
    assert (M.Persistencia().fit(d, "log_renta").predict(d) == 0).all()
    np.testing.assert_allclose(M.TendenciaPropia().fit(d, "log_renta").predict(d), [0.025, 0.0])


def test_backtest_y_seleccion(cargado, tmp_path, monkeypatch):
    monkeypatch.setattr(M, "OUT", tmp_path)
    res = M.main()
    assert {"error_grupos_medio_pct", "error_municipio_mediano_pct"} <= set(res.columns)
    elegido = json.loads((tmp_path / "03_resultados.json").read_text())["modelo_elegido"]
    nombres = {C.nombre for C in M.MODELOS}
    assert set(elegido) == set(M.VARIABLES) and set(elegido.values()) <= nombres
    det = pd.read_csv(tmp_path / "03_backtest_detalle.csv")
    assert set(det["corte"]) == {str(c) for c in M.CORTES_BACKTEST}


def test_cli_backtest(cargado, tmp_path, monkeypatch):
    monkeypatch.setattr(M, "OUT", tmp_path)
    monkeypatch.setattr(M, "MODELOS", [M.Persistencia, M.Ridge])
    M.cli([])
    assert (tmp_path / "03_backtest_resumen.csv").exists()
