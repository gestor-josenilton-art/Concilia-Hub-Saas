## Titulo do Bloco
Objetivo: importar extratos bancarios CSV ou OFX por tenant.
Entradas: arquivo bruto do banco.
Saidas: transacoes normalizadas para conciliacao.
Efeitos colaterais: grava raw file, uploads e statement_entries.
Como testar: anexar um CSV ou OFX de exemplo.
Onde corrigir: `modules/statements/service.py`.
