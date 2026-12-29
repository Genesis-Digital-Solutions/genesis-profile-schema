"""
module_progress/evaluate.py — o estado de um módulo e de um perfil inteiro, pelas regras dos percursos.

Só lê. Nunca vai buscar nada nem devolve valores do perfil: só estados, códigos, caminhos e chaves de ligações. Uma regra
que falhe a ler dá «não se confirma daqui», nunca verde.
"""

from __future__ import annotations

from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from ..guide_done import GuideDone
from . import cases as C
from .checks import CHECKS
from .checks.connections import tabular_on_chart
from .links import BROKEN, OFF, link_state, lives_in_main, owner_of
from .model import (DECIDE, DEFAULT, DONE, MAIN, MISSING_STATES, NOTE_FOLLOWS, NOTHING, STATES, TODO, UNKNOWN, Ctx, Front,
                    Outcome, as_row, unknown, worst)
from .values import dig, mapping, present_at, test_ok

#: Erros de leitura de um perfil com formas estranhas (texto onde se espera um objeto, um inteiro enorme…).
_READ_ERRORS = (AttributeError, IndexError, KeyError, OverflowError, RecursionError, TypeError, ValueError)


def _guide(module: str) -> Mapping[str, Any]:
    from ..module_guides import loaded_guides
    for g in loaded_guides():
        if g["module"] == module:
            return g
    raise KeyError(module)


def _rule(raw: Any) -> Optional[GuideDone]:
    return GuideDone.model_validate(raw) if raw else None


#: Um passo feito num ecrã do Studio: o perfil não o guarda.
_OUTSIDE = GuideDone(outside=True)
#: O porquê quando quem lê fora do perfil diz que não está feito (`facts["módulo.passo"]` False).
OUTSIDE_CODES = {"auth.publish": "site_not_published", "team.people": "no_people"}
NOT_DONE_OUTSIDE = "not_done_outside"
#: Módulos cujos passos de ecrã podem não existir neste cliente: aí não aparecem (`visible: false`) nem têm estado.
_NO_SCREENS = {"tabular": tabular_on_chart}


def _screen_missing(step: Mapping[str, Any], ctx: Ctx) -> bool:
    return step.get("kind") == "screen" and ctx.module in _NO_SCREENS and _NO_SCREENS[ctx.module](ctx)


def _apply(rule: GuideDone, ctx: Ctx, essential: bool) -> Outcome:
    if rule.check:
        return CHECKS[rule.check](ctx)
    if rule.default_ok:
        return DEFAULT
    if rule.follows:
        return Outcome(note=NOTE_FOLLOWS, code=rule.follows)
    if rule.outside:
        fact = ctx.fact(f"{ctx.module}.{ctx.step}")
        return Outcome(DONE) if fact is True else unknown("outside_profile") if fact is not False else \
            Outcome(TODO, code=OUTSIDE_CODES.get(f"{ctx.module}.{ctx.step}", NOT_DONE_OUTSIDE))
    where = ctx.profile if ctx.item is None else ctx.item
    bad = [t.path for t in rule.all if not test_ok(where, t)]
    if rule.any and not any(test_ok(where, t) for t in rule.any):
        bad += [t.path for t in rule.any]
    if not bad:
        return Outcome(DONE)
    state = rule.otherwise or (TODO if essential else None)
    return Outcome(state, missing=tuple(dict.fromkeys(bad))) if state else NOTHING


def step_outcome(step: Mapping[str, Any], ctx: Ctx) -> Outcome:
    if step.get("kind") == "review":
        return NOTHING
    try:
        rule = _rule(step.get("done"))
        if rule is None and step.get("kind") == "screen":
            if _screen_missing(step, ctx):
                return NOTHING
            rule = _OUTSIDE
        if rule is None:
            return NOTHING
        return _apply(rule, ctx, step.get("level") == "essential")
    except _READ_ERRORS:
        return unknown("unreadable")


# ── que passos aparecem ──────────────────────────────────────────────────────

def _visible(step: Mapping[str, Any], has: Any, cases: Set[str]) -> bool:
    cond = step.get("show_if") or {}
    fields, case_in = cond.get("any_present") or [], cond.get("case_in") or []
    if not fields and not case_in:
        return True
    try:
        return any(has(f) for f in fields) or bool(cases & set(case_in))
    except _READ_ERRORS:
        return True                                          # não se leu: mostra-se


#: O nome de um item de uma lista é o `id` dele, escrito por quem configura: só um texto curto se devolve.
_MAX_ITEM_NAME = 120


def _items(profile: Any, root: str) -> List[Tuple[str, Mapping[str, Any]]]:
    """Os itens de um módulo de mapa: `[(nome, item)]`. Numa lista o nome é o `id`, ou a posição sem ele."""
    node = dig(profile, root)
    if isinstance(node, Mapping):
        return [(str(k) if len(str(k)) <= _MAX_ITEM_NAME else f"#{i + 1}", v)
                for i, (k, v) in enumerate(node.items()) if isinstance(v, Mapping)]
    if isinstance(node, list):
        return [(v["id"] if isinstance(v.get("id"), str) and 0 < len(v["id"]) <= _MAX_ITEM_NAME else f"#{i + 1}", v)
                for i, v in enumerate(node) if isinstance(v, Mapping)]
    return []


def profile_cases(module: str, profile: Any) -> Set[str]:
    """O caso de uso de um módulo de perfil, lido do que está gravado (vazio = nenhum)."""
    if module == "audio":
        return C.meetings_cases(profile)
    return C.docver_cases(profile) if module == "doc_verification" else set()


def _cases(module: str, profile: Any) -> Set[str]:
    try:
        return profile_cases(module, profile)
    except _READ_ERRORS:
        return set()


def _item_view(module: str, name: str, item: Mapping[str, Any], profile: Any, everyone: List[Mapping[str, Any]],
               memo: Dict[str, Any]):
    """(`tem valor`, casos) de um item, com as regras do editor."""
    try:
        return _view(module, name, item, profile, everyone, memo)
    except _READ_ERRORS:
        return (lambda f: True), set()


def _any_definition(everyone: List[Mapping[str, Any]], memo: Dict[str, Any], f: str) -> bool:
    if ("has", f) not in memo:
        memo[("has", f)] = any(C.definition_has(d, f) for d in everyone)
    return memo[("has", f)]


def _view(module: str, name: str, item: Mapping[str, Any], profile: Any, everyone: List[Mapping[str, Any]],
          memo: Dict[str, Any]):
    if module == "review_queues":
        if "named" not in memo:
            memo["named"] = C.approval_queues(profile)
        return (lambda f: C.queue_has(item, f)), {C.queue_case(name, item, profile, memo["named"])}
    if module == "ingest":
        return (lambda f: C.source_has(item, f)), {C.source_case(item)}
    if module == "intake":                                   # um passo condicional aparece se algum questionário o tiver
        if "case" not in memo:
            memo["case"] = C.intake_case(everyone)
        return (lambda f: _any_definition(everyone, memo, f)), {memo["case"]} if memo["case"] else set()
    return (lambda f: present_at(item, f)), set()


# ── um módulo ────────────────────────────────────────────────────────────────

def _in_use(guide: Mapping[str, Any], ctx: Ctx, items: Optional[List[Any]]) -> bool:
    if guide["scope"] == "map":
        return bool(items)
    try:
        rule = _rule(guide.get("used"))
        return True if rule is None else _apply(rule, ctx, True).state == DONE
    except _READ_ERRORS:
        return True                                          # não se leu: mostra-se, em vez de se esconder uma falta


def _links(guide: Mapping[str, Any], ctx: Ctx) -> List[Dict[str, Any]]:
    from ..module_guides import links_for
    if "declared" not in ctx.memo:
        declared = guide.get("links") or []
        ctx.memo["declared"] = [(owner_of(guide["module"], lk, declared), lk) for lk in links_for(guide["module"])]
    out = []
    for owner, link in ctx.memo["declared"]:
        try:
            state = link_state(owner, link, ctx)
        except _READ_ERRORS:
            state = "unknown"
        row = {"key": link["key"], "direction": link["direction"], "module": link["module"], "state": state}
        if link.get("required") and owner == guide["module"]:
            row["required"] = True
        out.append(row)
    return out


def _step_rows(guide: Mapping[str, Any], outcomes: Mapping[str, Outcome], shown: Set[str]) -> List[Dict[str, Any]]:
    return [{"key": s["key"], "level": s["level"], **({} if s["key"] in shown else {"visible": False}),
             **as_row(outcomes[s["key"]])} for s in guide["steps"]]


def evaluate_module(module: str, profile: Any, *, front: Optional[Front] = None,
                    facts: Optional[Mapping[str, Any]] = None, item: Optional[str] = None) -> Dict[str, Any]:
    """`{module, in_use, steps: [{key, level, visible?, state, note?, code?, missing?}], links: [{key, direction, module,
    state, required?}], items?: [{item, in_use, steps, links}], lives_in_main?}`.

    `profile` é o EFETIVO da frente (`Front`). Os passos avaliam-se todos; `visible: false` = não aparece no caso de uso
    detetado. Num módulo de mapa o passo vale o pior dos itens ligados. `item` limita a esse. `KeyError` com um módulo ou
    item que não existe."""
    guide = _guide(module)
    front = front or Front()
    prof: Mapping[str, Any] = mapping(profile)
    facts = facts or {}
    memo: Dict[str, Any] = {}

    def ctx_of(step: str, key: str = "", it: Optional[Mapping[str, Any]] = None) -> Ctx:
        return Ctx(module, step, prof, front, facts, it, key, memo)

    out: Dict[str, Any] = {"module": module}
    if lives_in_main(guide["root"].split(".", 1)[0], front):
        rows = {s["key"]: NOTHING if s.get("kind") == "review" else MAIN for s in guide["steps"]}
        return {**out, "in_use": False, "lives_in_main": True, "links": _links(guide, ctx_of("")),
                "steps": _step_rows(guide, rows, {s["key"] for s in guide["steps"]})}

    if guide["scope"] != "map":
        cases = _cases(module, prof)
        # As Reuniões decidem os passos só pelo caso de uso.
        has = (lambda f: False) if module == "audio" else (lambda f: present_at(prof, f))
        outcomes = {s["key"]: step_outcome(s, ctx_of(s["key"])) for s in guide["steps"]}
        shown = {s["key"] for s in guide["steps"] if _visible(s, has, cases) and not _screen_missing(s, ctx_of(s["key"]))}
        return {**out, "in_use": _in_use(guide, ctx_of(""), None), "steps": _step_rows(guide, outcomes, shown),
                "links": _links(guide, ctx_of(""))}

    pairs = _items(prof, guide["root"])
    everyone = [v for _k, v in pairs]
    if item is not None:
        pairs = [(k, v) for k, v in pairs if k == item]
        if not pairs:
            raise KeyError(item)
    rows, live, seen = [], [], set()
    for name, it in pairs:
        has, cases = _item_view(module, name, it, prof, everyone, memo)
        outcomes = {s["key"]: step_outcome(s, ctx_of(s["key"], name, it)) for s in guide["steps"]}
        shown = {s["key"] for s in guide["steps"] if _visible(s, has, cases)}
        used = module != "ingest" or C.source_on(it)         # uma caixa desligada não conta como falta
        if used:
            live.append((outcomes, shown))
            seen |= shown
        rows.append({"item": name, "in_use": used, "steps": _step_rows(guide, outcomes, shown),
                     "links": _links(guide, ctx_of("", name, it))})
    total = {s["key"]: worst([o[s["key"]] for o, shown in live if s["key"] in shown]) for s in guide["steps"]}
    first = next((s["key"] for s in guide["steps"] if s.get("kind") == "cases"), None)
    if not pairs and first:                                  # sem nenhum item, falta começar
        total[first] = Outcome(TODO)
    always = {s["key"] for s in guide["steps"] if _visible(s, lambda f: False, set())}
    return {**out, "in_use": bool(live), "steps": _step_rows(guide, total, seen or always), "items": rows,
            "links": _links(guide, ctx_of(""))}


# ── o que falta ──────────────────────────────────────────────────────────────

def missing_steps(result: Mapping[str, Any]) -> List[Dict[str, Any]]:
    """Os passos ESSENCIAIS e à vista de um resultado que contam como falta: `[{key, state, code?, missing?}]`."""
    return [{k: s[k] for k in ("key", "state", "code", "missing") if k in s} for s in result["steps"]
            if s["level"] == "essential" and s.get("visible", True) and s["state"] in MISSING_STATES]


def missing_links(result: Mapping[str, Any]) -> List[str]:
    """Os pré-requisitos (ligações `required`) desligados ou partidos."""
    return [lk["key"] for lk in result["links"] if lk.get("required") and lk["state"] in (OFF, BROKEN)]


def unsure_links(result: Mapping[str, Any]) -> List[str]:
    """Os pré-requisitos (ligações `required`) que não se confirmam."""
    return [lk["key"] for lk in result["links"] if lk.get("required") and lk["state"] == UNKNOWN]


def summary(result: Mapping[str, Any]) -> Dict[str, Any]:
    """Um módulo em poucas chaves: `{state, todo, decide, unknown, done, prerequisites, prerequisites_unknown}` (só passos essenciais à vista).
    `state`: `todo` com alguma falta, `decide` se só faltam decisões, `unknown` se só há o que não se confirma (também um
    pré-requisito), `done`. Um módulo que vive no principal não tem estado aqui: `{state: None, lives_in_main: True}`."""
    if result.get("lives_in_main"):
        return {"state": None, "lives_in_main": True}
    out: Dict[str, Any] = {k: [] for k in STATES}
    for s in result["steps"]:
        if s["level"] == "essential" and s.get("visible", True) and s["state"]:
            out[s["state"]].append(s["key"])
    out["prerequisites"] = missing_links(result)
    unsure = out["prerequisites_unknown"] = unsure_links(result)
    state = (TODO if out[TODO] or out["prerequisites"] else DECIDE if out[DECIDE] else UNKNOWN if out[UNKNOWN] or unsure
             else DONE)
    return {"state": state, **{k: v for k, v in out.items() if v}}


def evaluate_profile(profile: Any, *, front: Optional[Front] = None, facts: Optional[Mapping[str, Any]] = None,
                     modules: Optional[Iterable[str]] = None) -> List[Dict[str, Any]]:
    """O resultado de cada módulo EM USO, pela ordem de configuração. Com `modules`, só esses, em uso ou não."""
    from ..module_guides import loaded_guides
    wanted = None if modules is None else set(modules)
    out = []
    for g in loaded_guides():
        if wanted is not None and g["module"] not in wanted:
            continue
        r = evaluate_module(g["module"], profile, front=front, facts=facts)
        if wanted is not None or r["in_use"]:
            out.append(r)
    return out


__all__ = ["evaluate_module", "evaluate_profile", "missing_links", "missing_steps", "profile_cases", "step_outcome", "summary",
           "unsure_links"]
