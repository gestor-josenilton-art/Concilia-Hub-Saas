from __future__ import annotations

import importlib.util
from pathlib import Path

BOOTSTRAP_PATH = Path(__file__).resolve().parent / 'app' / 'bloco_1_orquestrador.py'
spec = importlib.util.spec_from_file_location('concilia_bootstrap', BOOTSTRAP_PATH)
if spec is None or spec.loader is None:
    raise RuntimeError('Nao foi possivel carregar o bloco orquestrador da aplicacao.')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)

if __name__ == '__main__':
    module.run()
