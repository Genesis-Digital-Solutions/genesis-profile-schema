"""
mcp_server.py — o assistente do cliente SERVIDO por MCP (passo 13 do épico «Agente colega», 19 Dez 2026).

PORQUÊ
──────
O Claude, o ChatGPT, o Copilot Studio e o M365 Copilot (e os sistemas do cliente) chamam o assistente do cliente como
uma ferramenta, com o login de cada pessoa e todas as regras do chat (regras das ações, aprovações, registo). É o
contrário do bloco `mcp`, onde o assistente é CLIENTE de servidores MCP de outros.

PORQUE NÃO `mcp.server`
───────────────────────
O core lê o bloco `mcp` com um modelo `extra="forbid"` (`MCPGlobalConfig`): uma chave nova lá dentro fazia um core
anterior — e os forks — recusarem a configuração MCP INTEIRA do cliente, em silêncio. Por isso é um bloco de topo seu.

DECISÕES (Bruno, 18–19 Dez 2026)
────────────────────────────────
- Login: o Entra do cliente é o servidor de autorização (perfil OAuth 2.1 `oauth21/2026-08`); o core só valida o
  token. `app_id` é o Application ID da app «MCP» própria do cliente (tokens v2, Application ID URI = o endereço MCP),
  que o Studio cria — nunca a app do chat web (essa emite tokens v1 que o chat usa).
- Só os clientes MCP listados em `clients` entram: o `azp` do token tem de ser o `app_id` de um cliente ligado. O
  `id` do cliente é o que fica no registo das ações (`via` = `mcp:<id>`, cadeia v5).
- Por frente: `enabled` e `tools` leem-se na frente (`/mcp` = principal, `/mcp/<slug>` = a frente); `app_id` e
  `clients` só no perfil PRINCIPAL (uma app por deployment do core).
- Nada nasce ligado: ausente/`null`/`enabled: false` = sem servidor MCP (o de hoje).

Segredos: nenhum. Os identificadores das apps do Entra não são segredos (vão em claro em qualquer token).
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

#: Application ID (GUID) de uma app do Entra.
GUID_RE = re.compile(r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}")
#: Id curto de um cliente MCP — o mesmo alfabeto da parte de `via` (`action_ledger.VIA_RE`).
CLIENT_ID_RE = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,30}[a-z0-9])?")
CLIENT_LABEL_MAX = 60
MAX_CLIENTS = 20
#: O scope que a app MCP publica e que o token tem de trazer (`scp`). Fixo: o Studio cria a app com ele.
SCOPE = "mcp.access"

#: Tipos de cliente que o Studio conhece (para os passos de configuração e os textos); `other` = qualquer outro.
CLIENT_KINDS = ("claude", "chatgpt", "copilot_studio", "m365_copilot", "vscode", "other")
ClientKind = Literal["claude", "chatgpt", "copilot_studio", "m365_copilot", "vscode", "other"]

#: Categorias Unicode recusadas num nome: controlo, formato (invisíveis, bidi, hífen suave, etiquetas), substitutos,
#: uso privado e separadores de linha/parágrafo — o nome aparece em registos e ecrãs (revisão de 19 Dez 2026: a lista
#: de intervalos deixava passar U+2060–2064, U+00AD, U+061C, U+180E e as etiquetas U+E0000–E007F).
_HIDDEN_CATEGORIES = ("Cc", "Cf", "Cs", "Co", "Zl", "Zp")
_NIL_GUID = "00000000-0000-0000-0000-000000000000"


def _has_hidden(s: str) -> bool:
    return any(unicodedata.category(ch) in _HIDDEN_CATEGORIES for ch in s)


def _guid(v: Any, what: str) -> Optional[str]:
    if v is None:
        return None
    if not isinstance(v, str):
        raise ValueError(f"{what}: tem de ser texto")
    s = v.strip().lower()
    if not GUID_RE.fullmatch(s) or s == _NIL_GUID:
        raise ValueError(f"{what}: Application ID do Entra (GUID, 8-4-4-4-12)")
    return s


class ProfileMcpServerClient(BaseModel):
    """Uma aplicação autorizada a chamar o assistente por MCP (o `azp` do token)."""
    model_config = ConfigDict(extra="allow")

    id: str
    label: str = ""
    kind: ClientKind = "other"
    app_id: str
    enabled: StrictBool = True

    @field_validator("id")
    @classmethod
    def _id(cls, v: Any) -> str:
        if not isinstance(v, str) or not CLIENT_ID_RE.fullmatch(v):
            raise ValueError("mcpServer.clients.id: minúsculas, dígitos e «-», 1 a 32 (fica no registo como mcp:<id>)")
        return v

    @field_validator("label", mode="before")
    @classmethod
    def _label(cls, v: Any) -> str:
        if v is None:                       # um `null` gravado ao limpar o campo não parte o save
            return ""
        if not isinstance(v, str):
            raise ValueError("mcpServer.clients.label: tem de ser texto")
        s = v.strip()
        if _has_hidden(s):
            raise ValueError("mcpServer.clients.label: caracteres de controlo ou invisíveis não são aceites")
        if len(s) > CLIENT_LABEL_MAX:
            raise ValueError(f"mcpServer.clients.label: até {CLIENT_LABEL_MAX} caracteres")
        return s

    @field_validator("app_id", mode="before")
    @classmethod
    def _app_id(cls, v: Any) -> str:
        out = _guid(v, "mcpServer.clients.app_id")
        if out is None:
            raise ValueError("mcpServer.clients.app_id: obrigatório")
        return out


class ProfileMcpServerTools(BaseModel):
    """Que ferramentas o assistente oferece por MCP. Nunca ferramentas cruas do ERP: só as de alto nível."""
    model_config = ConfigDict(extra="allow")

    # Perguntar ao assistente — o mesmo pipeline do chat (regras, aprovações, registo).
    ask_assistant: StrictBool = True
    # Ver o estado de um pedido feito por MCP (ação à espera de aprovação, aprovada, executada…).
    request_status: StrictBool = True
    # Ler a fila (lista e um item), com as mesmas permissões que a pessoa tem na /fila. Nunca decide.
    queue_read: StrictBool = False


class ProfileMcpServer(BaseModel):
    """`mcpServer` — o assistente servido por MCP. Ausente/`null` = desligado (o de hoje)."""
    model_config = ConfigDict(extra="allow")

    enabled: StrictBool = False
    app_id: Optional[str] = None
    clients: List[ProfileMcpServerClient] = Field(default_factory=list, max_length=MAX_CLIENTS)
    tools: ProfileMcpServerTools = Field(default_factory=ProfileMcpServerTools)

    @field_validator("app_id", mode="before")
    @classmethod
    def _app_id(cls, v: Any) -> Optional[str]:
        return _guid(v, "mcpServer.app_id")

    @field_validator("clients", "tools", mode="before")
    @classmethod
    def _null_is_default(cls, v: Any, info) -> Any:
        """Um `null` gravado (editor ao limpar, GAIBO, cópias antigas) vale a omissão — nunca recusa o perfil."""
        if v is None:
            return [] if info.field_name == "clients" else {}
        return v

    @model_validator(mode="after")
    def _clients_unique(self) -> "ProfileMcpServer":
        ids = [c.id for c in self.clients]
        if len(set(ids)) != len(ids):
            raise ValueError("mcpServer.clients: dois clientes com o mesmo id")
        apps = [c.app_id for c in self.clients]
        if len(set(apps)) != len(apps):
            raise ValueError("mcpServer.clients: duas entradas com o mesmo Application ID")
        if self.app_id and self.app_id in apps:
            raise ValueError("mcpServer.clients: a app MCP do assistente não pode ser também um cliente")
        labels = [c.label.casefold() for c in self.clients if c.label]
        if len(set(labels)) != len(labels):
            raise ValueError("mcpServer.clients: dois clientes com o mesmo nome (confundia os registos)")
        return self


def server_of(profile: Any) -> dict:
    """O bloco `mcpServer` de um perfil gravado, de forma tolerante (`{}` quando falta, é `null` ou não é um dict).
    Quem decide (o core) valida o que precisa; isto só evita rebentar num blob antigo."""
    if not isinstance(profile, dict):
        return {}
    block = profile.get("mcpServer")
    return block if isinstance(block, dict) else {}


__all__ = ["CLIENT_ID_RE", "CLIENT_KINDS", "CLIENT_LABEL_MAX", "GUID_RE", "MAX_CLIENTS", "SCOPE",
           "ProfileMcpServer", "ProfileMcpServerClient", "ProfileMcpServerTools", "server_of"]
