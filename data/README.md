# Datos

## Origen

| Fuente | Qué aporta | Licencia |
|---|---|---|
| **Incasòl** · registro de fianzas de alquiler por municipio (dataset `qww9-bvhh` del portal de datos abiertos de la Generalitat) | Contratos nuevos de alquiler registrados y renta media mensual, por municipio: anual desde 2007, trimestral desde 2019 | Reutilización libre citando la fuente (Departament de Territori, Habitatge i Transició Ecològica · Incasòl) |
| **BOE** · resoluciones TER/800/2024 (BOE-A-2024-5214) y TER/2408/2024 (BOE-A-2024-20576) | Municipios declarados zona de mercado residencial tensionado y fecha de efectos (ola 1: 16/03/2024; ola 2: 10/10/2024) | Dominio público |

No hay datos personales: el Incasòl publica agregados por municipio y suprime la renta cuando hay muy pocos contratos.

## Carpetas

| Carpeta | Contenido | ¿En el repo? | Cómo se usa |
|---|---|---|---|
| `snapshots/` | Instantánea del CSV del Incasòl (`.csv.gz`) y `catalogo.json` con sus huellas SHA-256, filas, columnas, fecha y URL | Sí | Es la **versión de datos** del proyecto. `zt-preparar` la descomprime en `raw/` y comprueba la huella antes de usarla |
| `referencia/municipios_tensionados.csv` | Los 271 municipios del BOE con su ola y fecha de efectos | Sí | Se cruza por nombre con el Incasòl para marcar el tratamiento |
| `raw/` | Bronze: el CSV tal cual + `bronze_metadata.json` (huella, origen, fecha) | No (se regenera) | Entrada de Silver |
| `silver/` | Datos limpios y tipados: `fianzas_trimestral.parquet`, `fianzas_anual.parquet` | No (se regenera) | Entrada del Gold |
| `gold/` | `panel_municipio_trimestre.parquet` (942 municipios × 30 trimestres, 27 columnas) e `informe_calidad.json` con la versión de datos | No (se regenera) | Entrada del modelado, el entrenamiento, la inferencia por lotes y la monitorización |
| `sample/` | Muestras pequeñas: 300 filas del Bronze y el Gold de 8 municipios (2 de la ola 1, 3 de la ola 2 y 3 de control) | Sí | Tests y smoke test de entrenamiento en CI |

## Versionado

- La versión vigente se indica en `snapshots/catalogo.json` (`vigente`). Cada instantánea se identifica por la huella
  SHA-256 del CSV; el pipeline se niega a usar una instantánea cuya huella no coincida.
- El Gold guarda en `informe_calidad.json` la versión de datos con la que se generó, y cada versión del modelo guarda
  en `metadata.json` (`version_datos`) la instantánea, la huella del Bronze y la huella del Gold con los que se entrenó.
- Para usar la versión más reciente de la fuente: `zt-preparar --fuente descarga` (las cifras pueden cambiar). Cómo
  añadirla como instantánea nueva: `CONTRIBUTING.md`.

## Esquema del Gold

Clave: `codigo_ine` + `periodo`. Variables principales: `contratos`, `renta_media` (€/mes), `log_renta`,
`log_contratos`, `ola` (0 control, 1, 2), `post` (trimestre tratado), `trimestre_transicion`,
`fraccion_trimestre_vigente`, `renta_no_publicada`, `trimestre_anomalo_fuente` (2026T1), `muestra_principal`,
`muestra_pre_tratamiento`. Descripción completa y controles de calidad: `docs/entregas/02_datos_y_preparacion.md`.
Los tests `tests/test_datos.py` comprueban esquema, forma, rangos y la integridad de la instantánea.
