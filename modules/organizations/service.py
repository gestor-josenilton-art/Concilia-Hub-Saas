from __future__ import annotations

from typing import Any

from config.settings import settings
from database.db import create_organization, list_organizations
from services.diagnostics import diagnostico_registros
from services.logger import write_log


def diagnostico_empresas() -> dict[str, Any]:
    return diagnostico_registros('empresas', list_organizations())


def criar_empresa(name: str, slug: str, tax_id: str, *, plan: str, created_by_user_id: int, owner_user_id: int | None) -> int:
    organization_id = create_organization(
        name=name,
        slug=slug,
        tax_id=tax_id,
        plan=plan or settings.default_plan,
        created_by_user_id=created_by_user_id,
        owner_user_id=owner_user_id,
        role='admin',
        allowed_modules=settings.default_modules,
    )
    write_log('organizations', 'success', 'Empresa criada', context={'slug': slug, 'organization_id': organization_id})
    return organization_id


def listar_empresas() -> list[dict[str, Any]]:
    return list_organizations()
