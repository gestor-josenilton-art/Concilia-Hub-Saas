from __future__ import annotations

import csv
import json
from datetime import datetime
from pathlib import Path
from typing import Iterable

from config.settings import settings


def _safe_name(value: str) -> str:
    return ''.join(char if char.isalnum() or char in {'-', '_', '.'} else '_' for char in value)[:120] or 'arquivo'


def save_raw_file(organization_slug: str, bucket: str, filename: str, content: bytes) -> str:
    timestamp = datetime.now().strftime('%Y%m%d-%H%M%S')
    target = settings.raw_dir / organization_slug / bucket
    target.mkdir(parents=True, exist_ok=True)
    path = target / f'{timestamp}-{_safe_name(filename)}'
    path.write_bytes(content)
    return str(path)


def save_json_output(organization_slug: str, filename: str, payload: dict) -> str:
    target = settings.output_dir / organization_slug
    target.mkdir(parents=True, exist_ok=True)
    path = target / _safe_name(filename)
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
    return str(path)


def save_csv_output(organization_slug: str, filename: str, rows: Iterable[dict]) -> str:
    rows = list(rows)
    target = settings.output_dir / organization_slug
    target.mkdir(parents=True, exist_ok=True)
    path = target / _safe_name(filename)
    if not rows:
        path.write_text('sem_dados\n', encoding='utf-8')
        return str(path)

    fieldnames: list[str] = []
    for row in rows:
        for key in row.keys():
            if key not in fieldnames:
                fieldnames.append(key)

    with path.open('w', encoding='utf-8', newline='') as handler:
        writer = csv.DictWriter(handler, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)
    return str(path)
