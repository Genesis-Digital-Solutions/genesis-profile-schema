"""
genesis_profile_schema/request_catalog.py — as listas FECHADAS de um pedido de atendimento (A-3b, Dez 2026):
os ASSUNTOS e as FREGUESIAS de cada frente.

PORQUÊ
──────
O extrator do pedido (core `core/platform/inbound/extract_request.py`) escolhe o assunto e a freguesia de uma lista
fechada; as regras de prioridade e as rotas citam-nos pelo ID. Hoje não há lista nenhuma: o `classifier.labels` do
email, o `tools.config.create_ticket.category_hints` do chat e o `voice.category_hints` da voz são texto solto, sem
id, uma por canal; e freguesias não existem em lado nenhum. Uma lista por frente, com `{id, label}`:

  * `id`   — estável. É o que as regras e as rotas citam: mudar o rótulo não parte nenhuma regra.
  * `label` — o que o modelo e o operador leem (uma linha, até `MAX_LABEL`).
  * SEM FILAS — o encaminhamento fica nas rotas que já existem (`channels.routes`, campo `request.subject`);
    uma lista com filas seria uma segunda fonte de verdade.

REGRAS EM CÓDIGO (as mesmas do core, `parse_choices`: o que o core recusa, o save recusa também)
────────────────────────────────────────────────────────────────────────────────────────────────
  * até `MAX_CHOICES` opções por lista; lista vazia vale «sem lista» (o campo fica sempre vazio);
  * `id` é uma chave da gramática das regras (`rules_grammar.is_valid_key`), única SEM distinção de maiúsculas
    («Buraco» e «buraco» seriam a mesma opção para quem lê);
  * `label` não vazio, numa linha, sem caracteres de controlo, até `MAX_LABEL`; e (só aqui, mais estrito que o core)
    sem caracteres invisíveis: formato, uso privado, seletores de variação (`_has_invisible`);
  * `extra="forbid"`: uma chave a mais (um nome de fila, por exemplo) recusa-se em vez de ficar ignorada.

Ausente/`null` = sem listas = o de hoje: o core não corre o extrator sem elas. O perfil de cada frente tem as suas
(a variante «Separada» não herda nada do principal). As mensagens de erro nunca ecoam os valores.
"""

from __future__ import annotations

import re
import unicodedata
from typing import List, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .rules_grammar import is_valid_key

MAX_CHOICES = 200
MAX_LABEL = 80
#: Controlo C0/C1, separadores de linha/parágrafo, controlos de direção e largura zero: o MESMO conjunto que o core
#: remove (`extract_request._CONTROL_RE`) — o que o core não aceita como uma linha, o save também não.
_CONTROL_RE = re.compile(r"[\x00-\x1f\x7f-\x9f\u200b-\u200f\u2028-\u202e\u2060-\u2069\ufeff]")
#: Além disso, o schema recusa o que não se vê e o core ainda aceita (o rótulo entra no prompt do extrator e no ecrã
#: do operador): formato (Cf: U+00AD, U+061C, «tags» U+E0000–E007F…), uso privado, por atribuir, substitutos; os
#: seletores de variação (também os mongóis), o U+034F, os preenchimentos Hangul, o braille em branco e as vogais
#: invisíveis do khmer; e mais de `MAX_MARKS` marcas combinatórias seguidas («zalgo»). Nenhum assunto ou freguesia
#: precisa deles. Endurecer SÓ o schema é seguro (o que o schema aceita o core aceita); o inverso deixava perfis
#: gravados a falhar fechado. `Cn` depende da versão do Unicode do Python (3.12 → 15.0): subir o Python no core, no
#: Studio e no schema ao mesmo tempo, ou um carácter novo passa num lado e é recusado no outro (recusa, nunca silêncio).
_INVISIBLE_CATEGORIES = ("Cc", "Cf", "Co", "Cn", "Cs", "Zl", "Zp")
_INVISIBLE_RE = re.compile("[\u034f\u115f\u1160\u17b4\u17b5\u180b-\u180d\u180f\u2800\u3164\uffa0\ufe00-\ufe0f\U000e0100-\U000e01ef]")
MAX_MARKS = 2


def _has_invisible(v: str) -> bool:
    if _INVISIBLE_RE.search(v) or any(unicodedata.category(ch) in _INVISIBLE_CATEGORIES for ch in v):
        return True
    run = 0
    for ch in v:
        run = run + 1 if unicodedata.category(ch) in ("Mn", "Me") else 0
        if run > MAX_MARKS:
            return True
    return False


def _one_line_label(v: str) -> str:
    if not isinstance(v, str) or not v.strip() or len(v) > MAX_LABEL:
        raise ValueError(f"rótulo: texto de 1 a {MAX_LABEL} caracteres")
    # `" ".join(v.split())` junta qualquer espaço (incluindo o não separável e os Unicode) como o core.
    if _CONTROL_RE.search(v) or _has_invisible(v) or " ".join(v.split()) != v:
        raise ValueError("rótulo: uma linha, sem caracteres de controlo nem espaços a mais")
    return v


class RequestChoice(BaseModel):
    """Uma opção de uma lista fechada: `{id, label}`."""
    model_config = ConfigDict(extra="forbid")

    id: str
    label: str

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not is_valid_key(v):
            raise ValueError("id: letras, algarismos e ._- (até 64)")
        return v

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        return _one_line_label(v)


def _check_choices(v: List[RequestChoice], what: str) -> List[RequestChoice]:
    if len(v) > MAX_CHOICES:
        raise ValueError(f"{what}: no máximo {MAX_CHOICES} opções")
    seen: set = set()
    for i, c in enumerate(v):
        if c.id.casefold() in seen:
            raise ValueError(f"{what}[{i}].id: repetido (sem distinguir maiúsculas)")
        seen.add(c.id.casefold())
    return v


class ProfileRequestCatalog(BaseModel):
    """`request_catalog` do perfil: assuntos e freguesias da frente. Ausente/`null` = o de hoje."""
    model_config = ConfigDict(extra="forbid")

    subjects: List[RequestChoice] = Field(default_factory=list)
    parishes: List[RequestChoice] = Field(default_factory=list)

    @field_validator("subjects", "parishes", mode="before")
    @classmethod
    def _null_is_empty(cls, v):
        # `null` vale lista vazia, como no `parse_choices` do core (`None` → `()`).
        return [] if v is None else v

    @field_validator("subjects")
    @classmethod
    def _subjects(cls, v: List[RequestChoice]) -> List[RequestChoice]:
        return _check_choices(v, "subjects")

    @field_validator("parishes")
    @classmethod
    def _parishes(cls, v: List[RequestChoice]) -> List[RequestChoice]:
        return _check_choices(v, "parishes")


def request_choices(profile: Optional[dict], key: str) -> Tuple[Tuple[str, str], ...]:
    """`(id, label)` da lista `key` («subjects» | «parishes») de um perfil já em dict. Nunca levanta e FALHA FECHADO: perfil sem o
    bloco, bloco inválido (um item mau, repetidos, acima do teto…) ou chave desconhecida dão `()` (o core não corre o extrator sem lista)."""
    block = profile.get("request_catalog") if isinstance(profile, dict) else None
    if not isinstance(block, dict) or key not in ("subjects", "parishes"):
        return ()
    try:                                    # falha fechada: um bloco com UM item mau não vale em parte
        parsed = ProfileRequestCatalog.model_validate(block)
    except ValueError:
        return ()
    return tuple((c.id, c.label) for c in getattr(parsed, key))
