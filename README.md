# MAGI
___

## Estrutura do projeto

```text
magi/
├── melchior/          (existente)
├── balthasar/         (existente)
├── casper/            (existente)
├── app.py
├── requirements.txt
├── Dockerfile
└── docker-compose.yml ← NOVO (unificado)
```

----
## Como usar:

```bash

git clone https://github.com/REVIVUM/magi.git

# 1. Entre na pasta magi
cd ~/magi

# 2. Suba tudo
docker compose up --build -d

# 3. Acompanhe os logs do MAGI
docker logs -f magi

# 4. Acesse o dashboard
#    http://localhost:9090

# 5. Ou execute direto via curl ( substituindo o fluxo manual )
curl -s -X POST http://localhost:9090/api/pipeline \
  -H "Content-Type: application/json" \
  -d '{
    "patient": {
      "id": "pac-001",
      "name": "Maria Silva",
      "age": 65,
      "comorbidities": ["diabetes", "hipertensao", "obesidade"]
    },
    "observations": [
      {"type": "blood_pressure", "systolic_pa": 185, "diastolic_pa": 115},
      {"type": "glucose", "value": 280, "unit": "mg/dL"}
    ],
    "risks_noted": ["tosse_prolongada", "febre"]
  }'

# 6. Health check de todos os serviços
curl http://localhost:9090/api/health
```

----
## Fluxo da Req:

```text
  Cliente (curl / navegador)
       │
       ▼
  ┌─────────┐   POST /api/pipeline
  │  MAGI   │   porta 9090
  │ :9090   │
  └────┬────┘
       │
       │  ① POST http://melchior:8080/api/evaluate
       ├──────────────────────────────────────────►  Melchior
       │                                             (avaliação clínica)
       │◄── JSON ──────────────────────────────────
       │
       │  ② POST http://balthasar:80/api/evaluate
       ├──────────────────────────────────────────►  Balthasar
       │                                             (análise de resposta)
       │◄── JSON ──────────────────────────────────
       │
       │  ③ POST http://casper:80/
       ├──────────────────────────────────────────►  Casper
       │                                             (gera interface HTML)
       │◄── HTML ──────────────────────────────────
       │
       ▼
  Resposta final (HTML do Casper) + headers X-MAGI-Trace
```

## Pontos-chave:

   - Os containers se comunicam internamente pela rede `magi-net` — não precisa mapear portas dos serviços individuais para o host.
   - Se um serviço falhar, o `MAGI` faz retry automático (3 tentativas com 2s de intervalo) e retorna o erro com o trace de onde falhou.
   - O dashboard em `http://localhost:9090` permite executar o pipeline direto do navegador e mostra o HTML final do Casper num iframe.
   - O header `X-MAGI-Trace` na resposta contém o `JSON` com status e tempo de cada etapa.