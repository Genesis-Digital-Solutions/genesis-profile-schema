"""
agent_owner.py — o RESPONSÁVEL pelos agentes de uma frente (passo 13B do épico «Agente colega», 17 Dez 2026).

PORQUÊ
──────
O catálogo de agentes (uma ficha por frente: o que sabe fazer, que regras o limitam, que identidade tem, em que estado
está) precisa de dizer QUEM responde por cada agente do lado do cliente — a pessoa a quem se pergunta «porque é que o
agente fez isto?» e que decide desligá-lo. Pede-o qualquer cliente
regulado (supervisão humana do lado de quem usa o sistema). Não existia em lado nenhum do perfil.

DECISÕES (Bruno, 17 Dez 2026)
─────────────────────────────
- Vive em `compliance.agent_owner`, por frente: é um facto do CLIENTE (como os `data_subject_rights`), editável por ele
  no GAIBO (`client_write`; o `compliance` não está no chão do GAIBO). Nunca sugerido pela IA (é uma pessoa).
- Texto livre — nome, função e um contacto opcional —, não uma referência a um membro da equipa: a equipa do core é
  opcional e os utilizadores do GAIBO não são membros dela.
- `None`/ausente = sem responsável indicado (o catálogo di-lo). Numa Partilhada, a frente sem nome herda o do
  principal; numa Separada não herda (o catálogo resolve-o pelas camadas, não pelo fundido).

VALIDAÇÃO
─────────
Textos curtos, sem caracteres de controlo nem invisíveis (o valor aparece em ecrãs, no JSON exportado e no GAIBO). O
contacto, quando há, é um email, um endereço https ou um telefone — outra coisa é recusada à entrada (um campo novo, sem
valores antigos na frota a partir).
"""

from __future__ import annotations

import re
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator, model_validator

NAME_MAX = 120
ROLE_MAX = 120
CONTACT_MAX = 200

_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2066-\u2069\ufeff]")
#: Email simples: parte local só com letras, dígitos e `._%+-`; domínio que acaba em letras.
_EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9-]{1,63})*"
                       r"\.[A-Za-z]{2,63}")
#: Endereço https com site (`https:///contactos` não leva a lado nenhum), sem credenciais (`@`), sem query nem
#: fragmento (`?`, `#`): o valor sai no catálogo e na exportação. O ecrã do Studio e o core têm a mesma expressão.
_HTTPS_RE = re.compile(r"https://(?=.{3,190}$)[^\s<>\"'`@?#/\\:]+(?::[0-9]{1,5})?"
                       r"(?:/[^\s<>\"'`@?#\\]*)?")
_PHONE_RE = re.compile(r"\+?[0-9][0-9 ()-]{5,24}")


def _clean(v: Any, field: str, limit: int) -> str:
    if v is None:
        return ""
    if not isinstance(v, str):
        raise ValueError(f"compliance.agent_owner.{field}: tem de ser texto")
    s = v.strip()
    if _CONTROL_RE.search(s):
        raise ValueError(f"compliance.agent_owner.{field}: caracteres de controlo ou invisíveis não são aceites")
    if len(s) > limit:
        raise ValueError(f"compliance.agent_owner.{field}: até {limit} caracteres")
    return s


def contact_kind(value: str) -> str:
    """`email` | `url` | `phone` | `""` (vazio). Uma forma desconhecida devolve `""` (o validador já a recusou)."""
    s = (value or "").strip()
    if not s:
        return ""
    if _EMAIL_RE.fullmatch(s):
        return "email"
    if _HTTPS_RE.fullmatch(s):
        return "url"
    if _PHONE_RE.fullmatch(s) and sum(ch.isdigit() for ch in s) >= 6:
        return "phone"
    return ""


class ProfileAgentOwner(BaseModel):
    """Quem responde pelos agentes desta frente, do lado do cliente.

    `extra="allow"` (revisão de 17 Dez 2026): uma chave que nasça aqui numa versão futura não pode fazer um core com
    este pin recusar o save do perfil inteiro; quem lê usa só as três (`owner_of`, o catálogo do core)."""
    model_config = ConfigDict(extra="allow")

    name: str = ""
    role: str = ""
    contact: str = ""

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, v: Any) -> str:
        return _clean(v, "name", NAME_MAX)

    @field_validator("role", mode="before")
    @classmethod
    def _role(cls, v: Any) -> str:
        return _clean(v, "role", ROLE_MAX)

    @field_validator("contact", mode="before")
    @classmethod
    def _contact(cls, v: Any) -> str:
        s = _clean(v, "contact", CONTACT_MAX)
        if s and not contact_kind(s):
            raise ValueError("compliance.agent_owner.contact: um email, um endereço https:// com site (sem credenciais nem "
                             "parâmetros) ou um telefone")
        return s

    @model_validator(mode="after")
    def _nome_obrigatorio(self) -> "ProfileAgentOwner":
        # Função ou contacto sem nome contava como «sem responsável» no catálogo, em silêncio.
        if not self.name and (self.role or self.contact):
            raise ValueError("compliance.agent_owner.name: indicar o nome de quem responde (há função ou contacto)")
        return self


def owner_of(compliance: Any) -> dict:
    """O responsável de UM `compliance` (camada ou perfil) como dict limpo, ou `{}` sem nome indicado. Tolerante
    (lê blobs gravados: `null`, lixo de versões antigas → `{}`) — nunca levanta."""
    raw = compliance.get("agent_owner") if isinstance(compliance, dict) else None
    if not isinstance(raw, dict):
        return {}
    try:
        got = ProfileAgentOwner.model_validate(raw)
    except Exception:  # noqa: BLE001 — um valor ilegível conta como «sem responsável», nunca rebenta quem lê
        return {}
    if not got.name:
        return {}
    return {"name": got.name, "role": got.role, "contact": got.contact}
