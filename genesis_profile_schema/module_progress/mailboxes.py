"""
module_progress/mailboxes.py — por onde chega o email: as caixas (`ingest.sources`) e as rotas (`channels.routes`).

As duas vivem no perfil PRINCIPAL e servem todas as frentes: a cópia que uma variante traga nunca é lida pelo core
(`ingest/source_scope.py`). Uma caixa pertence à frente do seu `variant_slug`; sem ele, ao principal, e o pedido nasce na
frente da caixa. «Viva» = o core lê-a: ligada, com endereço e com uma fila que aceita email.

Calcula-se uma vez por perfil avaliado e guarda-se no `Ctx.memo`: com muitas filas e muitas caixas, refazê-lo por fila
custava o produto das duas.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, FrozenSet, List, Mapping, Optional, Set, Tuple

from ..channels import MAX_ROUTES
from .cases import queues_of_source, source_on, source_queue
from .model import Ctx
from .values import dicts, items, mapping, queues_of, text

DOCVER = "doc_verification"


def on_ingest_channels(queue: Any) -> Optional[List[str]]:
    """Por onde a fila aceita ficheiros (`queue_entry_rules.channels_of` do core); None = a fila não tem extração."""
    on_ingest = mapping(mapping(queue).get("onIngest"))
    if not on_ingest.get("extractor"):
        return None
    raw = on_ingest.get("channels")
    rows = [raw] if isinstance(raw, str) else items(raw)
    return [str(c).strip().lower() for c in rows if str(c).strip()] if rows else ["email", "manual"]


#: A forma de um nome de variante (`profile_scope.normalize_slug` do core): `base`, e o que comece ou acabe por hífen, são nomes do principal.
_FRONT = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?")


def _front_known(profile: Mapping[str, Any], front: str) -> bool:
    """O core recusa a caixa de uma variante que o cliente não tem (`variant_unknown`, `variant_multiprofile_off`) ou com um nome que não serve
    (`variant_slug_malformed`)."""
    mp = mapping(profile.get("multiProfile"))
    return not front or (mp.get("enabled") is True and front != "base" and _FRONT.fullmatch(front) is not None and any(
        text(s).lower() == front for k in ("slugs", "disabledSlugs") for s in items(mp.get(k))))


def _alive(profile: Mapping[str, Any], src: Mapping[str, Any], front: str) -> bool:
    if not _front_known(profile, front) or not source_on(src) or not text(src.get("id")) or not text(src.get("mailbox")):
        return False
    # A fila de uma caixa de variante lê-se no perfil dela, que daqui não se tem.
    channels = None if front else on_ingest_channels(queues_of(profile).get(source_queue(src)))
    return channels is None or "email" in channels


@dataclass(frozen=True)
class Entries:
    """O que entra por email no cliente inteiro. As chaves são `(frente, fila)`; a frente vazia é o principal."""
    fed: FrozenSet[Tuple[str, str]]            # caixas que entregam na fila, mesmo desligadas (a ligação está feita)
    live: FrozenSet[Tuple[str, str]]           # caixas vivas que entregam na fila
    routed: FrozenSet[Tuple[str, str]]         # rotas para a fila por onde uma caixa viva passa
    cases: FrozenSet[str]                      # frentes onde uma rota abre casos da Verificação Documental
    any_live: bool
    #: `{id da caixa: (módulo, fila)}` das caixas vivas em que uma rota sem condições apanha todos os emails: a fila delas não se usa.
    caught: Mapping[str, Tuple[str, str]] = field(default_factory=dict)


def _entries(profile: Mapping[str, Any]) -> Entries:
    channels = mapping(profile.get("channels"))
    declared: Dict[str, Mapping[str, Any]] = {}
    for i in dicts(channels.get("inputs")):
        if i.get("channel") == "email":
            declared.setdefault(text(i.get("ingest_source")), i)
    # Com mais rotas do que o máximo o perfil não se grava: não se percorrem.
    routes = [r for r in dicts(channels.get("routes"))[:MAX_ROUTES] if r.get("enabled") is not False]
    fed: Set[Tuple[str, str]] = set()
    live: Set[Tuple[str, str]] = set()
    routed: Set[Tuple[str, str]] = set()
    cases: Set[str] = set()
    caught: Dict[str, Tuple[str, str]] = {}
    any_live = False
    for src in dicts(mapping(profile.get("ingest")).get("sources")):
        front, sid = text(src.get("variant_slug")).lower(), text(src.get("id"))
        into = {(front, q) for q in queues_of_source(src)}
        fed |= into
        if not _alive(profile, src, front):
            continue
        any_live = True
        entry = declared.get(sid)
        if entry is not None and entry.get("enabled") is False:
            live |= into                                     # entrada desligada: as rotas não lhe tocam
            continue
        name = text(entry.get("id")) or sid if entry is not None else sid
        for r in routes:
            only = items(r.get("inputs"))
            if (name not in only) if only else bool(front):  # sem entradas escolhidas, só as do principal
                continue
            to, when = mapping(r.get("to")), mapping(r.get("when"))
            if to.get("module") == "queue" and text(to.get("queue")):
                routed.add((front, text(to.get("queue"))))
            elif to.get("module") == DOCVER:
                cases.add(text(to.get("front")) or front)
            if not items(when.get("all")) and not items(when.get("any")):
                caught[sid] = (text(to.get("module")), text(to.get("queue")))
                break                                        # apanha tudo: nem as seguintes nem a fila da caixa a veem
        else:
            live |= into
    return Entries(frozenset(fed), frozenset(live), frozenset(routed), frozenset(cases), any_live, caught)


def entries_of(ctx: Ctx) -> Optional[Entries]:
    """As entradas por email do cliente. None = numa variante, com o principal por ler."""
    where = ctx.front.base if ctx.front.variant else ctx.profile
    if where is None:
        return None
    if "entries" not in ctx.memo:
        ctx.memo["entries"] = _entries(mapping(where))
    return ctx.memo["entries"]


def served(ctx: Ctx, src: Mapping[str, Any]) -> bool:
    """A variante dona desta caixa existe, com o modo ligado? Uma caixa do principal é sempre servida."""
    return _front_known(ctx.profile, text(src.get("variant_slug")).lower())


def queue_used(ctx: Ctx, src: Mapping[str, Any]) -> Optional[str]:
    """A fila onde os emails desta caixa acabam: a dela, ou a da rota que os apanha todos. None = vão todos para a Verificação Documental,
    e nenhuma fila se usa."""
    entries = entries_of(ctx)
    module, queue = (entries.caught if entries else {}).get(text(src.get("id")), ("queue", ""))
    return None if module == DOCVER else queue or source_queue(src)


__all__ = ["DOCVER", "Entries", "entries_of", "on_ingest_channels", "queue_used", "served"]
