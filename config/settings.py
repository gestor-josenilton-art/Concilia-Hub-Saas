from __future__ import annotations

import os
import sqlite3
import tempfile
from pathlib import Path


def _resolve_db_path(base_dir: Path, data_dir: Path | None = None) -> Path:
    configured = os.environ.get('CONCILIA_DB_PATH')
    if configured:
        return Path(configured)

    if data_dir is not None:
        candidate = Path(data_dir) / 'processed' / 'concilia_hub.db'
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(candidate) as connection:
                connection.execute('CREATE TABLE IF NOT EXISTS __healthcheck (id INTEGER PRIMARY KEY)')
                connection.commit()
            return candidate
        except sqlite3.Error:
            pass

    candidates = [
        base_dir / 'data' / 'processed' / 'concilia_hub.db',
        Path(tempfile.gettempdir()) / 'concilia_hub' / 'concilia_hub.db',
        Path(os.environ.get('LOCALAPPDATA', str(base_dir))) / 'concilia_hub' / 'concilia_hub.db',
    ]
    for candidate in candidates:
        try:
            candidate.parent.mkdir(parents=True, exist_ok=True)
            with sqlite3.connect(candidate) as connection:
                connection.execute('CREATE TABLE IF NOT EXISTS __healthcheck (id INTEGER PRIMARY KEY)')
                connection.commit()
            return candidate
        except sqlite3.Error:
            continue
    return candidates[-1]


class Settings:
    def __init__(self) -> None:
        self.base_dir = Path(__file__).resolve().parent.parent
        self.app_name = 'Concilia Hub SaaS'
        self.session_cookie = 'concilia_session'
        self.session_minutes = int(os.environ.get('SESSION_MINUTES', '480'))
        self.host = os.environ.get('HOST', '127.0.0.1')
        self.port = int(os.environ.get('PORT', '8000'))
        self.upload_limit_mb = int(os.environ.get('UPLOAD_LIMIT_MB', '8'))
        self.cookie_secure = os.environ.get('COOKIE_SECURE', '0') == '1'
        self.default_plan = 'profissional'
        self.data_root = Path(os.environ.get('CONCILIA_DATA_DIR', self.base_dir / 'data'))
        self.db_path_override = os.environ.get('CONCILIA_DB_PATH', '').strip()
        self.default_modules = [
            'dashboard',
            'counterparties',
            'ledger',
            'statements',
            'reconciliation',
            'reports',
            'diagnostics',
        ]
        self.app_dir = self.base_dir / 'app'
        self.modules_dir = self.base_dir / 'modules'
        self.services_dir = self.base_dir / 'services'
        self.auth_dir = self.base_dir / 'auth'
        self.database_dir = self.base_dir / 'database'
        self.ui_dir = self.base_dir / 'ui'
        self.data_dir = self.data_root
        self.raw_dir = self.data_dir / 'raw'
        self.processed_dir = self.data_dir / 'processed'
        self.output_dir = self.data_dir / 'output'
        self.models_dir = self.base_dir / 'models'
        self.logs_dir = self.data_dir / 'logs'
        self.config_dir = self.base_dir / 'config'
        self.static_dir = self.ui_dir / 'static'
        self.db_path = Path(self.db_path_override) if self.db_path_override else _resolve_db_path(self.base_dir, self.data_root)


settings = Settings()


def ensure_directories() -> None:
    for directory in [
        settings.app_dir,
        settings.modules_dir,
        settings.services_dir,
        settings.auth_dir,
        settings.database_dir,
        settings.ui_dir,
        settings.data_dir,
        settings.raw_dir,
        settings.processed_dir,
        settings.output_dir,
        settings.models_dir,
        settings.logs_dir,
        settings.config_dir,
        settings.static_dir,
        settings.db_path.parent,
    ]:
        directory.mkdir(parents=True, exist_ok=True)
