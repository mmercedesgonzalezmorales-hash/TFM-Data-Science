"""Tests del registro de modelos, de la promoción challenger/champion y del smoke test de entrenamiento."""

from __future__ import annotations

import json

import pytest

from zonas_tensionadas import entrenamiento, promocion, registro
from zonas_tensionadas.rutas import REGISTRO


class Constante:
    """Estimador mínimo para probar el registro."""

    def __init__(self, valor: float = 0.0):
        self.valor = valor

    def predict(self, d):
        return [self.valor] * len(d)


def _registrar(raiz, metrica: float, candidato: str = "X") -> str:
    return registro.registrar(
        {"log_renta": Constante(), "log_contratos": Constante()},
        {"candidato": candidato, "metrica_principal": metrica},
        {"entrada": []},
        {"variables": {}},
        raiz,
    )


def test_primera_version_es_baseline_y_no_se_mueve(tmp_path):
    v1 = _registrar(tmp_path, 10.0)
    v2 = _registrar(tmp_path, 9.0)
    assert (v1, v2) == ("v1", "v2")
    assert registro.leer_indice(tmp_path)["alias"]["baseline"] == "v1"
    with pytest.raises(ValueError, match="baseline"):
        registro.asignar_alias("baseline", "v2", "prueba", tmp_path)


def test_alias_y_versiones_invalidos(tmp_path):
    _registrar(tmp_path, 10.0)
    with pytest.raises(ValueError, match="Alias desconocido"):
        registro.asignar_alias("produccion", "v1", "x", tmp_path)
    with pytest.raises(KeyError):
        registro.asignar_alias("champion", "v9", "x", tmp_path)
    with pytest.raises(KeyError):
        registro.resolver("champion", tmp_path)


def test_no_sobrescribe_versiones(tmp_path):
    _registrar(tmp_path, 10.0)
    (registro.carpeta(tmp_path) / "v2").mkdir()
    with pytest.raises(FileExistsError):
        _registrar(tmp_path, 9.0)


def test_cargar_por_alias_y_por_version(tmp_path):
    _registrar(tmp_path, 10.0)
    registro.asignar_alias("champion", "v1", "x", tmp_path)
    m = registro.cargar("champion", tmp_path)
    assert m.version == "v1" and m.metadata["metrica_principal"] == 10.0
    assert registro.cargar("v1", tmp_path).version == "v1"
    historial = registro.leer_indice(tmp_path)["historial_alias"]
    assert [h["alias"] for h in historial] == ["baseline", "champion"]


@pytest.mark.parametrize(
    ("challenger", "champion", "esperado"),
    [(9.0, None, True), (9.0, 10.0, True), (9.8, 10.0, False), (9.75, 10.0, True), (11.0, 10.0, False)],
)
def test_criterio_de_promocion(challenger, champion, esperado):
    assert promocion.decidir(challenger, champion) is esperado


def test_promocion_promociona_y_rechaza(tmp_path):
    _registrar(tmp_path, 10.0)
    registro.asignar_alias("challenger", "v1", "x", tmp_path)
    assert promocion.promocionar(tmp_path)["promociona"]  # sin champion: primera puesta en producción
    _registrar(tmp_path, 8.0)
    registro.asignar_alias("challenger", "v2", "x", tmp_path)
    assert promocion.promocionar(tmp_path, simular=True)["promociona"]
    assert registro.resolver("champion", tmp_path) == "v1"  # simular no mueve nada
    assert promocion.promocionar(tmp_path)["promociona"]
    assert registro.resolver("champion", tmp_path) == "v2"
    _registrar(tmp_path, 8.1)
    registro.asignar_alias("challenger", "v3", "x", tmp_path)
    d = promocion.promocionar(tmp_path)
    assert not d["promociona"] and registro.resolver("champion", tmp_path) == "v2"
    lineas = (registro.carpeta(tmp_path) / "promociones.jsonl").read_text().splitlines()
    assert [json.loads(x)["promociona"] for x in lineas] == [True, True, False]


def test_promocion_sin_challenger_falla(tmp_path):
    with pytest.raises(RuntimeError):
        promocion.promocionar(tmp_path)


def test_promocion_cuando_challenger_ya_es_champion(tmp_path):
    _registrar(tmp_path, 10.0)
    registro.asignar_alias("challenger", "v1", "x", tmp_path)
    registro.asignar_alias("champion", "v1", "x", tmp_path)
    promocion.cli(["--registro", str(tmp_path)])
    assert "ya es el champion" in (registro.carpeta(tmp_path) / "promociones.jsonl").read_text()


def test_smoke_entrenamiento(tmp_path, capsys):
    """Entrenamiento mínimo de principio a fin con la muestra del Gold (lo mismo que ejecuta CI)."""
    entrenamiento.cli(["--smoke", "--candidatos", "B0,M1", "--registro", str(tmp_path)])
    indice = registro.leer_indice(tmp_path)
    assert [v["version"] for v in indice["versiones"]] == ["v1", "v2"]
    assert indice["alias"]["baseline"] == "v1" and "challenger" in indice["alias"]
    m = registro.cargar("v2", tmp_path)
    assert m.metadata["corte_entrenamiento"] == "2023Q4"
    informe = (registro.carpeta(tmp_path) / "v2" / "informe.md").read_text(encoding="utf-8")
    assert "Métricas del backtest" in informe and "log_renta" in informe
    assert m.metadata["version_datos"]["sha256_gold"]
    assert {c["nombre"] for c in m.firma["entrada"]} >= {"h", "base_r", "provincia"}
    for ref in m.referencia_deriva["variables"].values():
        assert sum(ref["proporciones"]) == pytest.approx(1.0)
    assert "smoke_ok" in capsys.readouterr().out


def test_cli_entrenar_rechaza_candidatos_desconocidos():
    with pytest.raises(SystemExit):
        entrenamiento.cli(["--candidatos", "X9"])


def test_registro_versionado_del_repositorio():
    """El registro del repo tiene baseline, challenger y champion, y el champion es la mejor versión."""
    indice = registro.leer_indice(REGISTRO)
    alias = indice["alias"]
    assert alias["baseline"] == "v1"
    assert {"challenger", "champion"} <= set(alias)
    mejor = min(indice["versiones"], key=lambda v: v["metrica_principal"])["version"]
    assert alias["champion"] == mejor
    champion = registro.cargar("champion", REGISTRO)
    assert champion.metadata["algoritmo"] == "M1 · Ridge"
    assert champion.metadata["version_datos"]["sha256_bronze"]
    assert champion.firma["salida"][0]["nombre"] == "cambio_log"
