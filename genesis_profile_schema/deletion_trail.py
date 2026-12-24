"""
deletion_trail.py — registo de que um COLABORADOR apagou conversas no assistente (3 Dez 2026).

PORQUÊ
──────
Na sodarca-dev uma conversa foi apagada e ninguém conseguiu saber quem foi: o único rasto era uma linha de consola
com um fragmento do id. Parecer `juridico/pareceres/2026-12-03-registo-apagamento-conversas-colaboradores.md`
(D1–D8) e decisões do Bruno de 3 Dez 2026, que mandam sobre o parecer:
  1. LIGADO POR OMISSÃO (o parecer recomendava desligado). `compliance.deletion_trail.enabled` vem `true`; o cliente
     pode desligá-lo, e desligar exige `reason`. Os campos da informação aos trabalhadores (L5: `workers_informed_at`,
     `dpo_informed_at`, `lia_done_at`, `policy_url`, `controller_instruction_ref`) são OPCIONAIS — o Studio avisa
     quando faltam (`missing_info`). O aviso no momento de apagar aparece sempre a internos; sem `policy_url`, sem
     o «Saber mais».
  2. Cortar a partir de uma mensagem NÃO gera entrada. Geram: apagar uma conversa, apagar tudo e o apagamento por um
     administrador.

O QUE FICA NUMA ENTRADA (D3 — lista POSITIVA, `DeletionTrailEntry`, campos desconhecidos recusados)
──────────────────────────────────────────────────────────────────────────────────────────────────
Só o ATO, nunca o conteúdo: quem (ficha + login), quando, que conversa (`conversation_ref` = HMAC com uma chave
própria do cliente, nunca o id em claro), a data de criação ao dia, contagens, a aplicação e o carimbo do regime,
fundamento e expiração. NENHUM campo de texto livre: cada texto tem um padrão fechado ou é uma enumeração — título,
excerto, conteúdo, hash do conteúdo, nomes de ficheiros, IP, user agent, dispositivo e duração não cabem (o teste
canário `tests/test_deletion_trail.py` parte se alguém acrescentar um campo de texto livre).

O que NÃO é: não é base de licitude nem declaração de conformidade. O produto regista e assinala; a decisão de manter
ligado e a política de utilização são do responsável pelo tratamento.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any, List, Literal, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

#: Por omissão LIGADO (decisão do Bruno, 3 Dez 2026).
DEFAULT_ENABLED = True

REASON_MAX = 500
URL_MAX = 500
INSTRUCTION_REF_MAX = 120

_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f\u200b-\u200f\u2028-\u202e\u2066-\u2069]")
_REF_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9 ._/#:()-]{0,119}")

#: Avisos do Studio quando falta informação (nunca recusam: decisão 1 do Bruno).
WARN_WORKERS = "workers_not_informed"
WARN_DPO = "dpo_not_informed"
WARN_LIA = "lia_missing"                 # só num responsável privado (al. f)); na AP a base é a al. e)
WARN_POLICY_URL = "policy_url_missing"   # o aviso aparece sem «Saber mais»
WARN_ENTITY_TYPE = "entity_type_unconfirmed"   # tipo por confirmar: não se sabe se a avaliação se aplica
WARNINGS = (WARN_WORKERS, WARN_DPO, WARN_LIA, WARN_ENTITY_TYPE, WARN_POLICY_URL)


def _check_date(v: Any, field: str) -> Optional[str]:
    if v is None or v == "":
        return None
    s = str(v).strip()
    if not _DATE_RE.fullmatch(s):
        raise ValueError(f"compliance.deletion_trail.{field}: data no formato AAAA-MM-DD")
    try:
        date.fromisoformat(s)
    except ValueError:
        raise ValueError(f"compliance.deletion_trail.{field}: data inválida") from None
    return s


def valid_policy_url(v: Any) -> str:
    """O URL da política interna se for `https://` sem espaços nem caracteres de controlo, até `URL_MAX`; '' senão.
    Nunca levanta (é o que o core usa para decidir se mostra o «Saber mais»)."""
    if not isinstance(v, str):
        return ""
    s = v.strip()
    if not s or len(s) > URL_MAX or not s.lower().startswith("https://") or len(s) <= len("https://"):
        return ""
    if _CONTROL_RE.search(s) or any(c.isspace() for c in s) or any(c in s for c in "<>\"'`\\"):
        return ""
    return s


class ProfileDeletionTrail(BaseModel):
    """`compliance.deletion_trail` do perfil BASE. Sem o bloco = ligado, sem a informação (o Studio avisa)."""
    model_config = ConfigDict(extra="allow")

    # Estrito: só `true`/`false` (um "false" ou 0 aceites como `False` aqui e lidos como ligado pelo `trail_enabled`
    # davam duas respostas); `null` = o valor por omissão (revisão independente de 3 Dez 2026, C6).
    enabled: StrictBool = DEFAULT_ENABLED
    # Obrigatório para DESLIGAR (decisão 1 do Bruno; parecer D1). Ao ligar pode ficar o motivo da ativação.
    reason: str = Field(default="", max_length=REASON_MAX)
    # L5 do parecer da lápide — opcionais; quando faltam, o Studio avisa (`missing_info`).
    workers_informed_at: Optional[str] = None
    dpo_informed_at: Optional[str] = None
    lia_done_at: Optional[str] = None        # avaliação de interesse legítimo (só num responsável privado)
    policy_url: Optional[str] = None         # a política interna: o «Saber mais» do aviso
    controller_instruction_ref: Optional[str] = None   # quando é a Genesis a mudar, a referência da instrução

    @field_validator("enabled", mode="before")
    @classmethod
    def _enabled_null_is_default(cls, v):
        return DEFAULT_ENABLED if v is None else v

    @field_validator("reason", mode="before")
    @classmethod
    def _reason(cls, v):
        if v is None:
            return ""
        s = " ".join(_CONTROL_RE.sub(" ", str(v)).split())
        return s

    @field_validator("workers_informed_at", "dpo_informed_at", "lia_done_at", mode="before")
    @classmethod
    def _dates(cls, v, info):
        return _check_date(v, info.field_name)

    @field_validator("policy_url", mode="before")
    @classmethod
    def _url(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        ok = valid_policy_url(v)
        if not ok:
            raise ValueError("compliance.deletion_trail.policy_url: um endereço https:// sem espaços, até "
                             f"{URL_MAX} caracteres")
        return ok

    @field_validator("controller_instruction_ref", mode="before")
    @classmethod
    def _instr(cls, v):
        if v is None or (isinstance(v, str) and not v.strip()):
            return None
        s = str(v).strip()
        if not _REF_RE.fullmatch(s):
            raise ValueError("compliance.deletion_trail.controller_instruction_ref: referência curta (letras, "
                             f"algarismos e . _ / # : ( ) -), até {INSTRUCTION_REF_MAX} caracteres")
        return s

    @model_validator(mode="after")
    def _off_needs_reason(self) -> "ProfileDeletionTrail":
        if not self.enabled and not self.reason:
            raise ValueError("compliance.deletion_trail.reason: para desligar o registo dos apagamentos de conversas "
                             "dos colaboradores é preciso o motivo")
        return self


def _block(profile: Mapping[str, Any]) -> Mapping[str, Any]:
    try:
        comp = (profile or {}).get("compliance") or {}
        b = comp.get("deletion_trail") if isinstance(comp, Mapping) else None
        return b if isinstance(b, Mapping) else {}
    except Exception:  # noqa: BLE001
        return {}


def trail_enabled(profile: Mapping[str, Any]) -> bool:
    """Ligado? Sem o bloco, ou com um valor que não é `false` explícito, LIGADO (decisão 1 do Bruno: o registo é a
    defesa da integridade; desligar é um ato deliberado, com motivo). Nunca levanta."""
    return _block(profile).get("enabled") is not False


def policy_url(profile: Mapping[str, Any]) -> str:
    """O «Saber mais» do aviso: o URL validado, ou ''. Nunca levanta."""
    return valid_policy_url(_block(profile).get("policy_url"))


def missing_info(profile: Mapping[str, Any]) -> List[str]:
    """O que falta para o registo estar acompanhado da informação aos trabalhadores (avisos do Studio, nunca
    recusas). Desligado → []. Nunca levanta."""
    try:
        if not trail_enabled(profile):
            return []
        b = _block(profile)
        out: List[str] = []
        if not b.get("workers_informed_at"):
            out.append(WARN_WORKERS)
        if not b.get("dpo_informed_at"):
            out.append(WARN_DPO)
        from genesis_profile_schema.entity_type import LEGITIMATE_INTEREST, entity_rule
        rule = entity_rule(profile, LEGITIMATE_INTEREST)
        if rule != "public" and not b.get("lia_done_at"):
            out.append(WARN_LIA if rule else WARN_ENTITY_TYPE)
        if not policy_url(profile):
            out.append(WARN_POLICY_URL)
        return out
    except Exception:  # noqa: BLE001
        return list(WARNINGS)


# ─────────────────────────────────────────────────────────────────────────────
# A ENTRADA (D3) — lista positiva. O core valida cada entrada por este modelo ANTES de a escrever.
# ─────────────────────────────────────────────────────────────────────────────

EVENT_ONE = "conversation_deleted"
EVENT_ALL = "all_conversations_deleted"
EVENT_ADMIN = "conversation_deleted_by_admin"
EVENTS = (EVENT_ONE, EVENT_ALL, EVENT_ADMIN)

#: Fundamento da conservação (D8): nunca o art. 17.º, n.º 3, al. e) como base da entrada.
RETENTION_BASIS = "purpose_audit_within_retention"
#: Só a prova de quem o RESPONSÁVEL declarou colaborador conta (parecer D2): a ficha ou a fonte declarada interna.
PROOFS = ("team_record", "internal_source")

#: A partição (valor da PK `/client_id`) no contentor `action_ledger` do cliente.
PARTITION = "_deletion_trail"

#: Teto de referências numa entrada de «apagar tudo»; mais do que isto parte em várias entradas (`part`/`parts`).
MAX_REFS_PER_ENTRY = 200

_HEX64 = r"[0-9a-f]{64}"
_RAW_PATTERNS = {
    # Identificadores com forma fechada — nenhum aceita espaços (texto livre não cabe). Ancorados: o `pattern` do
    # pydantic PROCURA (não casa o texto todo), e sem `^…$` «Maria Silva apagou isto» passava como login.
    "id": r"dt_[0-9a-f]{32}",
    "gesture_id": r"[0-9a-f]{32}",
    "actor_member_ref": r"(tm_[0-9a-f]{32}|erased:[0-9a-f]{24})",
    "subject_member_ref": r"(tm_[0-9a-f]{32}|erased:[0-9a-f]{24})",
    "actor_login_id": r"[A-Za-z0-9_.:@|+=/~-]{1,256}",
    "conversation_ref": _HEX64,
    "ref_kid": r"[A-Za-z0-9]{1,64}",
    "conversation_created_on": r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
    "occurred_at": r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z",
    "app_id": r"[a-z0-9][a-z0-9_-]{0,39}",
    "identity_source_id": r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}",
}
_TEXT_PATTERNS = {k: f"^{v}$" for k, v in _RAW_PATTERNS.items()}


class DeletionTrailEntry(BaseModel):
    """Uma entrada do registo de apagamentos. `extra="forbid"`: um campo que não esteja aqui é recusado."""
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=_TEXT_PATTERNS["id"])
    type: Literal["deletion_trail"] = "deletion_trail"
    # A partição PRÓPRIA no contentor do registo de ações do cliente (PK `/client_id`), como a lápide: as leituras
    # do registo são todas pela partição do cliente e nunca a veem.
    client_id: Literal["_deletion_trail"] = PARTITION
    event_type: Literal["conversation_deleted", "all_conversations_deleted", "conversation_deleted_by_admin"]
    # Um gesto «apagar tudo» partido em várias entradas partilha o `gesture_id`; `part` 1..`parts`.
    gesture_id: str = Field(pattern=_TEXT_PATTERNS["gesture_id"])
    part: int = Field(default=1, ge=1, le=1000)
    parts: int = Field(default=1, ge=1, le=1000)
    actor_member_ref: Optional[str] = Field(default=None, pattern=_TEXT_PATTERNS["actor_member_ref"])
    actor_login_id: str = Field(pattern=_TEXT_PATTERNS["actor_login_id"])
    occurred_at: str = Field(pattern=_TEXT_PATTERNS["occurred_at"])
    conversation_ref: Optional[str] = Field(default=None, pattern=_TEXT_PATTERNS["conversation_ref"])
    conversation_refs: List[str] = Field(default_factory=list, max_length=MAX_REFS_PER_ENTRY)
    ref_kid: str = Field(pattern=_TEXT_PATTERNS["ref_kid"])          # a versão da chave do HMAC
    conversation_created_on: Optional[str] = Field(default=None, pattern=_TEXT_PATTERNS["conversation_created_on"])
    message_count: int = Field(ge=0, le=10_000_000)
    conversation_count: int = Field(default=1, ge=0, le=1_000_000)
    linked_actions_count: Optional[int] = Field(default=None, ge=0, le=10_000_000)   # None = não se leu
    app_id: str = Field(default="", pattern=r"^([a-z0-9][a-z0-9_-]{0,39})?$")         # '' = a aplicação principal
    subject_member_ref: Optional[str] = Field(default=None, pattern=_TEXT_PATTERNS["subject_member_ref"])
    regime: Literal["internal"] = "internal"
    regime_proof: Literal["team_record", "internal_source"]
    identity_source_id: str = Field(pattern=_TEXT_PATTERNS["identity_source_id"])
    config_version: Optional[int] = Field(default=None, ge=0)
    retention_basis: Literal["purpose_audit_within_retention"] = RETENTION_BASIS
    expires_at: int = Field(ge=0)                                     # absoluto (epoch s): a pseudonimização não o muda
    ttl: int = Field(ge=1)
    pseudonymised: bool = False

    @field_validator("conversation_refs")
    @classmethod
    def _refs(cls, v):
        for r in v:
            if not isinstance(r, str) or not re.fullmatch(_HEX64, r):
                raise ValueError("conversation_refs: só HMAC em hexadecimal (64)")
        return v

    @model_validator(mode="after")
    def _shape(self) -> "DeletionTrailEntry":
        if self.event_type == EVENT_ALL:
            if self.conversation_ref is not None:
                raise ValueError("all_conversations_deleted: as referências vão em conversation_refs")
        else:
            if not self.conversation_ref or self.conversation_refs:
                raise ValueError(f"{self.event_type}: uma conversation_ref, sem conversation_refs")
        if (self.subject_member_ref is not None) != (self.event_type == EVENT_ADMIN):
            raise ValueError("subject_member_ref só (e sempre) num apagamento por um administrador")
        if self.part > self.parts:
            raise ValueError("part > parts")
        return self


#: Os campos permitidos, por nome (para os canários dos consumidores).
ENTRY_FIELDS = tuple(DeletionTrailEntry.model_fields)


__all__ = [
    "ProfileDeletionTrail", "DeletionTrailEntry", "ENTRY_FIELDS", "EVENTS", "EVENT_ONE", "EVENT_ALL", "EVENT_ADMIN",
    "PROOFS", "RETENTION_BASIS", "PARTITION", "MAX_REFS_PER_ENTRY", "DEFAULT_ENABLED", "WARNINGS", "WARN_WORKERS", "WARN_DPO",
    "WARN_LIA", "WARN_ENTITY_TYPE", "WARN_POLICY_URL", "trail_enabled", "policy_url", "missing_info", "valid_policy_url",
]
