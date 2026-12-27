"""
module_progress/checks — as regras de «feito» que não cabem em condições declarativas (`GuideDone.check`).

Cada função recebe o `Ctx` e devolve um `Outcome`; a chave é o nome da função. O percurso cita-a pelo nome e o
carregamento (`module_guides`) recusa um nome que não exista aqui.
"""

from __future__ import annotations

from typing import Callable, Dict

from ..model import Ctx, Outcome
from . import assistant, connections, documents, requests

CHECKS: Dict[str, Callable[[Ctx], Outcome]] = {
    **assistant.CHECKS, **connections.CHECKS, **requests.CHECKS, **documents.CHECKS}

if len(CHECKS) != sum(len(m.CHECKS) for m in (assistant, connections, requests, documents)):
    raise RuntimeError("module_progress.checks: duas regras com o mesmo nome")

__all__ = ["CHECKS"]
