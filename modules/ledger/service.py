from __future__ import annotations

from database.db import bulk_create_ledger_entries, create_ledger_entry, list_ledger_entries
from services.diagnostics import diagnostico_registros
from services.etl import load_records_from_file, normalize_ledger_record
from services.logger import write_log
from services.storage import save_raw_file


def diagnostico_razao(organization_id: int) -> dict[str, object]:
    return diagnostico_registros('razao', list_ledger_entries(organization_id, limit=1000))


def criar_lancamento_manual(organization_id: int, payload: dict[str, object]) -> int:
    entry_id = create_ledger_entry(organization_id, payload)
    write_log('ledger', 'success', 'Lancamento manual criado', context={'organization_id': organization_id, 'entry_id': entry_id})
    return entry_id


def importar_razao(organization_id: int, organization_slug: str, filename: str, content: bytes) -> int:
    raw_path = save_raw_file(organization_slug, 'razao', filename, content)
    normalized = [normalize_ledger_record(row) for row in load_records_from_file(content, filename)]
    normalized = [row for row in normalized if row['entry_date'] and row['amount'] > 0]
    total = bulk_create_ledger_entries(organization_id, normalized)
    write_log('ledger', 'success', 'Livro razao importado', context={'organization_id': organization_id, 'raw_path': raw_path, 'total': total})
    return total


def listar_lancamentos(organization_id: int) -> list[dict[str, object]]:
    return list_ledger_entries(organization_id)
