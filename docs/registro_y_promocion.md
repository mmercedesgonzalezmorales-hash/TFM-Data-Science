# Registro de modelos y promoción

## Cómo se versiona

El registro es una carpeta versionada en git: `models/registry/contrafactual/`. Cada versión es una subcarpeta
numerada (`v1`, `v2`, …) que se crea al registrar y **nunca se sobrescribe** (el código lo impide).

| Fichero | Contenido |
|---|---|
| `vN/modelo.joblib` | los dos estimadores entrenados (`log_renta` y `log_contratos`) |
| `vN/metadata.json` | candidato y algoritmo, corte de entrenamiento (2023T4), parámetros (ventana, horizonte, muestra, semilla), **métricas del backtest**, métrica principal, **versión de datos** (instantánea, huella del Bronze y del Gold), contexto de mercado en el origen, versiones de librerías y commit |
| `vN/informe.md` | resumen legible de la versión con la tabla de métricas del backtest |
| `vN/firma.json` | **firma**: esquema de entrada (14 variables con tipo, rango o valores) y de salida (`cambio_log`) |
| `vN/referencia_deriva.json` | deciles y proporciones de las variables de entrada en el entrenamiento: baseline para medir la deriva |
| `registro.json` | índice de versiones, alias vigentes e historial de cada cambio de alias (de, a, motivo, fecha) |
| `promociones.jsonl` | una línea por cada decisión de promoción, promocione o no |

## Alias

| Alias | Significado | Cómo se asigna |
|---|---|---|
| `baseline` | primera versión registrada; referencia mínima | automático al registrar `v1`; no se puede mover |
| `challenger` | mejor candidata de la última ronda de entrenamiento | `zt-entrenar` al terminar cada ronda |
| `champion` | modelo en producción: lo cargan la API, la inferencia por lotes y la monitorización | `zt-promocionar`, si el challenger mejora al champion |

Estado actual: `baseline` → v1 (B0 · Persistencia), `champion` → **v3 (M1 · Ridge)**, `challenger` → v4 (M2 · LightGBM).

## Mecanismo de promoción

`zt-promocionar` (`src/zonas_tensionadas/promocion.py`):

1. Lee el challenger y el champion del registro y sus métricas principales (error medio del grupo en los backtests, %;
   cuanto menor, mejor).
2. Si no hay champion, el challenger pasa a champion (primera puesta en producción).
3. Si lo hay, **promociona solo si el challenger mejora al champion en al menos 0,25 puntos**. Es el mismo umbral de la
   regla de elección de la Entrega 03: diferencias menores se consideran empate y se mantiene lo que está en producción.
4. Anota la decisión en `promociones.jsonl` y, si promociona, mueve el alias `champion` (queda en el historial).

**Es una promoción manual con criterio automático:** la decisión la toma el código con una regla fija y reproducible,
pero se lanza a mano (`zt-promocionar`, o `zt-promocionar --simular` para ver qué haría) después de revisar el
entrenamiento. No se promociona automáticamente en CI porque el modelo está congelado por diseño: cambiar el champion
cambia la estimación del efecto y debe ser una decisión consciente.

## Historia del registro

| Ronda | Comando | Resultado |
|---|---|---|
| 1 | `zt-entrenar --candidatos B0,B1` + `zt-promocionar` | v1 (B0, 10,26) y v2 (B1, 13,53). v1 es baseline, challenger y, al no haber champion, champion |
| 2 | `zt-entrenar --candidatos M1` + `zt-promocionar` | v3 (Ridge, 8,33) challenger. Mejora 1,93 puntos → **champion = v3** |
| 3 | `zt-entrenar --candidatos M2` + `zt-promocionar` | v4 (LightGBM, 10,98) challenger. Empeora 2,64 puntos → no se promociona |

Se reconstruye igual con `sh scripts/registrar_modelos.sh`.
