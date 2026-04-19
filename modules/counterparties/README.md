## Titulo do Bloco
Objetivo: cadastrar clientes e fornecedores por tenant.
Entradas: tipo, nome, CPF/CNPJ e observacoes.
Saidas: contrapartes disponiveis para razao e conciliacao.
Efeitos colaterais: grava counterparties no banco.
Como testar: cadastrar um cliente e um fornecedor.
Onde corrigir: `modules/counterparties/service.py`.
