"""checks/documents.py — os módulos com espaço próprio: Triagem de CVs, Verificação Documental, Reuniões e atas."""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Mapping, Tuple

from ..cases import docver_cases, meetings_cases, minutes_of
from ..links import OFF, UNKNOWN, login_mode, step_links_state, tool_on, workspace_on
from ..model import DEFAULT, MAIN, NOTHING, Ctx, Outcome, decide, done, todo, unknown
from ..mailboxes import entries_of
from ..values import dicts, dig, items, mapping, queues_of, text, tool_config
from .assistant import own_name


def _links_ready(ctx: Ctx, *optional: str) -> Outcome:
    """Todas as ligações do passo ligadas (as opcionais não contam)."""
    states = step_links_state(ctx, *optional)
    off = [f"link:{k}" for k, s in states.items() if s == OFF]
    if off:
        return todo(*off)
    if UNKNOWN not in states.values():
        return done()
    return unknown("mode_not_read" if login_mode(ctx) is None else "server_login")


# ── Triagem de CVs ───────────────────────────────────────────────────────────

_CV = "tools.config.analyse_cv"
_NOTICE_EMAIL = re.compile(r"[^@\s]{1,64}@[^@\s]{1,253}\.[A-Za-z]{2,24}")
_NOTICE_URL = re.compile(r"https://[^\s]{3,300}")


def cv_prepare(ctx: Ctx) -> Outcome:
    if not tool_on(ctx.profile, "analyse_cv"):
        return todo("link:tool")
    return _links_ready(ctx, "recruiters")


def cv_notices(ctx: Ctx) -> Outcome:
    """Os textos têm versão do produto; do cliente são a empresa (senão a da Identidade) e o contacto para os candidatos
    (`tools/cv_analysis/jobs/notice_settings.py` do core)."""
    n = mapping(tool_config(ctx.profile, "analyse_cv").get("candidate_notice"))
    contact = text(n.get("contact"))
    bad = []
    if not (_NOTICE_EMAIL.fullmatch(contact) or _NOTICE_URL.fullmatch(contact)):
        bad.append(f"{_CV}.candidate_notice.contact")
    if not text(n.get("company")) and not own_name(dig(ctx.profile, "identity.company_name")):
        bad.append(f"{_CV}.candidate_notice.company")
    return todo(*bad) if bad else done()


# ── Verificação Documental ───────────────────────────────────────────────────

_DV = "tools.config.verify_documents"


def docver_purpose(ctx: Ctx) -> Outcome:
    """Um esquema que é um caso de uso conhecido: um valor escrito à mão no JSON não conta."""
    return done() if docver_cases(ctx.profile) else todo(f"{_DV}.scheme")


def docver_prepare(ctx: Ctx) -> Outcome:
    return _links_ready(ctx, "people")


def docver_matrix(ctx: Ctx) -> Outcome:
    """As decisões do apoio jurídico: que células faltam só se sabe com o catálogo do esquema, que está no core."""
    pending = ctx.fact("docver_matrix_pending")
    if not isinstance(pending, int) or isinstance(pending, bool):
        return unknown("catalogue_not_read")
    return decide(f"{_DV}.rules") if pending else done()


def docver_case_entry(ctx: Ctx) -> Outcome:
    if ctx.front.variant:
        return MAIN
    entries = entries_of(ctx)
    return done() if entries is not None and "" in entries.cases else NOTHING


# ── Reuniões e atas ──────────────────────────────────────────────────────────

#: Quem preside quando a biblioteca não conhece o órgão.
_CHAIR_FALLBACK = ("presidente",)


def _key(v: Any) -> str:
    """`meeting.name_key` do core: sem acentos, maiúsculas nem espaços a mais."""
    s = unicodedata.normalize("NFKD", str(v or ""))
    return " ".join(s.encode("ascii", "ignore").decode("ascii").lower().split())


def _chair_roles(organ_type: Any) -> Tuple[str, ...]:
    from ...minutes_library import organ_info
    info = organ_info(organ_type or "camara_municipal")
    return tuple(_key(r) for r in (info or {}).get("preside") or _CHAIR_FALLBACK)


def has_chair(minutes: Mapping[str, Any]) -> bool:
    roles = _chair_roles(minutes.get("organ_type"))
    return any(_key(m.get("role")) == r or _key(m.get("role")).startswith(r + " ")
               for m in dicts(minutes.get("members")) if text(m.get("name")) for r in roles)


def audio_purpose(ctx: Ctx) -> Outcome:
    return done() if meetings_cases(ctx.profile) else todo("audio.live_transcription_enabled")


def audio_live(ctx: Ctx) -> Outcome:
    bad = []
    if not tool_on(ctx.profile, "transcribe_audio"):
        bad.append("link:tool")
    if dig(ctx.profile, "audio.live_transcription_enabled") is not True:
        bad.append("audio.live_transcription_enabled")
    if not workspace_on(ctx.profile):
        bad.append("link:workspace")
    return todo(*bad) if bad else done()


def audio_legal_model(ctx: Ctx) -> Outcome:
    """O órgão, os membros com cargo e quem preside: sem ele a ata sai com «[PRESIDENTE A CONFIRMAR]»."""
    from ...minutes_library import organ_info
    m = minutes_of(ctx.profile)
    if organ_info(m.get("organ_type") or "camara_municipal") is None:      # o core não faz a ata de um órgão que não conhece
        return todo("audio.municipal_minutes.organ_type", code="organ_unknown")
    members = [x for x in dicts(m.get("members")) if text(x.get("name"))]
    bad = []
    if not text(m.get("organ_name")):
        bad.append("audio.municipal_minutes.organ_name")
    if not members:
        bad.append("audio.municipal_minutes.members.name")
    if members and not (all(text(x.get("role")) for x in members) and has_chair(m)):
        bad.append("audio.municipal_minutes.members.role")
    code = "no_chair" if members and all(text(x.get("role")) for x in members) and not has_chair(m) else None
    return todo(*bad, code=code) if bad else done()


def audio_vocabulary(ctx: Ctx) -> Outcome:
    return done() if items(dig(ctx.profile, "audio.phrase_list")) else NOTHING


def audio_retention(ctx: Ctx) -> Outcome:
    return DEFAULT if dig(ctx.profile, "audio.files_retention_days") is None else done()


def audio_team(ctx: Ctx) -> Outcome:
    if ctx.front.shared:
        return MAIN
    team = mapping(ctx.profile.get("team"))
    return done() if team.get("enabled") is True and mapping(team.get("modules")).get("minutes") is True else NOTHING


def audio_actions(ctx: Ctx) -> Outcome:
    name = text(dig(ctx.profile, "audio.minutes_action_items_queue"))
    if not name:
        return NOTHING
    if name in queues_of(ctx.profile):
        return done()
    # Numa Partilhada com o principal por ler, a fila pode ser a dele.
    return unknown("main_not_read") if ctx.front.shared and ctx.front.base is None \
        else todo("audio.minutes_action_items_queue", code="queue_missing")


CHECKS = {f.__name__: f for f in (
    cv_prepare, cv_notices, docver_purpose, docver_prepare, docver_matrix, docver_case_entry, audio_purpose, audio_live,
    audio_legal_model, audio_vocabulary, audio_retention, audio_team, audio_actions)}
