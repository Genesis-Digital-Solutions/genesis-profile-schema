"""
genesis_profile_schema/queue_team_tools.py — o que a equipa pode fazer num pedido já criado, por fila (v0.1.239; handoff
`schema/oaz/2026-12-27-a5-chaves-fila-comentarios-anexos-modelos`; contrato 514):

  • `comments`        — comentários internos entre colegas (com autor e hora; não se editam nem apagam);
  • `attachments.add` — juntar um ficheiro a um pedido que já existe;
  • `citizenMessages` — escrever a quem fez o pedido, com modelos aprovados;
  • `notifications[].template` — um aviso automático com o texto de um modelo aprovado, em vez de `text`.

Tudo desligado por omissão: sem estas chaves a fila fica como estava. Os limites (tamanhos, número de comentários e de
ficheiros) são do core, nunca do perfil. O catálogo dos modelos também vive no core: aqui só o id. Sem versão aprovada, o
aviso não sai.

`template` só em `TEMPLATE_CHANNELS`: num canal que o core ainda não envia, o aviso ficava gravado e nunca saía. Um canal
novo acrescenta-se à lista quando o core o souber enviar. Um core que não conheça estas chaves ignora-as, por isso o Studio
só as pode gravar num core que anuncie `queue_comments`, `queue_attachments_add` ou `queue_citizen_messages`.
"""

from __future__ import annotations

import re
from typing import Tuple

from pydantic import BaseModel, ConfigDict, StrictBool

#: O id de um modelo do catálogo do core.
TEMPLATE_ID_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,47}")
#: Os canais em que um aviso pode usar um modelo aprovado.
TEMPLATE_CHANNELS: Tuple[str, ...] = ("sms", "email")


class QueueAttachments(BaseModel):
    model_config = ConfigDict(extra="forbid")
    add: StrictBool = False


def check_template(template: str, channel: str) -> None:
    """Recusa (`ValueError`) um id de modelo inválido ou um canal sem modelos. Vazio = o `text` do aviso."""
    if not template:
        return
    if not TEMPLATE_ID_RE.fullmatch(template):
        raise ValueError("o modelo é um id com minúsculas, algarismos, hífen ou sublinhado, até 48 carateres")
    if channel not in TEMPLATE_CHANNELS:
        raise ValueError("um aviso com modelo aprovado só pode sair por SMS ou por email")


__all__ = ["QueueAttachments", "TEMPLATE_CHANNELS", "TEMPLATE_ID_RE", "check_template"]
