# ¿Qué habría pasado sin la ley? · Zonas tensionadas y alquiler en Cataluña

Trabajo Fin de Máster (Data Science, Evolve). Paquete Python `tfm-zonas-tensionadas` (versión 1.0.0).
Madurez MLOps: **77 / 77 ítems, 10 / 10** ([evaluación ítem por ítem](docs/madurez_mlops.md)).

[![CI](https://github.com/mmercedesgonzalezmorales-hash/TFM-Data-Science/actions/workflows/ci.yml/badge.svg)](https://github.com/mmercedesgonzalezmorales-hash/TFM-Data-Science/actions/workflows/ci.yml)

## Qué problema resuelve y para quién

En 2024 Cataluña declaró **zonas de mercado residencial tensionado** (Ley 12/2023) en 271 municipios, en dos olas
(140 desde el 16/03/2024 y 131 desde el 10/10/2024). En ellos se topó el alquiler. La pregunta que se hacen las
administraciones es **qué efecto tuvo**: cuánto costaría hoy alquilar si no se hubiera aprobado.

Eso no se puede observar, así que el proyecto lo **estima con machine learning**: un modelo entrenado solo con datos
anteriores a la ley (hasta 2023T4) prevé, para cada municipio, la renta media y los contratos nuevos que cabía esperar
"sin ley". La diferencia con lo que pasó de verdad, descontando lo que se desviaron los municipios sin ley, es el
efecto estimado.

**Para quién:** personal técnico de la Generalitat y de los ayuntamientos que decide si prorrogar, ampliar o retirar la
declaración. Lo consume a través de un panel (prototipo en `docs/entregas/mockup/`), de ficheros por lotes y de una API.

**Resultado principal:** la renta de los municipios tensionados quedó entre un **5,9 % (ola 1) y un 6,9 % (ola 2) por
debajo** de lo previsto sin ley, con intervalos de confianza que no tocan el cero. En contratos hay indicios de caída,
pero no se pueden atribuir a la ley (ver `MODEL_CARD.md`).

## Arquitectura

```
 data/snapshots/  (CSV del Incasòl versionado con SHA-256)       data/referencia/ (lista del BOE)
        │                                                              │
        ▼                                                              ▼
 zt-preparar ──► Bronze ──► Silver ──► Gold: panel 942 municipios × 30 trimestres (+ versión de datos)
        │
        ├─► zt-backtest ──► elección del modelo (results/03_*)
        ├─► zt-entrenar ──► models/registry/contrafactual/vN  (modelo, métricas, firma, versión de datos)
        │        └─► zt-promocionar ──► alias challenger / champion  (promociones.jsonl)
        ├─► zt-evaluar ──► efecto, placebos, bootstrap, DiD (results/04_*, 05_*) ──► zt-frontal ──► panel
        ├─► zt-predecir ──► inferencia por lotes con el champion (predictions/)
        └─► zt-monitorizar ──► deriva frente a la referencia del entrenamiento (reports/), alerta si PSI ≥ 0,25

 zt-api (FastAPI) ──► carga el champion del registro ──► /health, /modelo, /predict  ──► logs JSON ──► zt-metricas-logs
```

**Servicios y dónde corren**

| Servicio | Qué hace | Local | Docker | Kubernetes |
|---|---|---|---|---|
| API de inferencia | `zt-api`, puerto 8000 | `zt-api` | `docker compose up api` (con health check) | `Deployment` `zt-api` (2 réplicas, probes en `/health`) + `Service` NodePort 30080 |
| Lote trimestral | `zt-preparar && zt-predecir && zt-monitorizar` | `sh scripts/pipeline_completo.sh` | `docker compose --profile lote run --rm lote` | `CronJob` `zt-lote-trimestral` (día 15 de ene, abr, jul y oct) |

Los manifiestos están en `deploy/k8s/` y se despliegan y verifican en cada ejecución de CI sobre un clúster efímero
(kind). Detalle en [`docs/despliegue.md`](docs/despliegue.md).

## Tipo de inferencia

- **Por lotes (batch), la principal.** El modelo está congelado en 2023T4 por diseño: una vez al trimestre se
  recalcula la previsión "sin ley" de los 250 municipios de la muestra y se compara con los datos nuevos (`zt-predecir`).
- **Online (API REST)**, para consultar la previsión de un municipio o de una historia cualquiera.

### Endpoints de la API

| Ruta | Método | Entrada | Salida |
|---|---|---|---|
| `/health` | GET | — | `{"estado": "ok", "modelo_version": "v3", "alias": "champion", "paquete": "1.0.0"}`; 503 si no hay modelo cargado |
| `/modelo` | GET | — | versión, candidato, algoritmo, corte de entrenamiento, métricas del backtest, versión de datos |
| `/predict` | POST | JSON `PeticionPrevision` (abajo) | JSON `RespuestaPrevision` (abajo); **422** con la lista de errores si la entrada no cumple el contrato |
| `/docs` | GET | — | documentación interactiva (OpenAPI) |

Entrada de `/predict` (`deploy/ejemplo_peticion.json`): historia de 8 trimestres que terminan en 2023T4.

```json
{
  "provincia": "08",
  "historia_renta": [944.4, 968.9, 990.2, 1001.5, 1010.0, 1032.1, 1050.7, 1068.3],
  "historia_contratos": [12832, 12467, 13010, 11950, 12100, 12350, 12780, 11900],
  "horizonte": 4
}
```

| Campo | Tipo | Reglas |
|---|---|---|
| `provincia` | string | código INE de provincia: `08`, `17`, `25` o `43` |
| `historia_renta` | 8 × número o `null` | €/mes, > 0; como mucho 2 `null` |
| `historia_contratos` | 8 × número o `null` | ≥ 0 |
| `horizonte` | entero | 1 a 10 trimestres después de 2023T4 (1 = 2024T1) |

No admite campos extra. Salida:

```json
{"modelo_version": "v3", "algoritmo": "M1 · Ridge", "origen": "2023Q4", "horizonte": 4,
 "periodo_objetivo": "2024Q4", "renta_prevista_sin_ley_eur_mes": 1121.18, "contratos_previstos_sin_ley": 10449.37}
```

## Cómo preparar el entorno

Requisitos: Python 3.12 (también funciona con 3.11 y 3.13) y git.

```bash
git clone https://github.com/mmercedesgonzalezmorales-hash/TFM-Data-Science.git
cd TFM-Data-Science
python -m venv .venv && source .venv/bin/activate        # Windows: .venv\Scripts\activate
pip install -r requirements.lock                         # todas las dependencias con versión fijada
pip install --no-deps -e .                               # el paquete y sus comandos zt-*
# para desarrollar y pasar los tests:  pip install -r requirements-dev.lock && pip install --no-deps -e .
```

Comprobación rápida: `zt-predecir --help` muestra la ayuda de la inferencia por lotes.

### Instalación desde los paquetes publicados

Cada release de GitHub (`vX.Y.Z`) se publica automáticamente:

```bash
pip install tfm-zonas-tensionadas==1.0.0                     # PyPI: https://pypi.org/project/tfm-zonas-tensionadas/
docker pull meri444/tfm-zonas-tensionadas:v1.0.0              # Docker Hub: https://hub.docker.com/r/meri444/tfm-zonas-tensionadas
docker run -p 8000:8000 meri444/tfm-zonas-tensionadas:v1.0.0  # API lista en http://localhost:8000/docs
```

El paquete de PyPI trae el código y los comandos `zt-*`; los datos versionados y el registro de modelos están en este
repositorio y dentro de la imagen de Docker, así que la forma más directa de usar la API es la imagen.

## Datos

La fuente es el registro de fianzas del Incasòl (Generalitat de Catalunya). La instantánea usada está **versionada en
el repositorio** (`data/snapshots/`, con su huella SHA-256 en `catalogo.json`), así que todo se reproduce sin conexión
y con las mismas cifras. Origen y uso de cada carpeta: [`data/README.md`](data/README.md). El análisis exploratorio (grupos, evolución de renta
y contratos, tendencias previas a la ley, calidad y variables del modelo) está en
[`notebooks/01_eda.ipynb`](notebooks/01_eda.ipynb).

```bash
zt-preparar                    # Bronze -> Silver -> Gold desde la instantánea versionada (≈ 6 s)
```

## Cómo entrenar el modelo

```bash
zt-preparar                                  # 1. datos
zt-backtest                                  # 2. backtests sin ver el futuro y elección (results/03_*)
zt-entrenar --candidatos M1                  # 3. entrena Ridge hasta 2023T4 y lo registra como vN (challenger)
zt-promocionar                               # 4. compara challenger con champion y promociona si mejora ≥ 0,25 pts
```

El registro versionado (`models/registry/contrafactual/`) se reconstruye con su misma historia con
`sh scripts/registrar_modelos.sh`. Cómo funcionan las versiones, los alias y la promoción:
[`docs/registro_y_promocion.md`](docs/registro_y_promocion.md).

## Cómo obtener una predicción

```bash
# Por lotes: todos los municipios, modelo champion, origen congelado 2023T4
zt-predecir                                   # -> predictions/predicciones_v3_2023Q4.csv

# Online: arrancar la API y pedir una previsión
zt-api &                                      # http://localhost:8000  (documentación en /docs)
curl -X POST http://localhost:8000/predict -H 'Content-Type: application/json' -d @deploy/ejemplo_peticion.json
```

Para reproducir las cifras del TFM (efecto, placebos, intervalos, salida por municipio y panel):
`sh scripts/pipeline_completo.sh` (≈ 6 min). CI comprueba en cada cambio que las cifras regeneradas coinciden con las
versionadas en `results/` (`scripts/comparar_resultados.py`): todo debe coincidir exactamente salvo las filas de
LightGBM, el candidato de robustez, que admiten hasta 2 puntos porque sus árboles pueden cambiar algún corte según las
instrucciones de la CPU (AVX2 frente a AVX-512). El modelo elegido (Ridge), el efecto, los placebos y los intervalos
se exigen idénticos.

## Docker

Una sola imagen (`Dockerfile`, base `python:3.12-slim`, usuario sin privilegios) con el paquete instalado, el registro
de modelos y la instantánea de datos. **Qué se ejecuta en Docker:**

| Paso | Comando | Qué corre dentro |
|---|---|---|
| Construir | `docker build -t tfm-zonas-tensionadas:1.0.0 .` | instala `requirements.lock` y el paquete |
| API (por defecto) | `docker run -p 8000:8000 tfm-zonas-tensionadas:1.0.0` | `zt-api`; `HEALTHCHECK` contra `/health` cada 15 s |
| Lote | `docker run --rm tfm-zonas-tensionadas:1.0.0 sh -c "zt-preparar && zt-predecir && zt-monitorizar"` | datos, inferencia por lotes y deriva |
| Los dos servicios | `docker compose up -d api` y `docker compose --profile lote run --rm lote` | `docker-compose.yml` |

La imagen se publica en Docker Hub (`meri444/tfm-zonas-tensionadas`) y el wheel en PyPI (`tfm-zonas-tensionadas`) al
publicar una release `vX.Y.Z` en GitHub (workflow `publicacion.yml`).

## Artefactos y metadatos que genera

| Artefacto | Dónde | Lo genera |
|---|---|---|
| Bronze + metadatos (huella, origen, fecha) | `data/raw/` (no versionado: se regenera) | `zt-preparar` |
| Gold e informe de calidad con la **versión de datos** | `data/gold/` (no versionado: se regenera) | `zt-preparar` |
| Backtests y elección del modelo | `results/03_*` | `zt-backtest` |
| Efectos, placebos, robustez, salida por municipio, gráficos | `results/04_*`, `results/05_*`, `results/figuras/` | `zt-evaluar` |
| Versiones del modelo: `modelo.joblib`, `metadata.json` (métricas, versión de datos, librerías), `informe.md`, `firma.json`, `referencia_deriva.json` | `models/registry/contrafactual/vN/` | `zt-entrenar` |
| Alias y su historial; decisiones de promoción | `registro.json`, `promociones.jsonl` | `zt-entrenar`, `zt-promocionar` |
| Predicciones por lotes | `predictions/predicciones_<versión>_<origen>.csv` | `zt-predecir` |
| Informe de deriva | `reports/deriva_<versión>_<trimestre>.json` | `zt-monitorizar` |
| Logs JSON (ejemplo real de la API) | `logs/api_ejemplo.jsonl` | `zt-api` con `ZT_LOG_FILE` |
| Métricas derivadas de los logs | `reports/metricas_logs.json` | `zt-metricas-logs` |
| Datos del panel | `docs/entregas/mockup/datos_mockup.js` | `zt-frontal` |
| Tests y cobertura | artefacto `tests-y-cobertura` de cada run de CI | CI |

## Tests

Viven en `tests/` (pytest; configuración en `pyproject.toml`). Se ejecutan con:

```bash
zt-preparar                       # los tests marcados datos_completos necesitan el Gold
pytest --cov                      # falla si algún test falla o si la cobertura baja del 85 %
```

Incluyen tests de datos (integridad de la instantánea, esquema, forma, rangos), de modelado (sin fuga de futuro),
evaluación, registro y promoción, un smoke test de entrenamiento, inferencia, API (contrato, entradas inválidas,
latencia acotada, logs) y monitorización (umbrales de alerta).

## Calidad y CI/CD

`.github/workflows/ci.yml` se ejecuta en cada push y pull request. Cualquier paso en rojo deja el run en rojo:

1. **Quality gate:** `ruff check` y `ruff format --check`, `detect-secrets` (contra `.secrets.baseline`), `pip-audit`
   sobre las dependencias fijadas, tests con cobertura mínima del 85 %.
2. **Smoke test del entrenamiento:** entrena, registra y promociona con la muestra del Gold.
3. **Reproducción:** ejecuta todos los comandos documentados, comprueba que las cifras coinciden con las versionadas y
   ejecuta los dos notebooks.
4. **Docker:** construye la imagen, espera a que el contenedor esté `healthy`, prueba la API y ejecuta el lote.
5. **Despliegue:** crea un clúster Kubernetes (kind), aplica `deploy/k8s/`, espera al rollout, prueba el servicio y
   lanza el CronJob.

Flujo de ramas y cómo contribuir: [`CONTRIBUTING.md`](CONTRIBUTING.md). Evaluación ítem por ítem con la rúbrica de
madurez MLOps: [`docs/madurez_mlops.md`](docs/madurez_mlops.md).

## Observabilidad

- **Logs estructurados en JSON** (`src/zonas_tensionadas/logs.py`): una línea por evento con `ts`, `nivel`, `logger`,
  `evento`, `mensaje` y los datos del evento. Cada predicción de la API registra latencia, entrada resumida y resultado.
- **Métricas a partir de los logs:** `zt-metricas-logs logs/api.jsonl` (volumen, latencia p50/p95, distribución de
  previsiones, tasa de inválidas) con alertas por umbral.
- **Deriva:** `zt-monitorizar` mide el PSI de las variables de entrada frente a la distribución del entrenamiento
  (baseline guardado con cada versión). Alerta si PSI ≥ 0,25.
- **Estrategia de reentrenamiento:** [`docs/monitorizacion.md`](docs/monitorizacion.md).

## Estructura del repositorio

```
src/zonas_tensionadas/   paquete (datos, modelado, evaluacion, registro, entrenamiento, promocion,
                         inferencia, api, monitorizacion, logs, frontal)
scripts/                 ejecuciones repetibles (pipeline completo, registro de modelos, scripts por entrega)
tests/                   tests (pytest)
notebooks/               01_eda (análisis exploratorio) y 02_preparacion_datos (pipeline paso a paso), ejecutados
data/                    instantánea versionada, referencia del BOE y muestras (ver data/README.md)
models/registry/         registro de modelos por carpetas versionadas
results/                 resultados del TFM (efectos, placebos, robustez, salida por municipio)
predictions/ reports/ logs/   artefactos de inferencia y monitorización (ejemplos versionados)
deploy/                  manifiestos de Kubernetes y petición de ejemplo
docs/                    entregas del TFM y documentación de MLOps
```

## Entregas del TFM

| Entrega | Documento | Cómo reproducirla |
|---|---|---|
| 01 · Ideas de producto | `docs/entregas/01_ideas_producto.md` | — |
| 02 · Datos y preparación | `docs/entregas/02_datos_y_preparacion.md` | `README_entrega02.md` |
| 03 · Machine learning | `docs/entregas/03_machine_learning.md` | `README_entrega03.md` |
| 04 · Diseño frontal y UX | `docs/entregas/04_diseno_frontal_ux.md` | `README_entrega04.md` |

## Licencia y atribución

Código bajo licencia MIT (`LICENSE`). Los datos son del Incasòl (Departament de Territori, Habitatge i Transició
Ecològica, Generalitat de Catalunya), reutilizables citando la fuente según las condiciones del portal de datos abiertos;
la lista de municipios procede del BOE.
