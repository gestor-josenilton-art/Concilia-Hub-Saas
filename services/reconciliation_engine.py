from __future__ import annotations

import re
import unicodedata
from datetime import date
from difflib import SequenceMatcher
from typing import Any


AMOUNT_EXACT_TOLERANCE = 0.01
AMOUNT_NEAR_TOLERANCE = 0.10
MIN_AUTO_SCORE = 0.60


def _normalize_text(value: Any) -> str:
    normalized = unicodedata.normalize('NFKD', str(value or '').strip().lower())
    ascii_only = ''.join(char for char in normalized if not unicodedata.combining(char))
    return ' '.join(re.sub(r'[^a-z0-9]+', ' ', ascii_only).split())


def _digits(value: Any) -> str:
    return ''.join(char for char in str(value or '') if char.isdigit())


def _days_between(left: str, right: str) -> int | None:
    if not left or not right:
        return None
    try:
        return abs((date.fromisoformat(left) - date.fromisoformat(right)).days)
    except ValueError:
        return None


def _compatible(statement_direction: str, ledger_type: str) -> bool:
    if statement_direction == 'credito' and ledger_type == 'recebimento':
        return True
    if statement_direction == 'debito' and ledger_type == 'pagamento':
        return True
    return False


def _similarity(left: str, right: str) -> float:
    if not left or not right:
        return 0.0
    return SequenceMatcher(None, left, right).ratio()


def _amount_score(statement_amount: float, ledger_amount: float) -> tuple[float, str] | None:
    amount_diff = abs(statement_amount - ledger_amount)
    if amount_diff <= AMOUNT_EXACT_TOLERANCE:
        return 0.40, 'valor_exato'
    if amount_diff <= AMOUNT_NEAR_TOLERANCE:
        return 0.24, 'valor_proximo'
    return None


def _score(statement_entry: dict[str, Any], ledger_entry: dict[str, Any]) -> tuple[float, str]:
    if not _compatible(str(statement_entry.get('direction', '')), str(ledger_entry.get('entry_type', ''))):
        return 0.0, 'direcao_incompativel'

    amount_tuple = _amount_score(float(statement_entry.get('amount', 0.0)), float(ledger_entry.get('amount', 0.0)))
    if amount_tuple is None:
        return 0.0, 'valor_diferente'

    score, amount_reason = amount_tuple
    reasons = [amount_reason]

    statement_date = str(statement_entry.get('entry_date', ''))
    ledger_date = str(ledger_entry.get('entry_date', ''))
    days_diff = _days_between(statement_date, ledger_date)
    if days_diff == 0:
        score += 0.18
        reasons.append('data_exata')
    elif days_diff is not None and days_diff <= 2:
        score += 0.12
        reasons.append('data_proxima')
    elif days_diff is not None and days_diff <= 5:
        score += 0.07
        reasons.append('data_tolerancia')
    elif days_diff is not None and days_diff > 10:
        score -= 0.08
        reasons.append('data_distante')

    statement_tax = _digits(statement_entry.get('tax_id', ''))
    ledger_tax = _digits(ledger_entry.get('tax_id', ''))
    if statement_tax and ledger_tax:
        if statement_tax == ledger_tax:
            score += 0.22
            reasons.append('cpf_cnpj_exato')
        else:
            score -= 0.12
            reasons.append('cpf_cnpj_divergente')

    statement_doc = _digits(statement_entry.get('document_number', ''))
    ledger_doc = _digits(ledger_entry.get('document_number', ''))
    if statement_doc and ledger_doc:
        if statement_doc == ledger_doc:
            score += 0.15
            reasons.append('documento_exato')
        else:
            score -= 0.08
            reasons.append('documento_divergente')

    statement_name = _normalize_text(statement_entry.get('counterparty_name') or statement_entry.get('description'))
    ledger_name = _normalize_text(ledger_entry.get('reference_name') or ledger_entry.get('description'))
    similarity = _similarity(statement_name, ledger_name)
    if statement_name and ledger_name:
        if statement_name == ledger_name:
            score += 0.18
            reasons.append('nome_exato')
        elif statement_name in ledger_name or ledger_name in statement_name:
            score += 0.13
            reasons.append('nome_contido')
        elif similarity >= 0.84:
            score += 0.12
            reasons.append('nome_muito_proximo')
        elif similarity >= 0.68:
            score += 0.08
            reasons.append('nome_proximo')
        elif similarity >= 0.52:
            score += 0.04
            reasons.append('nome_sugerido')
        else:
            score -= 0.04
            reasons.append('nome_fraco')

    module_name = _normalize_text(ledger_entry.get('source_module', ''))
    if module_name in {'clientes', 'fornecedores', 'contas a receber', 'contas a pagar'}:
        score += 0.02
        reasons.append('origem_modulo')

    return max(score, 0.0), ', '.join(reasons)


def _manual_rows(
    statement_entries: list[dict[str, Any]],
    ledger_entries: list[dict[str, Any]],
    manual_pairs: list[dict[str, Any]] | None,
) -> tuple[list[dict[str, Any]], set[int], set[int]]:
    results: list[dict[str, Any]] = []
    used_statement_ids: set[int] = set()
    used_ledger_ids: set[int] = set()
    if not manual_pairs:
        return results, used_statement_ids, used_ledger_ids

    statements_by_id = {int(row['id']): row for row in statement_entries}
    ledgers_by_id = {int(row['id']): row for row in ledger_entries}
    for pair in manual_pairs:
        statement_id = int(pair['statement_entry_id'])
        ledger_id = int(pair['ledger_entry_id'])
        if statement_id not in statements_by_id or ledger_id not in ledgers_by_id:
            continue
        used_statement_ids.add(statement_id)
        used_ledger_ids.add(ledger_id)
        note = str(pair.get('note') or 'ajuste_manual')
        results.append(
            {
                'statement_entry_id': statement_id,
                'ledger_entry_id': ledger_id,
                'match_score': 1.0,
                'match_reason': f'manual: {note}',
                'status': 'conciliado_manual',
            }
        )
    return results, used_statement_ids, used_ledger_ids


def reconcile(
    statement_entries: list[dict[str, Any]],
    ledger_entries: list[dict[str, Any]],
    *,
    manual_pairs: list[dict[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    results, used_statement_ids, used_ledgers = _manual_rows(statement_entries, ledger_entries, manual_pairs)

    for statement_entry in statement_entries:
        statement_id = int(statement_entry['id'])
        if statement_id in used_statement_ids:
            continue

        best_match: dict[str, Any] | None = None
        best_score = 0.0
        best_reason = 'sem_match'
        for ledger_entry in ledger_entries:
            ledger_id = int(ledger_entry['id'])
            if ledger_id in used_ledgers:
                continue
            score, reason = _score(statement_entry, ledger_entry)
            if score > best_score:
                best_score = score
                best_match = ledger_entry
                best_reason = reason

        if best_match and best_score >= MIN_AUTO_SCORE:
            used_ledgers.add(int(best_match['id']))
            results.append(
                {
                    'statement_entry_id': statement_id,
                    'ledger_entry_id': int(best_match['id']),
                    'match_score': round(best_score, 4),
                    'match_reason': best_reason,
                    'status': 'conciliado',
                }
            )
        else:
            results.append(
                {
                    'statement_entry_id': statement_id,
                    'ledger_entry_id': None,
                    'match_score': round(best_score, 4),
                    'match_reason': best_reason,
                    'status': 'nao_conciliado_extrato',
                }
            )

    for ledger_entry in ledger_entries:
        ledger_id = int(ledger_entry['id'])
        if ledger_id in used_ledgers:
            continue
        results.append(
            {
                'statement_entry_id': None,
                'ledger_entry_id': ledger_id,
                'match_score': 0.0,
                'match_reason': 'sem_correspondencia_no_extrato',
                'status': 'nao_conciliado_razao',
            }
        )

    conciliados = [row for row in results if row['status'] in {'conciliado', 'conciliado_manual'}]
    conciliados_manuais = [row for row in results if row['status'] == 'conciliado_manual']
    nao_extrato = [row for row in results if row['status'] == 'nao_conciliado_extrato']
    nao_razao = [row for row in results if row['status'] == 'nao_conciliado_razao']
    conciliado_ids = {row['statement_entry_id'] for row in conciliados if row['statement_entry_id'] is not None}

    summary = {
        'statement_count': len(statement_entries),
        'ledger_count': len(ledger_entries),
        'conciliado_count': len(conciliados),
        'conciliado_manual_count': len(conciliados_manuais),
        'nao_conciliado_extrato_count': len(nao_extrato),
        'nao_conciliado_razao_count': len(nao_razao),
        'conciliado_amount': round(
            sum(float(entry.get('amount', 0.0)) for entry in statement_entries if int(entry['id']) in conciliado_ids),
            2,
        ),
        'cobertura_percentual': round((len(conciliados) / len(statement_entries) * 100) if statement_entries else 0.0, 2),
    }
    return results, summary
