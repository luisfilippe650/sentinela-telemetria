# Sentinela — Telemetria de sensores

Projeto desenvolvido para o **INPE (Instituto Nacional de Pesquisas Espaciais)**.

Sua finalidade é coletar os dados de temperatura (e também umidade e nível de água) de um datalogger Campbell CR1000 e enviá-los ao servidor, alimentando uma página no portal.

## Como funciona

```
Datalogger CR1000 ──POST /sensores──▶ API (FastAPI) ──OTLP──▶ OpenTelemetry Collector ──▶ Prometheus ──▶ Portal
```

1. O **datalogger** envia a cada minuto a média das leituras dos sensores.
2. A **API** (FastAPI, este repositório) valida o registro, exige a chave `X-API-Key` e transforma as leituras em métricas.
3. O **Collector** (OpenTelemetry), no servidor, recebe as métricas da API.
4. O **Prometheus** coleta e armazena as métricas, e é a fonte de dados da página no portal.

### Dados coletados

| Grupo | Sensores | Métrica |
|---|---|---|
| Temperatura (°C) | 13 pontos (`BI_58`, `BI_54`, `AQ_57`, `BM_26`, ...) | `sensor.temperatura` |
| Umidade (%) | `BI_50` | `sensor.umidade` |
| Água | caixa de cima (MCA) e caixa gelada (boia) | `sensor.agua` |

Cada ponto leva os rótulos `sensor.id` (qual sensor) e `sensor.localizacao` (a estação, por exemplo `CR1000_Cetest`). Quando o sensor falha e o datalogger manda `NAN` ou `INF`, a leitura é descartada e não gera métrica.

O formato de envio está em [datalogger/modelo_envio.json](datalogger/modelo_envio.json), e o programa do datalogger em [datalogger/code.CR1](datalogger/code.CR1).

## Limitações conhecidas

- A hora da métrica é a hora em que a API recebe o registro, e não o `timestamp` do datalogger.
- A API não guarda os registros recebidos. Se ela, o Collector ou a rede ficarem fora do ar, esse intervalo fica com **buracos** no Prometheus. O datalogger mantém o histórico, mas ele ainda não é reenviado automaticamente.
- O mesmo registro enviado duas vezes não é detectado como duplicado.

## 1. Configurar (só na primeira vez)

Crie um arquivo `.env` na raiz do projeto, com valores secretos seus. Esse arquivo não vai para o git.

```
API_KEY=troque-esta-chave
COLLECTOR_TOKEN=troque-este-token
# opcional: IP do servidor onde roda o Collector (padrão: localhost)
OTLP_HOST=192.168.0.50
```

- `API_KEY`: chave que o datalogger envia no header `X-API-Key`. Sem ela a aplicação não sobe.
- `COLLECTOR_TOKEN`: token de acesso ao Collector. Deve ser o mesmo configurado no Collector do servidor. Sem ele a aplicação não sobe.
- `OTLP_HOST`: endereço da máquina onde roda o Collector.

Instale as dependências.

Linux/macOS:

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

Windows:

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
```

## 2. Subir o Collector e o Prometheus

No servidor, o Collector já roda por conta própria. O `docker-compose.yml` deste repositório serve para **simular** o servidor localmente.

```bash
docker compose up -d
```

## 3. Subir a API

```bash
.venv/bin/python -m uvicorn main:app --host 0.0.0.0 --port 8000
```

No Windows, use `.venv\Scripts\python` no lugar de `.venv/bin/python`.

- Documentação da API: http://localhost:8000/docs (envie a `API_KEY` no header `X-API-Key`)
- Prometheus: http://localhost:9090

## Testar um envio

```bash
curl -X POST http://localhost:8000/sensores \
  -H "X-API-Key: SUA_CHAVE" \
  -H "Content-Type: application/json" \
  -d @datalogger/modelo_envio.json
```

Resposta esperada: `200` com a mensagem "Registro ... recebido com sucesso". Chave errada devolve `401`, e um corpo fora do formato devolve `422`, com o campo recusado registrado no log.

## Simular a placa

O `simulador_datalogger/simulador.py` envia o JSON do datalogger com leituras aleatórias (de vez em quando um sensor manda `NAN`). Usa só a biblioteca padrão do Python. Os dados saem com a estação `SIMULADOR`, para não se misturarem com os da estação real.

Tudo local (Collector, Prometheus, API e simulador), com o `.env` do passo 1:

```bash
docker compose -f docker-compose.yml -f docker-compose.teste.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.teste.yml logs -f simulador
docker compose -f docker-compose.yml -f docker-compose.teste.yml down
```

No servidor, só o simulador, apontando para uma API que já está no ar:

```bash
API_URL=http://IP_DA_API:8000/sensores docker compose -f docker-compose.teste.yml up -d --no-deps simulador
docker compose -f docker-compose.teste.yml logs -f simulador
docker compose -f docker-compose.teste.yml rm -sf simulador   # parar
```

Variáveis opcionais: `INTERVALO` (segundos, padrão 5 no compose), `ESTACAO` e `API_PORT` (porta da API no host, padrão 8000). Sem Docker: `API_KEY=SUA_CHAVE python3 simulador_datalogger/simulador.py` (envia a cada 60 s).

## Conferir e parar

```bash
docker compose ps        # os dois serviços devem aparecer como "Up"
docker compose logs -f   # logs (Ctrl+C sai só dos logs)
docker compose down      # para o Collector e o Prometheus
```

A API para com `Ctrl+C`.

## Estrutura

| Arquivo | Função |
|---|---|
| `main.py` | API FastAPI: validação, autenticação e exportação das métricas |
| `collector.yaml` | Configuração do OpenTelemetry Collector |
| `prometheus.yml` | Configuração do Prometheus |
| `docker-compose.yml` | Collector e Prometheus para simulação local |
| `simulador_datalogger/` | Script que finge ser a placa, para testes |
| `docker-compose.teste.yml` | API e simulador em Docker |
| `datalogger/` | Programa do CR1000, modelos de envio e histórico de dados |
