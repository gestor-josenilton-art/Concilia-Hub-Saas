## Titulo do Bloco
Objetivo: registrar e importar o livro razao financeiro.
Entradas: CSV ou lancamento manual com valor, data e documento.
Saidas: contas a receber e pagar normalizadas.
Efeitos colaterais: grava ledger_entries e logs.
Como testar: importar CSV do razao com debitos e creditos.
Onde corrigir: `modules/ledger/service.py`.
