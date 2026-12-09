# Monitorización, alertas y estrategia de reentrenamiento

## Logs

Todos los comandos y la API escriben **logs estructurados en JSON**, una línea por evento
(`src/zonas_tensionadas/logs.py`): `ts` (UTC), `nivel`, `logger`, `evento`, `mensaje` y los datos del evento. Con
`ZT_LOG_FILE=<ruta>.jsonl` se guardan también en fichero.

Eventos principales: `prediccion` (API: latencia, provincia, horizonte, versión del modelo y previsión),
`peticion_invalida`, `api_arranque`, `inferencia_lote` (filas, municipios, previsiones nulas, latencia),
`version_registrada`, `alias_asignado`, `promocion`, `deriva` / `alerta_deriva`, `metricas_logs`, `gold_generado`.

Ejemplo real versionado: `logs/api_ejemplo.jsonl` (60 predicciones y 2 peticiones inválidas).

## Métricas derivadas de los logs

`zt-metricas-logs logs/api.jsonl` calcula volumen por evento y por nivel, latencia (p50, p95, máx.), distribución de
las rentas previstas y tasa de peticiones inválidas, y lo guarda en `reports/metricas_logs.json`.

| Alerta | Umbral |
|---|---|
| Latencia p95 de `/predict` | > 250 ms |
| Peticiones inválidas | > 20 % |

Con `--fallar-si-alerta` el comando termina con código 1, para usarlo en un job programado.

## Deriva de datos

`zt-monitorizar` compara la distribución de las 8 variables numéricas de entrada en un trimestre reciente con la del
entrenamiento, que se guarda con cada versión del modelo (`referencia_deriva.json`, el **baseline** de la deriva). Usa
el PSI sobre los deciles del entrenamiento:

| PSI | Estado |
|---|---|
| < 0,10 | estable |
| 0,10 – 0,25 | aviso |
| ≥ 0,25 | **alerta** (log `WARNING` con evento `alerta_deriva`; con `--fallar-si-alerta`, código de salida 1) |

Los umbrales están probados en `tests/test_monitorizacion.py`. El `CronJob` trimestral ejecuta la medición después de
cada lote.

**Situación actual** (`reports/deriva_v3_2026Q2.json`): alerta por el nivel de renta (`base_r`, PSI 0,38); el resto de
variables está estable o en aviso. Es lo esperable: las rentas han seguido subiendo desde 2023 y el nivel de 2026 queda
por encima de casi todo lo visto al entrenar.

## Estrategia de reentrenamiento

El modelo responde a una pregunta contrafactual: qué habría pasado sin la ley, sabiendo solo lo que se sabía antes de
la ley. Por eso **la versión en producción no se reentrena con datos posteriores a 2023T4**: hacerlo metería el efecto
de la ley en la previsión "sin ley" y lo borraría. La estrategia es:

1. **Cada trimestre (automático, CronJob):** con los datos nuevos del Incasòl se regenera el Gold, se recalcula la
   previsión del champion congelado, se compara con lo observado y se mide la deriva. No cambia el modelo.
2. **Deriva en alerta:** no dispara un reentrenamiento. Se revisa qué variable se mueve; si la previsión congelada deja
   de ser plausible para los municipios de control (su diferencia media sale de los rangos de los placebos), se anota
   como limitación y se amplía el horizonte de evaluación con cautela.
3. **Reentrenamiento sí, en estos casos (manual, con `zt-entrenar` + `zt-promocionar`):**
   - una nueva medida con otra fecha de efectos (por ejemplo, una tercera ola), que exige un modelo congelado en el
     trimestre anterior a esa fecha;
   - una corrección de los datos históricos anteriores a 2024 (nueva instantánea que cambia 2019–2023);
   - un candidato nuevo que mejore el error de los backtests en al menos 0,25 puntos.
   El candidato se registra como versión nueva y solo pasa a champion si supera la regla de promoción
   (`docs/registro_y_promocion.md`).
4. **Horizonte máximo:** el modelo prevé como mucho 10 trimestres desde 2023T4 (hasta 2026T2). Cuando el Incasòl
   publique 2026T3 se necesitará ampliar el horizonte de entrenamiento, lo que obliga a reentrenar y volver a validar
   con los backtests.
