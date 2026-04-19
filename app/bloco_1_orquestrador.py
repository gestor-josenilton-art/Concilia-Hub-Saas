from __future__ import annotations

from config.settings import ensure_directories, settings
from database.db import init_db
from ui.web import run_server


def run() -> None:
    ensure_directories()
    init_db()
    run_server(settings.host, settings.port)
