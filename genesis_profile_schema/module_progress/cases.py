"""
module_progress/cases.py — o que um item já tem e o caso de uso dele, para saber que passos aparecem.

Lê o perfil CRU, como o editor do Studio o lê para desenhar a vista guiada (as regras vinham do agente do Studio,
`agent/tools/module_setup_tools.py`, que passou a usar estas).
"""

from __future__ import annotations

from typing import Any, Dict, List, Mapping, Optional, Set

from .values import dicts, items, mapping, present, queues_of, text

LEGAL_CASES = frozenset({"municipal", "public_body", "private_body"})
_MAX_SLA = 8784            # um ano em horas (o teto do editor)
#: As rotas por rótulo que o core lê (`ingest/routing._MAX_ROUTES`).
_MAX_LABELS = 50


def _n(v: Any) -> bool:
    return isinstance(v, list) and len(v) > 0


def _sla_ok(v: Any) -> bool:
    if isinstance(v, bool) or v is None or str(v).strip() == "":
        return False
    try:
        n = float(v)
    except (TypeError, ValueError):
        return False
    return 0 < n <= _MAX_SLA


# ── filas (`reviewQueues`) ───────────────────────────────────────────────────

def queue_has(q: Mapping[str, Any], field: str) -> bool:
    """O campo conta como preenchido nesta fila? Ciclo próprio = `states` e `actions` não vazios."""
    v = q.get(field)
    lifecycle = _n(q.get("states")) and _n(q.get("actions"))
    if field == "label":
        return bool(text(v))
    if field == "businessKey":
        return bool(text(mapping(v).get("prefix")))
    if field in ("states", "actions"):
        return (not lifecycle) or _n(v)
    if field == "fields":
        return _n(v) or (v is not None and not isinstance(v, list))
    if field in ("summaryTables", "summaryTotals", "lineAmounts"):
        return bool(dicts(v)) if isinstance(v, list) else v is not None
    if field in ("leadColumns", "columnPlaceholders", "display"):
        return len(v) > 0 if isinstance(v, Mapping) else v is not None
    if field == "stepGroups":
        return lifecycle and _n(v)
    if field in ("documents", "conservation", "expiry"):
        return v is not None
    if field == "onQuestionnaire":
        return bool(dicts(v)) if isinstance(v, list) else v is not None
    if field in ("onCaseDecided", "onCandidate"):
        return mapping(v).get("enabled") is True
    if field in ("operatorNotes", "comments", "citizenMessages"):
        return v is True
    if field == "attachments":
        return mapping(v).get("add") is True
    if field == "numberFields":
        return any(text(x) for x in items(v))
    if field == "onValidate":
        # Também a meio (sem servidor): quem a começou a configurar quer gravar, e o passo diz o que falta.
        ov = mapping(v)
        return bool(text(ov.get("server")) or mapping(ov.get("mapping")) or ov.get("action"))
    if field == "onIngest":
        return bool(mapping(v).get("extractor"))
    if field in ("notifications", "gates", "triggers"):
        return lifecycle and _n(v)
    if field == "sla":
        sla = mapping(v)
        return _sla_ok(sla.get("value")) or any(_sla_ok(x) for x in mapping(sla.get("by_urgency")).values())
    return False


def approval_queues(profile: Any) -> Set[str]:
    """As filas que alguma regra de ações nomeia, ligada ou não."""
    rules = dicts(mapping(mapping(profile).get("actionRules")).get("rules"))
    return {text(mapping(r.get("approval")).get("queue")) for r in rules} - {""}


def queue_case(name: str, q: Mapping[str, Any], profile: Any, approvals: Optional[Set[str]] = None) -> str:
    """`approvals` = as `approval_queues` já lidas, para quem percorre muitas filas."""
    if queue_has(q, "onValidate"):
        return "orders_erp"
    p = mapping(profile)
    if name and name in (approval_queues(profile) if approvals is None else approvals):
        return "approvals"
    if name and text(mapping(p.get("voice")).get("queue")) == name:
        return "citizen_requests"
    return "citizen_requests" if _n(q.get("notifications")) else "simple"


# ── caixas de email (`ingest.sources`) ───────────────────────────────────────

def source_has(src: Mapping[str, Any], field: str) -> bool:
    v = src.get(field)
    if field == "classifier":
        c = mapping(v)
        t = mapping(c.get("triage"))
        return bool(text(c.get("hints"))) or _n(c.get("labels")) or _n(c.get("labels_process")) \
            or _n(t.get("urgency")) or _n(t.get("departments"))
    if field == "routes":
        return _n(v)
    if field == "ignore":
        i = mapping(v)
        return _n(i.get("senders")) or _n(i.get("domains")) or _n(i.get("subject_patterns"))
    if field == "accept":
        return _n(mapping(v).get("rules"))
    if field == "transport":
        return bool(text(v))
    if field == "enabled":
        return v is not False
    if isinstance(v, str):
        return bool(text(v))
    if isinstance(v, (list, Mapping)):
        return len(v) > 0
    return v is not None


def source_on(src: Mapping[str, Any]) -> bool:
    """Ligada como o core a lê (`source.get("enabled", True)`)."""
    return bool(src.get("enabled", True))


def source_queue(src: Mapping[str, Any]) -> str:
    """A fila da fonte: `queue`, senão o `id`. Só com espaços não é o `id`: o core fica sem fila (`pipeline.run_source`)."""
    return text(src.get("queue") or src.get("id"))


def owner_queues(src: Mapping[str, Any], profile: Any, owners: Mapping[str, Any]) -> Optional[Mapping[str, Any]]:
    """As filas onde a caixa entrega: as do principal, ou as da variante dona (`owners` = os perfis delas que se leram). None = por ler."""
    slug = text(src.get("variant_slug")).lower()
    if not slug:
        return queues_of(profile)
    return queues_of(owners[slug]) if isinstance(owners.get(slug), Mapping) else None


def queues_of_source(src: Mapping[str, Any]) -> List[str]:
    """Todas as filas que a fonte alimenta: a dela, as das rotas por rótulo e a de triagem (`ingest/routing.candidate_queues` do core: uma rota sem
    rótulo não encaminha, e num rótulo repetido ganha a primeira)."""
    routes: Dict[str, str] = {}
    for r in dicts(items(src.get("routes"))[:_MAX_LABELS]):
        if text(r.get("label")) and text(r.get("queue")):
            routes.setdefault(text(r.get("label")).lower(), text(r.get("queue")))
    return [q for q in (source_queue(src), *routes.values(), text(src.get("triage_queue"))) if q]


def source_case(src: Mapping[str, Any]) -> str:
    if source_has(src, "routes") or text(src.get("triage_queue")) or mapping(src.get("classifier")).get("triage"):
        return "service_requests"
    schema = mapping(mapping(src.get("extraction")).get("schema"))
    return "orders" if _n(schema.get("header")) or _n(schema.get("artigos")) else "simple"


# ── questionários (`intake.definitions`) ─────────────────────────────────────

_INTAKE_CASES = {
    "onboarding": "data_collection", "consent": "consent", "appropriateness": "investor_profile",
    "suitability": "investor_profile", "eligibility": "eligibility", "conflict_of_interest": "declarations",
    "supplier_due_diligence": "supplier",
}


def definition_has(d: Mapping[str, Any], field: str) -> bool:
    if field == "texts":
        t = mapping(d.get("texts"))
        return any(present(mapping(t.get(k)).get("text")) for k in ("intro", "privacy", "declaration", "documents_notice"))
    return present(d.get(field))


def intake_case(defs: List[Mapping[str, Any]]) -> Optional[str]:
    if not defs:
        return None
    ruled = next((d for d in defs if definition_has(d, "methodology")), None)
    if ruled is not None:
        use = ruled.get("use_case")
        return _INTAKE_CASES.get(use, "investor_profile") if isinstance(use, str) else "investor_profile"
    return "consent" if all(d.get("use_case") == "consent" for d in defs) else "data_collection"


# ── reuniões e verificação documental ────────────────────────────────────────

def minutes_of(profile: Any) -> Mapping[str, Any]:
    return mapping(mapping(mapping(profile).get("audio")).get("municipal_minutes"))


def meetings_cases(profile: Any) -> Set[str]:
    """Ata legal → os três casos legais (a família do órgão só muda o texto); senão, com a transcrição ao vivo, rápido ou
    interno; senão nenhum."""
    audio = mapping(mapping(profile).get("audio"))
    if minutes_of(profile).get("enabled") is True:
        return set(LEGAL_CASES)
    if audio.get("live_transcription_enabled") is not True:
        return set()
    return {"quick"} if audio.get("meetings_quick_mode") is True else {"internal"}


def docver_cases(profile: Any) -> Set[str]:
    """O caso do esquema gravado, pelas predefinições do pacote; um esquema sem predefinição não tem caso."""
    cfg = mapping(mapping(mapping(mapping(profile).get("tools")).get("config")).get("verify_documents"))
    base = text(cfg.get("scheme")).split("@", 1)[0].strip()
    if not base:
        return set()
    from ..module_guides import list_presets
    return {p["case"] for p in list_presets("doc_verification") if mapping(p.get("config")).get("scheme") == base}


__all__ = ["LEGAL_CASES", "approval_queues", "definition_has", "docver_cases", "intake_case", "meetings_cases", "minutes_of", "owner_queues",
           "queue_case", "queue_has", "queues_of_source", "source_case", "source_has", "source_on", "source_queue"]
