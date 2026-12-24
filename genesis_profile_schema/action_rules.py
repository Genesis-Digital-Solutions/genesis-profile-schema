"""
action_rules.py — regras por ação do agente (`actionRules`, v0.1.109, 14 Out 2026).

PORQUÊ
──────
Os bots passaram a AGIR (MCP com SAP/Xero/PHC, `create_ticket`, filas com
escrita no ERP). Até aqui o controlo era uma escolha por cliente
(`mcp.confirm_actions`) e quem confirmava era o próprio utilizador. Este bloco
deixa o cliente dizer, por ação: permitir, confirmar (como hoje), enviar para
aprovação de OUTRA pessoa (F2) ou bloquear — e com limites de valor
(«montante ≤ 500 € → aprovar»).

Pack `CONTEXT_PACK_acoes_regras_aprovacao_registo.md` (decisões D1–D8 e §10.6):
  • fora de `mcp.*` (que é interno: credenciais, `trusted`) — o cliente edita
    este bloco no GAIBO e a Genesis no Studio;
  • `enabled=False` (o default) = comportamento de hoje, byte a byte (D6);
  • os mínimos de segurança vivem no CÓDIGO do core e nenhuma regra os baixa
    (destrutiva nativa sempre confirmada, `never` retirado na v0.1.137, fail-safe
    por nome nas MCP);
  • ganha o mais restritivo: block > approve > confirm > allow;
  • limite que não se consegue avaliar (parâmetro em falta, moeda diferente)
    falha FECHADO — nunca se adivinha um câmbio (semântica do Intake);
  • `log_only`: a regra é avaliada e registada, mas não muda nada — o cliente
    vê o efeito antes de a ligar.

As regras que dependem do RESTO do perfil (fila que existe, servidor `per_user`)
vivem em `action_rules_problems()`, que nunca levanta: devolve problemas com
código estável e quem chama (Studio, backoffice) decide. Um valor mau nunca
impede o perfil de carregar; o core trata uma regra inválida como falha fechada.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Mapping, Optional, Tuple, Union

from pydantic import BaseModel, ConfigDict, Field

from genesis_profile_schema.approval_signature import ActionRulesSignedApproval

# ── Vocabulário ──────────────────────────────────────────────────────────────
MODES: Tuple[str, ...] = ("allow", "confirm", "approve", "block")
OVER_MODES: Tuple[str, ...] = ("confirm", "approve", "block")
OPS: Tuple[str, ...] = ("lte", "lt", "gte", "gt", "eq", "in")
# Ordem de força: ganha o maior.
STRENGTH: Dict[str, int] = {"allow": 0, "confirm": 1, "approve": 2, "block": 3}

MAX_RULES = 100
MAX_LIMITS = 10
MAX_PERIOD_LIMITS = 5
PERIODS: Tuple[str, ...] = ("day", "week", "month")
PER: Tuple[str, ...] = ("user", "client")
MAX_IN_VALUES = 50
NOTE_MAX = 300

_RULE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$", re.ASCII)
# `<servidor>.<tool>` (MCP) ou o nome de uma tool nativa.
_ACTION = re.compile(r"^[A-Za-z0-9_-]{1,64}(\.[A-Za-z0-9_.-]{1,128})?$", re.ASCII)
_CURRENCY = re.compile(r"^[A-Z]{3}$", re.ASCII)
# Valor de uma app role do Entra (o que vem na claim `roles`).
_ROLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,119}$", re.ASCII)
# Object id de um grupo do Entra (o que vem na claim `groups`).
_GROUP = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", re.ASCII)
_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s]{2,}$")

MAX_APPROVERS = 20
MAX_NOTIFY_EMAILS = 10
APPROVAL_EXPIRES_HOURS = 24          # prazo por omissão de um pedido de aprovação
APPROVAL_EXPIRES_MAX_HOURS = 720     # 30 dias

# ── Fila de aprovação (F2, 14 Out 2026) ──────────────────────────────────────
# A máquina de estados que o core reconhece numa fila de aprovação. O Studio
# cria a fila a partir de `approval_queue_template()`; o core só executa a
# ação quando um pedido `chat_action` chega a APPROVAL_APPROVED.
APPROVAL_PENDING = "pending"
APPROVAL_APPROVED = "approved"
APPROVAL_REJECTED = "rejected"
APPROVAL_EXPIRED = "expired"
APPROVAL_ACTION_APPROVE = "approve"
APPROVAL_ACTION_REJECT = "reject"
APPROVAL_ACTION_EXPIRE = "expire"
# v0.1.132 (27 Out 2026): quem PEDIU retira o pedido ainda pendente (o «Parar»
# da lista de passos, ou o botão na conversa), ou o operador ao parar a tarefa
# no Studio. Só a partir de `pending`: um pedido já aprovado (ou a executar)
# nunca se retira. Os aprovadores não retiram — recusam. Uma fila criada antes
# desta versão não tem o estado: `approval_queue_with_withdraw` acrescenta-o
# (o core fá-lo ao ler a fila; o perfil não precisa de ser regravado).
APPROVAL_WITHDRAWN = "withdrawn"
APPROVAL_ACTION_WITHDRAW = "withdraw"

# Problemas (códigos estáveis — o Studio e o backoffice traduzem-nos).
ERROR = "error"
WARNING = "warning"
INVALID_ID = "invalid_id"
DUPLICATE_ID = "duplicate_id"
INVALID_ACTION = "invalid_action"
INVALID_MODE = "invalid_mode"
APPROVE_WITHOUT_QUEUE = "approve_without_queue"     # aprovar sem fila escolhida
UNKNOWN_QUEUE = "unknown_queue"                     # fila que não existe no perfil
APPROVE_PER_USER = "approve_per_user"               # D2: servidor com login por utilizador
UNKNOWN_SERVER = "unknown_server"                   # servidor MCP que já não existe
INVALID_LIMIT = "invalid_limit"
IN_NEEDS_LIST = "in_needs_list"
NUMERIC_OP_ON_TEXT = "numeric_op_on_text"           # `≤` com um valor que não é número
INVALID_CURRENCY = "invalid_currency"
TOO_MANY_RULES = "too_many_rules"
TOO_MANY_LIMITS = "too_many_limits"
APPROVE_WITHOUT_APPROVERS = "approve_without_approvers"  # nem papel nem grupo (F2)
APPROVE_NATIVE = "approve_native"  # aprovar numa ação nativa (sem servidor): o core bloqueia sempre (15 Out 2026)
INVALID_APPROVER = "invalid_approver"               # papel/grupo com formato inválido
INVALID_NOTIFY_EMAIL = "invalid_notify_email"
APPROVAL_QUEUE_SHAPE = "approval_queue_shape"       # a fila não tem os estados/ações da aprovação
INVALID_PERIOD_LIMIT = "invalid_period_limit"       # F4: período, quem, máximo ou campo inválidos
TOO_MANY_PERIOD_LIMITS = "too_many_period_limits"
# v0.1.158 (valores de origem não confiável): campo sensível mal escrito, ou
# demasiados; e o aviso de uma regra «permitir» sem quem aprove quando o modo
# do perfil é «pedir aprovação» (um valor não confiável BLOQUEIA nessa regra).
INVALID_SENSITIVE_PARAM = "invalid_sensitive_param"
UNTRUSTED_BLOCKS_WITHOUT_APPROVAL = "untrusted_blocks_without_approval"
INVALID_UNTRUSTED_MODE = "invalid_untrusted_mode"
# v0.1.174 (passo 6 do épico «Agente colega»): as ferramentas do agente para contactar pessoas são do servidor
# reservado `contact` (nunca um servidor MCP — `RESERVED_MCP_SERVER_NAMES`). Mesmo em «permitir», o 1.º contacto com
# cada pessoa de fora vai SEMPRE a aprovação (decisão D1 do Bruno): sem fila e aprovadores na regra, não sai.
CONTACT_ACTIONS = ("contact.ask", "contact.tell")
CONTACT_FIRST_WITHOUT_APPROVERS = "contact_first_without_approvers"
# v0.1.226 (passo 10 F4): as ações da agenda Microsoft 365 também são de um nome reservado (`calendar`).
CALENDAR_ACTIONS = ("calendar.free_busy", "calendar.create_event")
# v0.1.180 (F-S173 do Studio, 25 Nov 2026): «Só nestes assistentes» (`rules[].variants`). Uma frente mal escrita
# (`lojaa` em vez de `loja`) deixava a regra sem efeito em lado nenhum — FALHA ABERTA: na `loja` a ação ficava sem a
# aprovação que o cliente pôs. Cada frente é `*` (todas), `_base` (só o principal) ou o slug de uma variante que o
# cliente TEM (`multiProfile.slugs` + `disabledSlugs` — uma desativada volta a valer ao religar, como no core
# `correction_target.unknown_front`). Erros: quem grava recusa.
INVALID_FRONT = "invalid_front"                     # não é `*`, `_base` nem a forma de um slug (ou não é lista)
UNKNOWN_FRONT = "unknown_front"                     # slug que não é variante deste cliente
FRONT_ALL = "*"
FRONT_BASE = "_base"
# A forma do slug de uma frente — a mesma do `channels.FRONT_RE` (o slug que o core cria).
_FRONT_SLUG = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$", re.ASCII)

# ── Valores de origem não confiável (v0.1.158, 5 Nov 2026) ──────────────────
# Defesa contra prompt injection AO NÍVEL DO VALOR (CaMeL/FIDES): quando o
# agente operador escreve num sistema com um valor sensível (IBAN, BIC, email,
# NIF/VAT, telefone — detetados pela forma — e os campos que a regra declara em
# `sensitive_params`) que não aparece em nenhum dado CONFIÁVEL que ele leu
# (servidores `trusted`, o objetivo configurado), o core regista-o e, no modo
# `approve`, a escrita vai para aprovação com o valor e a origem ligados por
# hash. `off` = nada; `log` (o que vale quando o bloco falta) = só registar.
UNTRUSTED_MODES: Tuple[str, ...] = ("off", "log", "approve")
UNTRUSTED_DEFAULT_MODE = "log"
MAX_SENSITIVE_PARAMS = 20
# Caminho de um campo dos parâmetros (`bank.iban`, `ship_to.address`).
_PARAM_PATH = re.compile(r"^[A-Za-z0-9_-]{1,64}(\.[A-Za-z0-9_-]{1,64}){0,5}$", re.ASCII)


# ── Modelos ──────────────────────────────────────────────────────────────────

class ActionRuleLimit(BaseModel):
    """Um limite sobre um parâmetro da ação: «montante ≤ 500 EUR → aprovar»."""
    model_config = ConfigDict(extra="allow")

    param: str = ""                              # campo do inputSchema da tool
    op: Literal["lte", "lt", "gte", "gt", "eq", "in"] = "lte"
    value: Optional[Union[float, int, str, List[Union[float, int, str]]]] = None
    # Quando o campo é dinheiro: a moeda do limite (ISO 4217). Um valor noutra
    # moeda NÃO se converte — falha fechada (passa a `over`).
    currency: Optional[str] = None
    # O que acontece quando o limite é ultrapassado (ou não se consegue ler).
    over: Literal["confirm", "approve", "block"] = "approve"


class ActionRulePeriodLimit(BaseModel):
    """F4 (v0.1.116): «no máximo N por dia/semana/mês», por pessoa ou para o
    cliente todo — a contar as ações FEITAS, ou a somar um campo
    («encomendas até 5 000 € por dia»). Os períodos são de calendário no fuso
    do cliente (`identity.timezone`; semana = segunda a domingo). Quando a ação
    passaria o máximo vale o `over`. Contagem ilegível (contentor do registo em
    falta, pessoa anónima com `per=user`, valor do campo ilegível ou noutra
    moeda) → falha FECHADA: vale o `over`."""
    model_config = ConfigDict(extra="allow")

    period: Literal["day", "week", "month"] = "day"
    per: Literal["user", "client"] = "user"
    max: float = Field(default=1, ge=0)
    # Vazio = contar ações; senão o campo (do inputSchema da tool) a somar.
    sum_param: str = ""
    currency: Optional[str] = None
    over: Literal["confirm", "approve", "block"] = "block"


class ActionRuleApproval(BaseModel):
    model_config = ConfigDict(extra="allow")

    queue: str = ""                              # chave de `reviewQueues`
    # Quem pode decidir (F2): app roles do Entra (claim `roles`) e/ou object
    # ids de grupos (claim `groups`). Pelo menos um — sem aprovadores o core
    # recusa decidir (falha fechada). Quem pediu nunca aprova.
    roles: List[str] = Field(default_factory=list)
    groups: List[str] = Field(default_factory=list)
    # Prazo do pedido; depois disto a ação já não corre (passa a «expirado»).
    expires_hours: int = Field(default=APPROVAL_EXPIRES_HOURS, ge=1, le=APPROVAL_EXPIRES_MAX_HOURS)
    # Email aos aprovadores quando chega um pedido (até 10).
    notify_emails: List[str] = Field(default_factory=list)
    # v0.1.229: aprovação confirmada com chave de acesso, só para esta regra (`approval_signature.py`). Ausente/`null` = o
    # que diz `actionRules.signed_approval`. `signature_reason`: porque é que o cliente a exige (só com `required`).
    signature: Optional[Literal["off", "optional", "required"]] = None
    signature_reason: Optional[str] = Field(default=None, max_length=500)


class ActionRule(BaseModel):
    """Regra para UMA ação. `id` é estável (vai para o registo de cada decisão)."""
    model_config = ConfigDict(extra="allow")

    id: str = ""
    # `<servidor>.<tool>` para MCP (o nome do servidor em `mcp.servers`) ou o
    # nome de uma tool nativa que age (`create_ticket`, `forget`…). Escolhido
    # de uma lista no editor, nunca escrito à mão.
    action: str = ""
    mode: Literal["allow", "confirm", "approve", "block"] = "confirm"
    limits: List[ActionRuleLimit] = Field(default_factory=list)
    # F4 (v0.1.116): limites por período (contagem ou soma).
    period_limits: List[ActionRulePeriodLimit] = Field(default_factory=list)
    approval: Optional[ActionRuleApproval] = None   # só com approve (F2)
    variants: List[str] = Field(default_factory=list)  # vazio = todas
    # Só registar: avalia e regista o que TERIA feito, sem mudar nada.
    log_only: bool = False
    note: str = ""                               # porquê, em linguagem de negócio
    # v0.1.158: campos desta ação cujo valor tem de vir de dados CONFIÁVEIS
    # (além dos detetados pela forma): «montante», «morada de entrega», «conta».
    sensitive_params: List[str] = Field(default_factory=list)


class ActionRulesUntrustedValues(BaseModel):
    """`actionRules.untrusted_values` (v0.1.158): o que o core faz a uma escrita
    do agente operador com um valor sensível que só veio de conteúdo não
    confiável (email, anexo, servidor não `trusted`) ou de lado nenhum."""
    model_config = ConfigDict(extra="allow")

    mode: Literal["off", "log", "approve"] = UNTRUSTED_DEFAULT_MODE


class ProfileActionRules(BaseModel):
    """`actionRules` do perfil. Desligado por omissão = comportamento de hoje."""
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    rules: List[ActionRule] = Field(default_factory=list)
    # v0.1.158: ausente/`null` = `log` (só registar).
    untrusted_values: Optional[ActionRulesUntrustedValues] = None
    # v0.1.229: ausente/`null` = desligado (ninguém confirma com chave; tudo como sempre). Regras em `approval_signature.py`.
    signed_approval: Optional[ActionRulesSignedApproval] = None


def untrusted_values_mode(block: Any) -> str:
    """O modo efetivo (`off` | `log` | `approve`) do bloco `actionRules`.
    Bloco/campo ausente ou `null` → `log`; um valor desconhecido → `approve`
    (falha fechada: quem escreveu algo queria mais do que registar). Nunca levanta."""
    try:
        uv = block.get("untrusted_values") if isinstance(block, Mapping) else None
        if not isinstance(uv, Mapping):
            return UNTRUSTED_DEFAULT_MODE
        mode = uv.get("mode")
        if mode is None:
            return UNTRUSTED_DEFAULT_MODE
        return str(mode) if str(mode) in UNTRUSTED_MODES else "approve"
    except Exception:  # noqa: BLE001
        return "approve"


def sensitive_params_of(rule: Any) -> List[str]:
    """Os caminhos declarados na regra, válidos e sem repetidos (até ao máximo)."""
    raw = rule.get("sensitive_params") if isinstance(rule, Mapping) else None
    if not isinstance(raw, list):
        return []
    out: List[str] = []
    for p in raw:
        p = str(p or "").strip()
        if _PARAM_PATH.fullmatch(p) and p not in out:
            out.append(p)
    return out[:MAX_SENSITIVE_PARAMS]


# ── Regras que dependem do resto do perfil ──────────────────────────────────

def _is_number(v: Any) -> bool:
    return isinstance(v, (int, float)) and not isinstance(v, bool)


def _mcp_servers(profile: Mapping[str, Any]) -> Dict[str, Mapping[str, Any]]:
    servers = ((profile or {}).get("mcp") or {}).get("servers") or []
    out: Dict[str, Mapping[str, Any]] = {}
    if isinstance(servers, list):
        for s in servers:
            if isinstance(s, Mapping) and s.get("name"):
                out[str(s["name"])] = s
    return out


def _limit_problems(limit: Any) -> List[Tuple[str, str]]:
    if not isinstance(limit, Mapping):
        return [(INVALID_LIMIT, ERROR)]
    out: List[Tuple[str, str]] = []
    param = str(limit.get("param") or "").strip()
    op = str(limit.get("op") or "lte")
    value = limit.get("value")
    if not param or op not in OPS or value is None or (isinstance(value, str) and not value.strip()):
        out.append((INVALID_LIMIT, ERROR))
    if str(limit.get("over") or "approve") not in OVER_MODES:
        out.append((INVALID_MODE, ERROR))
    if op == "in":
        if not isinstance(value, list) or not value or len(value) > MAX_IN_VALUES:
            out.append((IN_NEEDS_LIST, ERROR))
    elif op in ("lte", "lt", "gte", "gt") and value is not None and not _is_number(value):
        # «≤ 'abc'» nunca é verdade nem falso com sentido. Aviso: o core trata
        # como não avaliável (falha fechada), não rebenta.
        out.append((NUMERIC_OP_ON_TEXT, WARNING))
    cur = limit.get("currency")
    if cur not in (None, "") and not _CURRENCY.fullmatch(str(cur)):
        out.append((INVALID_CURRENCY, ERROR))
    return out


def _period_limit_problems(pl: Any) -> List[Tuple[str, str]]:
    if not isinstance(pl, Mapping):
        return [(INVALID_PERIOD_LIMIT, ERROR)]
    out: List[Tuple[str, str]] = []
    mx = pl.get("max")
    if (str(pl.get("period") or "day") not in PERIODS or str(pl.get("per") or "user") not in PER
            or not _is_number(mx) or mx < 0):
        out.append((INVALID_PERIOD_LIMIT, ERROR))
    if str(pl.get("over") or "block") not in OVER_MODES:
        out.append((INVALID_MODE, ERROR))
    cur = pl.get("currency")
    if cur not in (None, "") and not _CURRENCY.fullmatch(str(cur)):
        out.append((INVALID_CURRENCY, ERROR))
    return out


_WITHDRAWN_STATE: Dict[str, Any] = {"id": APPROVAL_WITHDRAWN, "kind": "final", "label": "Retirado"}
_WITHDRAW_ACTION: Dict[str, Any] = {"id": APPROVAL_ACTION_WITHDRAW, "from": [APPROVAL_PENDING],
                                    "to": APPROVAL_WITHDRAWN, "label": "Retirar"}


def approval_queue_template() -> Dict[str, Any]:
    """A fila de aprovação que o Studio cria (estados e ações que o core
    reconhece; os campos são só de leitura — os parâmetros de uma ação a
    aprovar nunca se editam). Rótulos em português; o editor traduz."""
    def field(key, pt, en, order, ftype="text"):
        return {"key": key, "label": {"pt": pt, "en": en}, "type": ftype,
                "editable": False, "order": order}
    return {
        "label": "Aprovações",
        "states": [
            {"id": APPROVAL_PENDING, "kind": "open", "label": "Pendente"},
            {"id": APPROVAL_APPROVED, "kind": "final", "label": "Aprovado"},
            {"id": APPROVAL_REJECTED, "kind": "final", "label": "Recusado"},
            {"id": APPROVAL_EXPIRED, "kind": "final", "label": "Expirado"},
            dict(_WITHDRAWN_STATE),
        ],
        "actions": [
            {"id": APPROVAL_ACTION_APPROVE, "from": [APPROVAL_PENDING], "to": APPROVAL_APPROVED,
             "label": "Aprovar"},
            {"id": APPROVAL_ACTION_REJECT, "from": [APPROVAL_PENDING], "to": APPROVAL_REJECTED,
             "label": "Recusar", "note_required": True},
            {"id": APPROVAL_ACTION_EXPIRE, "from": [APPROVAL_PENDING], "to": APPROVAL_EXPIRED,
             "label": "Expirar"},
            dict(_WITHDRAW_ACTION, **{"from": list(_WITHDRAW_ACTION["from"])}),
        ],
        "businessKey": {"prefix": "APR"},
        "fields": [
            field("pedido", "Pedido", "Request", 1),
            field("acao", "Ação", "Action", 2),
            field("parametros", "Parâmetros", "Parameters", 3, "textarea"),
            field("regra", "Regra", "Rule", 4),
            field("motivo", "Motivo", "Reason", 5),
            field("pedido_por", "Pedido por", "Requested by", 6),
            field("prazo", "Prazo", "Deadline", 7, "datetime"),
        ],
    }


def approval_queue_with_withdraw(queue: Mapping[str, Any]) -> Dict[str, Any]:
    """A fila com o estado «retirado» e a ação «retirar» (v0.1.132). Uma fila
    criada antes não os tem: acrescentam-se a uma CÓPIA, sem tocar no resto.
    Só numa fila de aprovação (`approval_queue_shape_ok`); qualquer outra fila
    volta igual. Se a fila já tem um estado ou uma ação com estes ids mas com
    outra forma (editada à mão), não se mexe — o core recusa retirar nela."""
    out = dict(queue or {})
    if not approval_queue_shape_ok(out):
        return out
    states = [s for s in (out.get("states") or []) if isinstance(s, Mapping)]
    actions = [a for a in (out.get("actions") or []) if isinstance(a, Mapping)]
    if not any(str(s.get("id")) == APPROVAL_WITHDRAWN for s in states):
        out["states"] = list(out.get("states") or []) + [dict(_WITHDRAWN_STATE)]
    if not any(str(a.get("id")) == APPROVAL_ACTION_WITHDRAW for a in actions):
        out["actions"] = list(out.get("actions") or []) + [
            dict(_WITHDRAW_ACTION, **{"from": list(_WITHDRAW_ACTION["from"])})]
    return out


def approval_queue_can_withdraw(queue: Mapping[str, Any]) -> bool:
    """A fila (já com `approval_queue_with_withdraw`) leva um pedido pendente
    a «retirado» pela ação «retirar»?"""
    try:
        states = {str(s.get("id")): str(s.get("kind") or "open")
                  for s in (queue.get("states") or []) if isinstance(s, Mapping)}
        a = next((a for a in (queue.get("actions") or [])
                  if isinstance(a, Mapping) and str(a.get("id")) == APPROVAL_ACTION_WITHDRAW), None)
        return (states.get(APPROVAL_WITHDRAWN) == "final" and a is not None
                and str(a.get("to") or "") == APPROVAL_WITHDRAWN
                and APPROVAL_PENDING in [str(f) for f in (a.get("from") or [])])
    except Exception:  # noqa: BLE001
        return False


def approval_queue_shape_ok(queue: Mapping[str, Any]) -> bool:
    """A fila tem os estados e as ações que o core reconhece?"""
    try:
        states = {str(s.get("id")): str(s.get("kind") or "open")
                  for s in (queue.get("states") or []) if isinstance(s, Mapping)}
        actions = {str(a.get("id")): a for a in (queue.get("actions") or []) if isinstance(a, Mapping)}
        if states.get(APPROVAL_PENDING) not in ("open", "parked"):
            return False
        for sid in (APPROVAL_APPROVED, APPROVAL_REJECTED, APPROVAL_EXPIRED):
            if states.get(sid) != "final":
                return False
        for aid, to in ((APPROVAL_ACTION_APPROVE, APPROVAL_APPROVED),
                        (APPROVAL_ACTION_REJECT, APPROVAL_REJECTED),
                        (APPROVAL_ACTION_EXPIRE, APPROVAL_EXPIRED)):
            a = actions.get(aid)
            if not a or str(a.get("to") or "") != to:
                return False
        return True
    except Exception:  # noqa: BLE001
        return False


def rule_uses_approve(rule: Any) -> bool:
    """A regra pode pedir APROVAÇÃO: pelo modo, por um limite (`over`, por omissão
    `approve`) ou por um limite por período com `over: approve`. Pública desde a
    v0.1.120 — as áreas da equipa (`team.team_areas`) usam a mesma regra. Nunca levanta."""
    if not isinstance(rule, Mapping):
        return False
    limits = rule.get("limits") if isinstance(rule.get("limits"), list) else []
    plimits = rule.get("period_limits") if isinstance(rule.get("period_limits"), list) else []
    return (str(rule.get("mode") or "") == "approve"
            or any(isinstance(l, Mapping) and str(l.get("over") or "approve") == "approve" for l in limits)
            or any(isinstance(pl, Mapping) and str(pl.get("over") or "block") == "approve" for pl in plimits))


def known_fronts_of(profile: Any) -> Optional[List[str]]:
    """As frentes que o cliente TEM, do bloco `multiProfile` do perfil PRINCIPAL (`slugs` + `disabledSlugs`,
    normalizadas) — ou None quando o perfil não traz o bloco (a camada de uma variante não o tem: «não sei» nunca
    vira «não existe»). Nunca levanta."""
    try:
        mp = (profile or {}).get("multiProfile") if isinstance(profile, Mapping) else None
        if not isinstance(mp, Mapping):
            return None
        out: List[str] = []
        for key in ("slugs", "disabledSlugs"):
            vals = mp.get(key)
            for v in (vals if isinstance(vals, list) else []):
                s = str(v or "").strip().lower()
                if s and s not in out:
                    out.append(s)
        return out
    except Exception:  # noqa: BLE001
        return None


def front_problems(fronts: Any, known: Optional[List[str]], allow_base: bool = True) -> List[str]:
    """Os códigos de uma lista `rules[].variants` (sem repetidos): `invalid_front` (não é lista, ou um item que não
    é `*`, `_base` nem a forma de um slug) e `unknown_front` (slug fora de `known`; com `known=None` não se sabe e
    não se assinala). Vazio/None = todas as frentes (válido). Mesma normalização do core (`fronts_match`).
    `allow_base=False` (a CAMADA de uma variante): `_base` também é `unknown_front` — lá a regra só corre com o slug
    da variante, por isso «só o principal» nunca vale."""
    if fronts is None or fronts == "":
        return []
    if not isinstance(fronts, (list, tuple)):
        return [INVALID_FRONT]            # o core nunca a aplica (falha fechada lá, mas a regra fica sem efeito)
    codes: List[str] = []
    known_set = set(known) if known is not None else None
    for raw in fronts:
        if not isinstance(raw, str):
            code = INVALID_FRONT
        else:
            f = raw.strip().lower()
            if not f or f == FRONT_ALL or (f == FRONT_BASE and allow_base):
                continue
            if f == FRONT_BASE:
                code = UNKNOWN_FRONT
            elif not _FRONT_SLUG.fullmatch(f):
                code = INVALID_FRONT
            elif known_set is not None and f not in known_set:
                code = UNKNOWN_FRONT
            else:
                continue
        if code not in codes:
            codes.append(code)
    return codes


def action_rules_problems(profile: Mapping[str, Any],
                          known_fronts: Optional[List[str]] = None,
                          layer_slug: Optional[str] = None, *, layer_base: Any = None, layer_separate: bool = False,
                          today: Optional[str] = None) -> List[Dict[str, str]]:
    """Problemas do bloco `actionRules` à luz do RESTO do perfil.

    Devolve `[{"rule_id", "code", "severity"}]` (lista vazia = tudo bem). Nunca
    levanta. `rule_id` vazio para problemas do bloco inteiro.

    `known_fronts` (v0.1.180): as frentes do cliente para validar `rules[].variants`. Omisso → as do
    `multiProfile` do próprio perfil (`known_fronts_of`); quem valida a CAMADA de uma variante (sem o bloco) passa as
    do principal. Sem nenhuma das duas, só se confere a forma.

    `layer_slug`: o perfil é a CAMADA dessa variante (o blob `<cliente>__<slug>.json`). No core a lista
    `actionRules.rules` da camada SUBSTITUI a do principal e corre só com o slug dela: lá só valem vazio, `*` e o
    próprio slug (`_base` e as outras frentes nunca se aplicariam). Ganha a `known_fronts`.

    `layer_base` (o perfil do principal) e `layer_separate` servem a confirmação com chave de acesso, que numa Partilhada
    herda do principal e numa Separada não (`approval_signature.problems`)."""
    out: List[Dict[str, str]] = []

    def add(rule_id: str, code: str, severity: str) -> None:
        out.append({"rule_id": rule_id, "code": code, "severity": severity})

    try:
        block = (profile or {}).get("actionRules") or {}
        rules = block.get("rules") if isinstance(block, Mapping) else None
        # Antes da saída por falta de regras: a opção também se liga no bloco, sem nenhuma.
        from genesis_profile_schema.approval_signature import problems as signature_problems
        for p in signature_problems(profile, layer=layer_slug is not None, base=layer_base, separate=layer_separate, today=today):
            add(p["rule_id"], p["code"], ERROR)
        if not isinstance(rules, list):
            return out
        if len(rules) > MAX_RULES:
            add("", TOO_MANY_RULES, ERROR)
        queues = (profile or {}).get("reviewQueues") or {}
        queues = queues if isinstance(queues, Mapping) else {}
        servers = _mcp_servers(profile)
        seen: set = set()
        uv = block.get("untrusted_values") if isinstance(block, Mapping) else None
        if isinstance(uv, Mapping) and uv.get("mode") is not None and str(uv.get("mode")) not in UNTRUSTED_MODES:
            add("", INVALID_UNTRUSTED_MODE, ERROR)
        untrusted_approve = untrusted_values_mode(block) == "approve"
        allow_base = True
        if layer_slug is not None:
            known = [str(layer_slug).strip().lower()]
            allow_base = False
        elif known_fronts is not None:
            known = [str(k or "").strip().lower() for k in known_fronts if str(k or "").strip()]
        else:
            known = known_fronts_of(profile)
        for raw in rules:
            if not isinstance(raw, Mapping):
                add("", INVALID_ACTION, ERROR)
                continue
            rid = str(raw.get("id") or "")
            if not _RULE_ID.fullmatch(rid):
                add(rid, INVALID_ID, ERROR)
            elif rid in seen:
                add(rid, DUPLICATE_ID, ERROR)
            seen.add(rid)

            action = str(raw.get("action") or "")
            if not _ACTION.fullmatch(action):
                add(rid, INVALID_ACTION, ERROR)
            mode = str(raw.get("mode") or "confirm")
            if mode not in MODES:
                add(rid, INVALID_MODE, ERROR)
            for code in front_problems(raw.get("variants"), known, allow_base):
                add(rid, code, ERROR)

            server = action.split(".", 1)[0] if "." in action else ""
            if server and action not in CONTACT_ACTIONS and action not in CALENDAR_ACTIONS:
                if server not in servers:
                    # Assinalado, nunca apagado: o servidor pode voltar.
                    add(rid, UNKNOWN_SERVER, WARNING)

            plimits = raw.get("period_limits") or []
            if not isinstance(plimits, list):
                add(rid, INVALID_PERIOD_LIMIT, ERROR)
                plimits = []
            if len(plimits) > MAX_PERIOD_LIMITS:
                add(rid, TOO_MANY_PERIOD_LIMITS, ERROR)
            for pl in plimits:
                for code, sev in _period_limit_problems(pl):
                    add(rid, code, sev)
            limits = raw.get("limits") or []
            if not isinstance(limits, list):
                add(rid, INVALID_LIMIT, ERROR)
                limits = []
            if len(limits) > MAX_LIMITS:
                add(rid, TOO_MANY_LIMITS, ERROR)
            for lim in limits:
                for code, sev in _limit_problems(lim):
                    add(rid, code, sev)

            sens = raw.get("sensitive_params")
            if sens is not None and (not isinstance(sens, list) or len(sens) > MAX_SENSITIVE_PARAMS
                                     or any(not _PARAM_PATH.fullmatch(str(p or "").strip()) for p in sens)):
                add(rid, INVALID_SENSITIVE_PARAM, ERROR)

            # Contactos do agente: nas tarefas da fila «confirmar» pede a uma pessoa da fila (no chat é o «sim» de
            # quem pede, mas a regra é a mesma e a fila tem de servir as tarefas).
            uses_approve = rule_uses_approve(raw) or (action in CONTACT_ACTIONS and mode == "confirm")
            appr_cfg = raw.get("approval") if isinstance(raw.get("approval"), Mapping) else {}
            has_approvers = bool(str(appr_cfg.get("queue") or "")) and bool(
                (appr_cfg.get("roles") or []) or (appr_cfg.get("groups") or []))
            if (untrusted_approve and server and not has_approvers and mode in ("allow", "confirm")
                    and raw.get("log_only") is not True):
                # Um valor não confiável pede aprovação — sem fila nem aprovadores
                # nesta regra, a escrita do agente fica BLOQUEADA (falha fechada).
                add(rid, UNTRUSTED_BLOCKS_WITHOUT_APPROVAL, WARNING)
            contact_queue = str(appr_cfg.get("queue") or "")
            if (action in CONTACT_ACTIONS and not uses_approve and contact_queue and mode != "block"
                    and raw.get("log_only") is not True):
                if contact_queue not in queues:
                    add(rid, UNKNOWN_QUEUE, ERROR)
                elif not approval_queue_shape_ok(queues.get(contact_queue) or {}):
                    add(rid, APPROVAL_QUEUE_SHAPE, ERROR)
            if (action in CONTACT_ACTIONS and not uses_approve and not has_approvers and mode != "block"
                    and raw.get("log_only") is not True):
                # «permitir» sem quem aprove: os membros da equipa recebem, mas a 1.ª mensagem a cada pessoa de fora
                # (e o que vai para fora depois de dados dos sistemas) nunca sai.
                add(rid, CONTACT_FIRST_WITHOUT_APPROVERS, WARNING)
            if uses_approve and not server:
                add(rid, APPROVE_NATIVE, ERROR)
            elif uses_approve:
                queue = str(((raw.get("approval") or {}) if isinstance(raw.get("approval"), Mapping)
                             else {}).get("queue") or "")
                if not queue:
                    add(rid, APPROVE_WITHOUT_QUEUE, ERROR)
                elif queue not in queues:
                    add(rid, UNKNOWN_QUEUE, ERROR)
                elif not approval_queue_shape_ok(queues.get(queue) or {}):
                    add(rid, APPROVAL_QUEUE_SHAPE, ERROR)
                appr = raw.get("approval") if isinstance(raw.get("approval"), Mapping) else {}
                roles = appr.get("roles") or []
                groups = appr.get("groups") or []
                roles = roles if isinstance(roles, list) else []
                groups = groups if isinstance(groups, list) else []
                if not roles and not groups:
                    add(rid, APPROVE_WITHOUT_APPROVERS, ERROR)
                if (len(roles) + len(groups) > MAX_APPROVERS
                        or any(not _ROLE.fullmatch(str(r)) for r in roles)
                        or any(not _GROUP.fullmatch(str(g)) for g in groups)):
                    add(rid, INVALID_APPROVER, ERROR)
                emails = appr.get("notify_emails") or []
                if (not isinstance(emails, list) or len(emails) > MAX_NOTIFY_EMAILS
                        or any(not _EMAIL.fullmatch(str(e)) for e in emails)):
                    add(rid, INVALID_NOTIFY_EMAIL, WARNING)
                # D2: a aprovação corre fora da conversa, sem o login de quem
                # pediu — um servidor `per_user` ficaria sem token.
                srv = servers.get(server) if server else None
                if srv and ((srv.get("auth") or {}).get("per_user") is True):
                    add(rid, APPROVE_PER_USER, ERROR)
    except Exception:  # noqa: BLE001 — nunca levanta (contrato do módulo)
        add("", INVALID_ACTION, ERROR)
    return out
