"""
genesis_profile_schema/tool_doc_verification_applicants.py — `tools.config.verify_documents.coherence.applicants`: o que tem de estar
registado para comparar entre si os documentos de uma CANDIDATURA a um apoio, e o interruptor (v0.1.231, 25 Dez 2026; parecer
`2026-12-25-coerencia-candidaturas-e-urbanisticos`, R1, R6 e R24).

Os documentos são de quem se candidata e quem os compara é a entidade que decide. Por isso só se liga com todos os registos: sem este bloco
completo o genai-core trata a opção como desligada (`tools/doc_verification/jobs/coherence_applicant_terms.py`). Só vale num aviso em que
se candidatam pessoas coletivas; isso declara-o o esquema no core, nunca o perfil.

  * enabled: liga a comparação. É DESTE bloco, e não o `coherence.enabled` dos concursos, que aqui não conta: assim o que é um ato do cliente
    viaja, tranca-se e retira-se inteiro. Desligado por omissão;
  * instruction_*: a instrução escrita do cliente (quem, quando, referência);
  * notice_*: o texto de informação publicado para os requerentes (onde, quando, quem confirmou);
  * impact_reviewed_on: a data da avaliação de impacto sobre a proteção de dados, revista com esta opção;
  * applies_from: comparam-se as candidaturas APRESENTADAS desde esta data. Pode ser futura;
  * criterion: porque é essa a data, por palavras. A mesma regra para todas as candidaturas do aviso (igualdade).
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any

from pydantic import BaseModel, ConfigDict, StrictBool, field_validator

from .doc_verification_dossier import SafeTerm, SafeText

__all__ = ["CoherenceApplicants"]


class CoherenceApplicants(BaseModel):
    """`coherence.applicants` — ver o docstring do módulo. Todos os registos são obrigatórios."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False
    instruction_by: SafeTerm
    instruction_on: date
    instruction_ref: SafeText
    notice_where: SafeText
    notice_on: date
    notice_confirmed_by: SafeTerm
    impact_reviewed_on: date
    applies_from: date
    criterion: SafeText

    @field_validator("instruction_on", "notice_on", "impact_reviewed_on", "applies_from", mode="before")
    @classmethod
    def _only_a_day(cls, value: Any) -> Any:
        """O perfil guarda o que chega: um número ou uma data com hora validavam, e o core, que só lê AAAA-MM-DD, tratava a opção como desligada."""
        if isinstance(value, str) and re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value) or type(value) is date:
            return value
        raise ValueError("usa uma data na forma AAAA-MM-DD")

    @field_validator("instruction_on", "notice_on", "impact_reviewed_on")
    @classmethod
    def _already_done(cls, value: date) -> date:
        """Um registo é de uma coisa feita. A folga de um dia é a diferença entre Lisboa e UTC."""
        if value > datetime.now(timezone.utc).date() + timedelta(days=1):
            raise ValueError("esta data não pode ser futura")
        return value
