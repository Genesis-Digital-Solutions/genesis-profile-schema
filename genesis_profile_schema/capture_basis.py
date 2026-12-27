"""
capture_basis.py — que fundamento jurídico pode ter a captura de contactos (`tools.config.record_contact_details`), pelo tipo de
entidade do cliente (v0.1.238, 27 Dez 2026; decisões do Bruno de 27 Dez; parecer
`2026-12-27-fundamento-captura-de-contactos-entidades-publicas.md`).

A TABELA (`TABLE`)
──────────────────
Quem escolhe é o cliente, responsável pelo tratamento. O produto só recusa o que a lei exclui e avisa do que é duvidoso:
  • `show`   — serve;
  • `warn`   — serve só em alguns casos: o ecrã diz quais;
  • `refuse` — recusado em escolhas novas. O interesse legítimo não vale para uma autoridade pública nas suas atribuições
    (RGPD, art. 6.º, n.º 1, último parágrafo), e um tipo POR CONFIRMAR nunca se lê como privada.
O interesse público pede sempre a norma que o prevê (art. 6.º, n.º 3); o interesse legítimo, a data da avaliação; numa
empresa pública, também o motivo. O produto confere que estão escritos, nunca diz que estão certos.

SÓ ESCOLHAS NOVAS
─────────────────
`capture_problems` diz o que falta; `is_new_choice` diz se a escrita mexe na captura. Uma configuração antiga continua a
funcionar e a gravar-se com o resto do perfil, com aviso; nada se converte sozinho. Por isso as regras que dependem do tipo
NÃO estão no modelo do perfil (recusavam o perfil inteiro): quem trava é o Studio, ao gravar e ao promover. No modelo está só
o que vale para o valor novo, que nenhum perfil antigo tem.

Um core com o schema anterior recusa o perfil inteiro com `public_interest`: o Studio só o grava num core que anuncie
`capture_public_interest`. As leituras nunca levantam.
"""

from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Mapping, Optional

from .entity_type import CONCESSION, PRIVATE, PUBLIC, PUBLIC_COMPANY, clean_reason, entity_type, special_case

TOOL = "record_contact_details"
LOC = f"tools.config.{TOOL}"

CONSENT, CONTRACT = "consent", "contract"
LEGITIMATE_INTEREST, PUBLIC_INTEREST = "legitimate_interest", "public_interest"
BASES = (PUBLIC_INTEREST, CONTRACT, CONSENT, LEGITIMATE_INTEREST)

#: Autoridade pública (Estado, autarquia, instituto, ordem profissional), empresa pública ou municipal, concessionária ou
#: privada com serviço público delegado, privada, e o tipo por confirmar.
AUTHORITY, UNCONFIRMED = "authority", "unconfirmed"
KINDS = (AUTHORITY, PUBLIC_COMPANY, CONCESSION, PRIVATE, UNCONFIRMED)

SHOW, WARN, REFUSE = "show", "warn", "refuse"

#: Tipo de entidade → fundamentos, pela ordem em que se mostram.
TABLE: Dict[str, Dict[str, str]] = {
    AUTHORITY: {PUBLIC_INTEREST: SHOW, CONTRACT: WARN, CONSENT: WARN, LEGITIMATE_INTEREST: REFUSE},
    PUBLIC_COMPANY: {PUBLIC_INTEREST: SHOW, CONTRACT: SHOW, CONSENT: WARN, LEGITIMATE_INTEREST: WARN},
    CONCESSION: {CONTRACT: SHOW, CONSENT: SHOW, LEGITIMATE_INTEREST: SHOW, PUBLIC_INTEREST: WARN},
    PRIVATE: {CONSENT: SHOW, CONTRACT: SHOW, LEGITIMATE_INTEREST: SHOW, PUBLIC_INTEREST: WARN},
    UNCONFIRMED: {CONSENT: WARN, CONTRACT: SHOW, PUBLIC_INTEREST: WARN, LEGITIMATE_INTEREST: REFUSE},
}

TEXT_MIN, TEXT_MAX = 5, 300

REFUSED_PUBLIC = "capture_basis_refused_public"
REFUSED_UNCONFIRMED = "capture_basis_refused_unconfirmed"
NORM_MISSING = "capture_norm_missing"
REASON_MISSING = "capture_reason_missing"
ASSESSMENT_MISSING = "capture_assessment_missing"
ASSESSMENT_FUTURE = "capture_assessment_in_future"
PURPOSE_MISSING = "capture_purpose_missing"
NO_PRIVACY = "capture_without_privacy_policy"
CODES = (REFUSED_PUBLIC, REFUSED_UNCONFIRMED, NORM_MISSING, REASON_MISSING, ASSESSMENT_MISSING, ASSESSMENT_FUTURE,
         PURPOSE_MISSING, NO_PRIVACY)

_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
#: A forma que o core aceita para mostrar uma ligação (`core/compliance/data_subject_rights.clean_channel`), query incluída.
_URL_RE = re.compile(r"https://[A-Za-z0-9.\-]{1,190}(:[0-9]{2,5})?(/[A-Za-z0-9._~%!$&'*+,;=:@/\-?#]*)?")
_URL_MAX = 2000
#: Quem e quando gravou: mudam sem que a escolha mude.
_STAMPS = ("legal_basis_set_by", "legal_basis_set_at")


def _map(v: Any) -> Mapping[str, Any]:
    return v if isinstance(v, Mapping) else {}


def _merged(base: Any, layer: Any) -> Dict[str, Any]:
    """Uma Partilhada por cima do principal, como o core a funde: objetos fundem-se, o resto substitui."""
    out = dict(_map(base))
    for k, v in _map(layer).items():
        if v is None:
            continue
        out[k] = _merged(out.get(k), v) if isinstance(v, Mapping) and isinstance(out.get(k), Mapping) else v
    return out


def effective(base: Any, layer: Any) -> Dict[str, Any]:
    """O que as regras leem de uma Partilhada (sem o tipo de entidade, que se passa à parte: é o do principal)."""
    b, v = _map(base), _map(layer)
    return {k: _merged(b.get(k), v.get(k)) for k in ("frontend", "tools")}


def config(profile: Any) -> Mapping[str, Any]:
    return _map(_map(_map(_map(profile).get("tools")).get("config")).get(TOOL))


def is_on(profile: Any) -> bool:
    """A ferramenta está ligada e tem campos: sem campos fica inerte."""
    enabled = _map(_map(profile).get("tools")).get("enabled")
    return isinstance(enabled, (list, tuple)) and TOOL in enabled and _has_fields(config(profile))


def _has_fields(cfg: Mapping[str, Any]) -> bool:
    fields = cfg.get("fields")
    return isinstance(fields, list) and any(isinstance(f, Mapping) and str(f.get("key") or "").strip() for f in fields)


def entity_kind(profile: Any) -> str:
    """A linha da tabela deste perfil. Um tipo por confirmar nunca é uma privada."""
    t = entity_type(profile)
    if t is None:
        return UNCONFIRMED
    return special_case(profile) or (AUTHORITY if t == PUBLIC else PRIVATE)


def options(profile: Any) -> List[Dict[str, str]]:
    """`[{value, state}]` pela ordem em que se mostram."""
    return [{"value": b, "state": s} for b, s in TABLE[entity_kind(profile)].items()]


def written_text(v: Any) -> str:
    """Um texto do cliente numa linha, ou '' se não chega a dizer nada."""
    s = clean_reason(v[:TEXT_MAX * 4]) if isinstance(v, str) else ""
    return s if len(s) >= TEXT_MIN else ""


def has_purpose(cfg: Any) -> bool:
    p = _map(cfg).get("purpose")
    texts = p.values() if isinstance(p, Mapping) else [p]
    return any(isinstance(t, str) and t.strip() for t in texts)


def date_of(v: Any) -> Optional[date]:
    if not isinstance(v, str) or not _DATE_RE.fullmatch(v):
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        return None


def privacy_url(profile: Any) -> str:
    """`frontend.privacyPolicyUrl` se for um https que se possa mostrar; '' senão."""
    v = _map(_map(profile).get("frontend")).get("privacyPolicyUrl")
    s = v.strip() if isinstance(v, str) and len(v) <= _URL_MAX else ""
    return s if _URL_RE.fullmatch(s) else ""


def _p(code: str, field: str) -> Dict[str, str]:
    return {"loc": field if field.startswith("frontend.") else f"{LOC}.{field}" if field else LOC, "code": code}


def capture_problems(profile: Any, *, entity: Any = None, today: Optional[date] = None) -> List[Dict[str, str]]:
    """`[{loc, code}]` do que a captura deste perfil (o EFETIVO da frente) tem contra as regras; vazio = cumpre-as.
    `entity` = o perfil da ENTIDADE da frente, de onde se lê o tipo (o principal, salvo numa Separada de outro cliente);
    None = este mesmo perfil.

    O fundamento que a lei exclui conta mesmo sem campos ou com a ferramenta desligada (uma variante podia herdá-lo e ligar-se depois);
    o que falta preencher, só com ela ligada."""
    cfg = config(profile)
    basis, kind = cfg.get("legal_basis"), entity_kind(profile if entity is None else entity)
    out: List[Dict[str, str]] = []
    if isinstance(basis, str) and TABLE[kind].get(basis) == REFUSE:
        out.append(_p(REFUSED_UNCONFIRMED if kind == UNCONFIRMED else REFUSED_PUBLIC, "legal_basis"))
    if not is_on(profile):
        return out
    if basis == PUBLIC_INTEREST and not written_text(cfg.get("legal_basis_norm")):
        out.append(_p(NORM_MISSING, "legal_basis_norm"))
    if basis == LEGITIMATE_INTEREST and not out:               # recusado: não se pede o resto
        when = date_of(cfg.get("legal_basis_assessed_on"))
        if when is None:
            out.append(_p(ASSESSMENT_MISSING, "legal_basis_assessed_on"))
        elif when > (today or datetime.now(timezone.utc).date()) + timedelta(days=1):          # um dia de folga: fusos
            out.append(_p(ASSESSMENT_FUTURE, "legal_basis_assessed_on"))
        if kind == PUBLIC_COMPANY and not written_text(cfg.get("legal_basis_reason")):
            out.append(_p(REASON_MISSING, "legal_basis_reason"))
    if not has_purpose(cfg):
        out.append(_p(PURPOSE_MISSING, "purpose"))
    if not privacy_url(profile):
        out.append(_p(NO_PRIVACY, "frontend.privacyPolicyUrl"))
    return out


def _canonical(v: Any) -> Any:
    """Sem vazios e com um texto por língua igual ao texto solto: abrir e gravar no editor não é uma escolha nova."""
    if isinstance(v, Mapping):
        out = {str(k): c for k, c in ((k, _canonical(x)) for k, x in v.items()) if c is not None}
        return out or None
    if isinstance(v, (list, tuple)):
        return [c for c in (_canonical(x) for x in v) if c is not None] or None
    if isinstance(v, str):
        return v.strip() or None
    return None if v is None or v is False or v == 0 else v


def _text_map(v: Any) -> Any:
    c = _canonical(v)
    return next(iter(c.values())) if isinstance(c, dict) and len(c) == 1 else c


def _choice(profile: Any) -> Dict[str, Any]:
    cfg = {k: v for k, v in config(profile).items() if k not in _STAMPS}
    out = _map(_canonical({k: v for k, v in cfg.items() if k not in ("purpose", "fields")}))
    fields = [{**{k: _canonical(x) for k, x in f.items() if k != "label" and _canonical(x) is not None},
               "label": _text_map(f.get("label"))}
              for f in cfg.get("fields") or [] if isinstance(f, Mapping)] if isinstance(cfg.get("fields"), list) else []
    # Um número escrito como texto («365») é o mesmo prazo.
    return {**out, "retention_days": str(out.get("retention_days") or ""), "purpose": _text_map(cfg.get("purpose")),
            "fields": fields}


def is_new_choice(before: Any, after: Any) -> bool:
    """A escrita (perfis EFETIVOS) mexe na captura ou liga-a? Desligá-la, ou tirá-la, nunca é uma escolha nova.
    Com ela parada (desligada ou sem campos) só o fundamento conta: um que a lei exclui não pode ficar à espera de se ligar."""
    if not config(after):
        return False
    if not is_on(after):
        return _canonical(config(after).get("legal_basis")) not in (None, _canonical(config(before).get("legal_basis")))
    return _choice(before) != _choice(after) or (is_on(after) and not is_on(before))


__all__ = ["ASSESSMENT_FUTURE", "ASSESSMENT_MISSING", "AUTHORITY", "BASES", "CODES", "CONSENT", "CONTRACT", "KINDS",
           "LEGITIMATE_INTEREST", "LOC", "NORM_MISSING", "NO_PRIVACY", "PUBLIC_INTEREST",
           "PURPOSE_MISSING", "REASON_MISSING", "REFUSE", "REFUSED_PUBLIC", "REFUSED_UNCONFIRMED", "SHOW", "TABLE",
           "TEXT_MAX", "TEXT_MIN", "TOOL", "UNCONFIRMED", "WARN", "capture_problems", "config", "date_of", "effective",
           "entity_kind", "has_purpose", "is_new_choice", "is_on", "options", "privacy_url", "written_text"]
