from __future__ import annotations

import csv
import io
import re
import unicodedata
import zipfile
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

from models.aliases import FIELD_ALIASES

DATE_FORMATS = [
    '%d/%m/%Y',
    '%d/%m/%Y %H:%M:%S',
    '%Y-%m-%d',
    '%Y-%m-%d %H:%M:%S',
    '%d-%m-%Y',
    '%Y%m%d',
    '%Y%m%d%H%M%S',
]


def normalize_key(value: str) -> str:
    normalized = unicodedata.normalize('NFKD', value or '')
    ascii_only = ''.join(char for char in normalized if not unicodedata.combining(char))
    return ''.join(char.lower() if char.isalnum() else '_' for char in ascii_only).strip('_')


def normalize_text(value: Any) -> str:
    if value is None:
        return ''
    text = ' '.join(str(value).strip().split())
    return text[:255]


def normalize_tax_id(value: Any) -> str:
    digits = ''.join(char for char in str(value or '') if char.isdigit())
    if len(digits) in {11, 14}:
        return digits
    return ''


def extract_tax_id(*values: Any) -> str:
    pattern = re.compile(r'(\d{11}|\d{14})')
    for value in values:
        digits = ''.join(char for char in str(value or '') if char.isdigit())
        match = pattern.search(digits)
        if match:
            return match.group(1)
    return ''


def parse_amount(value: Any, default: float = 0.0) -> float:
    if value in (None, ''):
        return default
    text = str(value).strip().replace('R$', '').replace(' ', '')
    if text.count(',') == 1 and text.count('.') >= 1:
        text = text.replace('.', '').replace(',', '.')
    elif text.count(',') == 1 and text.count('.') == 0:
        text = text.replace(',', '.')
    try:
        return float(text)
    except ValueError:
        cleaned = ''.join(char for char in text if char.isdigit() or char in {'.', '-', ','})
        if cleaned.count(',') == 1 and cleaned.count('.') >= 1:
            cleaned = cleaned.replace('.', '').replace(',', '.')
        elif cleaned.count(',') == 1 and cleaned.count('.') == 0:
            cleaned = cleaned.replace(',', '.')
        try:
            return float(cleaned)
        except ValueError:
            return default


def parse_date(value: Any) -> str:
    if value in (None, ''):
        return ''
    if isinstance(value, (int, float)):
        numeric = float(value)
        if 20000 <= numeric <= 60000:
            excel_epoch = datetime(1899, 12, 30)
            return (excel_epoch + timedelta(days=numeric)).date().isoformat()
    text = str(value).strip().replace('T', ' ').replace('Z', '')
    if text.replace('.', '', 1).isdigit():
        numeric = float(text)
        if 20000 <= numeric <= 60000:
            excel_epoch = datetime(1899, 12, 30)
            return (excel_epoch + timedelta(days=numeric)).date().isoformat()
    cleaned = re.sub(r'[^0-9/\-: ]', '', text)
    for pattern in DATE_FORMATS:
        try:
            if pattern == '%Y%m%d':
                return datetime.strptime(''.join(char for char in cleaned if char.isdigit())[:8], pattern).date().isoformat()
            if pattern == '%Y%m%d%H%M%S':
                return datetime.strptime(''.join(char for char in cleaned if char.isdigit())[:14], pattern).date().isoformat()
            return datetime.strptime(cleaned[:19], pattern).date().isoformat()
        except ValueError:
            continue
    return ''


def _choose(row: dict[str, Any], aliases: list[str]) -> Any:
    normalized = {normalize_key(key): value for key, value in row.items()}
    for alias in aliases:
        value = normalized.get(normalize_key(alias))
        if value not in (None, ''):
            return value
    return ''


def _direction_from_type(raw_type: str, amount: float) -> str:
    text = normalize_key(raw_type)
    if text in {'credito', 'credit', 'c', 'cr', 'recebimento'}:
        return 'credito'
    if text in {'debito', 'debit', 'd', 'db', 'pagamento'}:
        return 'debito'
    return 'credito' if amount >= 0 else 'debito'


def load_tabular_bytes(content: bytes, filename: str) -> list[dict[str, Any]]:
    text = content.decode('utf-8-sig', errors='ignore')
    sample = '\n'.join(text.splitlines()[:5]) or 'coluna\nvalor'
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=';,\t|')
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ';' if ';' in sample else ','
    reader = csv.DictReader(io.StringIO(text), delimiter=delimiter)
    return [dict(row) for row in reader if any(str(value or '').strip() for value in row.values())]


def load_ofx_bytes(content: bytes) -> list[dict[str, Any]]:
    text = content.decode('utf-8', errors='ignore')
    blocks = re.findall(r'<STMTTRN>(.*?)</STMTTRN>', text, flags=re.IGNORECASE | re.DOTALL)
    rows: list[dict[str, Any]] = []
    for block in blocks:
        row: dict[str, Any] = {}
        for tag in ['TRNTYPE', 'DTPOSTED', 'TRNAMT', 'FITID', 'CHECKNUM', 'MEMO', 'NAME']:
            match = re.search(fr'<{tag}>([^<\r\n]+)', block, flags=re.IGNORECASE)
            if match:
                row[tag.lower()] = match.group(1).strip()
        if row:
            rows.append(row)
    return rows


def _column_index(cell_reference: str) -> int:
    letters = ''.join(char for char in cell_reference if char.isalpha()).upper()
    index = 0
    for char in letters:
        index = index * 26 + (ord(char) - 64)
    return max(index - 1, 0)


def _xlsx_shared_strings(archive: zipfile.ZipFile) -> list[str]:
    if 'xl/sharedStrings.xml' not in archive.namelist():
        return []
    root = ET.fromstring(archive.read('xl/sharedStrings.xml'))
    values: list[str] = []
    for item in root.findall('.//{*}si'):
        text = ''.join(node.text or '' for node in item.findall('.//{*}t'))
        values.append(text)
    return values


def load_xlsx_bytes(content: bytes) -> list[dict[str, Any]]:
    with zipfile.ZipFile(io.BytesIO(content)) as archive:
        sheet_names = sorted(name for name in archive.namelist() if name.startswith('xl/worksheets/sheet') and name.endswith('.xml'))
        if not sheet_names:
            return []
        shared_strings = _xlsx_shared_strings(archive)
        root = ET.fromstring(archive.read(sheet_names[0]))
        rows: list[list[str]] = []
        for row in root.findall('.//{*}sheetData/{*}row'):
            values: list[str] = []
            for cell in row.findall('{*}c'):
                cell_ref = cell.attrib.get('r', '')
                index = _column_index(cell_ref)
                while len(values) <= index:
                    values.append('')
                cell_type = cell.attrib.get('t')
                value = ''
                if cell_type == 'inlineStr':
                    value = ''.join(node.text or '' for node in cell.findall('.//{*}t'))
                else:
                    raw_value = cell.findtext('{*}v', default='')
                    if cell_type == 's' and raw_value.isdigit():
                        lookup = int(raw_value)
                        value = shared_strings[lookup] if 0 <= lookup < len(shared_strings) else raw_value
                    else:
                        value = raw_value
                values[index] = value
            if any(str(item).strip() for item in values):
                rows.append(values)
    if not rows:
        return []
    headers = [str(value).strip() or f'coluna_{idx + 1}' for idx, value in enumerate(rows[0])]
    records: list[dict[str, Any]] = []
    for row in rows[1:]:
        padded = row + [''] * (len(headers) - len(row))
        record = {headers[idx]: padded[idx] for idx in range(len(headers))}
        if any(str(value).strip() for value in record.values()):
            records.append(record)
    return records


def normalize_statement_record(raw: dict[str, Any]) -> dict[str, Any]:
    raw_amount = parse_amount(_choose(raw, FIELD_ALIASES['valor']))
    raw_type = str(_choose(raw, FIELD_ALIASES['tipo']))
    direction = _direction_from_type(raw_type, raw_amount)
    description = normalize_text(_choose(raw, FIELD_ALIASES['descricao']))
    counterparty_name = normalize_text(_choose(raw, FIELD_ALIASES['nome']) or description)
    tax_id = normalize_tax_id(_choose(raw, FIELD_ALIASES['cpf_cnpj'])) or extract_tax_id(counterparty_name, description)
    return {
        'entry_date': parse_date(_choose(raw, FIELD_ALIASES['data'])),
        'amount': abs(raw_amount),
        'direction': direction,
        'description': description,
        'counterparty_name': counterparty_name,
        'tax_id': tax_id,
        'document_number': normalize_text(_choose(raw, FIELD_ALIASES['documento'])),
        'balance': parse_amount(_choose(raw, FIELD_ALIASES['saldo']), 0.0),
        'raw_payload': raw,
    }


def normalize_ledger_record(raw: dict[str, Any]) -> dict[str, Any]:
    amount = parse_amount(_choose(raw, FIELD_ALIASES['valor']))
    entry_type_raw = str(_choose(raw, FIELD_ALIASES['tipo']))
    entry_type = 'recebimento' if _direction_from_type(entry_type_raw, amount) == 'credito' else 'pagamento'
    description = normalize_text(_choose(raw, FIELD_ALIASES['descricao']))
    reference_name = normalize_text(_choose(raw, FIELD_ALIASES['nome']) or description)
    tax_id = normalize_tax_id(_choose(raw, FIELD_ALIASES['cpf_cnpj'])) or extract_tax_id(reference_name, description)
    return {
        'entry_date': parse_date(_choose(raw, FIELD_ALIASES['data'])),
        'amount': abs(amount),
        'entry_type': entry_type,
        'description': description,
        'reference_name': reference_name,
        'tax_id': tax_id,
        'document_number': normalize_text(_choose(raw, FIELD_ALIASES['documento'])),
        'source_module': normalize_text(_choose(raw, FIELD_ALIASES['modulo']) or 'livro_razao'),
        'status': 'aberto',
        'raw_payload': raw,
    }


def load_records_from_file(content: bytes, filename: str) -> list[dict[str, Any]]:
    suffix = Path(filename).suffix.lower()
    if suffix == '.ofx':
        return load_ofx_bytes(content)
    if suffix in {'.xlsx', '.xlsm'}:
        return load_xlsx_bytes(content)
    return load_tabular_bytes(content, filename)
