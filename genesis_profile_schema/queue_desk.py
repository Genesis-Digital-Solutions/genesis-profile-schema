"""
genesis_profile_schema/queue_desk.py — a fila como mesa de trabalho (v0.1.246, 30 Dez 2026).

O que a `/fila` precisa de saber para se organizar pelo trabalho, e não pelos nomes internos:

- `reviewQueues.<fila>.stepGroups` — FASES: passos seguidos lidos como um só bloco, na lista e no desenho do fluxo.
      [{"id": "dados", "label": "Dados", "steps": ["new"]}]
  Nasceu no módulo de fluxos do Studio como arrumação do desenho; aqui ganha forma. Um passo está numa fase no máximo e um
  passo final não entra em nenhuma: o core larga o que já não existe, porque retirar um passo não pode impedir de gravar.
- `reviewQueues.<fila>.display` — nomes e destaques: como se chama um pedido desta fila, como se chama o sistema onde se
  grava, que dados o identificam e que colunas ficam em segundo plano. Só ecrã: nada muda no que se grava nem no ERP.
- `states[].attentionColumns` — as COLUNAS de uma tabela que o passo pede (o par de `attentionFields`, que só vale para
  dados de topo: `artigos.valor` numa lista de campos criava um dado novo com esse nome no pedido).
- `actions[].requires` / `requiresColumns` — dados que têm de estar preenchidos para a ação se fazer. Quem recusa é o core.
- `gates[].call.options` — as escolhas que a verificação devolve para um dado do pedido: `{"ship_to_id": "ship_to_options"}`.

O PRODUTOR do contrato é o genai-core (`core/managers/queue_desk/`), que valida outra vez e passa ao fecore o que se
percebe. Um core anterior ignora as cinco: a fila desenha-se sem elas e as ações correm como sempre.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Annotated, Any, Dict, List, Mapping, Optional

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

_KEY_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}", re.ASCII)
_LANG_RE = re.compile(r"[a-z]{2,3}(-[A-Za-z0-9]{2,8})?", re.ASCII)
_INVISIBLE = ("Cc", "Cf", "Cs", "Zl", "Zp")

#: Tetos (os mesmos no core).
GROUPS_MAX = 40
GROUP_STEPS_MAX = 100
NAME_MAX = 120
DESK_LANGS_MAX = 10
ITEM_NAME_MAX = 40
SYSTEM_NAME_MAX = 40
HIGHLIGHTS_MAX = 4
DESK_TABLES_MAX = 5
DESK_COLUMNS_MAX = 30
UNITS_MAX = 3
REQUIRES_MAX = 30
OPTIONS_MAX = 5


def _key(v: str) -> str:
    if not _KEY_RE.fullmatch(v):
        raise ValueError(f"nome de dado inválido ({v[:40]!r}): letras, algarismos, «.», «_» ou «-», até 64")
    return v


def _line(max_len: int):
    def check(v: str) -> str:
        s = v.strip()
        if not s:
            raise ValueError("texto vazio")
        if any(unicodedata.category(ch) in _INVISIBLE for ch in s):
            raise ValueError("o texto tem caracteres de controlo ou invisíveis")
        if len(s) > max_len:
            raise ValueError(f"no máximo {max_len} caracteres (recebidos {len(s)})")
        return s
    return check


def _by_lang(max_len: int):
    one = _line(max_len)

    def check(v: Dict[str, str]) -> Dict[str, str]:
        if not v:
            raise ValueError("texto em pelo menos uma língua")
        if len(v) > DESK_LANGS_MAX:
            raise ValueError(f"no máximo {DESK_LANGS_MAX} línguas")
        for lang in v:
            if not _LANG_RE.fullmatch(lang):
                raise ValueError(f"código de língua inválido ({lang[:20]!r})")
        return {lang: one(t) for lang, t in v.items()}
    return check


def _unique(v: List[str]) -> List[str]:
    if len(set(v)) != len(v):
        raise ValueError("repetido na lista")
    return v


def _tables(v: Dict[str, List[str]]) -> Dict[str, List[str]]:
    if len(v) > DESK_TABLES_MAX:
        raise ValueError(f"no máximo {DESK_TABLES_MAX} tabelas")
    for table, cols in v.items():
        _key(table)
        if not cols:
            raise ValueError(f"{table}: lista vazia — retirar a tabela")
    return v


Key = Annotated[str, AfterValidator(_key)]
I18nText = Annotated[Dict[str, str], AfterValidator(_by_lang(ITEM_NAME_MAX))]
Columns = Annotated[List[Key], Field(max_length=DESK_COLUMNS_MAX), AfterValidator(_unique)]
#: `{tabela: [coluna]}`.
TableColumns = Annotated[Dict[str, Columns], AfterValidator(_tables)]


def _units(v: Dict[str, Dict[str, List[str]]]) -> Dict[str, Dict[str, List[str]]]:
    if len(v) > DESK_TABLES_MAX:
        raise ValueError(f"no máximo {DESK_TABLES_MAX} tabelas")
    for table, cols in v.items():
        _key(table)
        if not cols or len(cols) > DESK_COLUMNS_MAX:
            raise ValueError(f"{table}: entre 1 e {DESK_COLUMNS_MAX} colunas")
        beside = [u for units in cols.values() for u in units]
        for col, units in cols.items():
            _key(col)
            if not units or len(units) > UNITS_MAX:
                raise ValueError(f"{table}.{col}: entre 1 e {UNITS_MAX} colunas ao lado")
        if len(set(beside)) != len(beside):
            raise ValueError(f"{table}: a mesma coluna ao lado de duas")
        if set(beside) & set(cols):
            raise ValueError(f"{table}: uma coluna que se mostra ao lado de outra não pode ter as suas")
    return v


UnitColumns = Annotated[Dict[str, Dict[str, List[Key]]], AfterValidator(_units)]


class QueueStepGroup(BaseModel):
    """Uma fase. `steps` = ids de passos; os que já não existem não contam."""
    model_config = ConfigDict(extra="forbid")

    id: Key
    label: Annotated[str, AfterValidator(_line(NAME_MAX))]
    steps: Annotated[List[Annotated[str, Field(min_length=1, max_length=200)]],
                     Field(min_length=1, max_length=GROUP_STEPS_MAX), AfterValidator(_unique)]


def _groups(v: List[QueueStepGroup]) -> List[QueueStepGroup]:
    _unique([g.id for g in v])
    steps = [s for g in v for s in g.steps]
    if len(set(steps)) != len(steps):
        raise ValueError("um passo só pode estar numa fase")
    return v


QueueStepGroups = Annotated[List[QueueStepGroup], Field(max_length=GROUPS_MAX), AfterValidator(_groups)]


class QueueItemName(BaseModel):
    """Como se chama um pedido desta fila: «Encomenda» e «Encomendas»."""
    model_config = ConfigDict(extra="forbid")

    one: I18nText
    many: I18nText


class QueueDisplay(BaseModel):
    """Nomes e destaques da fila. Tudo opcional; ausente = o ecrã escolhe como até aqui."""
    model_config = ConfigDict(extra="forbid")

    itemName: Optional[QueueItemName] = None
    #: O sistema onde se grava, como a equipa lhe chama («SAP»). Ausente = «ERP».
    systemName: Optional[Annotated[str, AfterValidator(_line(SYSTEM_NAME_MAX))]] = None
    #: Dados do pedido que dão o nome, o número e o valor (na lista e no topo do pedido).
    title: Optional[Key] = None
    reference: Optional[Key] = None
    amount: Optional[Key] = None
    #: Mais dados no topo do pedido, por esta ordem.
    highlights: Optional[Annotated[List[Key], Field(max_length=HIGHLIGHTS_MAX), AfterValidator(_unique)]] = None
    #: Colunas que ficam em «Mais dados» de cada linha.
    moreColumns: Optional[TableColumns] = None
    #: Colunas que se leem ao lado de um número (a unidade, a moeda): `{tabela: {coluna: [colunas ao lado]}}`.
    unitColumns: Optional[UnitColumns] = None


def _top(v: List[str]) -> List[str]:
    for k in v:
        if "." in k:
            raise ValueError(f"{k!r}: uma coluna de uma tabela diz-se em requiresColumns ({{tabela: [coluna]}})")
    return _unique(v)


RequiredFields = Annotated[List[Key], Field(max_length=REQUIRES_MAX), AfterValidator(_top)]


def check_call_options(call: Optional[Mapping[str, Any]]) -> None:
    """`call.options` de uma verificação: `{dado do pedido: chave da resposta}`. Ausente = nada."""
    options = call.get("options") if isinstance(call, Mapping) else None
    if options is None:
        return
    if not isinstance(options, Mapping) or not options or len(options) > OPTIONS_MAX:
        raise ValueError(f"call.options: entre 1 e {OPTIONS_MAX} dados, cada um com a chave da resposta")
    for target, source in options.items():
        for v in (target, source):
            if not isinstance(v, str):
                raise ValueError("call.options: só nomes em texto")
            _key(v)
