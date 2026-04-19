# Concilia Hub SaaS

Mini ERP SaaS de conciliacao bancaria multi-tenant para empresas contabeis e financeiras.

## O que esta entregue
- autenticacao com senha hasheada em `scrypt`, sessao com expiracao e cookie `HttpOnly`
- painel administrador para criar usuarios, empresas e permissoes por modulo
- empresas isoladas por tenant, com troca de contexto por usuario
- modulos de clientes/fornecedores, livro razao, upload de extratos e conciliacao
- importacao de CSV, OFX e XLSX para extratos; CSV e XLSX para livro razao
- motor de conciliacao por valor, data, nome, CPF/CNPJ, documento e tolerancia contabil
- conciliacao manual assistida com overrides persistentes
- relatorio de conciliados, nao conciliados no extrato e nao conciliados no razao
- logs estruturados em `logs/*.log` e artefatos em `data/raw`, `data/processed` e `data/output`

## Estrutura principal
- `app/bloco_1_orquestrador.py`: inicializacao, paths, banco e servidor
- `auth/`: seguranca e sessao
- `database/`: schema e acesso a dados
- `modules/`: microsservicos de usuarios, empresas, contrapartes, razao, extratos e conciliacao
- `services/`: ETL, reconciliacao, diagnosticos, logs e armazenamento
- `ui/`: servidor HTTP e interface web dark fintech

## Como executar
```bash
python app.py
```
Abra `http://127.0.0.1:8000`.

## Primeiro acesso
1. crie o administrador na tela de setup
2. cadastre a primeira empresa/tenant
3. crie usuarios operacionais e associe-os aos tenants
4. importe clientes/fornecedores, livro razao e extratos
5. execute a conciliacao e consulte os relatarios

## Observacoes
- a importacao do livro razao espera colunas como `valor`, `data`, `nome`, `cpf`, `cnpj`, `documento`, `tipo`, `modulo`
- a importacao de extrato aceita aliases como `VLRDESDOB`, `VALOR_ORIGINAL`, `DTNEG`, `DTVENC`, `DHBAIXA`
- Render e Railway estao preparados em `DEPLOY.md`, `render.yaml`, `railway.toml` e `Procfile`
- Vercel nao e recomendavel para a arquitetura atual sem refatoracao para serverless/WSGI/ASGI
- o deploy publico nao foi feito neste ambiente; o link entregue nesta rodada segue local
