"""
genesis_profile_schema/team.py — Equipa e papéis do produto (v0.1.114, pack
«Equipa e papéis», 14 Out 2026; v0.1.120: `team_areas` e o papel pronto
«Intake — Auditor», 16 Out 2026).

UM sítio para «quem pode fazer o quê» em todo o produto: o cliente define
PAPÉIS com nomes do negócio («Aprovadores», «Revisores do Intake»), cada um
com CAPACIDADES de qualquer módulo; as PESSOAS e o ÂMBITO de cada atribuição
(`*` = principal e Partilhadas; `_base` = só o perfil base; ou uma frente — numa
Separada só conta o âmbito exato dela) vivem no genai-core (membros do produto),
geridos no GAIBO e no Studio pela mesma API. Uma ficha liga-se ao login de um
Entra de empresa (`tid`+`oid`) ou, desde a Equipa F4 (16 Out 2026), de um emissor
OIDC do principal marcado com `team_email_domains`, pelo email VERIFICADO de um
desses domínios (`iss`+`sub`); o widget, o Tester e o convidado nunca ligam fichas.

Simples de propósito (decisão do Bruno): os papéis vivem só no perfil BASE
(um catálogo por cliente); a separação por variante faz-se na atribuição.
Cada módulo tem um interruptor (`modules`): desligado = exatamente como hoje;
ligado = as capacidades dos papéis JUNTAM-SE ao que o módulo já tem
configurado — exceto o Intake (16 Out 2026): ligado, conta SÓ a equipa e os
`review.roles` dos questionários deixam de contar (a migração do Studio passa-os
antes para os papéis). Um papel pode também aceitar papéis/grupos do Entra
(`entra`, «Avançado») para clientes cuja TI o exija: as app roles só contam de um
emissor que é o diretório do cliente (o principal ou marcado `client_directory`),
os grupos só num login Entra de empresa.

O catálogo (`CAPABILITIES`) é a fonte de verdade das capacidades: o core
aplica-as, o Studio e o GAIBO mostram-nas em palavras (`label`, `help`).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Mapping, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field

from .team_people_numbers import TeamPeopleNumbers

# ── Módulos e capacidades ────────────────────────────────────────────────────
MODULE_TEAM = "team"
MODULE_APPROVALS = "approvals"
MODULE_QUEUES = "queues"
MODULE_INTAKE = "intake"
MODULE_DOCVER = "docver"
MODULE_VARIANT_ACCESS = "variant_access"
# v0.1.122 (F2 da equipa, 16 Out 2026): três áreas que até aqui não pediam papel.
MODULE_CV = "cv"                    # triagem de CVs
MODULE_MINUTES = "minutes"          # transcrição de reuniões/áudios e atas
MODULE_DOCUMENTS = "documents"      # faturas e mapas de quantidades
MODULES: Tuple[str, ...] = (MODULE_APPROVALS, MODULE_QUEUES, MODULE_INTAKE, MODULE_DOCVER,
                            MODULE_VARIANT_ACCESS, MODULE_CV, MODULE_MINUTES, MODULE_DOCUMENTS)


def _cap(cid: str, module: str, pt: str, en: str, hpt: str, hen: str, target: str = "") -> Dict[str, Any]:
    return {"id": cid, "module": module, "label": {"pt": pt, "en": en},
            "help": {"pt": hpt, "en": hen}, "target": target}


#: O catálogo. `target` = o que se pode escrever depois de `:` para limitar a
#: capacidade (ex.: `queue.operate:reclamacoes`); vazio = sem alvo.
CAPABILITIES: Tuple[Dict[str, Any], ...] = (
    _cap("team.manage", MODULE_TEAM, "Gerir a equipa", "Manage the team",
         "Convidar pessoas e dar ou tirar papéis.", "Invite people and give or remove roles."),
    # v0.1.182 (nível 2 da P15, 26 Nov 2026): os números por pessoa dos OUTROS no painel do agente — só com
    # `team.people_numbers` ligado e a base legal registada (`team_people_numbers.py`). «Todas as frentes»
    # (prefixo `team.`, como gerir a equipa) e nunca no Agent Tester. Cada pessoa vê sempre os seus, sem papel.
    _cap("team.people_numbers", MODULE_TEAM, "Ver os números por pessoa da equipa", "See the team's per-person numbers",
         "Ver as contagens de cada colega no painel do agente (só se o cliente as ligou). Cada consulta fica registada.",
         "See each colleague's counts in the agent panel (only if the client turned them on). Every view is logged."),
    _cap("variant.enter", MODULE_VARIANT_ACCESS, "Entrar na frente", "Enter the front",
         "Usar o assistente desta frente.", "Use this front's assistant."),
    _cap("actions.approve", MODULE_APPROVALS, "Aprovar ações do assistente", "Approve assistant actions",
         "Decidir os pedidos de aprovação (nunca os próprios).", "Decide approval requests (never your own).",
         target="rule"),
    _cap("queue.operate", MODULE_QUEUES, "Tratar pedidos da fila", "Handle queue requests",
         "Pegar, editar, decidir, mover e criar pedidos da fila. Inclui ver a fila.",
         "Claim, edit, decide, move and create the queue's requests. Includes viewing the queue.",
         target="queue"),
    # v0.1.122: ver sem tratar (supervisão, consulta). Quem trata também vê.
    _cap("queue.view", MODULE_QUEUES, "Ver a fila", "View the queue",
         "Ver os pedidos da fila e descarregar os anexos, sem os poder tratar.",
         "See the queue's requests and download their attachments, without handling them.",
         target="queue"),
    # v0.1.239: escrever sem modelo aprovado. Em nenhum papel pronto: é a entidade que o dá. O core exige também tratar a
    # mesma fila.
    _cap("queue.reply_free", MODULE_QUEUES, "Escrever em texto livre a quem fez o pedido",
         "Write free text to the requester",
         "Enviar uma mensagem sem modelo aprovado. Exige também poder tratar a fila. Cada envio fica registado como "
         "texto livre.",
         "Send a message without an approved template. Also requires being able to handle the queue. Every send is "
         "recorded as free text.",
         target="queue"),
    # v0.1.239 (28 Dez 2026): os pedidos que são documentos de arquivo (`queue_conservation.py`). Sem alvo: o arquivo é da
    # entidade, não de uma fila. Tratar ou ver uma fila não o inclui.
    _cap("queue.archive", MODULE_QUEUES, "Arquivo dos pedidos", "Request archive",
         "Consultar os pedidos em arquivo, também com o prazo de conservação terminado. É para o serviço de arquivo da "
         "entidade; cada consulta fica registada.",
         "View archived requests, also after their retention period has ended. It is for the entity's archive service; "
         "every view is logged."),
    # v0.1.240 (28 Dez 2026): quem decide guardar um pedido para lá do prazo da fila (`queue_expiry.py`).
    _cap("queue.retain", MODULE_QUEUES, "Reter pedidos", "Hold requests",
         "Impedir que um pedido concluído seja apagado no fim do prazo, por exemplo por causa de um litígio, e levantar essa "
         "retenção. Inclui ver a fila e receber o aviso mensal dos pedidos a apagar.",
         "Stop a completed request from being deleted at the end of its period, for instance because of a dispute, and lift "
         "that hold. Includes viewing the queue and the monthly notice of requests about to be deleted.",
         target="queue"),
    _cap("intake.view", MODULE_INTAKE, "Intake: ver processos", "Intake: view cases",
         "Ver os processos e as respostas.", "See cases and answers."),
    _cap("intake.create", MODULE_INTAKE, "Intake: criar e convidar", "Intake: create and invite",
         "Abrir processos e convidar quem responde.", "Open cases and invite respondents."),
    _cap("intake.review", MODULE_INTAKE, "Intake: 1.ª validação", "Intake: first review",
         "Validar o resultado proposto.", "Review the proposed outcome."),
    _cap("intake.second_review", MODULE_INTAKE, "Intake: 2.ª validação", "Intake: second review",
         "Confirmar quando a regra pede uma 2.ª pessoa.", "Confirm when a second person is required."),
    _cap("intake.export", MODULE_INTAKE, "Intake: documentos", "Intake: documents",
         "Descarregar os documentos dos processos.", "Download the cases' documents."),
    _cap("intake.quality", MODULE_INTAKE, "Intake: controlo de qualidade", "Intake: quality control",
         "Fazer o controlo de qualidade mensal.", "Run the monthly quality control."),
    _cap("docver.read", MODULE_DOCVER, "Casos: ver", "Cases: view",
         "Listar e ver os casos de verificação.", "List and view verification cases."),
    _cap("docver.write", MODULE_DOCVER, "Casos: criar e trabalhar", "Cases: create and work",
         "Criar casos, carregar documentos e exportar.", "Create cases, upload documents and export."),
    _cap("docver.decide", MODULE_DOCVER, "Casos: decidir", "Cases: decide",
         "Marcar as conclusões dos requisitos.", "Mark the requirements' conclusions."),
    _cap("docver.evidence", MODULE_DOCVER, "Casos: registo de evidência", "Cases: evidence register",
         "Gerir as fichas de evidência (certidões, alvarás…).", "Manage evidence records (certificates…)."),
    _cap("docver.admin", MODULE_DOCVER, "Casos: administrar", "Cases: administer",
         "Tudo nos casos, incluindo apagar.", "Everything on cases, including delete."),
    # v0.1.122 (F2): as três áreas novas — um papel por área (decisão do Bruno).
    _cap("cv.use", MODULE_CV, "Triagem de CVs", "CV screening",
         "Criar triagens, carregar CVs, ver os resultados e decidir os candidatos (vê dados pessoais dos candidatos).",
         "Create screenings, upload CVs, see the results and decide on candidates (sees candidates' personal data)."),
    _cap("minutes.use", MODULE_MINUTES, "Transcrição e atas", "Transcription and minutes",
         "Transcrever reuniões e áudios e ver as atas. Criar pedidos a partir de uma ata pede também o papel da fila.",
         "Transcribe meetings and audio and see the minutes. Creating requests from minutes also needs the queue role."),
    _cap("documents.use", MODULE_DOCUMENTS, "Ferramentas de documentos", "Document tools",
         "Extrair faturas e gerar mapas de quantidades no assistente. Enviar faturas para a fila pede também o papel da fila.",
         "Extract invoices and generate bills of quantities in the assistant. Sending invoices to the queue also needs the queue role."),
)
CAPABILITY_IDS: Tuple[str, ...] = tuple(c["id"] for c in CAPABILITIES)
_TARGETED = {c["id"] for c in CAPABILITIES if c["target"]}

MAX_ROLES = 50
MAX_CAPABILITIES = 40
MAX_ENTRA = 20

_ROLE_ID = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$", re.ASCII)
_TARGET = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$", re.ASCII)
_ENTRA_ROLE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,119}$", re.ASCII)
_GROUP = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$", re.ASCII)

# Problemas (códigos estáveis; o Studio e o GAIBO traduzem-nos).
ERROR = "error"
WARNING = "warning"
INVALID_ROLE_ID = "invalid_role_id"
DUPLICATE_ROLE_ID = "duplicate_role_id"
UNKNOWN_CAPABILITY = "unknown_capability"
INVALID_TARGET = "invalid_target"
#: Capacidades que só acrescentam a outra do mesmo módulo (v0.1.239): sozinhas não contam como «o módulo tem papel».
_ADD_ONS = frozenset({"queue.reply_free"})
INVALID_ENTRA = "invalid_entra"
TOO_MANY = "too_many"
MODULE_WITHOUT_ROLE = "module_without_role"     # módulo ligado, nenhum papel com capacidade dele
NO_TEAM_MANAGER = "no_team_manager"             # ninguém pode gerir a equipa


# ── Modelos ──────────────────────────────────────────────────────────────────

class TeamEntra(BaseModel):
    """«Avançado»: papéis/grupos do Entra que também valem como este papel."""
    model_config = ConfigDict(extra="allow")

    roles: List[str] = Field(default_factory=list)     # claim `roles`
    groups: List[str] = Field(default_factory=list)    # claim `groups` (id do objeto)


class TeamRole(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = ""                                       # estável (vai para as atribuições)
    label: str = ""                                    # nome do negócio
    # Capacidades do catálogo; com alvo: `queue.operate:reclamacoes`.
    capabilities: List[str] = Field(default_factory=list)
    entra: Optional[TeamEntra] = None


class TeamModules(BaseModel):
    """Interruptores por módulo — desligado = exatamente como hoje."""
    model_config = ConfigDict(extra="allow")

    approvals: bool = False
    queues: bool = False
    intake: bool = False
    docver: bool = False
    variant_access: bool = False
    cv: bool = False            # v0.1.122
    minutes: bool = False       # v0.1.122
    documents: bool = False     # v0.1.122


class TeamNotifyArea(BaseModel):
    """Avisos por email à equipa de UMA área (v0.1.165, 12 Nov 2026). Desligados por omissão.

    Vão para as pessoas da equipa que já entraram e que, NA FRENTE do trabalho, têm o papel que o
    trata (fila: quem opera aquela fila; Verificação Documental: quem escreve ou administra). Só a
    referência, o assunto e o link — nunca o conteúdo nem dados de quem enviou."""
    model_config = ConfigDict(extra="allow")

    # Resumo do trabalho NOVO (pedidos novos na fila, casos por reclamar) — no máximo um por hora
    # e por área; antes da hora só sai se o conjunto mudar.
    new: bool = False
    # Trabalho PARADO: pedidos fora do prazo (o da fila/urgência, senão o `ingest.alerts.aging_hours`)
    # e casos por reclamar a 7 dias de se apagarem (Verificação Documental, 30 dias).
    stale: bool = False


class TeamNotify(BaseModel):
    """Avisos à equipa por área (v0.1.165). Só as áreas onde entra trabalho sem uma pessoa o criar
    (por email): as filas e a Verificação Documental. O Intake tem os avisos próprios."""
    model_config = ConfigDict(extra="allow")

    queues: TeamNotifyArea = Field(default_factory=TeamNotifyArea)
    docver: TeamNotifyArea = Field(default_factory=TeamNotifyArea)


#: Quem pode usar o assistente (v0.1.121, «saída limpa», 16 Out 2026).
ENTRY_ANYONE = "anyone"     # qualquer conta com login (como até aqui)
ENTRY_TEAM = "team"         # só as pessoas da equipa (ficha ou papel do Entra mapeado)
ENTRIES: Tuple[str, ...] = (ENTRY_ANYONE, ENTRY_TEAM)


class ProfileTeam(BaseModel):
    """`team` do perfil. Desligado por omissão. No BASE conta tudo. Numa variante SEPARADA só `roles` (o
    catálogo da frente; sem `entra`), e o genai-core só o usa quando a frente é de OUTRO cliente — os papéis
    atribuídos com o âmbito dela resolvem-se aí, nunca no base que o backoffice do principal lê (resíduo do
    Finding 101, 15 Nov 2026; core `core/team/front_catalog.py`). Numa Partilhada o core recusa `team`."""
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    # Com `team` (e a equipa ligada), o genai-core recusa quem fez login mas não
    # é da equipa — tirar alguém da equipa tira-lhe o assistente (≤ 30 s). O
    # widget (o site do cliente garante a identidade) e o Tester passam; sem
    # login → 401. Vale no base e em todas as variantes (a separação por
    # variante fica para a sessão das autenticações por variante).
    entry: Literal["anyone", "team"] = ENTRY_ANYONE
    modules: TeamModules = Field(default_factory=TeamModules)
    roles: List[TeamRole] = Field(default_factory=list)
    # v0.1.165: avisos por email à equipa (trabalho novo / parado) por área — `TeamNotify`.
    notify: TeamNotify = Field(default_factory=TeamNotify)
    # v0.1.123: sinais da fase 2 da «Saúde da equipa» (ativação dos convites,
    # aprovações «a carimbo», separação de funções, acessos negados). Só a
    # Genesis liga, depois de o DPO validar o tamanho mínimo de grupo, as
    # retenções e o texto de transparência; desligado, o core nem regista os
    # acessos negados.
    insights_phase2: bool = False
    # v0.1.182 (nível 2 da P15 do épico «Agente colega», 26 Nov 2026): números por pessoa no painel do agente.
    # Desligado por omissão; ligar exige a base legal e a confirmação de que os trabalhadores foram informados
    # (`team_people_numbers.people_numbers_problems` — o save do core e o do Studio recusam sem elas).
    people_numbers: TeamPeopleNumbers = Field(default_factory=TeamPeopleNumbers)


# ── Papéis prontos (simples de usar) ─────────────────────────────────────────

_TEMPLATES: Dict[str, List[Dict[str, Any]]] = {
    MODULE_TEAM: [{"id": "gestor-equipa", "label": "Gestor da equipa", "capabilities": ["team.manage"]}],
    MODULE_APPROVALS: [{"id": "aprovador", "label": "Aprovador", "capabilities": ["actions.approve"]}],
    MODULE_QUEUES: [
        {"id": "operador-fila", "label": "Operador da fila", "capabilities": ["queue.operate"]},
        # v0.1.122: só ver (supervisão/consulta).
        {"id": "consulta-fila", "label": "Consulta da fila", "capabilities": ["queue.view"]},
        # v0.1.239: o serviço de arquivo da entidade.
        {"id": "arquivo-fila", "label": "Arquivo dos pedidos", "capabilities": ["queue.archive"]},
        # v0.1.240: quem retém pedidos e recebe o aviso do que se vai apagar.
        {"id": "administrador-fila", "label": "Administrador da fila", "capabilities": ["queue.retain"]},
    ],
    MODULE_CV: [{"id": "recrutador", "label": "Recrutador", "capabilities": ["cv.use"]}],
    MODULE_MINUTES: [{"id": "utilizador-atas", "label": "Utilizador de atas", "capabilities": ["minutes.use"]}],
    MODULE_DOCUMENTS: [{"id": "utilizador-documentos", "label": "Utilizador de documentos",
                        "capabilities": ["documents.use"]}],
    MODULE_VARIANT_ACCESS: [{"id": "utilizador", "label": "Utilizador", "capabilities": ["variant.enter"]}],
    MODULE_INTAKE: [
        {"id": "intake-comercial", "label": "Intake — Comercial", "capabilities": ["intake.view", "intake.create"]},
        {"id": "intake-revisor", "label": "Intake — Revisor", "capabilities": ["intake.view", "intake.review"]},
        {"id": "intake-supervisor", "label": "Intake — Supervisor",
         "capabilities": ["intake.view", "intake.review", "intake.second_review", "intake.export"]},
        {"id": "intake-compliance", "label": "Intake — Compliance",
         "capabilities": ["intake.view", "intake.export", "intake.quality"]},
        # v0.1.120: o par do `Intake.Auditor` do Entra (ver + documentos), para a
        # migração do Intake para a equipa não perder ninguém.
        {"id": "intake-auditor", "label": "Intake — Auditor", "capabilities": ["intake.view", "intake.export"]},
    ],
    MODULE_DOCVER: [
        {"id": "casos-leitor", "label": "Casos — Leitor", "capabilities": ["docver.read"]},
        {"id": "casos-analista", "label": "Casos — Analista", "capabilities": ["docver.read", "docver.write"]},
        {"id": "casos-decisor", "label": "Casos — Decisor", "capabilities": ["docver.read", "docver.decide"]},
        {"id": "casos-evidencia", "label": "Casos — Gestor de evidência",
         "capabilities": ["docver.read", "docver.evidence"]},
        {"id": "casos-admin", "label": "Casos — Administrador", "capabilities": ["docver.admin"]},
    ],
}


def role_templates(module: str) -> List[Dict[str, Any]]:
    """Os papéis prontos de um módulo (cópias novas)."""
    return [dict(r, capabilities=list(r["capabilities"])) for r in _TEMPLATES.get(module, [])]


def capability_of(entry: str) -> Tuple[str, str]:
    """`queue.operate:reclamacoes` → (`queue.operate`, `reclamacoes`)."""
    cid, _, target = str(entry or "").partition(":")
    return cid.strip(), target.strip()


def capability_module(cid: str) -> str:
    for c in CAPABILITIES:
        if c["id"] == cid:
            return c["module"]
    return ""


# ── Áreas disponíveis (v0.1.120, 16 Out 2026) ────────────────────────────────
#
# O Studio e o GAIBO mostram só as áreas que o cliente TEM configuradas — ninguém
# as escolhe à mão (decisão do Bruno, 16 Out 2026). Uma área está disponível
# quando a funcionalidade está configurada no perfil BASE ou em alguma variante:
#   queues          `frontend.features.reviewQueue`
#   approvals       `actionRules.enabled` com alguma regra que peça aprovação (modo ou
#                   limite — `action_rules.rule_uses_approve`)
#   intake          `intake.definitions` não vazio (só o BASE conta para o Intake)
#   docver          `verify_documents` em `tools.enabled`
#   variant_access  `multiProfile.enabled` com alguma variante ativa (só o BASE)
#   cv              `analyse_cv` em `tools.enabled`                       (v0.1.122)
#   minutes         `transcribe_audio` em `tools.enabled` — a transcrição ao vivo
#                   também a exige no genai-core (`live_enabled`)        (v0.1.122)
#   documents       `extract_invoice` ou `generate_boq` em `tools.enabled` (v0.1.122)
# `managed` = a equipa gere a área (`team.enabled` e `team.modules.<área>`).

def _m(d: Any, *path: str) -> Any:
    for k in path:
        if not isinstance(d, Mapping):
            return None
        d = d.get(k)
    return d


def _area_available(area: str, base: Mapping[str, Any], variants: List[Mapping[str, Any]]) -> bool:
    every = [base] + variants
    if area == MODULE_QUEUES:
        return any(_m(p, "frontend", "features", "reviewQueue") is True for p in every)
    if area == MODULE_APPROVALS:
        from genesis_profile_schema.action_rules import rule_uses_approve

        def approves(p: Any) -> bool:
            ar = _m(p, "actionRules")
            rules = _m(ar, "rules")
            return (_m(ar, "enabled") is True and isinstance(rules, list)
                    and any(rule_uses_approve(r) for r in rules))
        return any(approves(p) for p in every)
    if area == MODULE_INTAKE:
        defs = _m(base, "intake", "definitions")
        return isinstance(defs, Mapping) and len(defs) > 0
    tools_for = {MODULE_DOCVER: ("verify_documents",), MODULE_CV: ("analyse_cv",),
                 MODULE_MINUTES: ("transcribe_audio",),
                 MODULE_DOCUMENTS: ("extract_invoice", "generate_boq")}
    if area in tools_for:
        def has_tool(p: Any) -> bool:
            en = _m(p, "tools", "enabled")
            return isinstance(en, list) and any(t in en for t in tools_for[area])
        return any(has_tool(p) for p in every)
    if area == MODULE_VARIANT_ACCESS:
        mp = _m(base, "multiProfile")
        slugs = _m(mp, "slugs") if isinstance(_m(mp, "slugs"), list) else []
        off = _m(mp, "disabledSlugs") if isinstance(_m(mp, "disabledSlugs"), list) else []
        return _m(mp, "enabled") is True and any(s not in off for s in slugs)
    return False


def team_areas(base: Mapping[str, Any], variants: Optional[Mapping[str, Mapping[str, Any]]] = None
               ) -> List[Dict[str, Any]]:
    """`[{"id", "available", "managed"}]` por área, na ordem de `MODULES`.

    `base` é o perfil BASE; `variants` (slug → perfil) as variantes, se se
    souberem — sem elas conta só o base (pode dizer «não disponível» a uma área
    configurada só numa variante: quem chama diz se as leu). Nunca levanta."""
    out: List[Dict[str, Any]] = []
    try:
        base = base if isinstance(base, Mapping) else {}
        vs = [v for v in (variants or {}).values() if isinstance(v, Mapping)] if isinstance(variants, Mapping) else []
        team = _m(base, "team") if isinstance(_m(base, "team"), Mapping) else {}
        mods = _m(team, "modules") if isinstance(_m(team, "modules"), Mapping) else {}
        on = team.get("enabled") is True
        for a in MODULES:
            out.append({"id": a, "available": _area_available(a, base, vs),
                        "managed": on and mods.get(a) is True})
    except Exception:  # noqa: BLE001 — nunca levanta
        return [{"id": a, "available": False, "managed": False} for a in MODULES]
    return out


# ── Problemas ────────────────────────────────────────────────────────────────

def team_problems(profile: Mapping[str, Any]) -> List[Dict[str, str]]:
    """`[{"role_id", "code", "severity"}]` do bloco `team` (vazio = tudo bem).
    Nunca levanta."""
    out: List[Dict[str, str]] = []

    def add(role_id: str, code: str, severity: str) -> None:
        out.append({"role_id": role_id, "code": code, "severity": severity})

    try:
        team = (profile or {}).get("team") or {}
        if not isinstance(team, Mapping):
            return out
        roles = team.get("roles") or []
        if not isinstance(roles, list):
            add("", INVALID_ROLE_ID, ERROR)
            return out
        if len(roles) > MAX_ROLES:
            add("", TOO_MANY, ERROR)
        seen: set = set()
        granted: set = set()
        for raw in roles:
            if not isinstance(raw, Mapping):
                add("", INVALID_ROLE_ID, ERROR)
                continue
            rid = str(raw.get("id") or "")
            if not _ROLE_ID.fullmatch(rid):
                add(rid, INVALID_ROLE_ID, ERROR)
            elif rid in seen:
                add(rid, DUPLICATE_ROLE_ID, ERROR)
            seen.add(rid)
            caps = raw.get("capabilities") or []
            if not isinstance(caps, list) or len(caps) > MAX_CAPABILITIES:
                add(rid, TOO_MANY, ERROR)
                caps = []
            for entry in caps:
                cid, target = capability_of(entry)
                if cid not in CAPABILITY_IDS:
                    add(rid, UNKNOWN_CAPABILITY, ERROR)
                    continue
                if target and (cid not in _TARGETED or not _TARGET.fullmatch(target)):
                    add(rid, INVALID_TARGET, ERROR)
                granted.add(cid)
            entra = raw.get("entra") or {}
            if isinstance(entra, Mapping):
                eroles = entra.get("roles") or []
                egroups = entra.get("groups") or []
                if (not isinstance(eroles, list) or not isinstance(egroups, list)
                        or len(eroles) + len(egroups) > MAX_ENTRA
                        or any(not _ENTRA_ROLE.fullmatch(str(x)) for x in eroles)
                        or any(not _GROUP.fullmatch(str(x)) for x in egroups)):
                    add(rid, INVALID_ENTRA, ERROR)
        if team.get("enabled") is True:
            if "team.manage" not in granted:
                add("", NO_TEAM_MANAGER, WARNING)
            mods = team.get("modules") or {}
            for m in MODULES:
                if isinstance(mods, Mapping) and mods.get(m) is True and not any(
                        capability_module(c) == m for c in granted - _ADD_ONS):
                    add(m, MODULE_WITHOUT_ROLE, WARNING)
    except Exception:  # noqa: BLE001 — nunca levanta
        add("", INVALID_ROLE_ID, ERROR)
    return out
