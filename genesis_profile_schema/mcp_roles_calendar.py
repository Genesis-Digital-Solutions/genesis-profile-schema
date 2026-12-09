"""
genesis_profile_schema/mcp_roles_calendar.py — `mcp.servers[].roles.calendar` (v0.1.207, passo 10 do épico «Agente
colega», fase F3; decisões D1, D3, D4 e D12 do Bruno, 8 Dez 2026): a AGENDA que um servidor MCP dá ao core.

Como o `record` (`mcp_roles.py`): o perfil diz QUE TOOL faz o quê e ONDE estão os campos — nunca um adaptador REST
genérico (sem URL, método nem cabeçalhos; `extra="forbid"`).

  calendar: {
    free_busy: {                   # ler SÓ livre/ocupado de uma pessoa num período (parecer de 8 Dez 2026, R9)
      tool: "calendar_free_busy",  # nome BRUTO (sem o prefixo do servidor); tem de ser uma leitura
      start_param: "start",        # parâmetros de topo que levam o início e o fim (ISO 8601 com fuso)
      end_param: "end",
      busy_field: "busy",          # opcional: caminho da LISTA de ocupados no resultado (omissão: busy)
      busy_start: "start",         # opcional: dentro de cada ocupado, onde está o início e o fim (omissão: start/end)
      busy_end: "end"
    },
    create_event: {                # criar UM evento PRIVADO, sem convidados (D3)
      tool: "calendar_create_event",
      start_param: "start", end_param: "end",
      title_param: "title",        # o título: nome da pessoa e uma referência, nada mais
      note_param: "note",          # opcional: a nota «marcada pelo assistente de IA»
      id_field: "event_id"         # opcional: onde está o id do evento no resultado (omissão: event_id)
    }
  }

DE QUEM É A AGENDA. Não há parâmetro de «membro»: é SEMPRE a pessoa por quem a tarefa age, preenchida pelo core no
parâmetro «por quem se age» do servidor (`acting_for_param` ou a marca `x-genesis-acting-for` que o próprio servidor
declare), com a autorização permanente dela que cubra `<servidor>.<tool>` — o modelo nunca escolhe de quem é a agenda, e
revogar a autorização corta o acesso no momento seguinte (R9). Uma tool de agenda sem esse parâmetro não se chama.
Por isso nenhum parâmetro daqui pode ser o «por quem se age».

As tools com papel de agenda são do CORE: o assistente não as vê nem as chama (a marcação passa pelas verificações
do core — horário, hora escolhida pela pessoa, releitura, regras de ação). Exposição `internal`.
⚠️ ORDEM DE ROLLOUT: o `MCPServerConfig` do core é `extra="forbid"` — escrever SÓ num core que anuncie
`calendar_mcp`; sem ela a config MCP INTEIRA do cliente é recusada.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer, model_validator

from genesis_profile_schema.mcp_roles_common import _PARAM_RE, _PATH_RE, _TOOL_RE, _limpo

_MSG_TOOL = "nome da tool sem o prefixo: letras sem acentos, algarismos, «_», «.» e «-» (até 128)"
_MSG_PARAM = "nome de um parâmetro: letras sem acentos, algarismos, «_» e «-», a começar por letra ou «_» (até 64)"
_MSG_PATH = ("caminho no resultado: chaves separadas por «.» (até 6), cada uma com letras sem acentos, algarismos, «_» "
             "e «-»")


def _obrigatorio(v, padrao, campo: str, msg: str) -> str:
    s = _limpo(v, padrao, campo, msg)
    if s is None:
        raise ValueError(f"{campo}: obrigatório")
    return s


def _sem_repetidos(nomes: list, onde: str) -> None:
    vistos = [n for n in nomes if n]
    if len(vistos) != len(set(vistos)):
        raise ValueError(f"{onde}: cada parâmetro tem de ser diferente")


class ProfileMCPFreeBusyRole(BaseModel):
    """`roles.calendar.free_busy` — a tool que dá os ocupados de uma pessoa num período."""
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(..., min_length=1, max_length=128)
    start_param: str = Field(..., min_length=1, max_length=64)
    end_param: str = Field(..., min_length=1, max_length=64)
    busy_field: Optional[str] = None
    busy_start: Optional[str] = None
    busy_end: Optional[str] = None

    @field_validator("tool", mode="before")
    @classmethod
    def _tool(cls, v):
        return _obrigatorio(v, _TOOL_RE, "tool", _MSG_TOOL)

    @field_validator("start_param", "end_param", mode="before")
    @classmethod
    def _param(cls, v, info):
        return _obrigatorio(v, _PARAM_RE, info.field_name, _MSG_PARAM)

    @field_validator("busy_field", "busy_start", "busy_end", mode="before")
    @classmethod
    def _caminho(cls, v, info):
        return _limpo(v, _PATH_RE, info.field_name, _MSG_PATH)

    @model_validator(mode="after")
    def _diferentes(self):
        _sem_repetidos([self.start_param, self.end_param], "free_busy")
        return self

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("busy_field", "busy_start", "busy_end"):
                if not dados.get(k):
                    dados.pop(k, None)
        return dados


class ProfileMCPCreateEventRole(BaseModel):
    """`roles.calendar.create_event` — a tool que cria UM evento privado, sem convidados."""
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(..., min_length=1, max_length=128)
    start_param: str = Field(..., min_length=1, max_length=64)
    end_param: str = Field(..., min_length=1, max_length=64)
    title_param: str = Field(..., min_length=1, max_length=64)
    note_param: Optional[str] = None
    id_field: Optional[str] = None

    @field_validator("tool", mode="before")
    @classmethod
    def _tool(cls, v):
        return _obrigatorio(v, _TOOL_RE, "tool", _MSG_TOOL)

    @field_validator("start_param", "end_param", "title_param", mode="before")
    @classmethod
    def _param(cls, v, info):
        return _obrigatorio(v, _PARAM_RE, info.field_name, _MSG_PARAM)

    @field_validator("note_param", mode="before")
    @classmethod
    def _nota(cls, v):
        return _limpo(v, _PARAM_RE, "note_param", _MSG_PARAM)

    @field_validator("id_field", mode="before")
    @classmethod
    def _caminho(cls, v):
        return _limpo(v, _PATH_RE, "id_field", _MSG_PATH)

    @model_validator(mode="after")
    def _diferentes(self):
        _sem_repetidos([self.start_param, self.end_param, self.title_param, self.note_param], "create_event")
        return self

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("note_param", "id_field"):
                if not dados.get(k):
                    dados.pop(k, None)
        return dados


class ProfileMCPCalendarRole(BaseModel):
    """`roles.calendar` — ver o topo. As duas tools são obrigatórias e diferentes."""
    model_config = ConfigDict(extra="forbid")

    free_busy: ProfileMCPFreeBusyRole
    create_event: ProfileMCPCreateEventRole

    @model_validator(mode="after")
    def _tools_diferentes(self):
        if self.free_busy.tool == self.create_event.tool:
            raise ValueError("calendar: a tool de livre/ocupado e a de criar o evento têm de ser diferentes")
        return self

    def params(self) -> list:
        """Todos os parâmetros que o core preenche (para a recusa do «por quem se age» em `mcp_roles`)."""
        fb, ce = self.free_busy, self.create_event
        return [p for p in (fb.start_param, fb.end_param, ce.start_param, ce.end_param, ce.title_param,
                            ce.note_param) if p]


__all__ = ["ProfileMCPCalendarRole", "ProfileMCPFreeBusyRole", "ProfileMCPCreateEventRole"]
