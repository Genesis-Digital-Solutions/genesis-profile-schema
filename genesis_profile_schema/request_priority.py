"""
genesis_profile_schema/request_priority.py — as REGRAS DE PRIORIDADE de um pedido de atendimento, por frente (A-3b,
Dez 2026; genesis-handoffs PR #21).

PORQUÊ
──────
Caderno, Anexo Técnico 1.2 b): a prioridade segue «regras aprovadas pelo Município»; 3 f): sem atributos sensíveis.
O core já tem o motor (`core/platform/inbound/priority_rules.py`, `parse_rules` + `decide_priority`); faltava o
sítio do perfil onde as regras se escrevem. Por frente, ao lado do `request_catalog` (os assuntos são por frente; a
variante «Separada» não herda).

FORMA
─────
`request_priority: {rules: [{id, when, urgency}], default_urgency}`. Ausente/`null` = sem regras = a urgência de
hoje (a do classificador). Um objeto tem SEMPRE as duas chaves (regras completas: nenhuma regra casa → a urgência por
omissão; nunca se volta à do modelo). `{}` recusa-se: no core desligava o extrator inteiro, em silêncio.

REGRAS EM CÓDIGO (as do `parse_rules` do core; onde o schema é mais estrito, diz-se)
─────────────────────────────────────────────────────────────────────────────────────
  * até `MAX_RULES` regras; `id` chave da gramática, ÚNICO sem distinguir maiúsculas (o core só distingue a grafia
    exata — mais estrito aqui, é seguro);
  * `when` na gramática partilhada (`rules_grammar.validate_predicate`, sem pontuações nem referências a desfechos),
    e SÓ sobre as entradas da allowlist `ALLOWED_INPUTS` — sem `cmp`, montantes, mapas, sinais nem o ano de
    referência; cada literal serve à sua entrada (canal ∈ `CHANNELS`; listas de campos ∈ `FIELDS`; booleanos);
  * os assuntos e as freguesias citados existem no `request_catalog` DA MESMA FRENTE (`catalog_errors`, chamado pelo
    modelo do perfil);
  * `urgency`/`default_urgency`: texto de 1 a `MAX_URGENCY_CHARS`, numa linha. Se a urgência existe nas urgências
    das filas/fontes NÃO se valida aqui (dependem das fontes de email e das rotas): o Studio avisa no Guardar e o
    core, com uma urgência que não existe, ignora as regras dessa caixa (a urgência fica a de hoje; o extrator e as
    rotas por assunto continuam), com um aviso no log.

As listas `ALLOWED_INPUTS`, `CHANNELS` e `FIELDS` são cópias das do core; o teste espelho do core
(`tests/test_request_priority_schema_mirror.py`) confirma que batem. As
mensagens de erro nunca ecoam os valores configurados.
"""

from __future__ import annotations

import re
from typing import Any, Dict, Iterable, List, Optional, Set

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .rules_grammar import is_valid_key, validate_predicate

MAX_RULES = 100
MAX_URGENCY_CHARS = 60

#: Canais de um pedido, como as regras os citam (core `priority_rules.CHANNELS`).
CHANNELS = ("email", "chat", "voice")
#: Os campos do resultado do extrator (core `extract_request.FIELDS`): os valores de `incomplete`/`ambiguous`.
FIELDS = ("subject", "parish", "location", "occurred_on", "description", "contact")

CHOICE_INPUTS = ("subject", "parish")
FLAG_LIST_INPUTS = ("incomplete", "ambiguous")
BOOL_INPUTS = ("unsupported", "has_location", "has_occurred_on", "has_contact")
#: A ALLOWLIST (core `priority_rules.ALLOWED_INPUTS`): as únicas entradas que uma regra pode ler. Acrescentar uma
#: é uma decisão de proteção de dados (3 f), nunca texto livre nem dados da pessoa.
ALLOWED_INPUTS = ("channel",) + CHOICE_INPUTS + FLAG_LIST_INPUTS + BOOL_INPUTS

_CHOICE_OPS = ("eq", "ne", "in", "nin", "answered")
_FLAG_LIST_OPS = ("contains", "answered")
_BOOL_OPS = ("eq", "ne")

#: O mesmo conjunto do `extract_request._CONTROL_RE` do core (o `one_line` dele): o que lá não é uma linha, aqui recusa.
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]")


def _urgency(v: Any, what: str) -> str:
    if not isinstance(v, str) or not v.strip() or len(v) > MAX_URGENCY_CHARS \
            or _CONTROL_RE.search(v) or " ".join(v.split()) != v:
        raise ValueError(f"{what}: texto de 1 a {MAX_URGENCY_CHARS} caracteres, numa linha, sem espaços a mais")
    return v


def _check_refs(refs: Any, what: str) -> None:
    """A trava da allowlist (core `priority_rules._check_refs`), menos os ids do catálogo (ver `catalog_errors`)."""
    if refs.money_questions or refs.numeric_questions or refs.map_keys or refs.scores or refs.red_flags \
            or refs.uses_incomplete or refs.uses_any_red_flag or refs.uses_reference_year:
        raise ValueError(f"{what}: só condições sobre as entradas permitidas (sem cmp, map, money, score)")
    if refs.questions - set(ALLOWED_INPUTS):
        raise ValueError(f"{what}: refere entradas fora da allowlist ({', '.join(ALLOWED_INPUTS)})")
    for key, op, literal in refs.literals:
        if key == "channel":
            ok = op in _CHOICE_OPS and literal in CHANNELS
        elif key in CHOICE_INPUTS:
            ok = op in _CHOICE_OPS and isinstance(literal, str)
        elif key in FLAG_LIST_INPUTS:
            ok = op in _FLAG_LIST_OPS and literal in FIELDS
        else:
            ok = op in _BOOL_OPS and isinstance(literal, bool)
        if not ok:
            raise ValueError(f"{what}: operador ou valor que não serve à entrada {key!r}")


class PriorityRule(BaseModel):
    """Uma regra: `{id, when, urgency}`. A 1.ª que casa dá a urgência."""
    model_config = ConfigDict(extra="forbid")

    id: str
    when: Dict[str, Any]
    urgency: str

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not is_valid_key(v):
            raise ValueError("id: letras, algarismos e ._- (até 64)")
        return v

    @field_validator("when")
    @classmethod
    def _when(cls, v: Dict[str, Any]) -> Dict[str, Any]:
        try:
            refs = validate_predicate(v, allow_scores=False, allow_outcome_refs=False)
        except ValueError:
            # `from None`: a mensagem da gramática pode citar o valor configurado.
            raise ValueError("when: fora da gramática das regras") from None
        _check_refs(refs, "when")
        return v

    @field_validator("urgency")
    @classmethod
    def _urgency(cls, v: str) -> str:
        return _urgency(v, "urgency")


class ProfileRequestPriority(BaseModel):
    """`request_priority` da frente. Ausente/`null` = sem regras (a urgência de hoje)."""
    model_config = ConfigDict(extra="forbid")

    rules: List[PriorityRule] = Field(max_length=MAX_RULES)
    default_urgency: str

    @field_validator("rules")
    @classmethod
    def _unique_ids(cls, v: List[PriorityRule]) -> List[PriorityRule]:
        seen: Set[str] = set()
        for i, r in enumerate(v):
            if r.id.casefold() in seen:
                raise ValueError(f"rules[{i}].id: repetido (sem distinguir maiúsculas)")
            seen.add(r.id.casefold())
        return v

    @field_validator("default_urgency")
    @classmethod
    def _default(cls, v: str) -> str:
        return _urgency(v, "default_urgency")

    def urgencies(self) -> List[str]:
        """As urgências que as regras dão (a por omissão primeiro), sem repetir a grafia."""
        return list(dict.fromkeys([self.default_urgency, *(r.urgency for r in self.rules)]))


def _choice_literals(when: Any) -> Iterable[tuple]:
    refs = validate_predicate(when, allow_scores=False, allow_outcome_refs=False)
    for key, _op, literal in refs.literals:
        if key in CHOICE_INPUTS:
            yield key, literal


def catalog_errors(priority: Optional[ProfileRequestPriority], catalog: Any) -> List[str]:
    """Regras que citam um assunto ou uma freguesia que não existe no `request_catalog` da mesma frente (o id
    exato). Mensagens com o índice da regra, nunca o valor. Sem regras → [].

    Sem `request_catalog` no MESMO documento (`None`) não se cruza: a camada de uma variante Partilhada valida-se
    sozinha (core `profile_front_write._validate`) e herda o catálogo do principal — recusá-la aqui partia esse save.
    O Studio cruza com o catálogo EFETIVO da frente no save; o core, sem assuntos, não corre o extrator. Pela mesma
    razão só se cruzam as listas PRESENTES no documento (`model_fields_set`): uma camada que redefine os assuntos
    herda as freguesias do principal."""
    if priority is None or catalog is None:
        return []
    present = getattr(catalog, "model_fields_set", None) or set()
    ids = {"subject": {c.id for c in (getattr(catalog, "subjects", None) or [])},
           "parish": {c.id for c in (getattr(catalog, "parishes", None) or [])}}
    out: List[str] = []
    for i, rule in enumerate(priority.rules):
        for key, literal in _choice_literals(rule.when):
            if ("subjects" if key == "subject" else "parishes") in present and literal not in ids[key]:
                what = "assunto" if key == "subject" else "freguesia"
                out.append(f"request_priority.rules[{i}]: {what} fora do request_catalog da frente")
                break
    return out


__all__ = ["ProfileRequestPriority", "PriorityRule", "catalog_errors", "ALLOWED_INPUTS", "CHANNELS", "FIELDS",
           "MAX_RULES", "MAX_URGENCY_CHARS"]
