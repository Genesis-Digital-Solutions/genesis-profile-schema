"""
genesis_profile_schema/agentic_calendar.py — `agentic.calendar` (v0.1.207, passo 10 do épico «Agente colega», fase F3;
decisões D1, D3, D4 e D6 do Bruno, 8 Dez 2026): a AGENDA com que o agente propõe horários e marca reuniões.
Microsoft 365 desde a v0.1.226 (fase F4; decisões D-G1 a D-G3 de 23 Dez 2026).

  calendar: {
    provider: "mcp",               # "mcp" (um servidor com o papel «Agenda») ou "graph" (Microsoft 365)
    server: "crm",                 # só com "mcp": o servidor com o papel `roles.calendar` (`mcp_roles_calendar.py`)
    control_mailbox: "x@y.pt",     # só com "graph": a caixa de controlo (abaixo)
    hours: {start: "09:00", end: "18:00", business_days_only: true},   # horário de trabalho (parecer, R9)
    duration_minutes: 60,          # duração de uma reunião/visita (15–240)
    slots: 3,                      # quantos horários se propõem de cada vez (2–5)
    lookahead_days: 10,            # até quantos dias à frente se procura (1–30)
    min_notice_hours: 24           # antecedência mínima de um horário proposto (1–168)
  }

O que faz (D4): quando o agente de uma tarefa abre uma conversa de qualificação com um formulário que tem um campo de
tipo `slot`, o core lê o livre/ocupado da agenda da pessoa POR QUEM A TAREFA AGE e propõe `slots` horários livres,
DENTRO do horário de trabalho (na hora do cliente, `identity.timezone`; com `business_days_only`, só nos dias úteis do
`calendar` — fins de semana e feriados), com a antecedência mínima. A pessoa escolhe um na conversa (nunca vê a
agenda); a MARCAÇÃO acontece depois, na tarefa, pela ferramenta do core: relê o livre/ocupado, cria o evento PRIVADO
na agenda dessa pessoa, sem convidar ninguém (D3), e nunca no período de descanso (fica à espera da próxima abertura).
A confirmação à pessoa de fora vai por mensagem (`contact.tell`).

`graph` (v0.1.226): a agenda Microsoft 365 da pessoa por quem a tarefa age, pela ligação ao Microsoft 365 do cliente
(as credenciais vivem no ambiente do core, nunca aqui). O acesso dá-se SÓ no Exchange (RBAC for Applications), limitado às
caixas escolhidas, e NUNCA no Entra: as duas permissões somam-se e a do Entra abre todas as caixas. A `control_mailbox` é
uma caixa que fica FORA desse limite: o core confirma, antes de usar a agenda, que o acesso a ela é recusado — se não for,
o limite não existe e a agenda não se usa. As ações são `calendar.free_busy` e `calendar.create_event` (nome de servidor
reservado, `RESERVED_MCP_SERVER_NAMES`), as mesmas no passo do agente, nas regras de ação e nas autorizações. Só num core
que anuncie `calendar_graph`; um anterior recusa o perfil inteiro.

Ausente = sem agenda (o de hoje): o campo `slot` não se propõe e o agente não marca. A janela não atravessa a
meia-noite (`start` < `end`). Exposição `internal` (a Genesis liga, como as conversas de qualificação).
"""

from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import (BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator, model_serializer,
                      model_validator)

CALENDAR_PROVIDERS = ("mcp", "graph")
#: As ações da agenda Microsoft 365 (`provider: "graph"`), do servidor reservado `calendar`.
CALENDAR_SERVER = "calendar"
CALENDAR_ACTIONS = ("calendar.free_busy", "calendar.create_event")
#: O endereço da caixa de controlo: um email simples, sem nome nem espaços.
MAILBOX_RE = re.compile(r"[A-Za-z0-9._%+-]{1,64}@[A-Za-z0-9](?:[A-Za-z0-9-]{0,61}[A-Za-z0-9])?(?:\.[A-Za-z0-9-]{1,63})*"
                        r"\.[A-Za-z]{2,63}", re.ASCII)
_HHMM_RE = re.compile(r"([01][0-9]|2[0-3]):([0-5][0-9])")
#: O mesmo critério dos nomes de servidor MCP que um `record:<servidor>:<id>` aceita.
SERVER_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,49}")


class AgenticCalendarHours(BaseModel):
    """O horário de trabalho em que se propõe e se marca (na hora do cliente)."""
    model_config = ConfigDict(extra="forbid")

    start: str = "09:00"
    end: str = "18:00"
    business_days_only: StrictBool = True

    @field_validator("start", "end")
    @classmethod
    def _hhmm(cls, v: str) -> str:
        s = str(v or "").strip()
        if not _HHMM_RE.fullmatch(s):
            raise ValueError("hora no formato HH:MM (00:00–23:59)")
        return s

    @model_validator(mode="after")
    def _ordem(self):
        if self.start >= self.end:
            raise ValueError("hours: o início tem de ser antes do fim (a janela não atravessa a meia-noite)")
        return self


class AgenticCalendar(BaseModel):
    """`agentic.calendar` — ver o topo."""
    model_config = ConfigDict(extra="forbid")

    provider: Literal["mcp", "graph"] = "mcp"
    # Obrigatório com `mcp`, sem efeito com `graph` (`_fornecedor`).
    server: Optional[str] = Field(default=None, max_length=50)
    # Obrigatória com `graph`, sem efeito com `mcp`.
    control_mailbox: Optional[str] = Field(default=None, max_length=254)
    hours: AgenticCalendarHours = Field(default_factory=AgenticCalendarHours)
    # StrictInt: «60.0» ou «"60"» seriam aceites aqui e recusados pelo core e pelo Studio (a agenda calava-se no core).
    duration_minutes: StrictInt = Field(default=60, ge=15, le=240)
    slots: StrictInt = Field(default=3, ge=2, le=5)
    lookahead_days: StrictInt = Field(default=10, ge=1, le=30)
    min_notice_hours: StrictInt = Field(default=24, ge=1, le=168)

    @field_validator("server", mode="before")
    @classmethod
    def _server(cls, v):
        if v is None:
            return None
        s = str(v or "").strip() if isinstance(v, str) else v
        if not isinstance(s, str) or not SERVER_RE.fullmatch(s):
            raise ValueError("server: o nome de um servidor MCP do perfil (letras sem acentos, algarismos, «_», «.» "
                             "e «-»)")
        return s

    @field_validator("control_mailbox", mode="before")
    @classmethod
    def _control_mailbox(cls, v):
        if v is None:
            return None
        s = v.strip().lower() if isinstance(v, str) else v
        if not isinstance(s, str) or len(s) > 254 or not MAILBOX_RE.fullmatch(s):
            raise ValueError("control_mailbox: o endereço de email de uma caixa do cliente")
        return s

    @model_validator(mode="after")
    def _fornecedor(self):
        """O campo do outro fornecedor sai, não é um erro: uma variante Partilhada que muda de fornecedor herda o do
        principal na fusão das camadas (uma camada não consegue apagar um valor herdado)."""
        if self.provider == "mcp":
            if not self.server:
                raise ValueError("server: obrigatório quando a agenda é um servidor MCP")
            self.control_mailbox = None
        else:
            if not self.control_mailbox:
                raise ValueError("control_mailbox: obrigatória com a agenda Microsoft 365 (uma caixa fora do limite)")
            self.server = None
        return self

    @model_serializer(mode="wrap")
    def _so_o_do_fornecedor(self, handler):
        """Só sai o campo do fornecedor: um core anterior (`extra="forbid"`) recusava o perfil com a chave nova a null."""
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("server", "control_mailbox"):
                if dados.get(k) is None:
                    dados.pop(k, None)
        return dados

    @model_validator(mode="after")
    def _cabe_na_janela(self):
        h = self.hours
        minutos = (int(h.end[:2]) * 60 + int(h.end[3:])) - (int(h.start[:2]) * 60 + int(h.start[3:]))
        if self.duration_minutes > minutos:
            raise ValueError("duration_minutes: a reunião não cabe no horário de trabalho")
        if self.min_notice_hours >= self.lookahead_days * 24:
            # Nunca haveria horário nenhum para propor (revisão de 9 Dez 2026).
            raise ValueError("min_notice_hours: a antecedência mínima tem de ser menor do que os dias à frente")
        return self


def calendar_of(agentic: object) -> Optional[AgenticCalendar]:
    """A agenda de um bloco `agentic` (modelo ou dict), já validada; None se ausente ou inválida."""
    raw = getattr(agentic, "calendar", None) if not isinstance(agentic, dict) else agentic.get("calendar")
    if raw is None:
        return None
    try:
        return raw if isinstance(raw, AgenticCalendar) else AgenticCalendar.model_validate(raw)
    except Exception:  # noqa: BLE001 — inválida = sem agenda (quem lê falha fechada)
        return None


__all__ = ["AgenticCalendar", "AgenticCalendarHours", "CALENDAR_PROVIDERS", "CALENDAR_SERVER", "CALENDAR_ACTIONS",
           "calendar_of", "SERVER_RE", "MAILBOX_RE"]
