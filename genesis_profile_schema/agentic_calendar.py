"""
genesis_profile_schema/agentic_calendar.py — `agentic.calendar` (v0.1.207, passo 10 do épico «Agente colega», fase F3;
decisões D1, D3, D4 e D6 do Bruno, 8 Dez 2026): a AGENDA com que o agente propõe horários e marca reuniões.

  calendar: {
    provider: "mcp",               # D1: MCP primeiro; "graph" (Microsoft 365) chega na F4
    server: "crm",                 # o servidor MCP com o papel `roles.calendar` (`mcp_roles_calendar.py`)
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

Ausente = sem agenda (o de hoje): o campo `slot` não se propõe e o agente não marca. A janela não atravessa a
meia-noite (`start` < `end`). Exposição `internal` (a Genesis liga, como as conversas de qualificação).
"""

from __future__ import annotations

import re
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator, model_validator

CALENDAR_PROVIDERS = ("mcp",)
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

    provider: Literal["mcp"] = "mcp"
    server: str = Field(..., min_length=1, max_length=50)
    hours: AgenticCalendarHours = Field(default_factory=AgenticCalendarHours)
    # StrictInt: «60.0» ou «"60"» seriam aceites aqui e recusados pelo core e pelo Studio (a agenda calava-se no core).
    duration_minutes: StrictInt = Field(default=60, ge=15, le=240)
    slots: StrictInt = Field(default=3, ge=2, le=5)
    lookahead_days: StrictInt = Field(default=10, ge=1, le=30)
    min_notice_hours: StrictInt = Field(default=24, ge=1, le=168)

    @field_validator("server", mode="before")
    @classmethod
    def _server(cls, v):
        s = str(v or "").strip() if isinstance(v, str) else v
        if not isinstance(s, str) or not SERVER_RE.fullmatch(s):
            raise ValueError("server: o nome de um servidor MCP do perfil (letras sem acentos, algarismos, «_», «.» "
                             "e «-»)")
        return s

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


__all__ = ["AgenticCalendar", "AgenticCalendarHours", "CALENDAR_PROVIDERS", "calendar_of", "SERVER_RE"]
