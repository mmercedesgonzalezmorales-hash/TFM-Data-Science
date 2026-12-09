"""zonas_tensionadas: efecto de las zonas de mercado residencial tensionado sobre el alquiler en Cataluña.

Paquete del TFM. Módulos:
    datos          pipeline Bronze -> Silver -> Gold a partir de la instantánea versionada del Incasòl
    modelado       variables, baselines y modelos; backtests y elección del modelo
    evaluacion     previsión congelada en 2023T4, efecto de la ley, placebos, bootstrap y DiD
    registro       registro de modelos por carpetas versionadas (baseline, challenger, champion)
    entrenamiento  entrena los candidatos y los registra con métricas, firma y versión de datos
    promocion      compara challenger contra champion y promociona si mejora
    inferencia     predicción por lotes y predicción de una petición (la usa la API)
    api            servicio HTTP de inferencia (FastAPI)
    monitorizacion deriva frente al baseline, alertas y métricas a partir de los logs
    frontal        datos del prototipo del frontal (Entrega 04)
"""

__version__ = "1.0.0"
