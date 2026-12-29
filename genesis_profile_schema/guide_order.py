"""
guide_order.py — por que ordem se configura um cliente e quem trata de cada passo (v0.1.237; F6c do «Novo cliente»).

Fica ao lado do `guide_done.py` (o que conta como feito) e serve o ecrã «O que falta» do Studio, o agente e um backoffice
futuro, para todos dizerem o mesmo:
  • `GUIDE_AREAS` — os cinco grupos de módulos, pela ordem recomendada; a `area` de cada percurso é uma destas e a `order` dos
    módulos segue-as (validado ao carregar);
  • `WHO` — quem trata de um passo: a Genesis, o cliente ou o IT do cliente (os mesmos nomes do passo a passo Multicloud);
  • `ask` de um passo — o pedido a enviar a quem trata, em linguagem de quem o recebe: sem nomes de ecrãs nossos e sem pedir
    palavras-passe nem chaves;
  • `after` de um passo — os passos (`módulo.passo`) que têm de estar feitos antes.
"""

from __future__ import annotations

import re
from typing import Any, Dict, List, Sequence

#: Quem trata de um passo.
WHO = ("genesis", "client", "client_it")
#: `módulo.passo`.
REF_RE = r"^[a-z][a-z0-9_]{0,39}\.[a-z][a-z0-9_]{0,39}$"

GUIDE_AREAS: Sequence[Dict[str, Any]] = (
    {"key": "base", "title": {"pt": "Base", "en": "Basics"},
     "hint": {"pt": "Quem é o assistente, quem entra e o que a lei pede",
              "en": "Who the assistant is, who gets in and what the law asks"}},
    {"key": "knowledge", "title": {"pt": "Conhecimento e ligações", "en": "Knowledge and connections"},
     "hint": {"pt": "Vêm antes dos processos que os usam", "en": "Come before the processes that use them"}},
    {"key": "processes", "title": {"pt": "Processos", "en": "Processes"},
     "hint": {"pt": "O caminho de cada pedido desenha-se nos Fluxos", "en": "The path of each request is designed in Flows"}},
    {"key": "channels", "title": {"pt": "Canais", "en": "Channels"},
     "hint": {"pt": "Precisam da fila de destino", "en": "They need the target queue"}},
    {"key": "rules", "title": {"pt": "Regras e outras frentes", "en": "Rules and other fronts"},
     "hint": {"pt": "Fecham-se no fim", "en": "Closed last"}},
)
AREA_KEYS = tuple(a["key"] for a in GUIDE_AREAS)

#: Um pedido nunca leva a pessoa a mandar um segredo por email.
_SECRET_WORDS = re.compile(r"(?i)palavras?[- ]?passe|passwords?|\bsenhas?\b|segredo|secret|credencia|credential|\btokens?\b|\bapi.?keys?\b"
                           r"|chaves? de (acesso|api)|access keys?|cadeia de liga|connection string|\bSAS\b")


def check_ask(text: Dict[str, str]) -> Dict[str, str]:
    for lang, t in text.items():
        if _SECRET_WORDS.search(t):
            raise ValueError(f"o pedido em {lang!r} pede um segredo: combina-se outra forma, nunca por escrito")
    return text


def check_step_owner(step: Any) -> None:
    """Todo o passo essencial, e todo o que pede uma decisão, diz quem o trata; o que não é da Genesis e pode faltar leva o
    texto do pedido (um passo em que vale a omissão, ou que sai de outro, nunca falta)."""
    owned = (step.level == "essential" and step.kind != "review") or step.decision is not None
    if owned and step.who is None:
        raise ValueError(f"passo {step.key!r}: falta dizer quem o trata (`who`)")
    if step.ask is not None and step.who in (None, "genesis"):
        raise ValueError(f"passo {step.key!r}: `ask` é um pedido ao cliente ou ao IT dele")
    if step.ask_for and step.ask is None:
        raise ValueError(f"passo {step.key!r}: `ask_for` afina o pedido e precisa do `ask`")
    never_missing = step.done is not None and (step.done.default_ok or step.done.follows is not None)
    if step.level == "essential" and step.who in ("client", "client_it") and step.ask is None and not never_missing:
        raise ValueError(f"passo {step.key!r}: falta o texto do pedido a quem o trata (`ask`)")


def check_guides(docs: Sequence[Dict[str, Any]]) -> None:
    """O conjunto: a `order` segue as áreas, sem dois módulos no mesmo lugar, e os `after` existem e não andam em roda."""
    places = [(AREA_KEYS.index(d["area"]), d["order"], d["module"]) for d in docs]
    by_order = sorted(places, key=lambda p: p[1])
    if len({p[1] for p in places}) != len(places):
        raise ValueError("dois percursos com a mesma `order`")
    if by_order != sorted(places):
        raise ValueError("a `order` dos percursos não segue a ordem das áreas (`GUIDE_AREAS`)")
    after = {f"{d['module']}.{s['key']}": list(s.get("after") or []) for d in docs for s in d["steps"]}
    for ref, needs in after.items():
        bad = sorted(set(needs) - set(after))
        if bad:
            raise ValueError(f"{ref}: `after` com passos que não existem {bad}")
    state: Dict[str, int] = {}

    def visit(ref: str, trail: List[str]) -> None:
        if state.get(ref) == 2:
            return
        if state.get(ref) == 1:
            raise ValueError(f"`after` em roda: {' → '.join([*trail, ref])}")
        state[ref] = 1
        for need in after[ref]:
            visit(need, [*trail, ref])
        state[ref] = 2

    for ref in after:
        visit(ref, [])


__all__ = ["AREA_KEYS", "GUIDE_AREAS", "REF_RE", "WHO", "check_ask", "check_guides", "check_step_owner"]
