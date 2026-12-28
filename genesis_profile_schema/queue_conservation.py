"""
genesis_profile_schema/queue_conservation.py — quanto tempo se conservam os pedidos de uma fila, e o que se faz depois
(`reviewQueues.<fila>.conservation`, v0.1.239; decisões do Bruno de 28 Dez 2026; parecer
`2026-12-28-destino-final-dos-pedidos-da-fila.md`).

Só para entidades com o regime arquivístico ligado, onde um pedido é um documento de arquivo (Portaria 112/2023). Os
dados são os da tabela de seleção e indica-os o serviço de arquivo da entidade: ninguém os escolhe nem os adivinha, por
isso não há valor por omissão e `None` ou ausente quer dizer «por definir», nunca «sem prazo».

  • `single`: todos os pedidos da fila são da mesma classe. Exige classe, prazo em anos, de onde conta e destino final;
  • `mixed`: a fila mistura classes. A classe é a de cada pedido e o serviço de arquivo indica-a um a um.

`count_from: other` = o prazo não conta da conclusão do pedido (por exemplo, do fim de uma licença), e o produto não
conhece a data. Nem ele, nem o destino `C` (conservação permanente) ou `CP` (parcial) deixam eliminar pela fila.
"""

from __future__ import annotations

from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictInt, model_validator

SINGLE, MIXED = "single", "mixed"
FROM_CLOSE, FROM_OTHER = "close", "other"
DISPOSE, KEEP, SAMPLE = "E", "C", "CP"
MAX_YEARS = 100
#: A classe da tabela de seleção: a mesma gramática das séries do Intake.
CLASS_PATTERN = r"^[0-9A-Za-z][0-9A-Za-z./-]{0,39}$"


class QueueConservation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    classes: Literal["single", "mixed"]
    classification: Optional[str] = Field(default=None, pattern=CLASS_PATTERN)
    years: Optional[StrictInt] = Field(default=None, ge=1, le=MAX_YEARS)
    count_from: Optional[Literal["close", "other"]] = None
    destination: Optional[Literal["E", "C", "CP"]] = None

    @model_validator(mode="after")
    def _whole(self):
        given = [v is not None for v in (self.classification, self.years, self.count_from, self.destination)]
        if self.classes == SINGLE and not all(given):
            raise ValueError("indique a classe, o prazo em anos, de onde conta o prazo e o destino final")
        if self.classes == MIXED and any(given):
            raise ValueError("numa fila com várias classes, a classe, o prazo e o destino são os de cada pedido")
        return self


__all__ = ["CLASS_PATTERN", "DISPOSE", "FROM_CLOSE", "FROM_OTHER", "KEEP", "MAX_YEARS", "MIXED", "QueueConservation", "SAMPLE", "SINGLE"]
