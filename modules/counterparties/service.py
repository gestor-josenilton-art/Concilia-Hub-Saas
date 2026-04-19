from __future__ import annotations

from typing import Any

from database.db import create_counterparty, list_counterparties
from services.diagnostics import diagnostico_registros
from services.logger import write_log


def diagnostico_contrapartes(organization_id: int) -> dict[str, Any]:
    return diagnostico_registros('contrapartes', list_counterparties(organization_id))


def criar_contraparte(organization_id: int, *, entity_type: str, name: str, tax_id: str, notes: str) -> int:
    counterpart_id = create_counterparty(organization_id, entity_type=entity_type, name=name, tax_id=tax_id, notes=notes)
    write_log('counterparties', 'success', 'Contraparte criada', context={'organization_id': organization_id, 'counterpart_id': counterpart_id})
    return counterpart_id


def listar_contrapartes(organization_id: int) -> list[dict[str, Any]]:
    return list_counterparties(organization_id)
