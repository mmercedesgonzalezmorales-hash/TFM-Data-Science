"""API de inferencia online (FastAPI).

Carga el modelo ``champion`` del registro al arrancar y expone:

    GET  /health    estado del servicio y versión del modelo cargado (lo usan Docker y Kubernetes)
    GET  /modelo    metadatos del modelo: versión, algoritmo, corte, métricas y versión de datos
    POST /predict   previsión "sin ley" de renta y contratos para la historia de un municipio

Arranque:
    zt-api                     # http://0.0.0.0:8000  (variables ZT_HOST_API, ZT_PUERTO_API, ZT_MODELO)
    uvicorn zonas_tensionadas.api:app

Cada petición deja un log JSON con su latencia, la entrada resumida y el resultado.
"""

from __future__ import annotations

import os
import time
import uuid
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from zonas_tensionadas import __version__, inferencia, logs, registro

log = logs.get_logger("api")

HistoriaRenta = Annotated[list[float | None], Field(min_length=8, max_length=8)]
HistoriaContratos = Annotated[list[float | None], Field(min_length=8, max_length=8)]


class PeticionPrevision(BaseModel):
    """Historia de un municipio en los 8 trimestres que terminan en 2023T4 (del más antiguo al más reciente)."""

    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "provincia": "08",
                    "historia_renta": [944.4, 968.9, 990.2, 1001.5, 1010.0, 1032.1, 1050.7, 1068.3],
                    "historia_contratos": [12832, 12467, 13010, 11950, 12100, 12350, 12780, 11900],
                    "horizonte": 4,
                }
            ]
        },
    )

    provincia: str = Field(description="código INE de provincia: 08, 17, 25 o 43", pattern=r"^(08|17|25|43)$")
    historia_renta: HistoriaRenta = Field(description="renta media (€/mes) de 8 trimestres; null si falta")
    historia_contratos: HistoriaContratos = Field(description="contratos nuevos de 8 trimestres; null si falta")
    horizonte: int = Field(ge=1, le=10, description="trimestres después de 2023T4 (1 = 2024T1)")

    @field_validator("historia_renta")
    @classmethod
    def renta_positiva(cls, v: list[float | None]) -> list[float | None]:
        if any(x is not None and x <= 0 for x in v):
            raise ValueError("la renta debe ser positiva")
        if sum(x is None for x in v) > 2:
            raise ValueError("faltan más de 2 trimestres de renta: el modelo necesita al menos 6 de 8")
        return v

    @field_validator("historia_contratos")
    @classmethod
    def contratos_no_negativos(cls, v: list[float | None]) -> list[float | None]:
        if any(x is not None and x < 0 for x in v):
            raise ValueError("los contratos no pueden ser negativos")
        return v


class RespuestaPrevision(BaseModel):
    modelo_version: str
    algoritmo: str
    origen: str
    horizonte: int
    periodo_objetivo: str
    renta_prevista_sin_ley_eur_mes: float
    contratos_previstos_sin_ley: float


class Salud(BaseModel):
    estado: str
    modelo_version: str | None
    alias: str
    paquete: str


ESTADO: dict = {}


@asynccontextmanager
async def ciclo_de_vida(app: FastAPI):
    logs.configurar()
    alias = os.environ.get("ZT_MODELO", "champion")
    ESTADO["alias"] = alias
    ESTADO["modelo"] = registro.cargar(alias)
    log.info(
        "modelo cargado", extra={"evento": "api_arranque", "alias": alias, "modelo_version": ESTADO["modelo"].version}
    )
    yield
    ESTADO.clear()


app = FastAPI(title="Zonas tensionadas · previsión sin ley", version=__version__, lifespan=ciclo_de_vida)


@app.exception_handler(RequestValidationError)
async def peticion_invalida(request: Request, exc: RequestValidationError) -> JSONResponse:
    errores = [{"campo": ".".join(str(x) for x in e["loc"][1:]), "error": e["msg"]} for e in exc.errors()]
    log.warning(
        "petición inválida", extra={"evento": "peticion_invalida", "ruta": request.url.path, "errores": errores}
    )
    return JSONResponse(status_code=422, content={"detalle": "petición inválida", "errores": errores})


@app.get("/health", response_model=Salud)
def health() -> Salud:
    modelo = ESTADO.get("modelo")
    if modelo is None:
        raise HTTPException(status_code=503, detail="modelo no cargado")
    return Salud(estado="ok", modelo_version=modelo.version, alias=ESTADO["alias"], paquete=__version__)


@app.get("/modelo")
def modelo_info() -> dict:
    m = ESTADO["modelo"].metadata
    claves = (
        "version",
        "candidato",
        "algoritmo",
        "corte_entrenamiento",
        "metrica_principal",
        "metricas_backtest",
        "version_datos",
        "registrada",
    )
    return {k: m.get(k) for k in claves}


@app.post("/predict", response_model=RespuestaPrevision)
def predict(peticion: PeticionPrevision) -> RespuestaPrevision:
    t0 = time.perf_counter()
    modelo = ESTADO["modelo"]
    try:
        resultado = inferencia.predecir_peticion(modelo, inferencia.Peticion(**peticion.model_dump()))
    except inferencia.PeticionInvalida as e:
        log.warning("petición inválida", extra={"evento": "peticion_invalida", "ruta": "/predict", "errores": [str(e)]})
        raise HTTPException(status_code=422, detail=str(e)) from e
    latencia = round((time.perf_counter() - t0) * 1000, 2)
    log.info(
        "predicción",
        extra={
            "evento": "prediccion",
            "id": uuid.uuid4().hex[:12],
            "latencia_ms": latencia,
            "provincia": peticion.provincia,
            "horizonte": peticion.horizonte,
            "modelo_version": modelo.version,
            "renta_prevista": resultado["renta_prevista_sin_ley_eur_mes"],
            "contratos_previstos": resultado["contratos_previstos_sin_ley"],
        },
    )
    return RespuestaPrevision(**resultado)


def cli() -> None:
    import uvicorn

    uvicorn.run(
        "zonas_tensionadas.api:app",
        host=os.environ.get("ZT_HOST_API", "0.0.0.0"),  # noqa: S104
        port=int(os.environ.get("ZT_PUERTO_API", "8000")),
        log_config=None,
    )


if __name__ == "__main__":
    cli()
