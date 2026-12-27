"""
guide_done.py — como um percurso DECLARA que um passo está feito (v0.1.236, 27 Dez 2026; F6a do «Novo cliente»).

Fica no JSON do percurso (`module_guides/*.json`, `steps[].done` e `used`), ao lado do passo a que diz respeito; quem
calcula é o `module_progress`. Substitui o `done_if`, que só sabia «todos com valor» e deixava o resto da regra escrita
duas vezes, no editor e no agente do Studio.

UMA REGRA POR PASSO, de um destes tipos:
  • `all` / `any`  — condições sobre campos (`GuideTest`); nos módulos de mapa os caminhos são do item;
  • `check`        — uma função com nome do `module_progress.checks`, para o que não cabe em condições;
  • `default_ok`   — sem nada escrito vale a omissão do produto: nunca é uma falta;
  • `outside`      — o perfil não o prova (segredos, contas ligadas, pessoas): só com um facto dado por quem chama;
  • `follows`      — não tem estado próprio, sai de outro passo (`módulo.passo`).
"""

from __future__ import annotations

from typing import List, Literal, Optional, Union

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_serializer, model_validator

_CLOSED = ConfigDict(extra="forbid")
_NAME_RE = r"^[a-z][a-z0-9_]{1,59}$"
_REF_RE = r"^[a-z][a-z0-9_]{0,39}\.[a-z][a-z0-9_]{0,39}$"


def _only_said(v):
    """Só o que a regra diz: o percurso segue para o ecrã e para o agente sem os campos por usar."""
    return {k: x for k, x in v.items() if x not in (None, False, []) or (k == "equals" and x is False)}


class GuideTest(BaseModel):
    """Uma condição sobre um caminho: algum dos valores lá escritos serve. Sem mais nada basta ter valor (`false`, `0` e
    vazios não contam)."""
    model_config = _CLOSED
    path: str = Field(min_length=1, max_length=200)
    #: O valor que conta; numa lista, um dos itens.
    equals: Optional[Union[StrictBool, str]] = None
    #: Só conta um endereço https.
    https: StrictBool = False
    #: Valores de origem do produto, que não contam como preenchidos (comparação sem maiúsculas).
    not_values: List[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _one_way(self):
        if self.equals is not None and (self.https or self.not_values):
            raise ValueError(f"condição de {self.path!r}: `equals` não se junta a `https` nem a `not_values`")
        return self

    @model_serializer(mode="wrap")
    def _short(self, handler):
        return _only_said(handler(self))


class GuideDone(BaseModel):
    model_config = _CLOSED
    all: List[GuideTest] = Field(default_factory=list, max_length=10)
    any: List[GuideTest] = Field(default_factory=list, max_length=10)
    check: Optional[str] = Field(default=None, pattern=_NAME_RE)
    default_ok: StrictBool = False
    outside: StrictBool = False
    follows: Optional[str] = Field(default=None, pattern=_REF_RE)
    #: O estado quando as condições falham: `todo` (de origem num passo essencial) ou `decide` (falta uma decisão de uma
    #: pessoa). Num passo que não é essencial, sem isto não se diz nada.
    otherwise: Optional[Literal["todo", "decide"]] = None

    @model_validator(mode="after")
    def _one_kind(self):
        kinds = [bool(self.all or self.any), self.check is not None, self.default_ok, self.outside,
                 self.follows is not None]
        if sum(kinds) != 1:
            raise ValueError("uma regra de «feito» tem exatamente um tipo: all/any, check, default_ok, outside ou follows")
        if self.otherwise and not (self.all or self.any):
            raise ValueError("`otherwise` só com `all`/`any` (um `check` diz ele próprio o estado)")
        return self

    @model_serializer(mode="wrap")
    def _short(self, handler):
        return _only_said(handler(self))

    def tests(self) -> List[GuideTest]:
        return [*self.all, *self.any]


__all__ = ["GuideDone", "GuideTest"]
