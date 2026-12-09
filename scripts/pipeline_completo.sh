#!/usr/bin/env sh
# Ejecución completa y repetible del proyecto, de los datos versionados a la salida del producto.
# Uso (desde la raíz del repositorio, con el paquete instalado):  sh scripts/pipeline_completo.sh
set -eu
zt-preparar       # 1. Bronze -> Silver -> Gold desde la instantánea versionada (data/snapshots/)
zt-backtest       # 2. backtests sin ver el futuro y elección del modelo        -> results/03_*
zt-evaluar        # 3. previsión congelada, efecto, placebos, bootstrap, DiD    -> results/04_*, 05_*
zt-frontal        # 4. datos del prototipo del frontal                         -> docs/entregas/mockup/
zt-predecir       # 5. inferencia por lotes con el modelo champion             -> predictions/
zt-monitorizar    # 6. deriva frente a la referencia del entrenamiento          -> reports/
