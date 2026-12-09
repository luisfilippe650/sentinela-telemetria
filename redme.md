# Telemetria de sensores

A API (FastAPI) recebe as leituras do datalogger em `POST /sensores` e envia as métricas para o OpenTelemetry Collector. O Prometheus coleta e armazena essas métricas.

## 1. Configurar (só na primeira vez)

Crie um arquivo `.env` na raiz do projeto, com valores secretos seus:

```
API_KEY=troque-esta-chave
COLLECTOR_TOKEN=troque-este-token
# opcional: IP do servidor onde roda o Collector (padrão: localhost)
OTLP_HOST=192.168.0.50
```

Instale as dependências:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

## 2. Subir o Docker (Collector e Prometheus)

```bash
docker compose up -d
```

## 3. Subir o FastAPI

```bash
.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

- Documentação da API: http://localhost:8000/docs (envie a `API_KEY` no header `X-API-Key`)
- Prometheus: http://localhost:9090

## Conferir e parar

```bash
docker compose ps        # os dois serviços devem aparecer como "Up"
docker compose logs -f   # logs (Ctrl+C sai só dos logs)
docker compose down      # para o Collector e o Prometheus
```

O FastAPI para com `Ctrl+C`.

 192.168.0.50