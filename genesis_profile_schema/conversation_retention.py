"""
genesis_profile_schema/conversation_retention.py — como se lê o prazo das
conversas (`compliance.retention`), v0.1.194.

R9 do parecer jurídico de 2 Dez 2026 (RGPD art. 5.º, n.º 1, al. e), e art. 13.º,
n.º 2, al. a)), opção A do Bruno:

  • um 0 deixa de querer dizer «sem expiração» por si só. Só há «nunca» quando
    o responsável o escolhe de forma consciente, com
    `conversations_<classe>_never` = true (o prazo em dias é então ignorado);
  • um 0 SEM essa escolha é o default antigo (até à v0.1.193 o default dos
    autenticados era 0, e o save grava os defaults) e lê-se como
    `LEGACY_ZERO_AUTHENTICATED_DAYS` (365) nos autenticados — a margem dos 7
    clientes que tinham «nunca» por herança, igual aos 15 que já estavam a 365;
    nos anónimos (nenhum perfil tinha 0) lê-se como o default;
  • clientes novos: 180 nas duas classes.

O genai-core e o Studio fazem a mesma conta em código próprio (funcionam sem o
pin) e têm um teste que a compara com este módulo quando o pacote o tem. O
contrato está no `CONTRATOS_ENTRE_REPOS.md`.
"""

from __future__ import annotations

from typing import Any, Dict, Optional

DEFAULT_ANONYMOUS_DAYS = 180
DEFAULT_AUTHENTICATED_DAYS = 180
#: Como se lê um 0 gravado nos autenticados SEM `conversations_authenticated_never`.
LEGACY_ZERO_AUTHENTICATED_DAYS = 365

ANONYMOUS_DAYS = "conversations_anonymous_days"
AUTHENTICATED_DAYS = "conversations_authenticated_days"
ANONYMOUS_NEVER = "conversations_anonymous_never"
AUTHENTICATED_NEVER = "conversations_authenticated_never"


def coerce_days(value: Any) -> Optional[int]:
    """int ≥ 0, ou None quando o valor não presta (ausente, vazio, bool,
    negativo, não numérico, infinito). Igual ao `_coerce_days` do core."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str):
        value = value.strip()
        if not value:
            return None
    try:
        days = int(value)
    except (TypeError, ValueError, OverflowError):
        return None
    return days if days >= 0 else None


def _one(ret: Dict[str, Any], key: str, never_key: str, default: int, legacy_zero: int) -> int:
    if ret.get(never_key) is True:
        return 0
    v = coerce_days(ret.get(key))
    if v is None:
        return default
    return legacy_zero if v == 0 else v


def effective_conversation_retention(retention: Any) -> Dict[str, int]:
    """`{"anonymous_days", "authenticated_days"}` efetivos de um bloco
    `compliance.retention` CRU (dict). 0 = nunca, e só com `*_never` true.
    Ausente ou inválido → o default; 0 sem a escolha → o valor de transição.
    Nunca levanta."""
    ret = retention if isinstance(retention, dict) else {}
    return {
        "anonymous_days": _one(ret, ANONYMOUS_DAYS, ANONYMOUS_NEVER,
                               DEFAULT_ANONYMOUS_DAYS, DEFAULT_ANONYMOUS_DAYS),
        "authenticated_days": _one(ret, AUTHENTICATED_DAYS, AUTHENTICATED_NEVER,
                                   DEFAULT_AUTHENTICATED_DAYS, LEGACY_ZERO_AUTHENTICATED_DAYS),
    }
