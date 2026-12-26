"""
genesis_profile_schema/queue_action_decision.py — o que uma ação de uma fila decide para fora
(`reviewQueues.<fila>.actions[].decision`, v0.1.235, módulo de fluxos).

  favourable | partial | unfavourable   a ação concede, recusa, limita ou impõe algo a quem fez o pedido
  none                                  um passo interno, ou um pedido de elementos: não há resultado a comunicar
  None (ausente)                        por classificar: funciona como antes

Numa entidade que não seja privada (pública ou por confirmar), carregar no botão não é praticar o ato: o resultado de uma ação
que decide só se comunica depois de registada a versão assinada (CPA, arts. 114.º e 151.º; parecer de 25 Dez 2026, T8). Até lá,
quem fez o pedido só sabe que há novidades. Quem classifica é quem configura; o nome do botão não chega para o deduzir.
"""

from __future__ import annotations

from typing import Any, Literal, Optional

QueueActionDecision = Literal["favourable", "partial", "unfavourable", "none"]
#: Os sentidos que têm um resultado a comunicar.
DECIDING = ("favourable", "partial", "unfavourable")


def deciding(value: Any) -> Optional[str]:
    """O sentido de uma ação que decide; None quando não decide, está por classificar ou traz outra coisa."""
    return value if isinstance(value, str) and value in DECIDING else None


__all__ = ["QueueActionDecision", "DECIDING", "deciding"]
