"""Tests de la inferencia: contrato de entrada, petición suelta y lote."""

from __future__ import annotations

import dataclasses

import numpy as np
import pandas as pd
import pytest

from zonas_tensionadas import evaluacion as E
from zonas_tensionadas import inferencia, registro
from zonas_tensionadas import modelado as M
from zonas_tensionadas.rutas import REGISTRO

PETICION = inferencia.Peticion(
    provincia="08",
    historia_renta=[944.4, 968.9, 990.2, 1001.5, 1010.0, 1032.1, 1050.7, 1068.3],
    historia_contratos=[12832, 12467, 13010, 11950, 12100, 12350, 12780, 11900],
    horizonte=4,
)


@pytest.fixture(scope="module")
def champion():
    return registro.cargar("champion", REGISTRO)


def test_peticion_valida(champion):
    r = inferencia.predecir_peticion(champion, PETICION)
    assert r["periodo_objetivo"] == "2024Q4"
    assert 500 < r["renta_prevista_sin_ley_eur_mes"] < 3000
    assert r["contratos_previstos_sin_ley"] > 0


@pytest.mark.parametrize(
    ("cambio", "error"),
    [
        ({"provincia": "28"}, "provincia"),
        ({"historia_renta": [900.0] * 7}, "8 trimestres"),
        ({"historia_contratos": [10.0] * 9}, "8 trimestres"),
        ({"horizonte": 0}, "horizonte"),
        ({"horizonte": 11}, "horizonte"),
        ({"historia_renta": [900.0] * 7 + [-1.0]}, "positiva"),
        ({"historia_contratos": [10.0] * 7 + [-1.0]}, "negativos"),
        ({"historia_renta": [None, None, None, 900.0, 900.0, 900.0, 900.0, 900.0]}, "6 de 8"),
    ],
)
def test_contrato_rechaza_entradas_invalidas(champion, cambio, error):
    with pytest.raises(inferencia.PeticionInvalida, match=error):
        inferencia.predecir_peticion(champion, dataclasses.replace(PETICION, **cambio))


def test_admite_hasta_dos_huecos(champion):
    p = dataclasses.replace(PETICION, historia_renta=[None, 968.9, 990.2, None, 1010.0, 1032.1, 1050.7, 1068.3])
    assert inferencia.predecir_peticion(champion, p)["renta_prevista_sin_ley_eur_mes"] > 0


def test_todas_las_versiones_registradas_predicen():
    for v in registro.leer_indice(REGISTRO)["versiones"]:
        r = inferencia.predecir_peticion(registro.cargar(v["version"], REGISTRO), PETICION)
        assert r["renta_prevista_sin_ley_eur_mes"] > 0


def test_lote_con_la_muestra(usar_gold_muestra, registro_muestra, tmp_path, capsys):
    inferencia.cli(["--registro", str(registro_muestra), "--salida", str(tmp_path)])
    f = next(tmp_path.glob("predicciones_*_2023Q4.csv"))
    p = pd.read_csv(f, dtype={"codigo_ine": str})
    assert p["codigo_ine"].nunique() == 8
    assert set(p["variable"]) == set(M.VARIABLES)
    assert p["h"].between(1, M.H_MAX).all()
    assert p["previsto_sin_ley"].notna().all()
    assert '"evento": "inferencia_lote"' in capsys.readouterr().out


@pytest.mark.datos_completos
def test_lote_reproduce_la_prevision_de_la_evaluacion(champion, tmp_path):
    """El modelo cargado del registro da la misma previsión 'sin ley' que se usa para medir el efecto."""
    lote = inferencia.predecir_lote(champion)
    info, series, trimestres = M.cargar()
    p = E.prever(info, series, trimestres, "log_renta", M.Ridge).reset_index()
    a = lote[lote["variable"] == "log_renta"].set_index(["codigo_ine", "periodo_objetivo"])["previsto_sin_ley"]
    b = np.exp(p.set_index(["codigo_ine", "periodo_objetivo"])["previsto_log"]).reindex(a.index)
    assert len(a) == len(b) == 2500
    np.testing.assert_allclose(a.to_numpy(), b.to_numpy(), atol=0.006)
