"""Comprueba que los resultados regenerados coinciden con los versionados.

Uso (lo ejecuta CI en el job de reproducción):
    cp -r results /tmp/esperado_results        # antes de regenerar
    sh scripts/pipeline_completo.sh
    python scripts/comparar_resultados.py /tmp/esperado_results results

Regla:
  - Todo lo que no es LightGBM tiene que coincidir exactamente (con la precisión con la que se guarda, 0,001).
  - Las filas y campos de LightGBM (candidato de robustez, no el modelo elegido) admiten hasta
    ``TOLERANCIA_LIGHTGBM`` puntos: sus árboles eligen cortes discretos y diferencias mínimas de coma flotante entre
    CPUs (instrucciones AVX2 frente a AVX-512) pueden mover algún corte. Ridge, los baselines, el efecto principal,
    los placebos y los intervalos no dependen de eso y se exigen idénticos.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

TOLERANCIA_EXACTA = 0.0011
TOLERANCIA_LIGHTGBM = 2.0


def _comparar_json(a, b, ruta: str, errores: list[str], lgbm: bool = False) -> float:
    """Devuelve la mayor diferencia encontrada en campos de LightGBM."""
    lgbm = lgbm or "LightGBM" in ruta
    if isinstance(a, dict):  # una fila de tabla guardada como registro: {"modelo": "M2 · LightGBM", ...}
        lgbm = lgbm or any(isinstance(v, str) and "LightGBM" in v for v in a.values())
    maximo = 0.0
    if isinstance(a, dict) and isinstance(b, dict):
        if set(a) != set(b):
            errores.append(f"{ruta}: claves distintas {sorted(set(a) ^ set(b))}")
            return maximo
        for k in a:
            maximo = max(maximo, _comparar_json(a[k], b[k], f"{ruta}/{k}", errores, lgbm))
    elif isinstance(a, list) and isinstance(b, list):
        if len(a) != len(b):
            errores.append(f"{ruta}: longitudes distintas {len(a)} != {len(b)}")
            return maximo
        for i, (x, y) in enumerate(zip(a, b, strict=True)):
            maximo = max(maximo, _comparar_json(x, y, f"{ruta}[{i}]", errores, lgbm))
    elif isinstance(a, (int, float)) and isinstance(b, (int, float)) and not isinstance(a, bool):
        d = abs(float(a) - float(b))
        if d > (TOLERANCIA_LIGHTGBM if lgbm else TOLERANCIA_EXACTA):
            errores.append(f"{ruta}: {a} != {b}")
        if lgbm:
            maximo = d
    elif a != b:
        errores.append(f"{ruta}: {a!r} != {b!r}")
    return maximo


def _comparar_csv(fa: Path, fb: Path, errores: list[str]) -> float:
    a, b = pd.read_csv(fa), pd.read_csv(fb)
    if list(a.columns) != list(b.columns) or a.shape != b.shape:
        errores.append(f"{fa.name}: columnas o forma distintas {a.shape} != {b.shape}")
        return 0.0
    texto = a.select_dtypes(exclude="number").columns
    numeros = a.select_dtypes(include="number").columns
    if not a[texto].fillna("").equals(b[texto].fillna("")):
        errores.append(f"{fa.name}: columnas de texto distintas")
        return 0.0
    es_lgbm = a[texto].astype(str).apply(lambda c: c.str.contains("LightGBM")).any(axis=1)
    diff = (a[numeros] - b[numeros]).abs()
    nan_distintos = (a[numeros].isna() != b[numeros].isna()).any(axis=1)
    malos = (diff[~es_lgbm] > TOLERANCIA_EXACTA).any(axis=1) | (nan_distintos & ~es_lgbm)
    malos_lgbm = (diff[es_lgbm] > TOLERANCIA_LIGHTGBM).any(axis=1)
    for i in list(malos[malos].index[:5]) + list(malos_lgbm[malos_lgbm].index[:5]):
        errores.append(f"{fa.name} fila {i}: {a.loc[i].to_dict()} != {b.loc[i].to_dict()}")
    return float(diff[es_lgbm].max().max()) if es_lgbm.any() else 0.0


def comparar(esperado: Path, obtenido: Path) -> list[str]:
    errores: list[str] = []
    maximo_lgbm = 0.0
    for fa in sorted(esperado.glob("*")):
        fb = obtenido / fa.name
        if fa.suffix not in {".csv", ".json"}:
            continue
        if not fb.exists():
            errores.append(f"{fa.name}: no se ha regenerado")
        elif fa.suffix == ".csv":
            maximo_lgbm = max(maximo_lgbm, _comparar_csv(fa, fb, errores))
        else:
            a = json.loads(fa.read_text(encoding="utf-8"))
            b = json.loads(fb.read_text(encoding="utf-8"))
            maximo_lgbm = max(maximo_lgbm, _comparar_json(a, b, fa.name, errores))
    print(f"Mayor diferencia en LightGBM: {maximo_lgbm:.3f} puntos (tolerancia {TOLERANCIA_LIGHTGBM})")
    return errores


if __name__ == "__main__":
    errores = comparar(Path(sys.argv[1]), Path(sys.argv[2]))
    for e in errores:
        print("DIFERENCIA:", e)
    print("Resultados reproducidos" if not errores else f"{len(errores)} diferencias")
    sys.exit(1 if errores else 0)
