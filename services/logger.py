from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config.settings import settings


def write_log(service: str, status: str, message: str, *, error: str | None = None, context: dict[str, Any] | None = None) -> None:
    payload: dict[str, Any] = {
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'status': status,
        'message': message,
    }
    if error:
        payload['error'] = error
    if context:
        payload['context'] = context

    log_path = Path(settings.logs_dir) / f'{service}.log'
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with log_path.open('a', encoding='utf-8') as handler:
        handler.write(json.dumps(payload, ensure_ascii=True) + '\n')
