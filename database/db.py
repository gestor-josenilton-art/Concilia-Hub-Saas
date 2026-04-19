from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from typing import Any, Iterator

from config.settings import settings


@contextmanager
def get_connection() -> Iterator[sqlite3.Connection]:
    settings.db_path.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(settings.db_path)
    connection.row_factory = sqlite3.Row
    connection.execute('PRAGMA foreign_keys = ON')
    try:
        yield connection
        connection.commit()
    finally:
        connection.close()


def _rows_to_dicts(rows: list[Any]) -> list[dict[str, Any]]:
    return [dict(row) for row in rows]


def fetch_all(sql: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with get_connection() as connection:
        return _rows_to_dicts(connection.execute(sql, params).fetchall())


def fetch_one(sql: str, params: tuple[Any, ...] = ()) -> dict[str, Any] | None:
    with get_connection() as connection:
        row = connection.execute(sql, params).fetchone()
        return dict(row) if row else None


def execute(sql: str, params: tuple[Any, ...] = ()) -> None:
    with get_connection() as connection:
        connection.execute(sql, params)


def executemany(sql: str, rows: list[tuple[Any, ...]]) -> None:
    with get_connection() as connection:
        connection.executemany(sql, rows)


def insert_and_get_id(sql: str, params: tuple[Any, ...]) -> int:
    with get_connection() as connection:
        cursor = connection.execute(sql, params)
        return int(cursor.lastrowid)


def _json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False)


def _json_loads(value: Any, fallback: Any) -> Any:
    if not value:
        return fallback
    try:
        return json.loads(value)
    except json.JSONDecodeError:
        return fallback


def init_db() -> None:
    with get_connection() as connection:
        connection.executescript(
            '''
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                full_name TEXT NOT NULL,
                email TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                is_admin INTEGER NOT NULL DEFAULT 0,
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS organizations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                slug TEXT NOT NULL UNIQUE,
                tax_id TEXT NOT NULL DEFAULT '',
                plan TEXT NOT NULL DEFAULT 'profissional',
                status TEXT NOT NULL DEFAULT 'ativo',
                created_by_user_id INTEGER,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (created_by_user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS memberships (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                organization_id INTEGER NOT NULL,
                role TEXT NOT NULL DEFAULT 'operador',
                allowed_modules TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(user_id, organization_id),
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS sessions (
                token TEXT PRIMARY KEY,
                user_id INTEGER NOT NULL,
                organization_id INTEGER NOT NULL,
                expires_at TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
                FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS counterparties (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization_id INTEGER NOT NULL,
                entity_type TEXT NOT NULL,
                name TEXT NOT NULL,
                tax_id TEXT NOT NULL DEFAULT '',
                notes TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS ledger_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization_id INTEGER NOT NULL,
                entry_date TEXT NOT NULL,
                amount REAL NOT NULL,
                entry_type TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                reference_name TEXT NOT NULL DEFAULT '',
                tax_id TEXT NOT NULL DEFAULT '',
                document_number TEXT NOT NULL DEFAULT '',
                source_module TEXT NOT NULL DEFAULT 'livro_razao',
                status TEXT NOT NULL DEFAULT 'aberto',
                raw_payload TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS statement_uploads (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization_id INTEGER NOT NULL,
                filename TEXT NOT NULL,
                source_format TEXT NOT NULL,
                raw_path TEXT NOT NULL,
                record_count INTEGER NOT NULL DEFAULT 0,
                imported_by_user_id INTEGER NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE,
                FOREIGN KEY (imported_by_user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS statement_entries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization_id INTEGER NOT NULL,
                upload_id INTEGER NOT NULL,
                entry_date TEXT NOT NULL,
                amount REAL NOT NULL,
                direction TEXT NOT NULL,
                description TEXT NOT NULL DEFAULT '',
                counterparty_name TEXT NOT NULL DEFAULT '',
                tax_id TEXT NOT NULL DEFAULT '',
                document_number TEXT NOT NULL DEFAULT '',
                balance REAL NOT NULL DEFAULT 0,
                raw_payload TEXT NOT NULL DEFAULT '{}',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE,
                FOREIGN KEY (upload_id) REFERENCES statement_uploads(id) ON DELETE CASCADE
            );

            CREATE TABLE IF NOT EXISTS reconciliation_runs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization_id INTEGER NOT NULL,
                upload_id INTEGER NOT NULL,
                created_by_user_id INTEGER NOT NULL,
                summary_json TEXT NOT NULL,
                output_json_path TEXT NOT NULL DEFAULT '',
                output_csv_path TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE,
                FOREIGN KEY (upload_id) REFERENCES statement_uploads(id) ON DELETE CASCADE,
                FOREIGN KEY (created_by_user_id) REFERENCES users(id)
            );

            CREATE TABLE IF NOT EXISTS reconciliations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id INTEGER NOT NULL,
                statement_entry_id INTEGER,
                ledger_entry_id INTEGER,
                match_score REAL NOT NULL DEFAULT 0,
                match_reason TEXT NOT NULL DEFAULT '',
                status TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (run_id) REFERENCES reconciliation_runs(id) ON DELETE CASCADE,
                FOREIGN KEY (statement_entry_id) REFERENCES statement_entries(id) ON DELETE SET NULL,
                FOREIGN KEY (ledger_entry_id) REFERENCES ledger_entries(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS reconciliation_overrides (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization_id INTEGER NOT NULL,
                statement_entry_id INTEGER NOT NULL,
                ledger_entry_id INTEGER NOT NULL,
                created_by_user_id INTEGER NOT NULL,
                note TEXT NOT NULL DEFAULT '',
                is_active INTEGER NOT NULL DEFAULT 1,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(statement_entry_id),
                UNIQUE(ledger_entry_id),
                FOREIGN KEY (organization_id) REFERENCES organizations(id) ON DELETE CASCADE,
                FOREIGN KEY (statement_entry_id) REFERENCES statement_entries(id) ON DELETE CASCADE,
                FOREIGN KEY (ledger_entry_id) REFERENCES ledger_entries(id) ON DELETE CASCADE,
                FOREIGN KEY (created_by_user_id) REFERENCES users(id) ON DELETE CASCADE
            );
            '''
        )


def count_users() -> int:
    row = fetch_one('SELECT COUNT(*) AS total FROM users')
    return int(row['total']) if row else 0


def create_initial_admin(*, full_name: str, email: str, password_hash: str, organization_name: str, organization_slug: str, tax_id: str, plan: str) -> tuple[int, int]:
    user_id = insert_and_get_id(
        'INSERT INTO users (full_name, email, password_hash, is_admin) VALUES (?, ?, ?, 1)',
        (full_name.strip(), email.strip().lower(), password_hash),
    )
    organization_id = create_organization(
        name=organization_name,
        slug=organization_slug,
        tax_id=tax_id,
        plan=plan or settings.default_plan,
        created_by_user_id=user_id,
        owner_user_id=user_id,
        role='admin',
        allowed_modules=settings.default_modules,
    )
    return user_id, organization_id


def create_user(*, full_name: str, email: str, password_hash: str, is_admin: bool) -> int:
    return insert_and_get_id(
        'INSERT INTO users (full_name, email, password_hash, is_admin) VALUES (?, ?, ?, ?)',
        (full_name.strip(), email.strip().lower(), password_hash, 1 if is_admin else 0),
    )


def list_users() -> list[dict[str, Any]]:
    return fetch_all('SELECT id, full_name, email, is_admin, is_active, created_at FROM users ORDER BY full_name')


def get_user_by_email(email: str) -> dict[str, Any] | None:
    return fetch_one('SELECT * FROM users WHERE email = ?', (email.strip().lower(),))


def get_user(user_id: int) -> dict[str, Any] | None:
    return fetch_one('SELECT * FROM users WHERE id = ?', (user_id,))


def create_organization(*, name: str, slug: str, tax_id: str, plan: str, created_by_user_id: int | None, owner_user_id: int | None = None, role: str = 'operador', allowed_modules: list[str] | None = None) -> int:
    organization_id = insert_and_get_id(
        'INSERT INTO organizations (name, slug, tax_id, plan, created_by_user_id) VALUES (?, ?, ?, ?, ?)',
        (name.strip(), slug.strip().lower(), tax_id.strip(), plan or settings.default_plan, created_by_user_id),
    )
    if owner_user_id:
        assign_user_to_organization(owner_user_id, organization_id, role=role, allowed_modules=allowed_modules or settings.default_modules)
    return organization_id


def list_organizations() -> list[dict[str, Any]]:
    return fetch_all('SELECT * FROM organizations ORDER BY name')


def get_organization(organization_id: int) -> dict[str, Any] | None:
    return fetch_one('SELECT * FROM organizations WHERE id = ?', (organization_id,))


def assign_user_to_organization(user_id: int, organization_id: int, *, role: str, allowed_modules: list[str]) -> None:
    execute(
        '''
        INSERT INTO memberships (user_id, organization_id, role, allowed_modules)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(user_id, organization_id)
        DO UPDATE SET role = excluded.role, allowed_modules = excluded.allowed_modules
        ''',
        (user_id, organization_id, role, _json_dumps(sorted(set(allowed_modules)))),
    )


def list_memberships() -> list[dict[str, Any]]:
    rows = fetch_all(
        '''
        SELECT m.id, u.full_name, u.email, o.name AS organization_name, m.role, m.allowed_modules, m.created_at
        FROM memberships m
        JOIN users u ON u.id = m.user_id
        JOIN organizations o ON o.id = m.organization_id
        ORDER BY u.full_name, o.name
        '''
    )
    for row in rows:
        row['allowed_modules'] = _json_loads(row.get('allowed_modules'), [])
    return rows


def list_user_organizations(user_id: int) -> list[dict[str, Any]]:
    rows = fetch_all(
        '''
        SELECT o.*, m.role, m.allowed_modules
        FROM memberships m
        JOIN organizations o ON o.id = m.organization_id
        WHERE m.user_id = ?
        ORDER BY o.name
        ''',
        (user_id,),
    )
    for row in rows:
        row['allowed_modules'] = _json_loads(row.get('allowed_modules'), [])
    return rows


def user_has_organization(user_id: int, organization_id: int) -> bool:
    row = fetch_one('SELECT 1 AS ok FROM memberships WHERE user_id = ? AND organization_id = ?', (user_id, organization_id))
    return bool(row)


def create_session(token: str, user_id: int, organization_id: int, expires_at: str) -> None:
    execute('INSERT INTO sessions (token, user_id, organization_id, expires_at) VALUES (?, ?, ?, ?)', (token, user_id, organization_id, expires_at))


def get_session(token: str) -> dict[str, Any] | None:
    row = fetch_one(
        '''
        SELECT s.token, s.user_id, s.organization_id, s.expires_at,
               u.full_name, u.email, u.is_admin, u.is_active,
               o.name AS organization_name, o.slug AS organization_slug, o.plan,
               m.role, m.allowed_modules
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        JOIN organizations o ON o.id = s.organization_id
        JOIN memberships m ON m.user_id = s.user_id AND m.organization_id = s.organization_id
        WHERE s.token = ?
        ''',
        (token,),
    )
    if not row:
        return None
    try:
        expires_at = datetime.fromisoformat(str(row['expires_at']))
    except ValueError:
        delete_session(token)
        return None
    if expires_at < datetime.now(timezone.utc):
        delete_session(token)
        return None
    row['allowed_modules'] = _json_loads(row.get('allowed_modules'), [])
    return row


def delete_session(token: str) -> None:
    execute('DELETE FROM sessions WHERE token = ?', (token,))


def switch_session_organization(token: str, organization_id: int) -> None:
    execute('UPDATE sessions SET organization_id = ? WHERE token = ?', (organization_id, token))


def create_counterparty(organization_id: int, *, entity_type: str, name: str, tax_id: str, notes: str) -> int:
    return insert_and_get_id(
        'INSERT INTO counterparties (organization_id, entity_type, name, tax_id, notes) VALUES (?, ?, ?, ?, ?)',
        (organization_id, entity_type, name.strip(), tax_id.strip(), notes.strip()),
    )


def list_counterparties(organization_id: int) -> list[dict[str, Any]]:
    return fetch_all('SELECT * FROM counterparties WHERE organization_id = ? ORDER BY entity_type, name', (organization_id,))


def create_ledger_entry(organization_id: int, payload: dict[str, Any]) -> int:
    return insert_and_get_id(
        '''
        INSERT INTO ledger_entries (
            organization_id, entry_date, amount, entry_type, description, reference_name,
            tax_id, document_number, source_module, status, raw_payload
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        (
            organization_id,
            payload['entry_date'],
            payload['amount'],
            payload['entry_type'],
            payload.get('description', ''),
            payload.get('reference_name', ''),
            payload.get('tax_id', ''),
            payload.get('document_number', ''),
            payload.get('source_module', 'livro_razao'),
            payload.get('status', 'aberto'),
            _json_dumps(payload.get('raw_payload', {})),
        ),
    )


def bulk_create_ledger_entries(organization_id: int, payloads: list[dict[str, Any]]) -> int:
    if not payloads:
        return 0
    rows = [
        (
            organization_id,
            payload['entry_date'],
            payload['amount'],
            payload['entry_type'],
            payload.get('description', ''),
            payload.get('reference_name', ''),
            payload.get('tax_id', ''),
            payload.get('document_number', ''),
            payload.get('source_module', 'livro_razao'),
            payload.get('status', 'aberto'),
            _json_dumps(payload.get('raw_payload', {})),
        )
        for payload in payloads
    ]
    executemany(
        '''
        INSERT INTO ledger_entries (
            organization_id, entry_date, amount, entry_type, description, reference_name,
            tax_id, document_number, source_module, status, raw_payload
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        rows,
    )
    return len(rows)


def list_ledger_entries(organization_id: int, limit: int = 200) -> list[dict[str, Any]]:
    return fetch_all('SELECT * FROM ledger_entries WHERE organization_id = ? ORDER BY entry_date DESC, id DESC LIMIT ?', (organization_id, limit))


def create_statement_upload(organization_id: int, *, filename: str, source_format: str, raw_path: str, record_count: int, imported_by_user_id: int) -> int:
    return insert_and_get_id(
        '''
        INSERT INTO statement_uploads (organization_id, filename, source_format, raw_path, record_count, imported_by_user_id)
        VALUES (?, ?, ?, ?, ?, ?)
        ''',
        (organization_id, filename, source_format, raw_path, record_count, imported_by_user_id),
    )


def bulk_create_statement_entries(organization_id: int, upload_id: int, payloads: list[dict[str, Any]]) -> int:
    if not payloads:
        return 0
    rows = [
        (
            organization_id,
            upload_id,
            payload['entry_date'],
            payload['amount'],
            payload['direction'],
            payload.get('description', ''),
            payload.get('counterparty_name', ''),
            payload.get('tax_id', ''),
            payload.get('document_number', ''),
            payload.get('balance', 0.0),
            _json_dumps(payload.get('raw_payload', {})),
        )
        for payload in payloads
    ]
    executemany(
        '''
        INSERT INTO statement_entries (
            organization_id, upload_id, entry_date, amount, direction, description,
            counterparty_name, tax_id, document_number, balance, raw_payload
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        ''',
        rows,
    )
    return len(rows)


def list_statement_uploads(organization_id: int) -> list[dict[str, Any]]:
    return fetch_all('SELECT * FROM statement_uploads WHERE organization_id = ? ORDER BY created_at DESC, id DESC', (organization_id,))


def get_statement_upload(upload_id: int) -> dict[str, Any] | None:
    return fetch_one('SELECT * FROM statement_uploads WHERE id = ?', (upload_id,))


def list_statement_entries(organization_id: int, upload_id: int | None = None, limit: int = 250) -> list[dict[str, Any]]:
    if upload_id:
        return fetch_all(
            'SELECT * FROM statement_entries WHERE organization_id = ? AND upload_id = ? ORDER BY entry_date DESC, id DESC LIMIT ?',
            (organization_id, upload_id, limit),
        )
    return fetch_all('SELECT * FROM statement_entries WHERE organization_id = ? ORDER BY entry_date DESC, id DESC LIMIT ?', (organization_id, limit))


def get_latest_statement_upload(organization_id: int) -> dict[str, Any] | None:
    return fetch_one('SELECT * FROM statement_uploads WHERE organization_id = ? ORDER BY created_at DESC, id DESC LIMIT 1', (organization_id,))


def create_reconciliation_run(organization_id: int, *, upload_id: int, created_by_user_id: int, summary: dict[str, Any], output_json_path: str, output_csv_path: str) -> int:
    return insert_and_get_id(
        '''
        INSERT INTO reconciliation_runs (organization_id, upload_id, created_by_user_id, summary_json, output_json_path, output_csv_path)
        VALUES (?, ?, ?, ?, ?, ?)
        ''',
        (organization_id, upload_id, created_by_user_id, _json_dumps(summary), output_json_path, output_csv_path),
    )


def replace_reconciliations(run_id: int, rows: list[dict[str, Any]]) -> int:
    execute('DELETE FROM reconciliations WHERE run_id = ?', (run_id,))
    if not rows:
        return 0
    executemany(
        'INSERT INTO reconciliations (run_id, statement_entry_id, ledger_entry_id, match_score, match_reason, status) VALUES (?, ?, ?, ?, ?, ?)',
        [
            (run_id, row.get('statement_entry_id'), row.get('ledger_entry_id'), row.get('match_score', 0.0), row.get('match_reason', ''), row.get('status', 'nao_conciliado_extrato'))
            for row in rows
        ],
    )
    return len(rows)


def get_latest_reconciliation_run(organization_id: int) -> dict[str, Any] | None:
    row = fetch_one('SELECT * FROM reconciliation_runs WHERE organization_id = ? ORDER BY created_at DESC, id DESC LIMIT 1', (organization_id,))
    if row:
        row['summary'] = _json_loads(row.get('summary_json'), {})
    return row


def get_reconciliation_run(run_id: int) -> dict[str, Any] | None:
    row = fetch_one('SELECT * FROM reconciliation_runs WHERE id = ?', (run_id,))
    if row:
        row['summary'] = _json_loads(row.get('summary_json'), {})
    return row


def update_reconciliation_run_summary(run_id: int, summary: dict[str, Any], output_json_path: str, output_csv_path: str) -> None:
    execute(
        'UPDATE reconciliation_runs SET summary_json = ?, output_json_path = ?, output_csv_path = ? WHERE id = ?',
        (_json_dumps(summary), output_json_path, output_csv_path, run_id),
    )


def list_reconciliations(run_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        '''
        SELECT r.*, 
               s.entry_date AS statement_date, s.amount AS statement_amount, s.description AS statement_description,
               s.counterparty_name, s.tax_id AS statement_tax_id, s.document_number AS statement_document,
               l.entry_date AS ledger_date, l.amount AS ledger_amount, l.description AS ledger_description,
               l.reference_name, l.tax_id AS ledger_tax_id, l.document_number AS ledger_document, l.entry_type
        FROM reconciliations r
        LEFT JOIN statement_entries s ON s.id = r.statement_entry_id
        LEFT JOIN ledger_entries l ON l.id = r.ledger_entry_id
        WHERE r.run_id = ?
        ORDER BY r.status, r.id
        ''',
        (run_id,),
    )


def get_statement_entry(statement_entry_id: int) -> dict[str, Any] | None:
    return fetch_one('SELECT * FROM statement_entries WHERE id = ?', (statement_entry_id,))


def get_ledger_entry(ledger_entry_id: int) -> dict[str, Any] | None:
    return fetch_one('SELECT * FROM ledger_entries WHERE id = ?', (ledger_entry_id,))


def list_active_reconciliation_overrides(organization_id: int) -> list[dict[str, Any]]:
    return fetch_all(
        '''
        SELECT ro.*, s.entry_date AS statement_date, s.amount AS statement_amount, s.counterparty_name,
               l.entry_date AS ledger_date, l.amount AS ledger_amount, l.reference_name
        FROM reconciliation_overrides ro
        JOIN statement_entries s ON s.id = ro.statement_entry_id
        JOIN ledger_entries l ON l.id = ro.ledger_entry_id
        WHERE ro.organization_id = ? AND ro.is_active = 1
        ORDER BY ro.created_at DESC, ro.id DESC
        ''',
        (organization_id,),
    )


def upsert_reconciliation_override(
    organization_id: int,
    *,
    statement_entry_id: int,
    ledger_entry_id: int,
    created_by_user_id: int,
    note: str,
) -> int:
    execute(
        '''
        DELETE FROM reconciliation_overrides
        WHERE organization_id = ? AND (statement_entry_id = ? OR ledger_entry_id = ?)
        ''',
        (organization_id, statement_entry_id, ledger_entry_id),
    )
    return insert_and_get_id(
        '''
        INSERT INTO reconciliation_overrides (
            organization_id, statement_entry_id, ledger_entry_id, created_by_user_id, note, is_active
        ) VALUES (?, ?, ?, ?, ?, 1)
        ''',
        (organization_id, statement_entry_id, ledger_entry_id, created_by_user_id, note.strip()),
    )
