# Madurez MLOps del proyecto

Evaluación del repositorio con la [rúbrica de madurez MLOps](https://github.com/franciscosanchezoliveredu/mlops_rubrica-madurez):
cada ítem, con la evidencia que lo demuestra en este repositorio.

## Resultado

**77 ítems cumplidos de 77 aplicables: 10 / 10, nivel "Ciclo cerrado".**

| Dimensión | Cumplidos / aplicables | Nivel (0–2) |
| --- | --- | --- |
| Base profesional | 39 / 39 | 2 |
| Ciclo del modelo | 26 / 26 | 2 |
| Operación (condicional, aplica) | 6 / 6 | 2 |
| Observabilidad | 6 / 6 | 2 |
| LLMOps (condicional) | no aplica: el proyecto no usa LLM | — |
| **Total** | **77 / 77** | **10 / 10** |

- Paquete: [tfm-zonas-tensionadas en PyPI](https://pypi.org/project/tfm-zonas-tensionadas/) (1.0.0)
- Imagen: [meri444/tfm-zonas-tensionadas en Docker Hub](https://hub.docker.com/r/meri444/tfm-zonas-tensionadas) (v1.0.0, latest)
- Ejecuciones de CI: [Actions](https://github.com/mmercedesgonzalezmorales-hash/TFM-Data-Science/actions)

## Base profesional · 39 / 39

| # | Ítem | Evidencia |
| --- | --- | --- |
| 1 | Estructura profesional (src layout) | `src/zonas_tensionadas/`, `tests/`, `scripts/`, `notebooks/`, `data/` |
| 2 | `pyproject.toml` | `pyproject.toml` |
| 3 | Nombre documentado | `name = "tfm-zonas-tensionadas"` |
| 4 | Versión documentada | `version = "1.0.0"` y `__version__` (un test comprueba que coinciden) |
| 5 | Entry points | `[project.scripts]`: `zt-preparar`, `zt-backtest`, `zt-entrenar`, `zt-promocionar`, `zt-predecir`, `zt-evaluar`, `zt-api`, `zt-monitorizar`, `zt-metricas-logs`, `zt-frontal` |
| 6 | Tests ejecutables | `tests/` (pytest) |
| 7 | Dónde viven los tests y cómo se ejecutan | [README](../README.md#tests) |
| 8 | Carpeta de datos | `data/` |
| 9 | Datos documentados (origen y uso) | [`data/README.md`](../data/README.md) |
| 10 | Notebooks fuera del paquete | `notebooks/` |
| 11 | Notebooks con análisis del caso de uso, ejecutados | [`01_eda.ipynb`](../notebooks/01_eda.ipynb) y [`02_preparacion_datos.ipynb`](../notebooks/02_preparacion_datos.ipynb); un test y la CI comprueban que se ejecutan sin errores |
| 12 | Carpeta de scripts repetibles | `scripts/` (`pipeline_completo.sh`, `registrar_modelos.sh`, scripts por entrega) |
| 13 | Reproducción sin errores | Job "Reproducción completa" de la CI |
| 14 | README: problema y para quién | [README](../README.md#qué-problema-resuelve-y-para-quién) |
| 15 | README: preparar el entorno | [README](../README.md#cómo-preparar-el-entorno) |
| 16 | README: entrenar | [README](../README.md#cómo-entrenar-el-modelo) |
| 17 | README: obtener una predicción | [README](../README.md#cómo-obtener-una-predicción) |
| 18 | README: pasos en Docker | [README](../README.md#docker) |
| 19 | README: tipo de inferencia | [README](../README.md#tipo-de-inferencia) (por lotes y online) |
| 20 | Endpoints documentados | [README](../README.md#endpoints-de-la-api) |
| 21 | Arquitectura desplegada | [README](../README.md#arquitectura) |
| 22 | Artefactos y metadatos | [README](../README.md#artefactos-y-metadatos-que-genera) |
| 23 | Model card | [`MODEL_CARD.md`](../MODEL_CARD.md) |
| 24 | `LICENSE` | [`LICENSE`](../LICENSE) |
| 25 | Guía de contribución | [`CONTRIBUTING.md`](../CONTRIBUTING.md) |
| 26 | `.gitignore` completo | [`.gitignore`](../.gitignore) |
| 27 | Dependencias fijadas | `pyproject.toml` (`==`), `requirements.lock`, `requirements-dev.lock` |
| 28 | Datos versionados y recuperables | `data/snapshots/` + `catalogo.json` con SHA-256 |
| 29 | Entrenamiento referencia la versión de datos | `version_datos` en `models/registry/contrafactual/vN/metadata.json` |
| 30 | Tests de datos | `tests/test_datos.py` (esquema, forma, rangos, integridad de la instantánea) |
| 31 | Entorno reconstruible desde el README | La CI instala desde cero con los `.lock` |
| 32 | `Dockerfile` | [`Dockerfile`](../Dockerfile) |
| 33 | La imagen construye | Job "Imagen Docker" de la CI |
| 34 | La imagen arranca y ejecuta | Mismo job: API probada y lote ejecutado dentro de la imagen |
| 35 | Health check | `HEALTHCHECK` en el `Dockerfile` + `/health` |
| 36 | `docker-compose.yml` | [`docker-compose.yml`](../docker-compose.yml) (`api` y `lote`) |
| 37 | Publicado en GitHub | Este repositorio |
| 38 | Paquete en PyPI | [tfm-zonas-tensionadas](https://pypi.org/project/tfm-zonas-tensionadas/) |
| 39 | Imagen en Docker Hub | [meri444/tfm-zonas-tensionadas](https://hub.docker.com/r/meri444/tfm-zonas-tensionadas) |

## Ciclo del modelo · 26 / 26

| # | Ítem | Evidencia |
| --- | --- | --- |
| 1 | Seguimiento recuperable | `models/registry/contrafactual/` y `results/03_backtest_*` |
| 2 | Métricas comparables | `metricas_backtest` y `metrica_principal` en cada `metadata.json` |
| 3 | Artefactos además del modelo | `informe.md`, `firma.json`, `referencia_deriva.json` por versión; `results/figuras/` |
| 4 | Versión registrada y baseline | v1 = baseline; [`docs/registro_y_promocion.md`](registro_y_promocion.md) |
| 5 | Firma | `firma.json` (14 entradas, salida `cambio_log`) |
| 6 | Alias challenger | `registro.json` → v4 |
| 7 | Alias champion | `registro.json` → v3 (Ridge) |
| 8 | Mecanismo de promoción | `zt-promocionar` (`src/zonas_tensionadas/promocion.py`) |
| 9 | Compara challenger vs champion | Mejora mínima de 0,25 puntos; decisiones en `promociones.jsonl` |
| 10 | Promoción documentada | [`docs/registro_y_promocion.md`](registro_y_promocion.md) |
| 11 | API con salud o batch, probada con ejemplo | `/health`, `deploy/ejemplo_peticion.json`, `zt-predecir` |
| 12 | Entrada y salida tipadas | Pydantic `PeticionPrevision` / `RespuestaPrevision` |
| 13 | Modelo cargado del registro | `registro.cargar("champion")` |
| 14 | Test de la API | `tests/test_api.py` |
| 15 | Test de contrato | Entradas inválidas → 422 (`tests/test_api.py`, `tests/test_inferencia.py`) |
| 16 | Test de latencia | `test_latencia_acotada` (p95 < 100 ms) |
| 17 | Workflow de CI | [`.github/workflows/ci.yml`](../.github/workflows/ci.yml) |
| 18 | El workflow ejecuta los tests | Job "Quality gate" |
| 19 | Ejecuciones en verde | [Actions](https://github.com/mmercedesgonzalezmorales-hash/TFM-Data-Science/actions) |
| 20 | Lint | `ruff check` y `ruff format --check` |
| 21 | Cobertura con umbral | `fail_under = 85` (real ≈ 99 %) |
| 22 | pip-audit | `pip-audit -r requirements-dev.lock` |
| 23 | detect-secrets | `detect-secrets-hook --baseline .secrets.baseline` |
| 24 | El gate bloquea | Sin `continue-on-error`; `main` protegida exige la CI en verde |
| 25 | Smoke test del entrenamiento | Job "Smoke test del entrenamiento" |
| 26 | Flujo de ramas documentado | [`CONTRIBUTING.md`](../CONTRIBUTING.md#flujo-de-trabajo-de-ramas) |

## Operación · 6 / 6

| # | Ítem | Evidencia |
| --- | --- | --- |
| 1 | Despliegue documentado | [`docs/despliegue.md`](despliegue.md) |
| 2 | Manifiestos | `deploy/k8s/` (Namespace, Deployment, Service, CronJob, kustomization) |
| 3 | Servicio expuesto | `Service` `zt-api` (80, NodePort 30080) |
| 4 | Health check en el despliegue | `readinessProbe` y `livenessProbe` en `/health` |
| 5 | Tarea programada | `CronJob` `zt-lote-trimestral` |
| 6 | Operación verificada | Job "Despliegue en Kubernetes (kind)": rollout, `/health`, `/predict` y CronJob en cada ejecución |

## Observabilidad · 6 / 6

| # | Ítem | Evidencia |
| --- | --- | --- |
| 1 | Logging estructurado | `src/zonas_tensionadas/logs.py` (JSON) |
| 2 | La inferencia produce logs | Eventos `prediccion` e `inferencia_lote`; `logs/api_ejemplo.jsonl` |
| 3 | Métrica derivada de los logs | `zt-metricas-logs` → `reports/metricas_logs.json` |
| 4 | Alerta con test del umbral | PSI ≥ 0,25; latencia p95 > 250 ms; inválidas > 20 % (`tests/test_monitorizacion.py`) |
| 5 | Deriva contra baseline | `referencia_deriva.json` → `reports/deriva_v3_2026Q2.json` |
| 6 | Estrategia de reentrenamiento | [`docs/monitorizacion.md`](monitorizacion.md#estrategia-de-reentrenamiento) |

**LLMOps:** no aplica (el proyecto no usa modelos de lenguaje).
