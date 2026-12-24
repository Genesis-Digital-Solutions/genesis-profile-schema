"""
entity_type.py — o tipo de entidade do cliente (Pública, Privada, Por confirmar) e as regras que dele dependem
(v0.1.229, 24 Dez 2026; decisões do Bruno de 24 Dez; parecer `2026-12-24-tipo-de-entidade-publica-privada.md`).

UMA ESCOLHA
───────────
`compliance.subject_regime.controller_type`: `public` | `private` | ausente = **Por confirmar**. Não há valor novo no
`Literal`: um core com o schema anterior recusava o save do perfil inteiro. «Por confirmar» NUNCA é «Privada» — quem
precisa do tipo lê `entity_type` ou `entity_rule`, nunca a chave em bruto nem `subject_regime.controller_type()` (que
dá `private` a um campo vazio e só serve o prazo por omissão).

AS REGRAS
─────────
  • SEGUEM O TIPO (`FOLLOW_RULES`): prazo do registo de trabalho, avaliação do interesse legítimo, prazo de resposta em
    Resultados, frase dos emails da fila, fundamento do aviso das reuniões sem órgão;
  • DECISÃO PRÓPRIA (`OWN_RULES`): conservação de processos (`archival_regime` do Intake e da Verificação Documental) e
    suspensão da licença (`public_entity` do documento da licença). O tipo recomenda, nunca as muda.
`rule_decisions.<regra> = {value: public|private, reason, decided_on}`: a decisão que se afasta do tipo, ou que confirma
uma regra. `special_case` ASSINALA as regras a confirmar com a entidade; a única que muda por causa dele é a eliminação
automática, que espera pela decisão numa concessionária.

A ELIMINAÇÃO ESPERA (`retention_hold`)
──────────────────────────────────────
Nenhum processo ou caso se elimina SOZINHO no fim do prazo enquanto o tipo estiver por confirmar, ou enquanto uma
entidade Pública (ou uma concessionária) não tiver decidido a conservação: eliminar um documento de arquivo não tem volta
(Portaria 112/2023). Não é um regime: nada fica marcado, e a decisão retoma o prazo de sempre.

`suspension` e `case_retention` guardam o que se decidiu; o que o core EXECUTA continua a ser a licença e o
`archival_regime`. `review` compara os dois e diz onde se contradizem (Studio: editor, lista da frota, promoção, agente).

O perfil que se passa é o da ENTIDADE: o principal (também para uma Partilhada) ou o de uma Separada de outro cliente,
que nunca herda o tipo. Quem chama escolhe-o (core: `config/entity_profile.py`). As leituras nunca levantam.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date
from typing import Any, Dict, List, Literal, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

PUBLIC, PRIVATE = "public", "private"
ENTITY_TYPES = (PUBLIC, PRIVATE)

WORK_RECORD, LEGITIMATE_INTEREST, RESULTS = "work_record", "legitimate_interest", "results"
QUEUE_EMAIL, MEETINGS = "queue_email", "meetings"
SUSPENSION, CASE_RETENTION = "suspension", "case_retention"
FOLLOW_RULES = (WORK_RECORD, LEGITIMATE_INTEREST, RESULTS, QUEUE_EMAIL, MEETINGS)
OWN_RULES = (SUSPENSION, CASE_RETENTION)
ENTITY_RULES = FOLLOW_RULES + OWN_RULES

#: Empresa pública ou municipal (tipo Pública) e concessionária ou entidade privada com serviço público delegado (tipo
#: Privada). Cada uma só existe com o tipo dela.
PUBLIC_COMPANY, CONCESSION = "public_company", "concession"
SPECIAL_CASES = (PUBLIC_COMPANY, CONCESSION)
SPECIAL_CASE_TYPE = {PUBLIC_COMPANY: PUBLIC, CONCESSION: PRIVATE}
#: As regras que cada caso especial manda confirmar com a entidade (parecer, tabela A).
CONFIRM_RULES = {PUBLIC_COMPANY: (LEGITIMATE_INTEREST, RESULTS, MEETINGS), CONCESSION: (CASE_RETENTION,)}

REASON_MIN, REASON_MAX = 10, 220

#: Porque a eliminação automática espera.
HOLD_TYPE = "entity_type_unconfirmed"
HOLD_DECISION = "case_retention_undecided"

#: Estados de uma regra em `review`. Pedem ação: `ATTENTION`.
FOLLOWS, WAITING_TYPE, TO_CONFIRM, UNDECIDED = "follows", "waiting_type", "to_confirm", "undecided"
CONFIRMED, JUSTIFIED, DIFFERS, UNREAD = "confirmed", "justified", "differs", "unread"
ATTENTION = (TO_CONFIRM, UNDECIDED, DIFFERS)

#: O que nunca entra num motivo: o cliente vê-o no perfil. Nomes e moradas não se detetam (o ecrã pede que não se ponham).
_PRIVATE_RE = re.compile(r"[^\s@]+@[^\s@]+\.[^\s@]+|[0-9]{9,}|(?<![0-9.-])[0-9]{3}[ .-][0-9]{3}[ .-][0-9]{3}(?![0-9])"
                         r"|[A-Za-z0-9_+=~-]{32,}")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")


def clean_reason(v: str) -> str:
    """Uma linha, sem caracteres de controlo nem invisíveis (bidi, largura zero, hífen opcional, etiquetas)."""
    return " ".join("".join(" " if unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") else c for c in v).split())


class EntityRuleDecision(BaseModel):
    """Uma regra decidida para esta entidade. O motivo é uma linha sem dados pessoais (o cliente vê-o). Um campo que esta
    versão não conhece passa: um core atrás do Studio não pode recusar o perfil inteiro."""
    model_config = ConfigDict(extra="allow")

    value: Literal["public", "private"]
    reason: str = Field(default="", max_length=REASON_MAX)
    decided_on: Optional[str] = None

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, v):
        if v is None:
            return ""
        if not isinstance(v, str):
            raise ValueError("compliance.subject_regime.rule_decisions: o motivo tem de ser texto")
        # O teto vai ANTES de tudo: a procura do email é quadrática e o `max_length` só se aplica depois disto.
        s = clean_reason(v[:REASON_MAX * 10 + 1])
        if len(v) > REASON_MAX * 10 or len(s) > REASON_MAX:
            raise ValueError(f"compliance.subject_regime.rule_decisions: o motivo tem no máximo {REASON_MAX} caracteres")
        if s and len(s) < REASON_MIN:
            raise ValueError(f"compliance.subject_regime.rule_decisions: o motivo tem de ter {REASON_MIN} a "
                             f"{REASON_MAX} caracteres")
        if _PRIVATE_RE.search(s):
            raise ValueError("compliance.subject_regime.rule_decisions: o motivo não pode ter emails, números longos nem "
                             "chaves (o cliente vê-o)")
        return s

    @field_validator("decided_on", mode="before")
    @classmethod
    def _date(cls, v):
        if v is None or v == "":
            return None
        if not isinstance(v, str) or not _DATE_RE.fullmatch(v):
            raise ValueError("compliance.subject_regime.rule_decisions: data no formato AAAA-MM-DD")
        try:
            date.fromisoformat(v)
        except ValueError:
            raise ValueError("compliance.subject_regime.rule_decisions: data inválida") from None
        return v


# ─── Leitura (nunca levanta) ─────────────────────────────────────────────────────────────────────────────────────


def _map(v: Any) -> Mapping[str, Any]:
    return v if isinstance(v, Mapping) else {}


def _block(profile: Any) -> Mapping[str, Any]:
    return _map(_map(_map(profile).get("compliance")).get("subject_regime"))


def entity_type(profile: Any) -> Optional[str]:
    """`public` | `private` | None = por confirmar (também com um valor que não se conhece)."""
    v = _block(profile).get("controller_type")
    return v if isinstance(v, str) and v in ENTITY_TYPES else None


def special_case(profile: Any) -> Optional[str]:
    """O caso especial, só com o tipo a que pertence."""
    v = _block(profile).get("special_case")
    ok = isinstance(v, str) and v in SPECIAL_CASES and SPECIAL_CASE_TYPE[v] == entity_type(profile)
    return v if ok else None


def rule_decision(profile: Any, rule: str) -> Optional[Dict[str, str]]:
    """`{value, reason}` da decisão gravada para a regra, ou None."""
    d = _map(_block(profile).get("rule_decisions")).get(rule) if rule in ENTITY_RULES else None
    d = _map(d)
    v, why = d.get("value"), d.get("reason")
    if not isinstance(v, str) or v not in ENTITY_TYPES:
        return None
    return {"value": v, "reason": why.strip() if isinstance(why, str) else ""}


def recommended(profile: Any, rule: str) -> Optional[str]:
    """O valor que o tipo recomenda para a regra (None = por confirmar)."""
    if rule == CASE_RETENTION and special_case(profile) == CONCESSION:
        return PUBLIC
    return entity_type(profile)


def entity_rule(profile: Any, rule: str) -> Optional[str]:
    """O valor de uma regra que SEGUE O TIPO: `public` | `private` | None (tipo por confirmar: quem chama decide
    o que mostrar e assinala que falta confirmar; nunca conclui que é privada). Uma regra de decisão própria não se lê aqui: levanta `ValueError`
    (a licença e o `archival_regime` são a fonte delas)."""
    if rule not in FOLLOW_RULES:
        raise ValueError(f"regra desconhecida ou de decisão própria: {rule!r}")
    t = entity_type(profile)
    if t is None:
        return None
    d = rule_decision(profile, rule)
    return d["value"] if d else t


def retention_hold(profile: Any) -> Optional[str]:
    """Porque a eliminação AUTOMÁTICA no fim do prazo espera (`HOLD_TYPE` | `HOLD_DECISION`), ou None = segue. Quem
    chama já tratou o `archival_regime` ligado (que tem o caminho dele)."""
    if entity_type(profile) is None:
        return HOLD_TYPE
    d = rule_decision(profile, CASE_RETENTION)
    if recommended(profile, CASE_RETENTION) == PUBLIC:
        # Eliminar numa entidade com arquivo público é uma exceção: só com a decisão escrita e o motivo.
        return None if d and d["value"] == PRIVATE and d["reason"] else HOLD_DECISION
    # Privada com o regime da AP escolhido mas ainda por configurar: espera por ele.
    return HOLD_DECISION if d and d["value"] == PUBLIC else None


def archival_on(profile: Any) -> bool:
    """O regime arquivístico da AP está ligado no perfil (Intake, ou a Verificação Documental deste perfil)?"""
    p = _map(profile)
    vd = _map(_map(_map(p.get("tools")).get("config")).get("verify_documents"))
    return (_map(p.get("intake")).get("archival_regime") == "public_administration"
            or vd.get("archival_regime") == "public_administration")


def _own_state(profile: Any, rule: str, on: Optional[bool]) -> str:
    """`on` = o que se executa hoje é o de uma entidade pública? None = não se leu."""
    if on is None:
        return UNREAD
    t, d, rec = entity_type(profile), rule_decision(profile, rule), recommended(profile, rule)
    if t is None:
        return DIFFERS if on else WAITING_TYPE
    current = PUBLIC if on else PRIVATE
    if rule == CASE_RETENTION and not on and retention_hold(profile):
        return UNDECIDED                      # também o regime escolhido e ainda por ligar: os processos esperam
    if d and d["value"] != current:
        return DIFFERS                        # o que se executa contradiz o que se decidiu (24 Dez 2026, revisão)
    if current == rec:
        return CONFIRMED if on else FOLLOWS
    if d and d["reason"]:
        return JUSTIFIED
    return DIFFERS if on else UNDECIDED


def review(profile: Any, *, keep_service: Optional[bool] = None, archival: Optional[bool] = None) -> Dict[str, Any]:
    """O tipo e o estado de cada regra: `{type, special_case, attention, rules: [{rule, own, state, value, recommended,
    reason}]}`. `keep_service` = a marca da licença (None = não se leu); `archival` = o regime ligado no principal ou em
    alguma frente desta entidade (None = lê-se do perfil dado). `attention` = o tipo por confirmar ou alguma regra a
    pedir ação. `value` None = à espera do tipo ou da decisão."""
    t, sp = entity_type(profile), special_case(profile)
    rules: List[Dict[str, Any]] = []
    for rule in FOLLOW_RULES:
        d = rule_decision(profile, rule)
        if t is None:
            state = WAITING_TYPE
        elif d is None:
            state = TO_CONFIRM if sp and rule in CONFIRM_RULES[sp] else FOLLOWS
        elif d["value"] == t:
            state = CONFIRMED
        else:
            state = JUSTIFIED if d["reason"] else DIFFERS
        rules.append({"rule": rule, "own": False, "state": state, "value": entity_rule(profile, rule),
                      "recommended": t, "reason": d["reason"] if d and t else ""})
    for rule, on in ((SUSPENSION, keep_service),
                     (CASE_RETENTION, archival if archival is not None else archival_on(profile))):
        state, d = _own_state(profile, rule, on), rule_decision(profile, rule)
        waiting = state in (UNREAD, WAITING_TYPE) or (rule == CASE_RETENTION and state == UNDECIDED)
        rules.append({"rule": rule, "own": True, "state": state,
                      "value": None if waiting else (PUBLIC if on else PRIVATE),
                      "recommended": recommended(profile, rule),
                      "reason": d["reason"] if d and state == JUSTIFIED else ""})
    return {"type": t, "special_case": sp, "rules": rules,
            "attention": t is None or any(r["state"] in ATTENTION for r in rules)}


__all__ = [
    "PUBLIC", "PRIVATE", "ENTITY_TYPES", "WORK_RECORD", "LEGITIMATE_INTEREST", "RESULTS", "QUEUE_EMAIL", "MEETINGS",
    "SUSPENSION", "CASE_RETENTION", "FOLLOW_RULES", "OWN_RULES", "ENTITY_RULES", "PUBLIC_COMPANY", "CONCESSION",
    "SPECIAL_CASES", "SPECIAL_CASE_TYPE", "CONFIRM_RULES", "REASON_MIN", "REASON_MAX", "HOLD_TYPE", "HOLD_DECISION",
    "FOLLOWS", "WAITING_TYPE", "TO_CONFIRM", "UNDECIDED", "CONFIRMED", "JUSTIFIED", "DIFFERS", "UNREAD", "ATTENTION",
    "EntityRuleDecision", "clean_reason", "entity_type", "special_case", "rule_decision", "recommended", "entity_rule",
    "retention_hold", "archival_on", "review",
]
