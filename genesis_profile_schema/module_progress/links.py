"""
module_progress/links.py — o estado de cada ligação entre módulos (`module_guides.links_for`).

`on` ligada · `off` desligada · `broken` nomeia uma fila que não existe · `main` vive no perfil principal ·
`unknown` não se confirma daqui. A regra genérica é a do «Mapa» do editor (o caminho da ligação, com o valor `expects`);
as que não cabem nela têm uma função, pela chave da ligação. O módulo que DECLARA a ligação é o que a recebe: a mesma
ligação dá o mesmo estado vista dos dois lados.
"""

from __future__ import annotations

from typing import Any, Callable, Dict, FrozenSet, List, Mapping, Optional, Tuple

from . import login as L
from .cases import owner_queues, source_queue
from .mailboxes import DOCVER, entries_of, queue_used
from .model import Ctx, Front
from .values import dicts, feature_on, mapping, queues_of, text, tool_config, tools_on

ON, OFF, BROKEN, MAIN, UNKNOWN = "on", "off", "broken", "main", "unknown"
LINK_STATES = (ON, OFF, BROKEN, MAIN, UNKNOWN)

#: Blocos que só funcionam com `enabled: true` (o core exige o `true` escrito).
_OFF_UNLESS_ENABLED = frozenset({"team", "voice", "contacts"})


def lives_in_main(root: str, front: Front) -> bool:
    """O bloco vale em todas as frentes e só se lê e muda no principal. A equipa de uma Separada é dela."""
    if not front.variant:
        return False
    return root in ("channels", "ingest", "intake", "multiProfile") or (root == "team" and not front.separate)


def _on(v: bool) -> str:
    return ON if v else OFF


def _values(profile: Any, path: str) -> List[Any]:
    root = path.split(".", 1)[0]
    if root in _OFF_UNLESS_ENABLED and mapping(mapping(profile).get(root)).get("enabled") is not True:
        return []
    cur: List[Any] = [profile]
    for part in path.split("."):
        nxt: List[Any] = []
        for v in cur:
            for it in v if isinstance(v, list) else [v]:
                if isinstance(it, Mapping) and part in it and (it is profile or it.get("enabled") is not False):
                    nxt.append(it[part])
        cur = nxt
    return [x for v in cur for x in (v if isinstance(v, list) else [v])]


def _written(v: Any) -> bool:
    if v is None or v is False:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    return len(v) > 0 if isinstance(v, (Mapping, list)) else True


def _generic(link: Mapping[str, Any], profile: Any) -> str:
    path = str(link.get("path") or "")
    parts = path.split(".")
    if parts[:2] == ["tools", "config"] and len(parts) > 2 and parts[2] not in tools_on(profile):
        return OFF
    vals = [v for v in _values(profile, path) if _written(v)]
    expects = link.get("expects")
    if not vals:
        return OFF
    return _on(expects is None or any(type(v) is type(expects) and v == expects for v in vals))


# ── ligações com regra própria ───────────────────────────────────────────────

def _team_area(area: str) -> Callable[[Ctx], str]:
    def rule(ctx: Ctx) -> str:
        team = mapping(ctx.profile.get("team"))
        return _on(team.get("enabled") is True and mapping(team.get("modules")).get(area) is True)
    return rule


def _team_only(ctx: Ctx) -> bool:
    """«Só a equipa» obriga o login no principal e em todas as Partilhadas, seja qual for o modo (`team/entry.forces_login`)."""
    where = ctx.front.base if ctx.front.shared and ctx.front.base is not None else ctx.profile
    team = mapping(mapping(where).get("team"))
    return not ctx.front.separate and team.get("enabled") is True and team.get("entry") == "team"


def login_mode(ctx: Ctx) -> Optional[str]:
    if _team_only(ctx):
        return "required"
    return L.effective_mode(ctx.profile, separate=ctx.front.separate, server=ctx.fact("server_auth_mode"))


def _login_required(ctx: Ctx) -> str:
    """Obrigatório E configurado: `required` sem login configurado deixa a frente sem acesso."""
    mode = login_mode(ctx)
    if mode is None:                                         # pode ser obrigatório no servidor, que daqui não se vê
        return OFF if L.login_state(ctx.profile, separate=ctx.front.separate) == L.MISSING else UNKNOWN
    if mode != "required":
        return OFF
    return {L.READY: ON, L.ENV: UNKNOWN, L.MISSING: OFF}[L.login_state(ctx.profile, separate=ctx.front.separate)]


def _login_any(ctx: Ctx) -> str:
    if login_mode(ctx) == "none":
        return OFF
    return {L.READY: ON, L.ENV: UNKNOWN, L.MISSING: OFF}[L.login_state(ctx.profile, separate=ctx.front.separate)]


def _team_login(ctx: Ctx) -> str:
    """A equipa pede um login em QUALQUER frente: sem ele neste perfil, pode estar numa variante."""
    state = _login_any(ctx)
    slugs = mapping(ctx.profile.get("multiProfile")).get("slugs")
    return UNKNOWN if state == OFF and isinstance(slugs, list) and slugs else state


def _high_risk(ctx: Ctx) -> str:
    """A triagem de CVs é alto risco (Anexo III, ponto 4): o nível, a resposta do emprego e as obrigações ligadas."""
    c = mapping(ctx.profile.get("compliance"))
    cls = mapping(c.get("classification"))
    return _on(cls.get("risk_level") == "high" and mapping(cls.get("annex_iii_answers")).get("employment") is True
               and mapping(c.get("high_risk")).get("enabled") is True)


def _contacts_timeline(ctx: Ctx) -> str:
    c = mapping(ctx.profile.get("contacts"))
    return _on(c.get("enabled") is True and c.get("link_intake") is True)


def _aging_alerts(ctx: Ctx) -> str:
    if ctx.front.variant:
        return MAIN
    return _on(mapping(mapping(ctx.profile.get("ingest")).get("alerts")).get("enabled") is True)


def _docver_email(ctx: Ctx) -> str:
    if ctx.front.variant:
        return MAIN
    entries = entries_of(ctx)
    return UNKNOWN if entries is None else _on("" in entries.cases)


# ── ligações de UMA fila (`ctx.item_key` = o nome dela) ──────────────────────

def _queue_email(ctx: Ctx) -> str:
    if ctx.module == "ingest" and ctx.item is not None:       # vista da caixa: a fila de destino existe?
        if queue_used(ctx, ctx.item) != source_queue(ctx.item):    # uma rota leva todos os emails para outro sítio
            return OFF
        queues = owner_queues(ctx.item, ctx.profile, ctx.front.owners)
        return UNKNOWN if queues is None else ON if source_queue(ctx.item) in queues else BROKEN
    entries = entries_of(ctx)
    return UNKNOWN if entries is None else _on((ctx.front.slug, ctx.item_key) in entries.fed)


def _routes_to_queues(profile: Any) -> FrozenSet[str]:
    routes = dicts(mapping(mapping(profile).get("channels")).get("routes"))
    return frozenset(text(mapping(r.get("to")).get("queue")) for r in routes
                     if r.get("enabled") is not False and mapping(r.get("to")).get("module") == "queue")


def _queue_route(ctx: Ctx) -> str:
    """No principal basta a rota estar ligada a esta fila; numa variante, tem de lá passar uma caixa dela."""
    entries = entries_of(ctx)
    if entries is None:
        return UNKNOWN
    if ctx.front.variant:
        return _on((ctx.front.slug, ctx.item_key) in entries.routed)
    if "routes_to" not in ctx.memo:
        ctx.memo["routes_to"] = _routes_to_queues(ctx.profile)
    return _on(ctx.item_key in ctx.memo["routes_to"])


def _queue_tool(tool: str) -> Callable[[Ctx], str]:
    def rule(ctx: Ctx) -> str:
        return _on(tool in tools_on(ctx.profile) and text(tool_config(ctx.profile, tool).get("queue")) == ctx.item_key)
    return rule


def _queue_voice(ctx: Ctx) -> str:
    """O telefone corre sempre no perfil principal (`voice/session.py` do core)."""
    if ctx.front.variant:
        return MAIN
    v = mapping(ctx.profile.get("voice"))
    reg = mapping(v.get("call_register"))
    return _on(v.get("enabled") is True and (text(v.get("queue")) == ctx.item_key or (
        reg.get("enabled") is True and text(reg.get("info_queue")) == ctx.item_key)))


def _queue_minutes(ctx: Ctx) -> str:
    return _on("transcribe_audio" in tools_on(ctx.profile)
               and text(mapping(ctx.profile.get("audio")).get("minutes_action_items_queue")) == ctx.item_key)


def rule_in_front(rule: Mapping[str, Any], front: Front) -> bool:
    """A regra vale nesta frente? (`correction_target.fronts_match` do core: vazio ou «*» = todas, `_base` = o principal.)"""
    fronts = rule.get("variants")
    if fronts is None or fronts == "":
        return True
    if not isinstance(fronts, (list, tuple)):
        return False
    names = [str(v).strip().lower() for v in fronts if str(v).strip()]
    return not names or "*" in names or (front.slug or "_base") in names


def _approval_queues(ctx: Ctx) -> FrozenSet[str]:
    """As filas onde uma regra LIGADA desta frente põe aprovações; uma regra só de registo não põe nada."""
    from ..action_rules import rule_uses_approve
    block = mapping(ctx.profile.get("actionRules"))
    if block.get("enabled") is not True:
        return frozenset()
    return frozenset(text(mapping(r.get("approval")).get("queue")) for r in dicts(block.get("rules"))
                     if r.get("log_only") is not True and rule_uses_approve(r) and rule_in_front(r, ctx.front))


def _queue_approval(ctx: Ctx) -> str:
    if "approvals" not in ctx.memo:
        ctx.memo["approvals"] = _approval_queues(ctx)
    return _on(ctx.item_key in ctx.memo["approvals"])


def _surveys_privacy(ctx: Ctx) -> str:
    from ..surveys import https_policy
    return _on(bool(https_policy(ctx.profile)))


#: (módulo que declara a ligação, chave) → regra.
_RULES: Dict[Tuple[str, str], Callable[[Ctx], str]] = {
    ("cv_screening", "login"): _login_required,
    ("cv_screening", "high_risk"): _high_risk,
    ("cv_screening", "recruiters"): _team_area("cv"),
    ("doc_verification", "login"): _login_required,
    ("doc_verification", "email"): _docver_email,
    ("intake", "team_roles"): _team_area("intake"),
    ("intake", "contacts_timeline"): _contacts_timeline,
    ("ingest", "aging_alerts"): _aging_alerts,
    ("surveys", "privacy"): _surveys_privacy,
    ("team", "login"): _team_login,
    ("mcp_server", "login"): _login_any,
}
#: As que só têm resposta para uma fila (sem fila, a regra genérica do caminho).
_QUEUE_RULES: Dict[str, Callable[[Ctx], str]] = {
    "ingest_email": _queue_email,
    "channel_route": _queue_route,
    "chat_ticket": _queue_tool("create_ticket"),
    "capture_lead": _queue_tool("record_contact_details"),
    "email_content": _queue_tool("get_email_content"),
    "voice_phone": _queue_voice,
    "minutes_items": _queue_minutes,
    "action_approval": _queue_approval,
}


def link_state(owner: str, link: Mapping[str, Any], ctx: Ctx) -> str:
    """O estado da ligação `link`, declarada pelo módulo `owner`, para a frente (e o item) de `ctx`."""
    key, path = str(link.get("key") or ""), str(link.get("path") or "")
    if owner == "review_queues" and ctx.item is not None and key in _QUEUE_RULES:
        return _QUEUE_RULES[key](ctx)
    # As outras não dependem do item: calculam-se uma vez.
    known = ctx.memo.setdefault("links", {})
    name = (owner, key, path)
    if name not in known:
        known[name] = _module_link(owner, link, key, path, ctx)
    return known[name]


def _module_link(owner: str, link: Mapping[str, Any], key: str, path: str, ctx: Ctx) -> str:
    if (owner, key) in _RULES:
        rule = _RULES[(owner, key)]
        if lives_in_main(path.split(".", 1)[0], ctx.front):
            return MAIN
        return rule(ctx)
    if lives_in_main(path.split(".", 1)[0], ctx.front):
        return MAIN
    state = _generic(link, ctx.profile)
    if state == ON and owner == "review_queues" and path.endswith("queue"):
        # Uma ligação que entra numa fila guarda o NOME dela: o nome tem de existir. Uma caixa sem fila usa o seu id.
        names = ([source_queue(s) for s in dicts(mapping(ctx.profile.get("ingest")).get("sources"))]
                 if path == "ingest.sources.queue" else [text(v) for v in _values(ctx.profile, path)])
        if any(n and n not in queues_of(ctx.profile) for n in names):
            return BROKEN
    return state


def owner_of(module: str, link: Mapping[str, Any], declared: List[Mapping[str, Any]]) -> str:
    """Quem declara uma ligação devolvida por `links_for(module)`: o próprio módulo, ou o outro lado."""
    mine = any(d.get("key") == link.get("key") and d.get("module") == link.get("module") and d.get("path") == link.get("path")
               and d.get("direction") == link.get("direction") for d in declared)
    return module if mine else str(link.get("module") or "")


def step_links_state(ctx: Ctx, *skip: str) -> Dict[str, str]:
    """`{chave: estado}` das ligações do passo atual, sem as de `skip`."""
    from ..module_guides import loaded_guides
    guide = next((g for g in loaded_guides() if g["module"] == ctx.module), {})
    step = next((s for s in guide.get("steps") or [] if s["key"] == ctx.step), {})
    by_key = {lk["key"]: lk for lk in guide.get("links") or []}
    return {k: link_state(ctx.module, by_key[k], ctx) for k in step.get("links") or [] if k not in skip}


def tool_on(profile: Any, tool: str) -> bool:
    return tool in tools_on(profile)


def workspace_on(profile: Any) -> bool:
    return feature_on(profile, "toolWorkspace")


__all__ = ["BROKEN", "DOCVER", "LINK_STATES", "MAIN", "OFF", "ON", "UNKNOWN", "link_state", "lives_in_main", "login_mode", "owner_of",
           "rule_in_front", "step_links_state", "tool_on", "workspace_on"]
