from __future__ import annotations

from typing import Any

from auth.security import hash_password
from config.settings import settings
from database.db import assign_user_to_organization, create_user, list_memberships, list_users
from services.diagnostics import diagnostico_registros
from services.logger import write_log


def diagnostico_usuarios() -> dict[str, Any]:
    return diagnostico_registros('usuarios', list_users())


def criar_usuario(full_name: str, email: str, password: str, *, is_admin: bool, organization_id: int | None, role: str, allowed_modules: list[str]) -> int:
    user_id = create_user(
        full_name=full_name,
        email=email,
        password_hash=hash_password(password),
        is_admin=is_admin,
    )
    if organization_id:
        assign_user_to_organization(user_id, organization_id, role=role, allowed_modules=allowed_modules or settings.default_modules)
    write_log('users', 'success', 'Usuario criado', context={'email': email, 'organization_id': organization_id})
    return user_id


def listar_usuarios() -> list[dict[str, Any]]:
    return list_users()


def listar_memberships() -> list[dict[str, Any]]:
    return list_memberships()
