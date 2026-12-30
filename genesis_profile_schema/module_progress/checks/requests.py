"""checks/requests.py — por onde entram os pedidos: Caixas de email, Canais, Filas, Intake, Captura, Inquéritos e Voz."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Tuple

from pydantic import ValidationError

from ... import queue_candidate as QC, queue_expiry as QE, queue_questionnaire as QQ
from ...capture_archive import regime_on
from ...entity_type import PUBLIC, entity_type, retention_hold
from ...queue_conservation import QueueConservation
from ..cases import definition_has, owner_queues, source_queue
from ..links import MAIN as IN_MAIN, ON, link_state, tool_on
from ..mailboxes import entries_of, on_ingest_channels, queue_used, served
from ..model import DEFAULT, DONE, MAIN, NOTE_DEFAULT, NOTE_FOLLOWS, NOTHING, Ctx, Outcome, decide, done, todo, unknown
from ..values import dicts, dig, items, mapping, queues_of, text, tool_config


# ── Caixas de email (o item é uma fonte) ─────────────────────────────────────

def _src(ctx: Ctx) -> Mapping[str, Any]:
    return ctx.item or {}


def _src_queues(ctx: Ctx) -> Optional[Mapping[str, Any]]:
    return owner_queues(_src(ctx), ctx.profile, ctx.front.owners)


def ingest_mailbox(ctx: Ctx) -> Outcome:
    src = _src(ctx)
    bad = [k for k in ("id", "mailbox") if not text(src.get(k))]
    if bad:
        return todo(*bad)
    if not served(ctx, src):                                 # o core não corre a caixa (`variant_unknown`, `variant_multiprofile_off`)
        return todo("variant_slug", code="variant_not_served")
    # Um email que o IMAP não consegue ler vai sempre para a fila da própria caixa, mesmo com uma rota que apanha tudo.
    needed = {queue_used(ctx, src), source_queue(src) if text(src.get("transport")).lower() == "imap" else None} - {None}
    if not needed:                                           # uma rota leva todos os emails para a Verificação Documental
        return done()
    queues = _src_queues(ctx)
    if queues is None:                                       # a fila é da variante dona, que não se leu
        return unknown("queue_in_variant")
    return done() if needed <= set(queues) else todo("queue", code="queue_missing")


def ingest_connection(ctx: Ctx) -> Outcome:
    """As credenciais vivem no cofre do cliente. Sem nada escrito a ligação é ao Microsoft 365."""
    ok = ctx.fact("ingest.connection")
    if ok is True:
        return done()
    if ok is False:
        return todo("transport", code="connection_failed")
    return unknown("credentials", note=None if text(_src(ctx).get("transport")) else NOTE_DEFAULT)


#: O que a extração de uma caixa pode ter sem definir o que se extrai (`request_payload._configured` do core).
_NEUTRAL = frozenset({"attachments", "deployment", "schema"})


def ingest_extraction(ctx: Ctx) -> Outcome:
    """Sem campos nem instruções próprias o core extrai os de uma ENCOMENDA: certo para encomendas, errado para o resto. Não é
    preciso decidir quando a fila tem a sua extração (`onIngest`) nem quando tem dados ou estados próprios e não grava num
    sistema: o core lê então os dados que ela declara (`ingest/request_payload.own_plan`), ou os de encomenda que ela usa."""
    ext = mapping(_src(ctx).get("extraction"))
    schema = mapping(ext.get("schema"))
    if text(ext.get("prompt")) or any(text(f.get("key")) for k in ("header", "artigos") for f in dicts(schema.get(k))):
        return done()
    used, queues = queue_used(ctx, _src(ctx)), _src_queues(ctx)
    if used is None:                                         # a Verificação Documental lê os documentos pelas regras dela
        return DEFAULT
    if queues is None:                                       # a fila é da variante dona, que não se leu
        return unknown("queue_in_variant")
    queue = mapping(queues.get(used))
    configured = any(v for k, v in ext.items() if k not in _NEUTRAL)
    own = mapping(queue.get("onIngest")).get("extractor") or (
        (items(queue.get("fields")) or items(queue.get("states")))
        and not queue.get("onIngest") and not queue.get("onValidate") and not configured)
    return DEFAULT if own else decide("extraction")


# ── Canais ───────────────────────────────────────────────────────────────────

def channels_inputs(ctx: Ctx) -> Outcome:
    """Declarar a entrada é opcional; o que conta é haver uma caixa ligada."""
    entries = entries_of(ctx)
    return done() if entries is not None and entries.any_live else todo("link:ingest_sources")


# ── Filas (o item é uma fila) ────────────────────────────────────────────────

def _captures(ctx: Ctx) -> bool:
    """A captura só grava com campos e com o fundamento jurídico escrito (`is_available` do core)."""
    return capture_fields(ctx).state == DONE and bool(text(tool_config(ctx.profile, "record_contact_details").get("legal_basis")))


def _case_queue(ctx: Ctx) -> Optional[str]:
    """A fila que recebe os casos decididos: só a primeira que o ligue (`case_followup/config.queue_for` do core)."""
    if "case_queue" not in ctx.memo:
        ctx.memo["case_queue"] = next((str(k) for k, q in queues_of(ctx.profile).items()
                                       if mapping(mapping(q).get("onCaseDecided")).get("enabled") is True), None)
    return ctx.memo["case_queue"]


def _managed(ctx: Ctx) -> bool:
    return QQ.queues_managed(ctx.front.base if ctx.front.variant else ctx.profile)


def _questionnaires(ctx: Ctx) -> Optional[Tuple[set, Dict[str, str]]]:
    """(as filas que recebem de um questionário que funciona, {fila: o que impede o primeiro que não funciona}). None = os questionários
    são do principal, e não se leu."""
    if "questionnaires" not in ctx.memo:
        main = ctx.front.base if ctx.front.variant else ctx.profile
        found = None
        if main is not None:
            queues = queues_of(ctx.profile)
            bad: Dict[Tuple[str, str], str] = {}
            for p in QQ.problems(queues, mapping(main.get("intake")).get("definitions"), team_managed=_managed(ctx),
                                 foreign=ctx.front.separate and ctx.front.foreign is not False):
                bad.setdefault((p.queue, p.definition), p.code)
            why: Dict[str, str] = {}
            for (queue, _definition), code in bad.items():
                why.setdefault(queue, code)
            found = ({str(q) for q, cfg in queues.items() for e in QQ.entries(cfg) if (str(q), str(e["definition"])) not in bad}, why)
        ctx.memo["questionnaires"] = found
    return ctx.memo["questionnaires"]


def _candidates(ctx: Ctx) -> Dict[str, str]:
    """{fila com a entrada dos candidatos ligada: o que a impede}; '' = recebe-os mesmo (só a primeira que a ligue)."""
    if "candidates" not in ctx.memo:
        queues = queues_of(ctx.profile)
        found = {str(q): "" for q, cfg in queues.items() if QC.is_on(cfg)}
        for q, code, _detail in reversed(QC.problems(queues, entity=entity_type(ctx.profile), team_managed=_managed(ctx))):
            found[q] = code                                      # fica o primeiro de cada fila
        if not tool_on(ctx.profile, "analyse_cv"):
            found = {q: "tool_off" for q in found}
        ctx.memo["candidates"] = found
    return ctx.memo["candidates"]


#: Tudo o que `_broken_origin` pode dizer: quem mostra o porquê tem de ter uma frase para cada um.
ORIGIN_CODES = ("case_tool_off", "case_twice", *(f"questionnaire_{c}" for c in QQ.CODES), *(f"candidate_{c}" for c in (*QC.CODES, "tool_off")))


def _broken_origin(ctx: Ctx) -> Optional[Tuple[str, str]]:
    """(campo, código) da primeira entrada desta fila que está escolhida e não entrega nada: um caso decidido, um questionário ou um
    candidato. Os códigos são os do `queue_questionnaire` e do `queue_candidate`, com o nome da entrada à frente."""
    if mapping((ctx.item or {}).get("onCaseDecided")).get("enabled") is True:
        if not tool_on(ctx.profile, "verify_documents"):
            return "onCaseDecided", "case_tool_off"
        if _case_queue(ctx) != ctx.item_key:
            return "onCaseDecided", "case_twice"
    forms = _questionnaires(ctx)
    if forms and ctx.item_key in forms[1]:
        return "onQuestionnaire", f"questionnaire_{forms[1][ctx.item_key]}"
    candidate = _candidates(ctx).get(ctx.item_key)
    return ("onCandidate", f"candidate_{candidate}") if candidate else None


def _other_ways(ctx: Ctx) -> List[str]:
    """As entradas que se escolhem na própria fila: carregar à mão, um caso decidido, um questionário e um candidato, que numa entidade
    pública não existe."""
    return ["onIngest", "onCaseDecided", "onQuestionnaire", *([] if entity_type(ctx.profile) == PUBLIC else ["onCandidate"])]


def _live_inputs(ctx: Ctx, states: Mapping[str, str]) -> set:
    """Por onde chegam MESMO pedidos a esta fila. `states` = as ligações dela que entregam pedidos."""
    forms, entries, here = _questionnaires(ctx), entries_of(ctx), (ctx.front.slug, ctx.item_key)
    out = {k for k, s in states.items() if s == ON} - {"ingest_email", "channel_route"}
    if "capture_lead" in out and not _captures(ctx):
        out.discard("capture_lead")
    if "manual" in (on_ingest_channels(ctx.item) or []):
        out.add("manual")
    if _case_queue(ctx) == ctx.item_key and tool_on(ctx.profile, "verify_documents"):
        out.add("case")
    if forms and ctx.item_key in forms[0]:
        out.add("questionnaire")
    if _candidates(ctx).get(ctx.item_key) == "":
        out.add("candidate")
    if entries is not None and (here in entries.live or here in entries.routed):
        out.add("email")
    return out


def _request_links(ctx: Ctx) -> Dict[str, str]:
    """As ligações do passo «De onde chegam os pedidos» que entregam pedidos (ler o email original não entrega)."""
    from ...module_guides import loaded_guides
    guide = next(g for g in loaded_guides() if g["module"] == ctx.module)
    links = {lk["key"]: lk for lk in guide["links"]}
    keys = next(s for s in guide["steps"] if s["key"] == "sources")["links"]
    return {k: link_state(ctx.module, links[k], ctx) for k in keys if k != "email_content"}


def queue_sources(ctx: Ctx) -> Outcome:
    """Chega MESMO algum pedido a esta fila? Uma entrada a funcionar, o carregamento à mão, um caso decidido na Verificação
    Documental, um questionário respondido ou um candidato marcado com «Avança». Uma ligação feita a uma entrada parada (caixa desligada, rota sem caixa) não chega.
    Uma entrada escolhida que não funciona diz-se pelo código, mesmo que a fila receba por outra."""
    broken, states = _broken_origin(ctx), _request_links(ctx)
    if _live_inputs(ctx, states):
        return done(broken[1] if broken else None)
    if entries_of(ctx) is None:
        return unknown("main_not_read")
    if ctx.front.shared and ctx.item_key in queues_of(ctx.front.base):       # a fila é a do principal: é lá que recebe
        return MAIN
    if broken:
        return todo(broken[0], code=broken[1])
    return todo(*(f"link:{k}" for k, s in states.items() if s != IN_MAIN), *_other_ways(ctx),
                code="input_off" if ON in states.values() else None)


def queue_retention(ctx: Ctx) -> Outcome:
    """Durante quanto tempo se guardam os pedidos concluídos. Decide-o o cliente e não há valor por omissão: enquanto ninguém o disser,
    nada se apaga. Com o regime arquivístico ligado são a classe, o prazo e o destino final (`conservation`); numa entidade privada, um
    prazo em meses (`expiry`). Com o tipo de entidade por confirmar o core não aplica nenhum dos dois: a pergunta espera por esse passo.
    Sem o regime, uma fila onde só entram aprovações não pergunta nada: a prova do que se aprovou tem o prazo do registo dela. Com o regime,
    também uma aprovação é documento de arquivo (`queue_archive/state.is_record` do core)."""
    q = ctx.item or {}
    if regime_on(ctx.profile):
        if not mapping(q.get("conservation")):
            return decide("conservation")
        try:
            QueueConservation.model_validate(dict(q["conservation"]))
        except ValidationError:                              # incompleta: o core não conta prazo nenhum
            return decide("conservation", code="invalid")
        return done()
    if entries_of(ctx) is not None and _live_inputs(ctx, _request_links(ctx)) == {"action_approval"}:
        return Outcome(code="approvals_only")
    unread = _entity_unread(ctx)
    if unread:
        return unknown(unread)
    who = _entity(ctx)
    if entity_type(who) is None:
        return Outcome(note=NOTE_FOLLOWS, code="compliance.entity_type")
    if retention_hold(who):                                  # pública ou concessionária sem o regime: nem prazo nem destino final valem
        return decide("conservation", code="archival_regime_off")
    if entity_type(who) == PUBLIC:                           # decidiu-se por escrito que não tem o regime: o core não apaga pedidos
        return DEFAULT
    period = mapping(q.get("expiry"))
    if not period:
        return decide("expiry")
    if QE.months_of(q) is None:
        return decide("expiry", code="expiry_originals" if QE.problem(q) else "invalid")
    if ctx.front.separate and ctx.front.foreign and not text(period.get("reference")):
        return todo("expiry", code="expiry_reference")       # sem a indicação escrita desse cliente, o core não apaga
    return done()


def _writes_on(ov: Mapping[str, Any]) -> List[str]:
    """As ações que gravam (`onValidate.action`: um id ou uma lista)."""
    raw = ov.get("action")
    return [t for t in (text(x) for x in (raw if isinstance(raw, list) else [raw])) if t]


def queue_erp(ctx: Ctx) -> Outcome:
    """A gravação chega MESMO a fazer-se? O core precisa do servidor (ligado, entre os do cliente) e da ferramenta e, numa fila com passos
    próprios, de uma ação que leve a `validated`: sem ela nunca grava, sem erro nenhum."""
    q = ctx.item or {}
    ov = mapping(q.get("onValidate"))
    server = text(ov.get("server"))
    if not server:
        return todo("onValidate.server", code="erp_no_server")
    if not text(ov.get("tool")):                                 # sem ferramenta o core trata a fila como se não gravasse
        return todo("onValidate.tool", code="erp_no_tool")
    known = [s for s in dicts(dig(ctx.profile, "mcp.servers")) if text(s.get("name")) == server]
    if dig(ctx.profile, "mcp.enabled") is not True or not known or all(s.get("enabled") is False for s in known):
        return todo("onValidate.server", code="erp_server_off" if known else "erp_server_unknown")
    # A fila não leva a identidade de ninguém: com o token de cada utilizador (só existe em `oauth2`), a chamada nunca é autorizada.
    if any(a.get("type") == "oauth2" and a.get("per_user") is True for a in (mapping(s.get("auth")) for s in known)):
        return todo("onValidate.server", code="erp_server_per_user")
    actions = dicts(q.get("actions"))
    if dicts(q.get("states")) and actions:
        writes = _writes_on(ov)
        if not any(text(a.get("id")) in writes and text(a.get("to")) == "validated" for a in actions):
            return todo("onValidate.action", code="erp_never_writes")
    return done()


# ── Intake (o item é um questionário) ────────────────────────────────────────

def intake_started(ctx: Ctx) -> Outcome:
    """O caso escolhe-se ao criar o questionário: existir um é o passo feito."""
    return done()


def intake_texts(ctx: Ctx) -> Outcome:
    return done() if definition_has(ctx.item or {}, "texts") else todo("texts")


def intake_retention(ctx: Ctx) -> Outcome:
    """Sem prazo o save recusa o questionário e o core não cria processos (`retention_required`)."""
    years = mapping((ctx.item or {}).get("retention")).get("years")
    return done() if isinstance(years, int) and not isinstance(years, bool) and years >= 1 else todo("retention")


# ── Captura ──────────────────────────────────────────────────────────────────

_CAPTURE = "tools.config.record_contact_details"


def capture_fields(ctx: Ctx) -> Outcome:
    fields = dicts(tool_config(ctx.profile, "record_contact_details").get("fields"))
    return done() if any(text(f.get("key")) for f in fields) else todo(f"{_CAPTURE}.fields.key")


def _entity(ctx: Ctx) -> Any:
    """O perfil de onde se lê o tipo de entidade da frente: o principal, salvo numa Separada de outro cliente."""
    own = not ctx.front.variant or (ctx.front.separate and ctx.front.foreign)
    return ctx.profile if own else (ctx.front.base or {})


def _entity_unread(ctx: Ctx) -> Optional[str]:
    """Porque não se sabe de que entidade é a frente, ou None = sabe-se."""
    if not ctx.front.variant or (ctx.front.separate and ctx.front.foreign):
        return None
    if ctx.front.separate and ctx.front.foreign is None:
        return "front_owner"
    return "main_not_read" if ctx.front.base is None else None


_ENTITY_TYPE = "compliance.subject_regime.controller_type"


def _todo_with_type(ctx: Ctx, missing: List[str]) -> Outcome:
    """O que falta, com o tipo de entidade no fim. Se só faltar ele e a frente seguir o do principal, diz-se que é lá que se confirma."""
    in_main = ctx.front.shared or (ctx.front.variant and ctx.front.foreign is False)
    return todo(*dict.fromkeys(missing), code="entity_type_in_main" if missing == [_ENTITY_TYPE] and in_main else None)


def capture_legal_basis(ctx: Ctx) -> Outcome:
    from ...capture_basis import has_purpose
    from ...entity_type import entity_type
    cfg = tool_config(ctx.profile, "record_contact_details")
    basis = text(cfg.get("legal_basis"))
    if not basis:
        return decide(f"{_CAPTURE}.legal_basis")
    from ...capture_basis import REFUSED_PUBLIC, REFUSED_UNCONFIRMED, capture_problems
    probs, unread = capture_problems(ctx.profile, entity=_entity(ctx)), _entity_unread(ctx)
    refused = any(p["code"] in (REFUSED_PUBLIC, REFUSED_UNCONFIRMED) for p in probs)
    if refused:                                                 # o cliente escolhe outro fundamento
        return unknown(unread) if unread else decide(f"{_CAPTURE}.legal_basis")
    if not has_purpose(cfg):                                    # também com a ferramenta ainda desligada
        return todo(f"{_CAPTURE}.purpose")
    missing = list(dict.fromkeys(p["loc"] for p in probs))
    if unread and not missing:
        return unknown(unread)
    if not unread and entity_type(_entity(ctx)) is None:        # por confirmar, o Studio não deixa ligar a captura
        missing.append(_ENTITY_TYPE)
    return _todo_with_type(ctx, missing) if missing else done()


def capture_retention(ctx: Ctx) -> Outcome:
    """Sem prazo escrito valem 365 dias. Com o regime arquivístico ligado, o prazo e o destino final são os da fila que recebe os
    contactos: sem uma que exista, o Studio não deixa ligar nem mudar a captura."""
    from ...capture_archive import queue_missing
    return todo(f"{_CAPTURE}.queue", code="capture_queue_missing") if queue_missing(ctx.profile) else DEFAULT


# ── Inquéritos ───────────────────────────────────────────────────────────────

def _survey_codes(ctx: Ctx) -> List[Mapping[str, str]]:
    from ...surveys import survey_problems
    return survey_problems(ctx.profile)                      # o perfil é sempre o efetivo da frente


def surveys_questions(ctx: Ctx) -> Outcome:
    probs = _survey_codes(ctx)
    if any(p["loc"] == "surveys" for p in probs):
        return todo("surveys.items", code="invalid")
    rows = items(dig(ctx.profile, "surveys.items"))
    on = [i for i, s in enumerate(rows) if mapping(s).get("enabled") is True]
    if not on:
        return todo("surveys.items.enabled")
    # Com um só problema no bloco o core não mostra nenhum inquérito (`active_surveys`), mesmo num que esteja desligado.
    bad = any(p["loc"].startswith("surveys.items") for p in probs)
    return todo("surveys.items.questions", code="survey_problems") if bad else done()


def surveys_conditions(ctx: Ctx) -> Outcome:
    """Os trabalhadores informados e, com um inquérito ligado, o que o core exige à volta dele (a política de privacidade em
    https e o responsável pelo tratamento)."""
    from ...entity_type import entity_type
    from ...surveys import _date_of
    informed = mapping(dig(ctx.profile, "surveys.workers_informed"))
    bad = [] if _date_of(informed.get("date")) and text(informed.get("by")) else ["surveys.workers_informed"]
    bad += [p["loc"] for p in _survey_codes(ctx) if not p["loc"].startswith("surveys.items") and p["loc"] != "surveys"]
    on = any(mapping(s).get("enabled") is True for s in items(dig(ctx.profile, "surveys.items")))
    unread = _entity_unread(ctx) if on else None
    if unread and not bad:
        return unknown(unread)
    if on and not unread and entity_type(_entity(ctx)) is None:      # o aviso do inquérito diz o fundamento, que depende do tipo
        bad.append(_ENTITY_TYPE)
    return _todo_with_type(ctx, bad) if bad else done()


# ── Voz ──────────────────────────────────────────────────────────────────────

def voice_phone(ctx: Ctx) -> Outcome:
    """Ligado e com modelo. O número e a rota não estão no perfil: sem o facto `voice.route` diz-se que não se viram."""
    if ctx.front.variant:                                    # o telefone atende sempre com o perfil principal
        return MAIN
    v = mapping(ctx.profile.get("voice"))
    if v.get("enabled") is not True:
        # Só a voz do site: o telefone não faz falta.
        return NOTHING if mapping(v.get("web")).get("enabled") is True else todo("voice.enabled")
    if not text(v.get("deployment")):
        return todo("voice.deployment")
    return done(None if ctx.fact("voice.route") is True else "number_not_seen")


CHECKS = {f.__name__: f for f in (
    ingest_mailbox, ingest_connection, ingest_extraction, channels_inputs, queue_sources, queue_retention, queue_erp,
    intake_started, intake_texts, intake_retention, capture_fields, capture_legal_basis, capture_retention,
    surveys_questions, surveys_conditions, voice_phone)}
