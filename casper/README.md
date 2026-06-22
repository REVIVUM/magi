# Casper
---

##  Estrutura do projeto

```text
casper/
├── Dockerfile
├── docker-compose.yml
├── .env
├── php/
│   └── uploads.ini
├── src/
│   ├── index.php
│   ├── render.php
│   └── assets/
│       └── style.css
```
---
## Como usar

### 1. Subir o container

```bash
git clone https://github.com/REVIVUM/casper.git

cd casper/

docker-compose up -d --build
```

O casper sobe em `http://localhost:8080`.

### 2. Enviar resposta via POST (integração com outros dockers)

```bash
curl -X POST http://localhost:8080 \
  -H "Content-Type: application/json" \
  -d @resposta.json
```

### 3. Enviar via formulário

Acesse `http://localhost:8080` no navegador — aparece um formulário onde pode colar o JSON e clicar em "Renderizar".

---

## Resumo do que o casper faz

| Aspecto	| Detalhe |
|---------|---------| 
| Entrada |	Aceita JSON via `POST application/json` ou formulário HTML  |
| Renderização  |	Converte o JSON do serviço `BALTHASA` em interface web mínima |
| Seções	| Header com badge de severidade, alerta principal (pulsante), resumo clínico, condições identificadas, métricas, ações imediatais, alertas alto/moderado, recomendações com prioridade |
| Design	| Dark theme, tipografia `IBM` Plex, cores de severidade (crítico/vermelho, alto/laranja, moderado/amarelo), sem dependências externas além de Google Fonts |
| Saúde |	Endpoint `/health.php` para healthcheck do Docker|
| Porta |	8080 (mapeada do container porta 80)|

A interface se adapta ao conteúdo do JSON — se faltar uma seção, ela simplesmente não renderiza. Quando você receber um JSON com severidade menor (sem alertas críticos, por exemplo), a interface se ajusta automaticamente.