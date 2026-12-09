"""
genesis_profile_schema/mcp_roles.py — `mcp.servers[].roles` (v0.1.206, passo 10 do épico «Agente colega», fase F2a;
decisões D7 e D12 do Bruno, 8 Dez 2026): os PAPÉIS que um servidor MCP desempenha para o core.

Um CRM, um sistema de leads ou um adaptador nosso fala MCP com as tools que tiver; o core não conhece os nomes delas.
Em vez de um adaptador REST genérico configurado no perfil (recusado pelo D12 — superfície de ataque e de erro), o perfil
diz, por servidor, QUE TOOL faz o quê e ONDE estão os campos no resultado:

  roles: {
    record: {                      # D7 — ler UM registo (uma lead, um cliente) para o agente o contactar
      tool: "crm_get_lead",        # nome BRUTO da tool (sem o prefixo do servidor); tem de ser uma leitura
      id_param: "lead_id",         # o parâmetro de topo que leva o id do registo
      email_field: "lead.email",   # caminho no resultado (chaves separadas por «.»; um índice numérico entra)
      phone_field: "lead.phone",   # pelo menos um dos dois (email ou telefone)
      name_field: "lead.name"      # opcional: o nome próprio de um texto-modelo aprovado (`channels_templates.py`)
    },
    acting_for_param: "acting_for" # o parâmetro das tools deste servidor que diz POR QUEM se age (passo 8); o core
                                   # trata-o como se o servidor o marcasse com `x-genesis-acting-for` — preenche-o ele,
                                   # o modelo nunca o vê nem escreve; só vale num servidor `trusted`
  }

Com `record`, o agente das tarefas pode contactar `record:<servidor>:<id>`: o core relê o registo por esta tool A CADA
envio (nunca o endereço que o modelo escreveu), só num servidor `trusted_data` (o core recusa noutro), e o endereço
conta como DECLARADO, não provado — aplica-se tudo o que já existe para pessoas de fora (aprovação do 1.º contacto,
opt-out, lista de supressão, horário de contacto, `consent_basis` das rotinas).

Exposição `internal` (a Genesis configura na consola MCP do Studio). Grava-se só com valor (`roles` vazio sai do dump).
⚠️ ORDEM DE ROLLOUT (a do `read_tools`): o `MCPServerConfig` do core é `extra="forbid"` — escrever `roles` SÓ num core
que anuncie `mcp_roles`; sem ela a config MCP INTEIRA do cliente é recusada. As forks não o conhecem.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer, model_validator

# Os padrões e a limpeza vivem em `mcp_roles_common.py` desde a v0.1.207 (sem ciclo com a agenda); os nomes ficam
# exportados daqui como antes (`channels_templates` importa `FIELD_PATH_PATTERN` daqui).
from genesis_profile_schema.mcp_roles_common import (FIELD_PATH_PATTERN, PARAM_NAME_PATTERN,  # noqa: F401
                                                     TOOL_NAME_PATTERN, _limpo, _PARAM_RE, _PATH_RE, _TOOL_RE)
# v0.1.207 (passo 10 F3): a agenda vive em módulo próprio.
from genesis_profile_schema.mcp_roles_calendar import ProfileMCPCalendarRole


class ProfileMCPRecordRole(BaseModel):
    """`roles.record` — a tool que lê UM registo e onde estão o email, o telefone e o nome (ver o topo)."""
    model_config = ConfigDict(extra="forbid")

    tool: str = Field(..., min_length=1, max_length=128)
    id_param: str = Field(..., min_length=1, max_length=64)
    email_field: Optional[str] = None
    phone_field: Optional[str] = None
    name_field: Optional[str] = None

    @field_validator("tool", mode="before")
    @classmethod
    def _tool(cls, v):
        s = _limpo(v, _TOOL_RE, "tool", "nome da tool sem o prefixo: letras sem acentos, algarismos, «_», «.» e «-» "
                                        "(até 128)")
        if s is None:
            raise ValueError("tool: obrigatório")
        return s

    @field_validator("id_param", mode="before")
    @classmethod
    def _id_param(cls, v):
        s = _limpo(v, _PARAM_RE, "id_param", "nome de um parâmetro: letras sem acentos, algarismos, «_» e «-», a "
                                             "começar por letra ou «_» (até 64)")
        if s is None:
            raise ValueError("id_param: obrigatório")
        return s

    @field_validator("email_field", "phone_field", "name_field", mode="before")
    @classmethod
    def _caminho(cls, v, info):
        return _limpo(v, _PATH_RE, info.field_name, "caminho no resultado: chaves separadas por «.» (até 6), cada uma "
                                                    "com letras sem acentos, algarismos, «_» e «-»")

    @model_validator(mode="after")
    def _um_contacto(self):
        if not self.email_field and not self.phone_field:
            raise ValueError("record: diga onde está o email ou o telefone no resultado (pelo menos um)")
        return self

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("email_field", "phone_field", "name_field"):
                if not dados.get(k):
                    dados.pop(k, None)
        return dados


class ProfileMCPRoles(BaseModel):
    """`mcp.servers[].roles` — ver o topo. Vazio = como se não existisse (o dump do servidor omite-o)."""
    model_config = ConfigDict(extra="forbid")

    record: Optional[ProfileMCPRecordRole] = None
    acting_for_param: Optional[str] = None
    # v0.1.207 (passo 10 F3, D1/D3/D12): a agenda — livre/ocupado e criar um evento privado (`mcp_roles_calendar.py`).
    calendar: Optional[ProfileMCPCalendarRole] = None

    @field_validator("acting_for_param", mode="before")
    @classmethod
    def _acting_for(cls, v):
        return _limpo(v, _PARAM_RE, "acting_for_param", "nome de um parâmetro: letras sem acentos, algarismos, «_» e "
                                                        "«-», a começar por letra ou «_» (até 64)")

    @model_validator(mode="after")
    def _id_nao_e_a_pessoa(self):
        # O id do registo vem do modelo (lido no servidor); o `acting_for` é preenchido pelo core e o valor do modelo
        # sai sempre — o mesmo parâmetro nas duas coisas deixava o registo por ler.
        if self.record and self.acting_for_param and self.record.id_param == self.acting_for_param:
            raise ValueError("roles: o parâmetro do id do registo não pode ser o mesmo do «por quem se age»")
        # A agenda é sempre a da pessoa por quem se age, preenchida pelo core: nenhum parâmetro da agenda pode ser esse.
        if self.calendar and self.acting_for_param and self.acting_for_param in self.calendar.params():
            raise ValueError("roles: um parâmetro da agenda não pode ser o mesmo do «por quem se age»")
        return self

    def is_empty(self) -> bool:
        return self.record is None and not self.acting_for_param and self.calendar is None

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            if self.record is None:
                dados.pop("record", None)
            if self.calendar is None:
                dados.pop("calendar", None)
            if not self.acting_for_param:
                dados.pop("acting_for_param", None)
        return dados


def roles_of(server: object) -> Optional[ProfileMCPRoles]:
    """Os papéis de um servidor (modelo, dict ou None), já validados; None se ausentes, vazios ou inválidos."""
    raw = getattr(server, "roles", None) if not isinstance(server, dict) else server.get("roles")
    if raw is None:
        return None
    try:
        roles = raw if isinstance(raw, ProfileMCPRoles) else ProfileMCPRoles.model_validate(raw)
    except Exception:  # noqa: BLE001 — inválido = sem papéis (quem lê falha fechada)
        return None
    return None if roles.is_empty() else roles


__all__ = ["ProfileMCPRoles", "ProfileMCPRecordRole", "ProfileMCPCalendarRole", "roles_of", "TOOL_NAME_PATTERN", "PARAM_NAME_PATTERN",
           "FIELD_PATH_PATTERN"]
