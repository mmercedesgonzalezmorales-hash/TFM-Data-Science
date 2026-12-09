"""Entrenamiento y registro de candidatos.

Para cada candidato pedido:
  1. mide su error en los backtests sin ver el futuro (cortes 2021T2–2022T4, ver ``modelado``);
  2. lo entrena SOLO con datos hasta 2023T4 (la previsión "sin ley" queda congelada ahí);
  3. lo registra como una versión nueva con sus métricas, su firma, la versión de datos usada y la
     distribución de las variables de entrada al entrenar (referencia para medir la deriva).
Al final, la mejor candidata de la ronda recibe el alias ``challenger``. La promoción a ``champion`` es un
paso aparte y explícito (``zt-promocionar``).

Uso (desde la raíz del repositorio):
    zt-entrenar --candidatos B0,B1     # baselines: persistencia y tendencia propia
    zt-entrenar --candidatos M1        # Ridge
    zt-entrenar --smoke --registro /tmp/registro   # prueba mínima con la muestra del Gold (CI)
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
import time
from importlib.metadata import version as version_libreria
from pathlib import Path

import numpy as np
import pandas as pd

from zonas_tensionadas import __version__, datos, logs, registro
from zonas_tensionadas import modelado as M

log = logs.get_logger("entrenamiento")

CANDIDATOS = {"B0": M.Persistencia, "B1": M.TendenciaPropia, "M1": M.Ridge, "M2": M.GBM}

# Variables de entrada cuya distribución se guarda como referencia para la deriva
VARIABLES_DERIVA = [
    "base_r",
    "var_anual_r",
    "pendiente_r",
    "volatilidad_r",
    "base_c",
    "var_anual_c",
    "pendiente_c",
    "volatilidad_c",
]

FIRMA = {
    "descripcion": "Previsión 'sin ley' del cambio de cada variable respecto al nivel base del municipio. "
    "Hay un estimador por variable (log_renta, log_contratos); los dos reciben la misma entrada.",
    "entrada": [
        {"nombre": "h", "tipo": "int", "rango": [1, 10], "descripcion": "trimestres desde el origen"},
        {"nombre": "base_r", "tipo": "float", "descripcion": "log de la renta media del último año (€/mes)"},
        {"nombre": "var_anual_r", "tipo": "float", "descripcion": "cambio del log de la renta en el último año"},
        {"nombre": "pendiente_r", "tipo": "float", "descripcion": "pendiente trimestral del log de la renta (8 trim.)"},
        {"nombre": "volatilidad_r", "tipo": "float", "descripcion": "desviación típica del cambio trimestral (renta)"},
        {"nombre": "base_c", "tipo": "float", "descripcion": "log(1 + contratos) medio del último año"},
        {"nombre": "var_anual_c", "tipo": "float", "descripcion": "cambio del log de contratos en el último año"},
        {"nombre": "pendiente_c", "tipo": "float", "descripcion": "pendiente trimestral del log de contratos"},
        {
            "nombre": "volatilidad_c",
            "tipo": "float",
            "descripcion": "desviación típica del cambio trimestral (contratos)",
        },
        {
            "nombre": "mercado_var_anual_r",
            "tipo": "float",
            "descripcion": "mediana catalana de var_anual_r en el origen",
        },
        {
            "nombre": "mercado_var_anual_c",
            "tipo": "float",
            "descripcion": "mediana catalana de var_anual_c en el origen",
        },
        {
            "nombre": "ley_2020_en_objetivo",
            "tipo": "int",
            "valores": [0, 1],
            "descripcion": "1 si el trimestre objetivo cae en la ley catalana 11/2020 (2020T4–2022T1)",
        },
        {
            "nombre": "provincia",
            "tipo": "str",
            "valores": ["08", "17", "25", "43"],
            "descripcion": "código INE de provincia",
        },
        {
            "nombre": "trimestre_objetivo",
            "tipo": "int",
            "valores": [1, 2, 3, 4],
            "descripcion": "trimestre del año previsto",
        },
    ],
    "salida": [
        {
            "nombre": "cambio_log",
            "tipo": "float",
            "descripcion": "valor previsto (en log) menos el nivel base; previsto = exp(base + cambio) en renta, "
            "expm1(base + cambio) en contratos",
        },
    ],
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def version_de_datos(gold: Path) -> dict:
    """Versión de los datos de entrenamiento: instantánea de origen + huella del Gold usado."""
    informe = gold.parent / "informe_calidad.json"
    base = json.loads(informe.read_text(encoding="utf-8")).get("version_datos", {}) if informe.exists() else {}
    return {**base, "gold": str(gold.name), "sha256_gold": sha256(gold)}


def referencia_deriva(entreno: pd.DataFrame) -> dict:
    """Deciles de cada variable de entrada en el conjunto de entrenamiento (una fila por municipio y origen)."""
    unicas = entreno.reset_index().drop_duplicates(["codigo_ine", "origen"])
    out = {"filas": len(unicas), "variables": {}}
    for v in VARIABLES_DERIVA:
        x = unicas[v].dropna().to_numpy()
        cortes = np.unique(np.quantile(x, np.linspace(0, 1, 11)))
        bordes = cortes.copy()
        bordes[0], bordes[-1] = -np.inf, np.inf
        conteo, _ = np.histogram(x, bins=bordes)
        out["variables"][v] = {
            "cortes": cortes.tolist(),
            "proporciones": (conteo / conteo.sum()).tolist(),
            "media": float(x.mean()),
            "desv": float(x.std()),
        }
    return out


def contexto_mercado(series: dict, trimestres: pd.PeriodIndex) -> dict:
    """Momento del mercado catalán en el origen congelado (2023T4): lo necesita la API para una petición suelta."""
    f = M.resumen_origen(series, trimestres, M.CORTE_FINAL)
    return {
        "origen": str(M.CORTE_FINAL),
        "mercado_var_anual_r": float(f["mercado_var_anual_r"].iloc[0]),
        "mercado_var_anual_c": float(f["mercado_var_anual_c"].iloc[0]),
    }


def entrenar(codigos: list[str], raiz_registro: Path | None = None) -> list[str]:
    """Mide, entrena y registra cada candidato. Devuelve las versiones registradas."""
    t0 = time.perf_counter()
    info, series, trimestres = M.cargar()
    clases = [CANDIDATOS[c] for c in codigos]
    det = M.backtest(info, series, trimestres, modelos=clases)
    res = M.resumir_backtest(det)
    datos_v = version_de_datos(M.GOLD)
    mercado = contexto_mercado(series, trimestres)
    entrenos = {v: M.conjunto_entrenamiento(series, trimestres, v, M.CORTE_FINAL) for v in M.VARIABLES}
    ref = referencia_deriva(entrenos["log_renta"])
    log.info(
        "datos de entrenamiento",
        extra={
            "evento": "datos_entrenamiento",
            "version_datos": datos_v,
            "municipios": len(info),
            "corte": str(M.CORTE_FINAL),
            "filas": {v: len(d) for v, d in entrenos.items()},
        },
    )
    registradas = []
    for codigo, Clase in zip(codigos, clases, strict=False):
        estimadores = {v: Clase().fit(entrenos[v], v) for v in M.VARIABLES}
        metricas = {v: {k: round(float(x), 3) for k, x in res.loc[(v, Clase.nombre)].items()} for v in M.VARIABLES}
        principal = round(float(np.mean([metricas[v]["error_grupos_medio_pct"] for v in M.VARIABLES])), 3)
        metadata = {
            "modelo": registro.NOMBRE_MODELO,
            "candidato": codigo,
            "algoritmo": Clase.nombre,
            "descripcion": (Clase.__doc__ or "").strip().split("\n")[0],
            "corte_entrenamiento": str(M.CORTE_FINAL),
            "horizonte_max": M.H_MAX,
            "ventana": M.VENTANA,
            "muestra": M.MUESTRA,
            "semilla": M.SEED,
            "metrica_principal": principal,
            "metrica_principal_descripcion": "error medio del grupo agregado en los backtests (%), media de "
            "renta y contratos; cuanto menor, mejor",
            "metricas_backtest": metricas,
            "cortes_backtest": [str(c) for c in M.CORTES_BACKTEST],
            "version_datos": datos_v,
            "contexto_mercado": mercado,
            "paquete": {
                "zonas_tensionadas": __version__,
                **{p: version_libreria(p) for p in ("scikit-learn", "lightgbm", "pandas", "numpy")},
            },
            "commit": os.environ.get("GITHUB_SHA"),
        }
        version = registro.registrar(estimadores, metadata, FIRMA, ref, raiz_registro)
        registradas.append(version)
    mejor = min(registradas, key=lambda v: registro.metrica(v, raiz_registro))
    registro.asignar_alias("challenger", mejor, "mejor candidata de la ronda de entrenamiento", raiz_registro)
    log.info(
        "entrenamiento terminado",
        extra={
            "evento": "entrenamiento",
            "versiones": registradas,
            "challenger": mejor,
            "duracion_s": round(time.perf_counter() - t0, 2),
        },
    )
    return registradas


def cli(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="zt-entrenar", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument(
        "--candidatos",
        default="B0,B1,M1,M2",
        help="códigos separados por comas: B0 persistencia, B1 tendencia, M1 Ridge, M2 LightGBM",
    )
    ap.add_argument("--registro", type=Path, default=None, help="carpeta del registro (por defecto models/registry)")
    ap.add_argument(
        "--smoke",
        action="store_true",
        help="prueba mínima: entrena con la muestra del Gold (data/sample) en un registro aparte",
    )
    args = ap.parse_args(argv)
    logs.configurar()
    codigos = [c.strip() for c in args.candidatos.split(",") if c.strip()]
    desconocidos = set(codigos) - set(CANDIDATOS)
    if desconocidos:
        ap.error(f"candidatos desconocidos: {sorted(desconocidos)}")
    if args.smoke:
        tmp = Path(tempfile.mkdtemp(prefix="zt-smoke-"))
        M.GOLD = datos.gold_desde_muestra(tmp / "gold" / "panel_municipio_trimestre.parquet")
        destino = args.registro or tmp / "registry"
        versiones = entrenar(codigos, destino)
        log.info(
            "smoke test de entrenamiento correcto",
            extra={"evento": "smoke_ok", "versiones": versiones, "registro": str(destino)},
        )
        return
    entrenar(codigos, args.registro)


if __name__ == "__main__":
    cli()
