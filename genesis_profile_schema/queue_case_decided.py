"""
genesis_profile_schema/queue_case_decided.py — uma fila que recebe um pedido quando um caso da Verificação Documental é
decidido (`reviewQueues.<fila>.onCaseDecided`, v0.1.234, módulo de fluxos).

O caso continua a decidir-se só na Verificação Documental; o pedido é o seguimento (validação, ofício, notificação). Leva o
mínimo: a referência do caso, o resultado, quem decidiu e quando, a data-limite legal e a ligação ao caso. Nunca o nome do
requerente, a fundamentação, os documentos nem o que a IA sugeriu. Um caso de acesso restrito e um recrutamento público não
criam pedidos.

Uma fila por frente: com mais do que uma ligada, o core usa a primeira. `None` ou ausente = desligado.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, StrictBool


class QueueCaseDecided(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool = False


__all__ = ["QueueCaseDecided"]
