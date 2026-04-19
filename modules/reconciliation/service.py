from __future__ import annotations

from datetime import datetime

from database.db import (
    create_reconciliation_run,
    get_latest_reconciliation_run,
    get_latest_statement_upload,
    get_statement_entry,
    get_ledger_entry,
    list_active_reconciliation_overrides,
    list_ledger_entries,
    list_reconciliations,
    list_statement_entries,
    replace_reconciliations,
    upsert_reconciliation_override,
)
from services.diagnostics import diagnostico_registros
from services.logger import write_log
from services.reconciliation_engine import reconcile
from services.storage import save_csv_output, save_json_output


def executar_conciliacao(organization_id: int, organization_slug: str, user_id: int, upload_id: int | None = None) -> dict[str, object]:
    upload = {'id': upload_id} if upload_id else get_latest_statement_upload(organization_id)
    if not upload:
        raise ValueError('Nenhum extrato foi importado para esta empresa.')

    statements = list_statement_entries(organization_id, upload_id=int(upload['id']), limit=5000)
    ledgers = list_ledger_entries(organization_id, limit=5000)
    manual_pairs = list_active_reconciliation_overrides(organization_id)
    results, summary = reconcile(statements, ledgers, manual_pairs=manual_pairs)

    timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    report_payload = {'summary': summary, 'results': results}
    output_json_path = save_json_output(organization_slug, f'conciliacao-{timestamp}.json', report_payload)
    output_csv_path = save_csv_output(organization_slug, f'conciliacao-{timestamp}.csv', results)

    run_id = create_reconciliation_run(
        organization_id,
        upload_id=int(upload['id']),
        created_by_user_id=user_id,
        summary=summary,
        output_json_path=output_json_path,
        output_csv_path=output_csv_path,
    )
    replace_reconciliations(run_id, results)
    write_log('reconciliation', 'success', 'Conciliacao executada', context={'organization_id': organization_id, 'run_id': run_id, 'summary': summary})
    latest = get_latest_reconciliation_run(organization_id) or {'id': run_id, 'summary': summary}
    latest['rows'] = list_reconciliations(run_id)
    return latest


def obter_ultimo_relatorio(organization_id: int) -> dict[str, object] | None:
    run = get_latest_reconciliation_run(organization_id)
    if run:
        run['rows'] = list_reconciliations(int(run['id']))
        run['manual_pairs'] = list_active_reconciliation_overrides(organization_id)
    return run


def diagnostico_conciliacao(organization_id: int) -> dict[str, object]:
    run = obter_ultimo_relatorio(organization_id)
    rows = run.get('rows', []) if run else []
    return diagnostico_registros('conciliacao', rows)


def registrar_conciliacao_manual(
    organization_id: int,
    organization_slug: str,
    user_id: int,
    *,
    statement_entry_id: int,
    ledger_entry_id: int,
    note: str,
) -> dict[str, object]:
    statement_entry = get_statement_entry(statement_entry_id)
    ledger_entry = get_ledger_entry(ledger_entry_id)
    if not statement_entry or int(statement_entry['organization_id']) != organization_id:
        raise ValueError('Lancamento do extrato nao encontrado para esta empresa.')
    if not ledger_entry or int(ledger_entry['organization_id']) != organization_id:
        raise ValueError('Lancamento do livro razao nao encontrado para esta empresa.')

    upsert_reconciliation_override(
        organization_id,
        statement_entry_id=statement_entry_id,
        ledger_entry_id=ledger_entry_id,
        created_by_user_id=user_id,
        note=note,
    )
    write_log(
        'reconciliation',
        'success',
        'Conciliacao manual registrada',
        context={
            'organization_id': organization_id,
            'statement_entry_id': statement_entry_id,
            'ledger_entry_id': ledger_entry_id,
        },
    )
    return executar_conciliacao(organization_id, organization_slug, user_id, upload_id=int(statement_entry['upload_id']))
