"""
module_progress/model.py — o que se avalia e o que se responde.

QUATRO ESTADOS (decisão do Bruno, 26 Dez 2026): `done` feito · `todo` por fazer · `decide` precisa de decisão de uma
pessoa · `unknown` não se confirma daqui. `None` = nada a dizer do passo, com uma nota que diz porquê: `default` (vale a
omissão do produto), `main` (faz-se no perfil principal) ou `follows` (sai de outro passo). Só `todo` e `decide` contam
como falta, e só num passo essencial. Nunca `done` sem ter lido o que o prova.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Mapping, Optional, Tuple

DONE, TODO, DECIDE, UNKNOWN = "done", "todo", "decide", "unknown"
STATES = (DONE, TODO, DECIDE, UNKNOWN)
#: Os estados que contam como falta.
MISSING_STATES = (TODO, DECIDE)

NOTE_DEFAULT, NOTE_MAIN, NOTE_FOLLOWS = "default", "main", "follows"
NOTES = (NOTE_DEFAULT, NOTE_MAIN, NOTE_FOLLOWS)


@dataclass(frozen=True)
class Front:
    """A frente avaliada. O perfil que se passa é sempre o EFETIVO dela, como o CORE o serve
    (`config/client_profile.get_variant_profile`), nunca a camada nem uma fusão simples: a Conformidade é a de
    `variant_compliance.front_compliance` (também numa Separada, onde parte da do principal), o `access` é só o da camada e
    os `mcp.disabledServers` já saíram. No Studio é o `agent.variant_profile.variant_view`."""
    #: O nome da variante; vazio = o perfil principal.
    slug: str = ""
    separate: bool = False
    #: Uma Separada de OUTRO cliente. None = por ler.
    foreign: Optional[bool] = False
    #: O perfil principal, quando se avalia uma variante. None = por ler.
    base: Optional[Mapping[str, Any]] = None
    #: Uma Separada que liga a pesquisa no conhecimento sem índice próprio: o core tira-lhe a ferramenta, por isso o perfil
    #: efetivo já não a mostra.
    kb_dropped: bool = False
    #: Só no principal: `{variante: perfil efetivo}` das donas das caixas de email, que vivem aqui e entregam na fila delas. A que
    #: não se leu, ou é de outro cliente, não vem: a caixa fica por confirmar.
    owners: Mapping[str, Mapping[str, Any]] = field(default_factory=dict)

    @property
    def variant(self) -> bool:
        return bool(self.slug)

    @property
    def shared(self) -> bool:
        return self.variant and not self.separate


@dataclass(frozen=True)
class Outcome:
    """O resultado de um passo. `missing` = caminhos do perfil ou `link:<chave>`; nunca valores."""
    state: Optional[str] = None
    note: Optional[str] = None
    code: Optional[str] = None
    missing: Tuple[str, ...] = ()


def done(code: Optional[str] = None) -> Outcome:
    return Outcome(DONE, code=code)


def todo(*missing: str, code: Optional[str] = None) -> Outcome:
    return Outcome(TODO, missing=tuple(missing), code=code)


def decide(*missing: str, code: Optional[str] = None) -> Outcome:
    return Outcome(DECIDE, missing=tuple(missing), code=code)


def unknown(code: Optional[str] = None, *, note: Optional[str] = None) -> Outcome:
    return Outcome(UNKNOWN, note=note, code=code)


#: Vale a omissão do produto.
DEFAULT = Outcome(note=NOTE_DEFAULT)
#: Faz-se no perfil principal.
MAIN = Outcome(note=NOTE_MAIN)
#: Nada a dizer (um passo opcional por usar, o «Rever e testar»).
NOTHING = Outcome()


@dataclass
class Ctx:
    """O que uma regra pode ler. Nada aqui vai buscar nada: o que não vem do perfil vem em `facts`."""
    module: str
    step: str
    profile: Mapping[str, Any]
    front: Front = field(default_factory=Front)
    facts: Mapping[str, Any] = field(default_factory=dict)
    #: Num módulo de mapa: o item (uma fila, uma caixa, um questionário) e o nome dele.
    item: Optional[Mapping[str, Any]] = None
    item_key: str = ""
    #: O que se calcula uma vez por módulo e serve todos os itens dele.
    memo: Dict[str, Any] = field(default_factory=dict)

    def fact(self, name: str) -> Any:
        """Um facto dado por quem chama; primeiro o deste item. None = não se leu."""
        if self.item_key and f"{name}:{self.item_key}" in self.facts:
            return self.facts[f"{name}:{self.item_key}"]
        return self.facts.get(name)


def as_row(o: Outcome) -> Dict[str, Any]:
    row: Dict[str, Any] = {"state": o.state}
    if o.note:
        row["note"] = o.note
    if o.code:
        row["code"] = o.code
    if o.missing:
        row["missing"] = list(o.missing)
    return row


#: Do que mais pede ação para o que menos pede: o passo de um mapa vale o pior dos seus itens.
_WORST: List[Optional[str]] = [TODO, DECIDE, UNKNOWN, DONE, None]


def worst(outcomes: List[Outcome]) -> Outcome:
    if not outcomes:
        return NOTHING
    first = min(outcomes, key=lambda o: _WORST.index(o.state))
    if first.state is None:
        return first
    same = [o for o in outcomes if o.state == first.state]
    missing = tuple(dict.fromkeys(m for o in same for m in o.missing))
    return Outcome(first.state, first.note, first.code, missing)
