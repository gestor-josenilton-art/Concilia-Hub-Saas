## Titulo do Bloco
Objetivo: conciliar extrato e livro razao por regras de score.
Entradas: transacoes do extrato e razao do tenant.
Saidas: conciliados, nao conciliados e relatorios.
Efeitos colaterais: grava reconciliation_runs, reconciliations e outputs.
Como testar: executar conciliacao apos importar dados.
Onde corrigir: `modules/reconciliation/service.py`.
