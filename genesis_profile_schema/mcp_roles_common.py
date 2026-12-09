"""
genesis_profile_schema/mcp_roles_common.py — os padrões e a limpeza partilhados pelos papéis de um servidor MCP
(`mcp_roles.py`, v0.1.206; `mcp_roles_calendar.py`, v0.1.207). Módulo próprio para os dois o importarem sem ciclo
(revisão de 9 Dez 2026: importar `mcp_roles_calendar` antes de `mcp_roles` dava `ImportError`). `mcp_roles` continua a
exportar os mesmos nomes.
"""

from __future__ import annotations

import re
from typing import Optional

#: Nome bruto de uma tool MCP (o mesmo critério dos nomes que o core aceita em `read_tools`, mais estrito nos caracteres).
TOOL_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,127}$"
#: Um parâmetro de topo do `inputSchema` (id do registo, `acting_for`).
PARAM_NAME_PATTERN = r"^[A-Za-z_][A-Za-z0-9_-]{0,63}$"
#: Caminho de um campo no resultado: 1 a 6 chaves separadas por «.»; cada chave letras sem acentos, algarismos, «_» e
#: «-» (um índice de lista é só algarismos). Sem `*`, sem filtros, sem expressões: lê-se, nunca se avalia.
FIELD_PATH_PATTERN = r"^[A-Za-z0-9_-]{1,64}(\.[A-Za-z0-9_-]{1,64}){0,5}$"

_TOOL_RE = re.compile(TOOL_NAME_PATTERN, re.ASCII)
_PARAM_RE = re.compile(PARAM_NAME_PATTERN, re.ASCII)
_PATH_RE = re.compile(FIELD_PATH_PATTERN, re.ASCII)


def _limpo(v, padrao: "re.Pattern[str]", campo: str, msg: str) -> Optional[str]:
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError(f"{campo}: tem de ser texto")
    s = v.strip()
    if s == "":
        return None
    if not padrao.fullmatch(s):
        raise ValueError(f"{campo}: {msg}")
    return s


__all__ = ["TOOL_NAME_PATTERN", "PARAM_NAME_PATTERN", "FIELD_PATH_PATTERN"]
