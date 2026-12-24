"""
subject_regime.py — regime dos titulares por fonte de identidade (v0.1.194, 2 Dez 2026).

PORQUÊ
──────
O apagamento RGPD trata de forma diferente duas pessoas (decisão do Bruno, 2 Dez 2026; parecer
`juridico/pareceres/2026-12-02-regimes-internos-externos-apagamento.md`, R1–R6):
  • EXTERNO (cidadão, cliente final, visitante): minimização — apaga-se tudo o que é dele, prazos curtos;
  • INTERNO (colaborador do cliente que trabalha nas aplicações): sai o operacional (ficha, contactos,
    preferências, conversas); o REGISTO DE TRABALHO (quem fez, o quê, porquê, quem aprovou) fica
    pseudonimizado até ao prazo do rasto interno (art. 17.º, n.º 3, als. b) e e) do RGPD).

A FORMA da identidade não decide (na Remax quem entra pelo widget são colaboradores; a Contera vai ser
mista). Decide a FONTE, declarada pelo responsável no perfil:
  • `external` (por omissão) — a pessoa só é interna com prova própria: uma ficha na equipa;
  • `internal` — toda a gente desta fonte é colaborador (ex.: o widget da intranet da Remax);
  • `mixed`   — interno só com prova por pessoa no momento do evento: ficha na equipa, papel do diretório
    do cliente, ou email verificado de um domínio da equipa do emissor.

TRAVAS (código, não texto)
──────────────────────────
  • `anonymous` (anónimos e convidados) só aceita `external`;
  • `widget` não aceita `mixed`: o token do widget é assinado pelo site, e nada nele prova uma pessoa;
  • um emissor público (Entra External ID / CIAM — contas criadas pelo próprio) só aceita `external`
    (validado em `ClientProfileSchema`, onde se veem os emissores).
Só se aplica a eventos FUTUROS (cada registo guarda o regime com que nasceu).

PRAZO DO RASTO INTERNO
──────────────────────
`compliance.retention.internal_audit_days`: por omissão 1095 dias (3 anos) num responsável privado e
1825 (5 anos) numa entidade pública (regra `work_record` de `entity_type.py`), contados de cada evento;
intervalo 180–3650. O ecrã avisa abaixo de 1 ano e abaixo de 3 anos (`internal_days_warnings`).
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Literal, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_serializer

from genesis_profile_schema.entity_type import SPECIAL_CASES, WORK_RECORD, EntityRuleDecision, entity_rule

REGIMES = ("external", "internal", "mixed")
DEFAULT_REGIME = "external"

#: Fontes que não são um emissor do perfil.
SOURCE_ANONYMOUS = "anonymous"
SOURCE_WIDGET = "widget"

CONTROLLER_TYPES = ("private", "public")
DEFAULT_CONTROLLER_TYPE = "private"

#: Prazo do rasto interno por omissão, em dias (parecer R6).
DEFAULT_INTERNAL_AUDIT_DAYS = {"private": 1095, "public": 1825}
MIN_INTERNAL_AUDIT_DAYS = 180
MAX_INTERNAL_AUDIT_DAYS = 3650
#: Abaixo destes valores o ecrã avisa (parecer R6): menos de 1 ano; menos de 3 anos.
INTERNAL_DAYS_WARN_SHORT = 365
INTERNAL_DAYS_WARN_BELOW_DEFAULT = 1095

MAX_SOURCES = 66                      # 64 emissores + widget + anonymous
_SOURCE_KEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}")
MAX_RULE_DECISIONS = 20
_RULE_KEY_RE = re.compile(r"[a-z][a-z_]{0,39}")


class ProfileSubjectRegime(BaseModel):
    """`compliance.subject_regime` do perfil BASE. Sem o bloco = tudo `external` (o de sempre: só a ficha da
    equipa faz de alguém um colaborador)."""
    model_config = ConfigDict(extra="allow")

    # Fonte → regime. Chaves: `anonymous`, `widget`, ou o `id` de um emissor de `frontend.auth.providers`.
    sources: Dict[str, Literal["external", "internal", "mixed"]] = Field(default_factory=dict)
    # O TIPO DE ENTIDADE do cliente (`entity_type.py`): a única escolha entre pública e privada. None = POR CONFIRMAR,
    # nunca «privada» — ler sempre por `entity_type.entity_type`/`entity_rule`.
    controller_type: Optional[Literal["private", "public"]] = None
    # v0.1.229: o caso especial (assinala as regras a confirmar) e as regras decididas para esta entidade. Só vão para o
    # blob com valor (`_entity_only_with_value`).
    special_case: Optional[Literal[SPECIAL_CASES]] = None  # type: ignore[valid-type]
    rule_decisions: Dict[str, EntityRuleDecision] = Field(default_factory=dict)

    @model_serializer(mode="wrap")
    def _entity_only_with_value(self, handler):
        data = handler(self)
        if isinstance(data, dict):
            for k in ("special_case", "rule_decisions"):
                if not data.get(k):
                    data.pop(k, None)
        return data

    @field_validator("special_case", mode="wrap")
    @classmethod
    def _future_case(cls, v, handler):
        # Um caso que esta versão não conhece passa como veio (um core atrás do Studio não pode recusar o perfil inteiro);
        # a leitura (`entity_type.special_case`) ignora-o.
        return v if isinstance(v, str) and v not in SPECIAL_CASES and _RULE_KEY_RE.fullmatch(v) else handler(v)

    @field_validator("rule_decisions", mode="before")
    @classmethod
    def _decisions(cls, v):
        if v is None:
            return {}
        if not isinstance(v, dict):
            raise ValueError("compliance.subject_regime.rule_decisions: esperado um mapa regra → decisão")
        # Uma regra que esta versão não conhece passa (um core atrás do Studio não pode recusar o save); não conta.
        if len(v) > MAX_RULE_DECISIONS or any(not _RULE_KEY_RE.fullmatch(str(k)) for k in v):
            raise ValueError("compliance.subject_regime.rule_decisions: regra inválida")
        return {k: d for k, d in v.items() if d is not None}

    @field_validator("sources", mode="before")
    @classmethod
    def _sources(cls, v):
        if v is None:
            return {}
        if not isinstance(v, dict):
            raise ValueError("compliance.subject_regime.sources: esperado um mapa fonte → regime")
        if len(v) > MAX_SOURCES:
            raise ValueError(f"compliance.subject_regime.sources: no máximo {MAX_SOURCES} fontes")
        out: Dict[str, Any] = {}
        for raw_key, regime in v.items():
            key = str(raw_key or "").strip()
            if not _SOURCE_KEY_RE.fullmatch(key):
                raise ValueError(f"compliance.subject_regime.sources: fonte inválida {str(raw_key)[:80]!r}")
            if key == SOURCE_ANONYMOUS and regime != "external":
                raise ValueError("compliance.subject_regime.sources: os anónimos e convidados são sempre externos")
            if key == SOURCE_WIDGET and regime == "mixed":
                raise ValueError("compliance.subject_regime.sources: o widget não pode ser misto (o token é "
                                 "assinado pelo site e não prova quem é colaborador) — interno ou externo")
            out[key] = regime
        return out


def _block(profile: Mapping[str, Any]) -> Mapping[str, Any]:
    try:
        comp = (profile or {}).get("compliance") or {}
        b = comp.get("subject_regime") if isinstance(comp, Mapping) else None
        return b if isinstance(b, Mapping) else {}
    except Exception:  # noqa: BLE001
        return {}


def source_regime(profile: Mapping[str, Any], source: str) -> str:
    """O regime declarado para a fonte (`external` | `internal` | `mixed`). Fonte desconhecida, perfil estranho,
    anónimos → `external`. Nunca levanta."""
    try:
        if not source or source == SOURCE_ANONYMOUS:
            return DEFAULT_REGIME
        sources = _block(profile).get("sources")
        v = sources.get(source) if isinstance(sources, Mapping) else None
        if v not in REGIMES or (source == SOURCE_WIDGET and v == "mixed"):
            return DEFAULT_REGIME
        return v
    except Exception:  # noqa: BLE001
        return DEFAULT_REGIME


def controller_type(profile: Mapping[str, Any]) -> str:
    """`private` | `public`, com `private` num campo vazio. Só para quem ainda não distingue «por confirmar»: código
    novo lê `entity_type.entity_type`. Nunca levanta."""
    v = _block(profile).get("controller_type")
    return v if v in CONTROLLER_TYPES else DEFAULT_CONTROLLER_TYPE


def internal_audit_days(profile: Mapping[str, Any]) -> int:
    """Dias do rasto interno: `compliance.retention.internal_audit_days`, ou o de omissão do tipo de responsável
    (1095 privado, 1825 público), sempre dentro de 180–3650. Nunca levanta."""
    default = DEFAULT_INTERNAL_AUDIT_DAYS[entity_rule(profile, WORK_RECORD) or DEFAULT_CONTROLLER_TYPE]
    try:
        ret = ((profile or {}).get("compliance") or {}).get("retention") or {}
        raw = ret.get("internal_audit_days") if isinstance(ret, Mapping) else None
        if raw is None or isinstance(raw, bool):
            return default
        n = int(raw)
    except Exception:  # noqa: BLE001
        return default
    return min(max(n, MIN_INTERNAL_AUDIT_DAYS), MAX_INTERNAL_AUDIT_DAYS)


def internal_days_warnings(days: int) -> List[str]:
    """Os avisos do ecrã para um prazo do rasto interno: `below_one_year`, `below_three_years`."""
    out: List[str] = []
    if days < INTERNAL_DAYS_WARN_SHORT:
        out.append("below_one_year")
    if days < INTERNAL_DAYS_WARN_BELOW_DEFAULT:
        out.append("below_three_years")
    return out


def is_public_provider(provider: Mapping[str, Any], tenant_mode: str = "") -> bool:
    """Um emissor de contas criadas pelo próprio (Entra External ID / CIAM): fonte pública, sempre externa."""
    iss = str((provider or {}).get("issuer") or "").strip().lower()
    host = re.sub(r"^https?://", "", iss).split("/", 1)[0].split(":", 1)[0]
    if host.endswith(".ciamlogin.com"):
        return True
    return tenant_mode == "ciam" and str((provider or {}).get("type") or "oidc") == "msal"


def public_source_errors(regime_sources: Mapping[str, Any], providers: List[Mapping[str, Any]],
                         tenant_mode: str = "") -> List[str]:
    """As fontes declaradas `internal`/`mixed` que são emissores públicos (para a validação do perfil)."""
    public = {str(p.get("id") or "").strip() for p in providers or []
              if isinstance(p, Mapping) and is_public_provider(p, tenant_mode)}
    return [k for k, v in (regime_sources or {}).items() if v in ("internal", "mixed") and k in public]


__all__ = [
    "ProfileSubjectRegime", "REGIMES", "DEFAULT_REGIME", "SOURCE_ANONYMOUS", "SOURCE_WIDGET",
    "CONTROLLER_TYPES", "DEFAULT_INTERNAL_AUDIT_DAYS", "MIN_INTERNAL_AUDIT_DAYS", "MAX_INTERNAL_AUDIT_DAYS",
    "INTERNAL_DAYS_WARN_SHORT", "INTERNAL_DAYS_WARN_BELOW_DEFAULT",
    "source_regime", "controller_type", "internal_audit_days", "internal_days_warnings",
    "is_public_provider", "public_source_errors",
]
