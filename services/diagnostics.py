from __future__ import annotations

from collections import defaultdict
from typing import Any

try:
    import pandas as pd
except ImportError:  # pragma: no cover
    pd = None


def diagnostico_registros(nome: str, registros: list[dict[str, Any]]) -> dict[str, Any]:
    if pd is not None:
        dataframe = pd.DataFrame(registros)
        return {
            'modulo': nome,
            'linhas': int(dataframe.shape[0]),
            'colunas': int(dataframe.shape[1]),
            'tipos': {str(col): str(dtype) for col, dtype in dataframe.dtypes.items()},
            'nulos': {str(col): int(dataframe[col].isna().sum()) for col in dataframe.columns},
        }

    if not registros:
        return {
            'modulo': nome,
            'linhas': 0,
            'colunas': 0,
            'tipos': {},
            'nulos': {},
        }

    keys: list[str] = []
    for registro in registros:
        for key in registro.keys():
            if key not in keys:
                keys.append(key)

    tipos: dict[str, set[str]] = defaultdict(set)
    nulos: dict[str, int] = {key: 0 for key in keys}
    for registro in registros:
        for key in keys:
            value = registro.get(key)
            if value in (None, '', []):
                nulos[key] += 1
            else:
                tipos[key].add(type(value).__name__)

    return {
        'modulo': nome,
        'linhas': len(registros),
        'colunas': len(keys),
        'tipos': {key: ', '.join(sorted(values)) or 'desconhecido' for key, values in tipos.items()},
        'nulos': nulos,
    }
