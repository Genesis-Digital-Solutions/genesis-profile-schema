"""
genesis_profile_schema/queue_expiry.py — durante quanto tempo se guardam os pedidos concluídos de uma fila, numa entidade
privada (`reviewQueues.<fila>.expiry`, v0.1.240; decisões do Bruno de 28 Dez 2026; parecer
`2026-12-28-prazo-dos-pedidos-da-fila-em-clientes-privados.md`).

No fim do prazo o pedido apaga-se sozinho, com os ficheiros, depois de 45 dias de aviso. Quem escolhe o prazo é o cliente,
responsável pelos dados: não há valor por omissão nem sugerido, e `None` ou ausente quer dizer «por definir» (nada se apaga).

Chave própria, à parte da `conservation` das entidades com o regime arquivístico: com a mesma chave, um engano no tipo de
entidade passava a apagar sozinho o que estava à espera do auto de eliminação.

  • `months`: 6 a 240, a contar do último ato do pedido concluído;
  • `commercial`: o cliente diz que a fila recebe faturas, encomendas ou outros documentos comerciais. Uma fila que grava no
    ERP é-o sempre;
  • `originals_kept`: o cliente confirmou que os originais desses documentos ficam noutro arquivo dele durante o prazo legal
    (Código Comercial, art. 40.º; CIVA, art. 52.º). Sem isto, uma fila comercial não aceita menos de 132 meses: os 10 anos
    são civis, e 120 meses não chegam;
  • `reference`: onde está a indicação do cliente («email de 28/12/2026»), sem dados pessoais.
"""

from __future__ import annotations

import re
from typing import Any, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator

MIN_MONTHS, MAX_MONTHS = 6, 240
#: 10 anos civis completos, a contar de qualquer dia do ano.
LEGAL_MONTHS = 132
REFERENCE_MAX = 120
#: Sem email nem nove algarismos seguidos (um NIF ou um telefone).
_PRIVATE_RE = re.compile(r"@|(?:[0-9][ .-]?){9}")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u2028\u2029]")

NEEDS_CONFIRMATION = "originals_not_confirmed"
CONFIRMATION_TEXT = ("esta fila pode receber faturas, encomendas ou outros documentos comerciais, que em regra se guardam 10 anos: "
                     f"confirme que os originais ficam noutro arquivo da entidade, ou indique pelo menos {LEGAL_MONTHS} meses")


class QueueExpiry(BaseModel):
    model_config = ConfigDict(extra="forbid")
    months: StrictInt = Field(ge=MIN_MONTHS, le=MAX_MONTHS)
    commercial: StrictBool = False
    originals_kept: StrictBool = False
    reference: str = Field(default="", max_length=REFERENCE_MAX)

    @field_validator("reference")
    @classmethod
    def _no_people(cls, v: str) -> str:
        if _CONTROL_RE.search(v) or _PRIVATE_RE.search(v):
            raise ValueError("a referência não pode ter emails, telefones, números de contribuinte nem quebras de linha")
        return v.strip()


def is_commercial(queue: Any) -> bool:
    """A fila recebe documentos comerciais? Grava no ERP, ou o cliente di-lo. `queue` = o bloco da fila, em dicionário."""
    q = queue if isinstance(queue, Mapping) else {}
    exp = q.get("expiry") if isinstance(q.get("expiry"), Mapping) else {}
    return bool(q.get("onValidate")) or exp.get("commercial") is True


def problem(queue: Any) -> Optional[str]:
    """Porque o prazo desta fila não se pode aplicar: `NEEDS_CONFIRMATION` ou None. O core pergunta outra vez antes de apagar."""
    exp = queue.get("expiry") if isinstance(queue, Mapping) else None
    if not isinstance(exp, Mapping) or not is_commercial(queue) or exp.get("originals_kept") is True:
        return None
    months = exp.get("months")
    return None if isinstance(months, int) and not isinstance(months, bool) and months >= LEGAL_MONTHS else NEEDS_CONFIRMATION


def months_of(queue: Any) -> Optional[int]:
    """O prazo que vale, lido em bruto, ou None: sem prazo, fora da regra ou por confirmar, nada se apaga."""
    exp = queue.get("expiry") if isinstance(queue, Mapping) else None
    months = exp.get("months") if isinstance(exp, Mapping) else None
    if isinstance(months, bool) or not isinstance(months, int) or not MIN_MONTHS <= months <= MAX_MONTHS or problem(queue):
        return None
    return months


__all__ = ["CONFIRMATION_TEXT", "LEGAL_MONTHS", "MAX_MONTHS", "MIN_MONTHS", "NEEDS_CONFIRMATION", "QueueExpiry", "REFERENCE_MAX", "is_commercial",
           "months_of", "problem"]
