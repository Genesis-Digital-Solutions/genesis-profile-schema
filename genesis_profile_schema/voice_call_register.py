"""
genesis_profile_schema/voice_call_register.py — `voice.call_register`: o registo de TODAS as chamadas telefónicas
atendidas na inbox dos canais (A-1, Dez 2026; decisão E4 do Bruno; genesis-handoffs PR #20).

Ligado, cada chamada abre um evento no início e fecha-o no fim (core `voice/call_register.py`); um varredor fecha os
que ficam abertos. O evento só leva metadados (canal, id da chamada, frente, hora, impressão do número, duração,
desfecho, ids dos pedidos): nunca o número, a transcrição, um resumo ou um nome.

  * `enabled`     — só `true` liga (StrictBool, como o core: `is True`). DESLIGADO por omissão: na voz seria
                    comportamento novo para toda a frota.
  * `info_queue`  — fila onde fica um item «informativo», já fechado, de uma chamada sem pedido nem transferência.
                    Vazio = não se cria item. O core só o cria numa fila com estados próprios (spec com `states`).
  * `info_status` — o estado FINAL dessa fila em que o item nasce; vazio = o 1.º estado final da spec.

Forma só: que a fila existe e tem estados, e que o estado é final, valida o Studio no save (depende das filas). Um
valor que o core não consiga usar faz o core não criar o item (com um aviso no log), nunca parar a chamada.
Só o Studio edita. Exposição (`exposure.py`): `enabled` é `client_read` — o cliente vê se o registo está ligado
(matéria de DPA, como a captura e a transcrição) — e `info_queue`/`info_status` são `internal`.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, StrictBool, field_validator

from .request_catalog import _CONTROL_RE

MAX_NAME = 80


class ProfileVoiceCallRegister(BaseModel):
    """`voice.call_register` — interruptor do registo das chamadas e a fila do item informativo."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False
    info_queue: str = ""
    info_status: str = ""

    @field_validator("info_queue", "info_status")
    @classmethod
    def _short(cls, v: str) -> str:
        # O core faz `strip()[:80]`: aqui recusa-se em vez de cortar em silêncio.
        if not isinstance(v, str) or v != v.strip() or len(v) > MAX_NAME or _CONTROL_RE.search(v):
            raise ValueError(f"texto sem espaços nas pontas, numa linha, até {MAX_NAME} caracteres")
        return v


__all__ = ["ProfileVoiceCallRegister", "MAX_NAME"]
