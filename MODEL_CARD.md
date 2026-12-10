# Model card · Modelo contrafactual "sin ley" (versión en producción: v3, Ridge)

| | |
|---|---|
| Nombre en el registro | `contrafactual` (`models/registry/contrafactual/`) |
| Versión en producción | **v3** (alias `champion`) · algoritmo **M1 · Ridge** |
| Otras versiones | v1 `baseline` (B0 · Persistencia), v2 (B1 · Tendencia propia), v4 `challenger` (M2 · LightGBM) |
| Tipo | Regresión de series temporales en panel; un estimador por variable (`log_renta`, `log_contratos`) |
| Corte de entrenamiento | **2023T4** (último trimestre completo antes de la ola 1). El modelo no se reentrena después: está congelado por diseño |
| Paquete | `tfm-zonas-tensionadas` 1.0.0 · scikit-learn 1.7.2 · LightGBM 4.6.0 · pandas 2.3.3 · numpy 2.3.5 |
| Firma | `models/registry/contrafactual/v3/firma.json` (14 variables de entrada; salida `cambio_log`) |

## Uso previsto

Prever, para cada municipio catalán de la muestra, la **renta media de los contratos nuevos** y el **número de contratos
nuevos** que cabía esperar entre 2024T1 y 2026T2 **si no se hubiera declarado la zona tensionada**. Comparando esa
previsión con lo observado, y descontando lo que se desviaron los municipios sin ley, se estima el efecto de la
declaración. Usuarios: personal técnico de administraciones que evalúa la medida.

**Fuera de alcance:** valorar viviendas concretas, prever precios de anuncio, predecir más allá de 10 trimestres desde
2023T4, o interpretar la cifra de un municipio aislado como el efecto causal de la ley (la cifra fiable es la del
conjunto de cada ola).

## Datos de entrenamiento

- Fuente: registro de fianzas del Incasòl. Instantánea `incasol-2026-11-15`, SHA-256 del CSV
  `602427170c393b4763e0118c48c1c5d52281d3eeea117750666fee8d7b6857a7` (ver `data/snapshots/catalogo.json`).
  La huella del Gold usado está en `metadata.json` de cada versión (`version_datos`).
- Muestra principal: 250 municipios con renta publicada en ≥ 90 % de los trimestres (134 ola 1, 87 ola 2, 29 control),
  el 95,6 % de los contratos.
- Periodo: 2019T1–2023T4. Una fila por municipio, trimestre de origen y horizonte (1–10).
- Variables (en cada origen, sin mirar después): nivel, cambio anual, pendiente y volatilidad de los últimos 8 trimestres
  de renta y contratos; momento del mercado catalán; provincia; trimestre objetivo; ley catalana 11/2020.

## Evaluación

Backtests sin ver el futuro: se entrena como si se estuviera en 2021T2, 2021T4, 2022T2 y 2022T4 y se prevé hasta
2023T4. Métrica principal: error medio del grupo agregado (%), que es el que importa para medir el efecto.

| Versión | Algoritmo | Error grupo renta | Error grupo contratos | Error mediano de un municipio (renta) | Métrica principal |
|---|---|---:|---:|---:|---:|
| v1 (baseline) | B0 · Persistencia | 9,46 % | 11,06 % | 9,54 % | 10,26 |
| v2 | B1 · Tendencia propia | 8,32 % | 18,75 % | 9,59 % | 13,53 |
| **v3 (champion)** | **M1 · Ridge** | **6,95 %** | **9,72 %** | **7,46 %** | **8,33** |
| v4 (challenger) | M2 · LightGBM | 7,49 % | 14,47 % | 8,21 % | 10,98 |

Ridge se promocionó sobre el baseline (mejora de 1,93 puntos); LightGBM no supera al champion y no se promocionó
(`promociones.jsonl`).

**Efecto estimado con v3** (`results/04_resultados.json`, IC 95 % por bootstrap de municipios):

| | Renta | Contratos |
|---|---|---|
| Ola 1, ajustado por control | **−5,87 %** [−8,18; −3,40] | −12,67 % [−18,14; −5,42] |
| Ola 2, ajustado por control | **−6,87 %** [−9,26; −4,74] | −3,31 % [−11,07; +5,87] |
| Ola 1 frente a ola 2 (2024T2–T3) | −4,82 % [−6,30; −3,36] | −14,50 % [−18,44; −9,01] |
| Contraste: diferencias en diferencias clásico | −4,90 % [−6,10; −3,68] | −17,79 % [−23,20; −11,99] |

Placebos (mismo cálculo en fechas sin ley): en renta, la ola 1 sale entre +5,4 % y +7,2 % y la ola 2 entre +0,1 % y
+1,8 %; el signo se invierte con la ley, así que el efecto en renta es, si acaso, conservador. En contratos los placebos
ya dan caídas de −2,9 % a −9,2 %: **la caída de contratos no se puede atribuir a la ley**.

## Limitaciones

- La declaración no fue aleatoria: se declararon los municipios donde el alquiler subía más deprisa.
- Grupo de control pequeño (29 municipios, 2,4 % de los contratos) y distinto de los tratados.
- Pocos trimestres después de la ley (8–9 en la ola 1, 5–6 en la ola 2).
- Error de previsión (7–10 %) grande frente al efecto buscado: por eso solo se usa la diferencia ajustada por el control.
- El Incasòl no recoge el alquiler de temporada ni el turístico; la renta media puede cambiar por composición.
- Deriva: en 2026T2 el nivel de renta (`base_r`) está fuera de la distribución del entrenamiento (PSI 0,38,
  `reports/deriva_v3_2026Q2.json`). Es esperable (las rentas siguen subiendo) y no invalida la previsión congelada,
  pero el modelo no debe usarse para prever desde orígenes recientes sin reentrenarlo (ver `docs/monitorizacion.md`).

## Consideraciones éticas

Los datos son agregados por municipio y no contienen datos personales (el Incasòl suprime la renta cuando hay pocos
contratos). El resultado puede usarse en un debate político: por eso el producto muestra siempre el intervalo, los
placebos y el aviso de que es una estimación, no una medida directa del efecto.
