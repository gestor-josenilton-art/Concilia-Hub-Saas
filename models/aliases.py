from __future__ import annotations

FIELD_ALIASES = {
    'valor': ['valor', 'amount', 'vlrdesdob', 'valor_original', 'valororiginal', 'trnamt'],
    'data': ['data', 'date', 'entry_date', 'dtneg', 'dtvenc', 'dhbaixa', 'dtposted'],
    'nome': ['nome', 'name', 'favorecido', 'cliente', 'fornecedor', 'contraparte', 'counterparty_name'],
    'descricao': ['descricao', 'description', 'historico', 'memo', 'detalhe'],
    'cpf_cnpj': ['cpf', 'cnpj', 'cpf_cnpj', 'documento', 'tax_id'],
    'documento': ['documento_numero', 'numero_documento', 'documento', 'fitid', 'checknum', 'referencia'],
    'tipo': ['tipo', 'entry_type', 'natureza', 'direction', 'debito_credito', 'trntype'],
    'saldo': ['saldo', 'balance'],
    'modulo': ['modulo', 'module', 'source_module', 'categoria'],
}
