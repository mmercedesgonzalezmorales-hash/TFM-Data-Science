#!/usr/bin/env sh
# Reconstruye el registro de modelos (models/registry/) con la misma historia que el versionado:
#   ronda 1: baselines B0 y B1  -> v1 (baseline), v2      -> champion = v1 (primera puesta en producción)
#   ronda 2: Ridge (M1)         -> v3 challenger          -> promociona: champion = v3
#   ronda 3: LightGBM (M2)      -> v4 challenger          -> no mejora: champion sigue en v3
# Requiere el Gold (zt-preparar). Borra el registro existente antes de empezar.
set -eu
rm -rf models/registry
zt-entrenar --candidatos B0,B1 && zt-promocionar
zt-entrenar --candidatos M1 && zt-promocionar
zt-entrenar --candidatos M2 && zt-promocionar
