"""checks/assistant.py — o assistente e a conformidade: Identidade, Ecrã, Autenticação, Pesquisa e Conformidade."""

from __future__ import annotations

import re
from typing import Any, Set

from .. import login as L
from ..links import login_mode, tool_on
from ..model import DEFAULT, MAIN, NOTHING, Ctx, Outcome, decide, done, todo, unknown
from ..values import GENESIS_NAMES, dicts, dig, items, mapping, text

#: As 8 perguntas do Anexo III (as chaves que o editor grava em `annex_iii_answers`).
ANNEX_III_AREAS = ("biometric", "critical_infra", "education", "employment", "essential_services", "law_enforcement",
                   "migration_justice", "health_decisions")
#: `core/compliance/data_subject_rights.py`: a forma de um canal que o core aceita mostrar.
_EMAIL = re.compile(r"[A-Za-z0-9._%+\-]{1,64}@[A-Za-z0-9.\-]{1,190}\.[A-Za-z]{2,24}")
_URL = re.compile(r"https://[A-Za-z0-9.\-]{1,190}(:[0-9]{2,5})?(/[A-Za-z0-9._~%!$&'*+,;=:@/\-?#]*)?")


_LINK = re.compile(r"(?i)(?:https?://|www\.)\S+")


def own_name(v: Any) -> bool:
    """Um nome do cliente: escrito e diferente do que vem de origem, que é o da Genesis."""
    return bool(text(v)) and text(v).lower() not in GENESIS_NAMES


def channel_ok(v: Any) -> bool:
    s = text(v)
    s = s[7:] if s.lower().startswith("mailto:") else s
    return bool(_EMAIL.fullmatch(s) or _URL.fullmatch(s))


def identity_who(ctx: Ctx) -> Outcome:
    bad = [f"identity.{k}" for k in ("company_name", "assistant_name") if not own_name(dig(ctx.profile, f"identity.{k}"))]
    return todo(*bad, code="genesis_name") if bad else done()


def identity_language(ctx: Ctx) -> Outcome:
    """«Só dentro de uma lista» com a lista aberta não restringe nada: falta dizer que línguas são."""
    if dig(ctx.profile, "language.strategy") != "restricted":
        return DEFAULT
    allowed = [text(x) for x in items(dig(ctx.profile, "language.allowed")) if text(x)]
    return decide("language.allowed", code="open_list") if not allowed or "*" in allowed else done()


def frontend_branding(ctx: Ctx) -> Outcome:
    b = mapping(dig(ctx.profile, "frontend.branding"))
    if not own_name(b.get("productName")):
        return todo("frontend.branding.productName")
    return done(None if text(b.get("logoLight")) or text(b.get("logoDark")) else "no_logo")


# ── Autenticação ─────────────────────────────────────────────────────────────

def auth_mode(ctx: Ctx) -> Outcome:
    """Só o que está no perfil conta: o site não lê o modo do servidor."""
    if L.mode_of(ctx.profile):
        return done()
    return decide("frontend.auth.mode", code="mode_on_server" if ctx.fact("server_auth_mode") else None)


def _own_app(ctx: Ctx) -> Outcome:
    """A app com que o site faz o login, e que o core valida."""
    state = L.login_state(ctx.profile, separate=ctx.front.separate)
    if state == L.READY:
        return done()
    if state == L.ENV:
        return unknown("server_login")
    if not text(L.auth_of(ctx.profile).get("clientId")):
        return todo("frontend.auth.clientId")
    return todo("frontend.auth.providers", code=L.login_problem(ctx.profile))


def auth_app(ctx: Ctx) -> Outcome:
    if login_mode(ctx) == "none":
        return done("no_login")
    if not text(L.auth_of(ctx.profile).get("clientId")):
        # Sem app própria, quem diz quem é a pessoa é o site do cliente: vale o estado dessa identidade.
        site = auth_widget(ctx)
        if site.state:
            return site
    return _own_app(ctx)


def auth_issuers(ctx: Ctx) -> Outcome:
    auth = L.auth_of(ctx.profile)
    if L.usable_issuers(auth):
        return done()
    return todo("frontend.auth.providers") if L.issuers_needed(auth) else NOTHING


def auth_access(ctx: Ctx) -> Outcome:
    return done() if isinstance(ctx.profile.get("access"), dict) else NOTHING


def auth_step_up(ctx: Ctx) -> Outcome:
    """O core só pede o login a meio da conversa com o modo opcional e com a app do site: sem um dos dois não faz nada."""
    if L.auth_of(ctx.profile).get("stepUp") is not True:
        return NOTHING
    mode = login_mode(ctx)
    if mode is None:
        return unknown("mode_not_read")
    return _own_app(ctx) if mode == "optional" else todo("frontend.auth.mode")


def auth_widget(ctx: Ctx) -> Outcome:
    """`widget_env_mode` = o que as variáveis do servidor dizem: `jwks` (valida pela chave publicada do site, sem segredo),
    `hs256`, `invalid` (o core recusa todos os tokens) ou `unknown`. Numa Separada o core ignora essas variáveis."""
    w = mapping(L.auth_of(ctx.profile).get("widget_identity"))
    if w.get("enabled") is not True:
        return NOTHING
    server, ref = None if ctx.front.separate else ctx.fact("widget_env_mode"), w.get("secret_ref")
    if server == "invalid":
        return todo(code="widget_server_invalid")
    if server == "unknown":
        return unknown("widget_server_unread")
    if server == "jwks" or L.widget_secret_ok(ref):
        return done()
    if server is None and not ctx.front.separate and not text(ref):
        return unknown("widget_server_unread")                 # pode validar pela chave do site
    return todo("frontend.auth.widget_identity.secret_ref")


# ── Pesquisa no conhecimento ─────────────────────────────────────────────────

def _index_names(profile: Any) -> Set[str]:
    v = dig(profile, "retrieval.search_index_names")
    return {text(x).lower() for x in (v.split(",") if isinstance(v, str) else items(v)) if text(x)}


def _many_indexes(profile: Any) -> bool:
    return any(text(i.get("name")) for i in dicts(dig(profile, "retrieval.indexes")))


def retrieval_in_use(ctx: Ctx) -> Outcome:
    on = ctx.front.kb_dropped or tool_on(ctx.profile, "search_knowledge_base") or _index_names(ctx.profile)
    return done() if on else todo()


def retrieval_indexes(ctx: Ctx) -> Outcome:
    """O core pesquisa nos `search_index_names`; o `indexes` só lhes dá peso e ordem. Uma Separada nunca usa o índice do
    principal: o core recusa-a (`front_isolation.isolation_problem`). O core compara também com as outras Partilhadas, que
    daqui não se veem: essas, a trava do Guardar recusa-as."""
    if not ctx.front.kb_dropped and not tool_on(ctx.profile, "search_knowledge_base"):
        return todo("link:kb_tool")
    names = _index_names(ctx.profile)
    if names:
        if not ctx.front.separate:
            return done()
        if ctx.front.base is None:
            return unknown("main_not_read")
        main = _index_names(ctx.front.base)
        if names & main:
            return todo("retrieval.search_index_names", code="index_of_main")
        return done() if main else unknown("main_index_not_seen")        # o do principal vem do servidor: não se compara
    if ctx.front.separate:                                  # o core tira-lhe a pesquisa: não usa o índice do servidor
        return todo("retrieval.search_index_names")
    server = ctx.fact("server_index")                       # o índice do servidor: vale quando o perfil não escreve nenhum
    if server is True:
        return done("index_on_server")
    return todo("retrieval.search_index_names", code="no_index") if server is False else unknown("server_index")


def retrieval_multi_index(ctx: Ctx) -> Outcome:
    return done() if _many_indexes(ctx.profile) else NOTHING


# ── Conformidade ─────────────────────────────────────────────────────────────

def compliance_entity_type(ctx: Ctx) -> Outcome:
    """O tipo é da ENTIDADE: uma Partilhada e uma Separada do mesmo cliente seguem o principal."""
    from ...entity_type import entity_type
    if ctx.front.shared or (ctx.front.variant and ctx.front.foreign is False):
        return MAIN
    if ctx.front.variant and ctx.front.foreign is None:
        return unknown("front_owner")
    return done() if entity_type(ctx.profile) else decide("compliance.subject_regime.controller_type")


def compliance_classification(ctx: Ctx) -> Outcome:
    cls = mapping(dig(ctx.profile, "compliance.classification"))
    answers = mapping(cls.get("annex_iii_answers"))
    bad = []
    if not all(isinstance(answers.get(k), bool) for k in ANNEX_III_AREAS):
        bad.append("compliance.classification.annex_iii_answers")
    if cls.get("risk_level") not in ("minimal", "limited", "high"):
        bad.append("compliance.classification.risk_level")
    return decide(*bad) if bad else done()


def compliance_data_subject(ctx: Ctx) -> Outcome:
    """O que o core mostra a quem pede para apagar os dados (`data_subject_rights.resolve`): sem os campos próprios usa o
    nome da empresa (nunca o da Genesis) e a política de privacidade."""
    from ...surveys import has_controller
    rights = mapping(dig(ctx.profile, "compliance.data_subject_rights"))
    bad = []
    # O core tira os endereços de um nome (`clean_name`): um que seja só isso deixa o pedido sem responsável.
    named = {"compliance": {"data_subject_rights": {"controller_name": _LINK.sub(" ", text(rights.get("controller_name")))}},
             "identity": {"company_name": _LINK.sub(" ", text(dig(ctx.profile, "identity.company_name")))}}
    if not has_controller(named):
        bad.append("compliance.data_subject_rights.controller_name")
    if not channel_ok(rights.get("request_channel")) and not channel_ok(dig(ctx.profile, "frontend.privacyPolicyUrl")):
        bad.append("compliance.data_subject_rights.request_channel")
    return todo(*bad) if bad else done()


CHECKS = {f.__name__: f for f in (
    identity_who, identity_language, frontend_branding, auth_mode, auth_app, auth_issuers, auth_access, auth_step_up,
    auth_widget, retrieval_in_use, retrieval_indexes, retrieval_multi_index, compliance_entity_type, compliance_classification,
    compliance_data_subject)}
