"""Finge ser o datalogger CR1000: envia o modelo_envio.json com leituras aleatórias."""

import json
import os
import random
import time
import urllib.request
from datetime import datetime
from pathlib import Path

API_URL = os.getenv("API_URL", "http://localhost:8000/sensores")
API_KEY = os.environ["API_KEY"]
INTERVALO = float(os.getenv("INTERVALO", "60"))  # segundos entre envios
# nome diferente da estação real, para não misturar dado falso no Prometheus
ESTACAO = os.getenv("ESTACAO", "SIMULADOR")
CHANCE_FALHA = float(os.getenv("CHANCE_FALHA", "0.02"))  # sensor mandando "NAN"
MODELO = Path(os.getenv("MODELO", Path(__file__).parent.parent / "datalogger" / "modelo_envio.json"))

FAIXAS = {
    "temperaturas_c": (15, 30),
    "umidade_pct": (10, 90),
    "agua": (0, 2),
}


def gerar(registro):
    dados = json.loads(MODELO.read_text())
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    dados["origem"]["estacao"] = ESTACAO
    dados["timestamp"] = dados["resumo"]["fim"] = agora
    dados["record"] = registro
    dados["resumo"]["total_registros"] = registro + 1
    for grupo, (minimo, maximo) in FAIXAS.items():
        for sensor in dados[grupo]:
            # o CR1000 manda os valores como texto
            valor = f"{random.uniform(minimo, maximo):.2f}"
            dados[grupo][sensor] = "NAN" if random.random() < CHANCE_FALHA else valor
    return dados


def enviar(dados):
    pedido = urllib.request.Request(
        API_URL,
        data=json.dumps(dados).encode(),
        headers={"Content-Type": "application/json", "X-API-Key": API_KEY},
    )
    with urllib.request.urlopen(pedido, timeout=10) as resposta:
        return f"{resposta.status} {resposta.read().decode()}"


registro = 0
while True:
    try:
        print(enviar(gerar(registro)), flush=True)
    except OSError as erro:  # API fora do ar, 401, 422...: avisa e tenta no próximo
        print(f"Falha no registro {registro}: {erro}", flush=True)
    registro += 1
    time.sleep(INTERVALO)
