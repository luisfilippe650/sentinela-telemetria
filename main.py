from opentelemetry import metrics
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.exporter.otlp.proto.http.metric_exporter import OTLPMetricExporter
from opentelemetry.sdk.resources import Resource
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.security import APIKeyHeader
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler
from dotenv import load_dotenv
from pydantic import AfterValidator, BaseModel, BeforeValidator, Field
from datetime import datetime
from math import isfinite
from typing import Annotated
import logging
import os
import secrets


# o datalogger manda "NAN"/"INF" quando o sensor falha: vira None
Leitura = Annotated[float | None, AfterValidator(lambda v: v if v is not None and isfinite(v) else None)]

# o CR1000 manda a data como mês/dia/ano; outros formatos seguem para a validação normal
def ler_data_cr1000(valor):
    try:
        return datetime.strptime(valor, "%m/%d/%Y %H:%M:%S")
    except (TypeError, ValueError):
        return valor


DataHora = Annotated[datetime, BeforeValidator(ler_data_cr1000)]


# mesmo modelo montado pelo datalogger/code.CR1
class Temperaturas(BaseModel):
    BI_58: Leitura
    BI_54: Leitura
    BI_46: Leitura
    AQ_57: Leitura
    AN_57: Leitura
    AN_54: Leitura
    AQ_54: Leitura
    AQ_45: Leitura
    AQ_50: Leitura
    BM_26: Leitura
    BM_21: Leitura
    BP_48: Leitura
    BI_50: Leitura


class Umidade(BaseModel):
    BI_50: Leitura


class Agua(BaseModel):
    caixa_cima_mca: Leitura
    caixa_gelada_boia: Leitura


class Origem(BaseModel):
    formato: str
    estacao: str = Field(min_length=1)
    datalogger: str
    serie: str
    sistema_operacional: str
    programa: str
    tabela: str


class Resumo(BaseModel):
    total_registros: int
    fim: DataHora
    intervalo: str


class Dados(BaseModel):
    origem: Origem
    resumo: Resumo
    timestamp: DataHora
    record: int
    intervalo: Leitura
    temperaturas_c: Temperaturas
    umidade_pct: Umidade
    agua: Agua



load_dotenv()
API_KEY = os.environ["API_KEY"]  # sem a chave, a aplicação nem sobe

api_key_header = APIKeyHeader(name="X-API-Key")


def verificar_chave(chave: str = Depends(api_key_header)):
    if not secrets.compare_digest(chave.encode(), API_KEY.encode()):
        raise HTTPException(status_code=401, detail="Chave inválida")


app = FastAPI()
log = logging.getLogger("uvicorn.error")  # já aparece no terminal do uvicorn


# registra tudo que bate na API, inclusive o que é recusado (401, 422, 404)
@app.middleware("http")
async def registrar_requisicao(request: Request, call_next):
    origem = request.client.host if request.client else "?"
    log.info("Chegou %s %s de %s", request.method, request.url.path, origem)
    resposta = await call_next(request)
    log.info("Respondeu %s para %s", resposta.status_code, origem)
    return resposta


# no 422, mostra o campo recusado e o que o datalogger mandou
@app.exception_handler(RequestValidationError)
async def registrar_422(request: Request, erro: RequestValidationError):
    for e in erro.errors():
        log.warning("422 em %s: %s", e["loc"], e["msg"])
    log.warning("Corpo recebido: %r", erro.body)
    return await request_validation_exception_handler(request, erro)


@app.post("/sensores", dependencies=[Depends(verificar_chave)])
def receber_dados(dados: Dados):
    grupos = [
        (temperatura_gauge, dados.temperaturas_c),
        (umidade_gauge, dados.umidade_pct),
        (agua_gauge, dados.agua),
    ]
    for gauge, grupo in grupos:
        for sensor, valor in grupo:
            if valor is not None:
                gauge.set(valor, attributes={"sensor.id": sensor, "sensor.localizacao": dados.origem.estacao})
    return {"message": f"Registro {dados.record} da estação {dados.origem.estacao} recebido com sucesso."}


# 1. Identificação do serviço que está enviando os dados
resource = Resource.create({
    "service.name": "servico-monitoramento-sensores",
    "environment": "producao"
})


COLLECTOR_TOKEN = os.environ["COLLECTOR_TOKEN"]

# endereço do Collector do servidor
OTLP_HOST = os.getenv("OTLP_HOST", "localhost")  # IP do servidor, definido no .env
OTLP_ENDPOINT = f"http://{OTLP_HOST}:4318/v1/metrics"

exporter = OTLPMetricExporter(
    endpoint=OTLP_ENDPOINT,
    headers={"Authorization": f"Bearer {COLLECTOR_TOKEN}"}
)


# 4. Leitor que envia os dados em lote  a cada 5 segundos
reader = PeriodicExportingMetricReader(exporter, export_interval_millis=5000)

provider = MeterProvider(resource=resource, metric_readers=[reader])

metrics.set_meter_provider(provider)


# 5. Criação do instrumento de medição (Gauge = valor pontual que sobe e desce)
meter = metrics.get_meter("iot.sensores")
temperatura_gauge = meter.create_gauge(
    name="sensor.temperatura",
    unit="Cel",
    description="Temperatura atual medida pelo sensor"
)
umidade_gauge = meter.create_gauge(
    name="sensor.umidade",
    unit="%",
    description="Umidade relativa medida pelo sensor"
)
# sem unit: as duas caixas d'água usam escalas diferentes
agua_gauge = meter.create_gauge(
    name="sensor.agua",
    description="Nível das caixas d'água"
)
