"""Monitorización: deriva de los datos frente al baseline del entrenamiento y métricas a partir de los logs.

Deriva (``zt-monitorizar``)
    Compara la distribución de las variables de entrada en un trimestre reciente con la que vio el modelo al
    entrenar (guardada en el registro, ``referencia_deriva.json``). Usa el PSI (Population Stability Index)
    sobre los deciles del entrenamiento:
        PSI < 0,10        estable
        0,10 – 0,25       aviso
        >= 0,25           ALERTA de deriva (log WARNING ``alerta_deriva``; con --fallar-si-alerta sale con código 1)

Métricas de logs (``zt-metricas-logs``)
    Lee un fichero .jsonl de logs (p. ej. el de la API) y calcula volumen por evento y nivel, latencia
    (p50, p95, máx.), distribución de las previsiones y tasa de peticiones inválidas. Alerta si la latencia p95
    supera ``UMBRAL_LATENCIA_P95_MS`` o si las inválidas superan ``UMBRAL_TASA_INVALIDAS``.

Estrategia de reentrenamiento: ver docs/monitorizacion.md.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from zonas_tensionadas import logs, registro
from zonas_tensionadas import modelado as M
from zonas_tensionadas.rutas import INFORMES

log = logs.get_logger("monitorizacion")

UMBRAL_PSI_AVISO = 0.10
UMBRAL_PSI_ALERTA = 0.25
UMBRAL_LATENCIA_P95_MS = 250.0
UMBRAL_TASA_INVALIDAS = 0.20
_EPS = 1e-4


# --------------------------------------------------------------------------------------------- Deriva
def psi(cortes: list[float], proporciones_ref: list[float], valores: np.ndarray) -> float:
    """PSI de ``valores`` frente a la distribución de referencia (deciles del entrenamiento)."""
    bordes = np.array(cortes, dtype=float)
    bordes[0], bordes[-1] = -np.inf, np.inf
    actual, _ = np.histogram(valores[~np.isnan(valores)], bins=bordes)
    actual = actual / max(actual.sum(), 1)
    ref = np.asarray(proporciones_ref, dtype=float)
    a, r = np.clip(actual, _EPS, None), np.clip(ref, _EPS, None)
    return float(np.sum((a - r) * np.log(a / r)))


def nivel_psi(valor: float) -> str:
    if valor >= UMBRAL_PSI_ALERTA:
        return "alerta"
    return "aviso" if valor >= UMBRAL_PSI_AVISO else "estable"


def deriva(referencia: dict, actuales: pd.DataFrame) -> dict:
    """PSI por variable y estado global (alerta si alguna variable supera el umbral)."""
    por_variable = {}
    for v, ref in referencia["variables"].items():
        valor = psi(ref["cortes"], ref["proporciones"], actuales[v].to_numpy(dtype=float))
        por_variable[v] = {
            "psi": round(valor, 4),
            "estado": nivel_psi(valor),
            "media_referencia": round(ref["media"], 4),
            "media_actual": round(float(np.nanmean(actuales[v])), 4),
        }
    estados = [x["estado"] for x in por_variable.values()]
    estado = "alerta" if "alerta" in estados else ("aviso" if "aviso" in estados else "estable")
    return {
        "estado": estado,
        "umbral_alerta": UMBRAL_PSI_ALERTA,
        "umbral_aviso": UMBRAL_PSI_AVISO,
        "variables": por_variable,
    }


def monitorizar(
    referencia_modelo: str = "champion",
    origen: str | None = None,
    raiz_registro: Path | None = None,
    salida: Path | None = None,
) -> dict:
    """Mide la deriva de las variables de entrada en ``origen`` (por defecto, el último trimestre del Gold)."""
    modelo = registro.cargar(referencia_modelo, raiz_registro)
    _, series, trimestres = M.cargar()
    q = pd.Period(origen, "Q") if origen else trimestres[-1]
    actuales = M.resumen_origen(series, trimestres, q)
    informe = {
        "modelo_version": modelo.version,
        "origen_referencia": modelo.metadata["corte_entrenamiento"],
        "origen_actual": str(q),
        "municipios": len(actuales),
        **deriva(modelo.referencia_deriva, actuales),
    }
    destino_dir = salida or INFORMES
    destino_dir.mkdir(parents=True, exist_ok=True)
    destino = destino_dir / f"deriva_{modelo.version}_{q}.json"
    destino.write_text(json.dumps(informe, indent=2, ensure_ascii=False), encoding="utf-8")
    extra = {
        "evento": "alerta_deriva" if informe["estado"] == "alerta" else "deriva",
        "estado": informe["estado"],
        "origen_actual": str(q),
        "modelo_version": modelo.version,
        "psi": {k: v["psi"] for k, v in informe["variables"].items()},
        "fichero": str(destino),
    }
    if informe["estado"] == "alerta":
        log.warning("ALERTA: deriva de datos por encima del umbral", extra=extra)
    else:
        log.info("deriva medida", extra=extra)
    return informe


# --------------------------------------------------------------------------------------------- Logs
def leer_logs(fichero: Path) -> pd.DataFrame:
    filas = []
    with open(fichero, encoding="utf-8") as f:
        for linea in f:
            linea = linea.strip()
            if linea:
                try:
                    filas.append(json.loads(linea))
                except json.JSONDecodeError:
                    filas.append({"evento": "linea_no_json", "nivel": "ERROR"})
    return pd.DataFrame(filas)


def metricas_logs(df: pd.DataFrame) -> dict:
    """Métricas derivadas de los logs y alertas simples sobre ellas."""
    if df.empty:
        return {"lineas": 0, "alertas": [], "estado": "sin_datos"}
    pred = df[df["evento"] == "prediccion"]
    invalidas = int((df["evento"] == "peticion_invalida").sum())
    peticiones = len(pred) + invalidas
    out: dict = {
        "lineas": len(df),
        "por_evento": df["evento"].value_counts().to_dict(),
        "por_nivel": df["nivel"].value_counts().to_dict() if "nivel" in df else {},
        "predicciones": len(pred),
        "peticiones_invalidas": invalidas,
        "tasa_invalidas": round(invalidas / peticiones, 4) if peticiones else 0.0,
    }
    if len(pred) and "latencia_ms" in pred:
        lat = pred["latencia_ms"].astype(float)
        out["latencia_ms"] = {
            "p50": round(float(lat.quantile(0.5)), 2),
            "p95": round(float(lat.quantile(0.95)), 2),
            "max": round(float(lat.max()), 2),
        }
    if len(pred) and "renta_prevista" in pred:
        r = pred["renta_prevista"].astype(float)
        out["renta_prevista_eur_mes"] = {
            k: round(float(r.quantile(q)), 1) for k, q in (("p10", 0.1), ("p50", 0.5), ("p90", 0.9))
        }
    alertas = []
    if out.get("latencia_ms", {}).get("p95", 0) > UMBRAL_LATENCIA_P95_MS:
        alertas.append(f"latencia p95 {out['latencia_ms']['p95']} ms > {UMBRAL_LATENCIA_P95_MS} ms")
    if out["tasa_invalidas"] > UMBRAL_TASA_INVALIDAS:
        alertas.append(f"tasa de peticiones inválidas {out['tasa_invalidas']:.0%} > {UMBRAL_TASA_INVALIDAS:.0%}")
    out["alertas"] = alertas
    out["estado"] = "alerta" if alertas else "ok"
    return out


# --------------------------------------------------------------------------------------------- CLI
def cli(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="zt-monitorizar", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--modelo", default="champion")
    ap.add_argument("--origen", default=None, help="trimestre a vigilar, p. ej. 2026Q2 (por defecto, el último)")
    ap.add_argument("--registro", type=Path, default=None)
    ap.add_argument("--salida", type=Path, default=None, help="carpeta del informe (por defecto reports/)")
    ap.add_argument("--fallar-si-alerta", action="store_true", help="código de salida 1 si hay alerta")
    args = ap.parse_args(argv)
    logs.configurar()
    informe = monitorizar(args.modelo, args.origen, args.registro, args.salida)
    if args.fallar_si_alerta and informe["estado"] == "alerta":
        sys.exit(1)


def cli_logs(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(
        prog="zt-metricas-logs", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("fichero", type=Path, help="fichero .jsonl de logs")
    ap.add_argument("--salida", type=Path, default=None, help="fichero JSON de salida (por defecto reports/)")
    ap.add_argument("--fallar-si-alerta", action="store_true")
    args = ap.parse_args(argv)
    logs.configurar()
    m = metricas_logs(leer_logs(args.fichero))
    destino = args.salida or INFORMES / "metricas_logs.json"
    destino.parent.mkdir(parents=True, exist_ok=True)
    destino.write_text(json.dumps(m, indent=2, ensure_ascii=False), encoding="utf-8")
    nivel = log.warning if m["estado"] == "alerta" else log.info
    nivel(
        "métricas de logs",
        extra={"evento": "metricas_logs", **{k: m[k] for k in ("estado", "alertas")}, "fichero": str(destino)},
    )
    if args.fallar_si_alerta and m["estado"] == "alerta":
        sys.exit(1)


if __name__ == "__main__":
    cli()
