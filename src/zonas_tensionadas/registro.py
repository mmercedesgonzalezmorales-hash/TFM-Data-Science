"""Registro de modelos por carpetas versionadas.

Cada versión del modelo "contrafactual" (la previsión de renta y contratos "sin ley") se guarda en su propia
carpeta, que nunca se sobrescribe:

    models/registry/contrafactual/
        registro.json          índice: versiones, alias vigentes e historial de cambios de alias
        promociones.jsonl      una línea por cada decisión de promoción (challenger contra champion)
        v1/                    primera versión registrada: queda identificada como baseline
            modelo.joblib      los estimadores entrenados (uno por variable: log_renta y log_contratos)
            metadata.json      candidato, parámetros, métricas del backtest, versión de datos, librerías...
            informe.md         resumen legible de la versión y tabla de métricas
            firma.json         esquema de entrada y de salida del modelo
            referencia_deriva.json  distribución de las variables de entrada al entrenar (para medir deriva)
        v2/ ...

Alias:
    baseline    la primera versión registrada (referencia mínima; no cambia nunca)
    challenger  la mejor candidata de la última ronda de entrenamiento
    champion    la versión en producción: la que cargan la API y la inferencia por lotes

La forma de versionar: números consecutivos v1, v2, ... asignados al registrar. Los alias se mueven con
``asignar_alias`` y cada movimiento queda anotado en ``registro.json`` (historial_alias).
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import joblib

from zonas_tensionadas import logs
from zonas_tensionadas.rutas import REGISTRO

log = logs.get_logger("registro")

NOMBRE_MODELO = "contrafactual"
ALIAS_VALIDOS = ("baseline", "challenger", "champion")


@dataclass
class ModeloRegistrado:
    """Una versión cargada del registro."""

    version: str
    estimadores: dict[str, Any]
    metadata: dict
    firma: dict
    referencia_deriva: dict


def _ahora() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def carpeta(raiz: Path | None = None) -> Path:
    return (raiz or REGISTRO) / NOMBRE_MODELO


def leer_indice(raiz: Path | None = None) -> dict:
    f = carpeta(raiz) / "registro.json"
    if not f.exists():
        return {"modelo": NOMBRE_MODELO, "versiones": [], "alias": {}, "historial_alias": []}
    return json.loads(f.read_text(encoding="utf-8"))


def _guardar_indice(indice: dict, raiz: Path | None = None) -> None:
    c = carpeta(raiz)
    c.mkdir(parents=True, exist_ok=True)
    (c / "registro.json").write_text(json.dumps(indice, indent=2, ensure_ascii=False), encoding="utf-8")


def registrar(
    estimadores: dict[str, Any], metadata: dict, firma: dict, referencia_deriva: dict, raiz: Path | None = None
) -> str:
    """Guarda una versión nueva y devuelve su identificador (v1, v2, ...). La primera queda como baseline."""
    indice = leer_indice(raiz)
    version = f"v{len(indice['versiones']) + 1}"
    destino = carpeta(raiz) / version
    if destino.exists():
        raise FileExistsError(f"La versión {version} ya existe: el registro no sobrescribe versiones")
    destino.mkdir(parents=True)
    joblib.dump(estimadores, destino / "modelo.joblib")
    metadata = {**metadata, "version": version, "registrada": _ahora()}
    for nombre, contenido in [
        ("metadata.json", metadata),
        ("firma.json", firma),
        ("referencia_deriva.json", referencia_deriva),
    ]:
        (destino / nombre).write_text(
            json.dumps(contenido, indent=2, ensure_ascii=False, default=str), encoding="utf-8"
        )
    (destino / "informe.md").write_text(informe_version(metadata), encoding="utf-8")
    indice["versiones"].append(
        {
            "version": version,
            "candidato": metadata.get("candidato"),
            "metrica_principal": metadata.get("metrica_principal"),
            "registrada": metadata["registrada"],
        }
    )
    _guardar_indice(indice, raiz)
    log.info(
        "versión registrada",
        extra={
            "evento": "version_registrada",
            "version": version,
            "candidato": metadata.get("candidato"),
            "metrica_principal": metadata.get("metrica_principal"),
        },
    )
    if version == "v1":
        asignar_alias("baseline", version, "primera versión registrada", raiz)
    return version


def informe_version(metadata: dict) -> str:
    """Informe legible de una versión (se guarda como vN/informe.md junto al modelo)."""
    lineas = [
        f"# Modelo contrafactual · {metadata['version']}",
        "",
        f"- Algoritmo: {metadata.get('algoritmo', '')} (candidato {metadata.get('candidato')})",
        f"- Registrada: {metadata['registrada']}",
        f"- Corte de entrenamiento: {metadata.get('corte_entrenamiento')}",
        f"- Métrica principal (error medio del grupo en los backtests, %): {metadata.get('metrica_principal')}",
    ]
    datos = metadata.get("version_datos") or {}
    if datos:
        lineas.append(
            f"- Versión de datos: instantánea {datos.get('instantanea')} · "
            f"SHA-256 del Gold {str(datos.get('sha256_gold', ''))[:12]}…"
        )
    metricas = metadata.get("metricas_backtest") or {}
    if metricas:
        columnas = list(next(iter(metricas.values())))
        lineas += [
            "",
            "## Métricas del backtest (%)",
            "",
            "| variable | " + " | ".join(columnas) + " |",
            "|---|" + "---:|" * len(columnas),
        ]
        lineas += [f"| {v} | " + " | ".join(str(m[c]) for c in columnas) + " |" for v, m in metricas.items()]
    return "\n".join(lineas) + "\n"


def asignar_alias(alias: str, version: str, motivo: str, raiz: Path | None = None) -> None:
    """Apunta un alias a una versión y deja constancia en el historial."""
    if alias not in ALIAS_VALIDOS:
        raise ValueError(f"Alias desconocido: {alias}. Válidos: {ALIAS_VALIDOS}")
    indice = leer_indice(raiz)
    if version not in {v["version"] for v in indice["versiones"]}:
        raise KeyError(f"La versión {version} no está registrada")
    if alias == "baseline" and "baseline" in indice["alias"] and indice["alias"]["baseline"] != version:
        raise ValueError("El baseline es la primera versión registrada y no se mueve")
    anterior = indice["alias"].get(alias)
    indice["alias"][alias] = version
    indice["historial_alias"].append(
        {"alias": alias, "de": anterior, "a": version, "motivo": motivo, "fecha": _ahora()}
    )
    _guardar_indice(indice, raiz)
    log.info(
        "alias asignado",
        extra={"evento": "alias_asignado", "alias": alias, "de": anterior, "a": version, "motivo": motivo},
    )


def resolver(referencia: str, raiz: Path | None = None) -> str:
    """Convierte un alias (champion, challenger, baseline) o una versión (v3) en una versión."""
    indice = leer_indice(raiz)
    if referencia in indice["alias"]:
        return indice["alias"][referencia]
    if referencia in {v["version"] for v in indice["versiones"]}:
        return referencia
    raise KeyError(f"'{referencia}' no es un alias asignado ni una versión registrada")


def cargar(referencia: str = "champion", raiz: Path | None = None) -> ModeloRegistrado:
    """Carga una versión del registro por alias o por número de versión."""
    version = resolver(referencia, raiz)
    c = carpeta(raiz) / version

    def leer(nombre: str) -> dict:
        return json.loads((c / nombre).read_text(encoding="utf-8"))

    return ModeloRegistrado(
        version=version,
        estimadores=joblib.load(c / "modelo.joblib"),
        metadata=leer("metadata.json"),
        firma=leer("firma.json"),
        referencia_deriva=leer("referencia_deriva.json"),
    )


def metrica(version: str, raiz: Path | None = None) -> float:
    """Métrica principal de una versión (error medio del grupo en el backtest, %; cuanto menor, mejor)."""
    v = next(x for x in leer_indice(raiz)["versiones"] if x["version"] == version)
    return float(v["metrica_principal"])


def anotar_promocion(decision: dict, raiz: Path | None = None) -> None:
    c = carpeta(raiz)
    c.mkdir(parents=True, exist_ok=True)
    with open(c / "promociones.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps({**decision, "fecha": _ahora()}, ensure_ascii=False) + "\n")
