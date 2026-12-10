"""Inferencia: por lotes (todos los municipios) y para una petición suelta (la usa la API).

El modelo se carga SIEMPRE desde el registro (por defecto, el alias ``champion``), nunca se reentrena aquí.

Inferencia por lotes (tipo de inferencia principal del proyecto: batch):
    zt-predecir                          # champion, origen congelado 2023T4, todos los municipios de la muestra
    zt-predecir --modelo v4 --origen 2023Q4

Escribe ``predictions/predicciones_<version>_<origen>.csv`` con una fila por municipio, variable y trimestre:
lo previsto "sin ley", lo observado (si ya existe) y la diferencia en %.
"""

from __future__ import annotations

import argparse
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from zonas_tensionadas import logs, registro
from zonas_tensionadas import modelado as M
from zonas_tensionadas.rutas import PREDICCIONES

log = logs.get_logger("inferencia")

PROVINCIAS = {"08": "Barcelona", "17": "Girona", "25": "Lleida", "43": "Tarragona"}


def a_nivel(variable: str, x):
    """Del log al nivel: €/mes para la renta, número de contratos para los contratos."""
    return np.exp(x) if variable == "log_renta" else np.expm1(x)


# --------------------------------------------------------------------------------------------- Petición suelta
@dataclass
class Peticion:
    """Historia de un municipio en los 8 trimestres que terminan en el origen del modelo (2023T4)."""

    provincia: str
    historia_renta: list[float | None]  # €/mes, del más antiguo al más reciente
    historia_contratos: list[float | None]  # contratos nuevos por trimestre
    horizonte: int  # 1..10 trimestres después del origen


class PeticionInvalida(ValueError):
    """La petición no cumple el contrato de entrada del modelo."""


def validar(p: Peticion) -> None:
    if p.provincia not in PROVINCIAS:
        raise PeticionInvalida(f"provincia debe ser uno de {sorted(PROVINCIAS)}")
    for nombre, h in (("historia_renta", p.historia_renta), ("historia_contratos", p.historia_contratos)):
        if len(h) != M.VENTANA:
            raise PeticionInvalida(f"{nombre} debe tener {M.VENTANA} trimestres")
    if not 1 <= p.horizonte <= M.H_MAX:
        raise PeticionInvalida(f"horizonte debe estar entre 1 y {M.H_MAX}")
    if any(x is not None and x <= 0 for x in p.historia_renta):
        raise PeticionInvalida("la renta debe ser positiva")
    if any(x is not None and x < 0 for x in p.historia_contratos):
        raise PeticionInvalida("los contratos no pueden ser negativos")
    if sum(x is None for x in p.historia_renta) > 2:
        raise PeticionInvalida("faltan más de 2 trimestres de renta: el modelo necesita al menos 6 de 8")


def entrada_desde_peticion(p: Peticion, contexto: dict) -> pd.DataFrame:
    """Construye la fila de entrada del modelo (mismas variables que en el entrenamiento)."""
    validar(p)
    origen = pd.Period(contexto["origen"], "Q")
    trimestres = pd.period_range(origen - (M.VENTANA - 1), origen, freq="Q")
    idx = pd.Index([f"{p.provincia}000"], name="codigo_ine")
    renta = np.log(np.array([np.nan if x is None else x for x in p.historia_renta], dtype=float))
    contratos = np.log1p(np.array([np.nan if x is None else x for x in p.historia_contratos], dtype=float))
    series = {
        "log_renta": pd.DataFrame([renta], index=idx, columns=trimestres),
        "log_contratos": pd.DataFrame([contratos], index=idx, columns=trimestres),
    }
    f = M.resumen_origen(series, trimestres, origen)
    # Con un solo municipio la mediana catalana no tiene sentido: se usa la del origen guardada con el modelo
    f["mercado_var_anual_r"] = contexto["mercado_var_anual_r"]
    f["mercado_var_anual_c"] = contexto["mercado_var_anual_c"]
    f["h"] = p.horizonte
    f["trimestre_objetivo"] = (origen + p.horizonte).quarter
    f["ley_2020_en_objetivo"] = 0
    return f


def predecir_peticion(modelo: registro.ModeloRegistrado, p: Peticion) -> dict:
    """Previsión 'sin ley' de renta y contratos para una petición."""
    contexto = modelo.metadata["contexto_mercado"]
    f = entrada_desde_peticion(p, contexto)
    out = {
        "modelo_version": modelo.version,
        "algoritmo": modelo.metadata["algoritmo"],
        "origen": contexto["origen"],
        "horizonte": p.horizonte,
        "periodo_objetivo": str(pd.Period(contexto["origen"], "Q") + p.horizonte),
    }
    for variable, base, clave in (
        ("log_renta", "base_r", "renta_prevista_sin_ley_eur_mes"),
        ("log_contratos", "base_c", "contratos_previstos_sin_ley"),
    ):
        cambio = float(modelo.estimadores[variable].predict(f)[0])
        out[clave] = round(float(a_nivel(variable, f[base].iloc[0] + cambio)), 2)
    return out


# --------------------------------------------------------------------------------------------- Por lotes
def predecir_lote(modelo: registro.ModeloRegistrado, origen: pd.Period | None = None) -> pd.DataFrame:
    """Previsión 'sin ley' de todos los municipios de la muestra desde ``origen`` (por defecto, 2023T4)."""
    origen = origen or pd.Period(modelo.metadata["corte_entrenamiento"], "Q")
    info, series, trimestres = M.cargar()
    partes = []
    for variable in M.VARIABLES:
        d = M.filas(series, trimestres, origen, variable, M.H_MAX, None)
        if not len(d):
            continue
        prev_log = d["base"].to_numpy() + modelo.estimadores[variable].predict(d)
        real = d["real"].to_numpy()
        partes.append(
            pd.DataFrame(
                {
                    "codigo_ine": d.index,
                    "municipio": info["municipio"].reindex(d.index).to_numpy(),
                    "grupo": info["grupo"].reindex(d.index).to_numpy(),
                    "variable": variable,
                    "origen": str(origen),
                    "h": d["h"].to_numpy(),
                    "periodo_objetivo": d["periodo_objetivo"].to_numpy(),
                    "previsto_sin_ley": np.round(a_nivel(variable, prev_log), 2),
                    "real": np.round(a_nivel(variable, real), 2),
                    "diferencia_pct": np.round(np.expm1(real - prev_log) * 100, 2),
                }
            )
        )
    return pd.concat(partes, ignore_index=True)


def ejecutar_lote(
    referencia: str = "champion",
    origen: str | None = None,
    salida: Path | None = None,
    raiz_registro: Path | None = None,
) -> Path:
    t0 = time.perf_counter()
    modelo = registro.cargar(referencia, raiz_registro)
    pred = predecir_lote(modelo, pd.Period(origen, "Q") if origen else None)
    destino_dir = salida or PREDICCIONES
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"predicciones_{modelo.version}_{pred['origen'].iloc[0]}.csv"
    pred.to_csv(destino, index=False)
    nulas = int(pred["previsto_sin_ley"].isna().sum())
    extra = {
        "evento": "inferencia_lote",
        "modelo_version": modelo.version,
        "alias": referencia,
        "origen": pred["origen"].iloc[0],
        "filas": len(pred),
        "municipios": int(pred["codigo_ine"].nunique()),
        "previsiones_nulas": nulas,
        "fichero": str(destino),
        "latencia_ms": round((time.perf_counter() - t0) * 1000, 1),
    }
    if nulas:
        log.warning("hay previsiones nulas", extra=extra)
    else:
        log.info("inferencia por lotes terminada", extra=extra)
    return destino


def cli(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="zt-predecir", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--modelo", default="champion", help="alias (champion, challenger, baseline) o versión (v3)")
    ap.add_argument("--origen", default=None, help="trimestre de origen, p. ej. 2023Q4 (por defecto, el del modelo)")
    ap.add_argument("--salida", type=Path, default=None, help="carpeta de salida (por defecto predictions/)")
    ap.add_argument("--registro", type=Path, default=None, help="carpeta del registro (por defecto models/registry)")
    args = ap.parse_args(argv)
    logs.configurar()
    ejecutar_lote(args.modelo, args.origen, args.salida, args.registro)


if __name__ == "__main__":
    cli()
