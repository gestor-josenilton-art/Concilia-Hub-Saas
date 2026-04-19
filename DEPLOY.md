# Deploy

## Render
- `render.yaml` esta pronto para subir o servico web.
- Variaveis essenciais: `HOST=0.0.0.0`, `PORT` fornecida pela plataforma.
- Health check: `/health`.
- Banco: SQLite funciona para MVP, mas para producao seria melhor migrar para Postgres.

## Railway
- `railway.toml` e `Procfile` estao prontos.
- Start command: `python app.py`.
- Health check: `/health`.
- Mesmo ponto do banco: SQLite serve para validacao inicial, nao para carga real multi-instancia.

## Vercel
- Esta arquitetura atual usa servidor Python stateful com `ThreadingHTTPServer`.
- Vercel e orientado a funcoes serverless e nao e o alvo certo para esse processo persistente.
- Para Vercel, o correto seria refatorar a aplicacao para WSGI/ASGI/serverless e trocar o armazenamento local por banco externo + storage externo.

## Recomendacao pratica
1. publicar primeiro em Render ou Railway
2. trocar SQLite por Postgres antes de uso comercial real
3. mover `data/raw` e `data/output` para storage externo no deploy publico
