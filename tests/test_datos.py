"""Tests de datos: integridad de la instantánea versionada, esquema, forma, rangos y pipeline Bronze→Gold."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from zonas_tensionadas import datos
from zonas_tensionadas.rutas import RAIZ

GOLD = RAIZ / "data" / "gold" / "panel_municipio_trimestre.parquet"

COLUMNAS_GOLD = {
    "codigo_ine": "object",
    "municipio": "object",
    "periodo": "object",
    "fecha_trimestre": "datetime64[ns]",
    "anio": "int",
    "trimestre": "int",
    "contratos": "Int64",
    "renta_media": "float64",
    "tramo_renta": "object",
    "fila_en_fuente": "bool",
    "renta_disponible": "bool",
    "renta_no_publicada": "bool",
    "log_renta": "float64",
    "log_contratos": "float64",
    "ola": "int",
    "grupo": "object",
    "fecha_efectos": "datetime64[ns]",
    "trimestre_transicion": "bool",
    "fraccion_trimestre_vigente": "float64",
    "post": "bool",
    "trimestres_desde_tratamiento": "float64",
    "periodo_ley_catalana_2020": "bool",
    "trimestre_anomalo_fuente": "bool",
    "cobertura_renta": "float64",
    "muestra_principal": "bool",
    "cobertura_renta_pre": "float64",
    "muestra_pre_tratamiento": "bool",
}


def _sha(contenido: bytes) -> str:
    return hashlib.sha256(contenido).hexdigest()


# --------------------------------------------------------------------------------------------- Instantánea
def test_catalogo_apunta_a_una_instantanea_existente():
    inst = datos.instantanea_vigente()
    assert (datos.SNAPSHOTS / inst["fichero"]).exists()
    assert inst["sha256_csv"] == datos.SHA256_REFERENCIA


def test_instantanea_integra_frente_al_catalogo():
    inst = datos.instantanea_vigente()
    bruto = (datos.SNAPSHOTS / inst["fichero"]).read_bytes()
    assert _sha(bruto) == inst["sha256_gz"]
    csv = gzip.decompress(bruto)
    assert _sha(csv) == inst["sha256_csv"]
    df = pd.read_csv(pd.io.common.BytesIO(csv), dtype=str)
    assert len(df) == inst["filas"]
    assert list(df.columns) == inst["columnas"]


def test_instantanea_corrupta_se_rechaza(tmp_path, monkeypatch):
    inst = datos.instantanea_vigente()
    falsa = tmp_path / "snapshots"
    falsa.mkdir()
    (falsa / inst["fichero"]).write_bytes(b"no es la instantanea")
    (falsa / "catalogo.json").write_text(datos.CATALOGO.read_text(encoding="utf-8"), encoding="utf-8")
    monkeypatch.setattr(datos, "SNAPSHOTS", falsa)
    monkeypatch.setattr(datos, "CATALOGO", falsa / "catalogo.json")
    with pytest.raises(ValueError, match="no coincide"):
        datos.restaurar_instantanea()


# --------------------------------------------------------------------------------------------- Transformaciones
def test_numero_es():
    s = pd.Series(["30.789", "1.134,61", "", "abc"])
    r = datos.numero_es(s)
    assert r.iloc[0] == 30789 and r.iloc[1] == pytest.approx(1134.61)
    assert r.iloc[2:].isna().all()


@pytest.mark.parametrize(
    ("boe", "incasol"),
    [
        ("la Bisbal d'Empordà", "Bisbal d'Empordà, la"),
        ("L'Hospitalet de Llobregat", "Hospitalet de Llobregat, l'"),
        ("Sant Cugat del Vallès", "Sant Cugat del Vallès"),
    ],
)
def test_clave_nombre_cruza_boe_e_incasol(boe, incasol):
    assert datos.clave_nombre(boe) == datos.clave_nombre(incasol)


@pytest.fixture(scope="module")
def bronze_reducido():
    """Bronze de la instantánea, solo con tres municipios (Barcelona, Girona y Abrera)."""
    bruto = gzip.decompress((datos.SNAPSHOTS / datos.instantanea_vigente()["fichero"]).read_bytes())
    df = pd.read_csv(pd.io.common.BytesIO(bruto), dtype=str, keep_default_na=False, na_values=[""])
    return df[df["Codi territorial"].isin(["08019", "17079", "08001"])].reset_index(drop=True)


def test_silver_desde_bronze_reducido(bronze_reducido):
    bronze = bronze_reducido
    trim, _anual, info = datos.a_silver(bronze)
    assert info["filas_bronze"] == len(bronze)
    assert {"codigo_ine", "periodo_q", "contratos", "renta_media"} <= set(trim.columns)
    assert trim["codigo_ine"].str.len().eq(5).all()
    assert (trim["renta_media"].dropna() > 0).all()
    assert info["coherencia_anual_vs_trimestral"]["coinciden_exactamente_pct"] > 90


def test_silver_rechaza_esquema_distinto():
    with pytest.raises(AssertionError, match="esquema"):
        datos.a_silver(pd.DataFrame({"otra": ["x"]}))


# --------------------------------------------------------------------------------------------- Pipeline completo
@pytest.fixture
def carpetas_temporales(tmp_path, monkeypatch):
    for nombre in ("RAW", "SILVER", "GOLD", "SAMPLE"):
        monkeypatch.setattr(datos, nombre, tmp_path / nombre.lower())
    monkeypatch.setattr(datos, "FICHERO_RAW", tmp_path / "raw" / "incasol_fianzas_municipi.csv")
    return tmp_path


def test_pipeline_desde_la_instantanea(carpetas_temporales):
    informe = datos.main("instantanea")
    assert informe["version_datos"] == {"instantanea": "incasol-2026-11-15", "sha256_bronze": datos.SHA256_REFERENCIA}
    g = pd.read_parquet(carpetas_temporales / "gold" / "panel_municipio_trimestre.parquet")
    assert informe["gold"]["filas"] == len(g) == 942 * 30
    assert informe["silver"]["municipios_tensionados_cruzados"] == 271
    meta = json.loads((carpetas_temporales / "raw" / "bronze_metadata.json").read_text())
    assert meta["coincide_con_referencia"] and meta["origen"] == "instantanea"
    assert (carpetas_temporales / "sample" / "gold_muestra.csv").exists()


def test_fuente_local_sin_fichero_falla(carpetas_temporales):
    with pytest.raises(FileNotFoundError):
        datos.descargar_bronze("local")


def test_descarga_con_huella_distinta_avisa(carpetas_temporales, monkeypatch, capsys):
    def falsa_descarga(url, destino):
        bruto = (datos.SNAPSHOTS / datos.instantanea_vigente()["fichero"]).read_bytes()
        Path(destino).write_bytes(gzip.decompress(bruto)[:-10])

    monkeypatch.setattr(datos.urllib.request, "urlretrieve", falsa_descarga)
    meta = datos.descargar_bronze("descarga")
    assert meta["origen"] == "descarga" and not meta["coincide_con_referencia"]
    assert "huella_distinta" in capsys.readouterr().out


def test_cli_preparar(carpetas_temporales):
    datos.cli(["--fuente", "instantanea"])
    assert (carpetas_temporales / "gold" / "informe_calidad.json").exists()


def test_gold_desde_muestra(tmp_path):
    g = pd.read_parquet(datos.gold_desde_muestra(tmp_path / "g.parquet"))
    assert g["codigo_ine"].nunique() == 8
    assert set(g["ola"]) == {0, 1, 2}


# --------------------------------------------------------------------------------------------- Gold completo
@pytest.fixture(scope="module")
def gold():
    return pd.read_parquet(GOLD)


@pytest.mark.datos_completos
def test_gold_esquema(gold):
    assert list(gold.columns) == list(COLUMNAS_GOLD)
    for col, tipo in COLUMNAS_GOLD.items():
        if tipo == "int":
            assert pd.api.types.is_integer_dtype(gold[col]), col
        elif tipo == "object":
            assert gold[col].dtype == object, col
        else:
            assert str(gold[col].dtype).startswith(tipo.split("[")[0]), col


@pytest.mark.datos_completos
def test_gold_forma_y_clave(gold):
    assert gold.shape == (942 * 30, len(COLUMNAS_GOLD))
    assert not gold.duplicated(["codigo_ine", "periodo"]).any()
    assert gold["periodo"].min() == "2019Q1" and gold["periodo"].max() == "2026Q2"


@pytest.mark.datos_completos
def test_gold_rangos(gold):
    assert gold["renta_media"].dropna().between(1, 10_000).all()
    assert (gold["contratos"].dropna() >= 0).all()
    assert gold["fraccion_trimestre_vigente"].between(0, 1).all()
    assert gold["ola"].isin([0, 1, 2]).all()
    assert gold["cobertura_renta"].between(0, 1).all()
    np.testing.assert_allclose(np.exp(gold["log_renta"].dropna()), gold["renta_media"].dropna(), rtol=1e-9)


@pytest.mark.datos_completos
def test_gold_muestras_y_tratamiento(gold):
    m = gold.drop_duplicates("codigo_ine")
    assert m.groupby("ola").size().to_dict() == {0: 671, 1: 140, 2: 131}
    assert m[m["muestra_principal"]].groupby("ola").size().to_dict() == {0: 29, 1: 134, 2: 87}
    assert int(m["muestra_pre_tratamiento"].sum()) == 266
    assert gold.loc[gold["trimestre_anomalo_fuente"], "periodo"].unique().tolist() == ["2026Q1"]


@pytest.mark.datos_completos
def test_gold_registra_su_version_de_datos():
    informe = json.loads((GOLD.parent / "informe_calidad.json").read_text(encoding="utf-8"))
    assert informe["version_datos"]["sha256_bronze"] == datos.instantanea_vigente()["sha256_csv"]
