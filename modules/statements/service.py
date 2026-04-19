from __future__ import annotations

from pathlib import Path

from database.db import bulk_create_statement_entries, create_statement_upload, get_latest_statement_upload, list_statement_entries, list_statement_uploads
from services.diagnostics import diagnostico_registros
from services.etl import load_records_from_file, normalize_statement_record
from services.logger import write_log
from services.storage import save_raw_file


def diagnostico_extratos(organization_id: int, upload_id: int | None = None) -> dict[str, object]:
    return diagnostico_registros('extratos', list_statement_entries(organization_id, upload_id=upload_id, limit=1000))


def importar_extrato(organization_id: int, organization_slug: str, user_id: int, filename: str, content: bytes) -> tuple[int, int]:
    raw_path = save_raw_file(organization_slug, 'extratos', filename, content)
    records = load_records_from_file(content, filename)
    normalized = [normalize_statement_record(row) for row in records]
    normalized = [row for row in normalized if row['entry_date'] and row['amount'] > 0]
    upload_id = create_statement_upload(
        organization_id,
        filename=filename,
        source_format=Path(filename).suffix.lower().replace('.', '') or 'csv',
        raw_path=raw_path,
        record_count=len(normalized),
        imported_by_user_id=user_id,
    )
    total = bulk_create_statement_entries(organization_id, upload_id, normalized)
    write_log('statements', 'success', 'Extrato importado', context={'organization_id': organization_id, 'upload_id': upload_id, 'total': total})
    return upload_id, total


def listar_uploads(organization_id: int) -> list[dict[str, object]]:
    return list_statement_uploads(organization_id)


def listar_movimentos(organization_id: int, upload_id: int | None = None) -> list[dict[str, object]]:
    return list_statement_entries(organization_id, upload_id=upload_id)


def obter_ultimo_upload(organization_id: int) -> dict[str, object] | None:
    return get_latest_statement_upload(organization_id)
