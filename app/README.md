## Titulo do Bloco
Objetivo: orquestrar configuracoes globais, paths, banco e inicializacao.
Entradas: host, porta, sessao e dependencias internas.
Saidas: servidor HTTP pronto para atender o SaaS.
Efeitos colaterais: garante pastas, inicializa schema e sobe o servidor.
Como testar: executar `python app.py`.
Onde corrigir: `app/bloco_1_orquestrador.py`.
