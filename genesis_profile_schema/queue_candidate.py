"""
genesis_profile_schema/queue_candidate.py — uma fila que recebe um pedido quando uma pessoa marca «Avança» num candidato da triagem de CVs
(`reviewQueues.<fila>.onCandidate`, v0.1.242, módulo de fluxos, contrato 521; parecer de 28 Dez 2026, O12 a O17).

O pedido é só logística (marcar a entrevista, pedir documentos). Leva a referência da candidatura, o nome do processo de triagem, a data e a
ligação; nunca o nome, o contacto, o CV, a avaliação da IA, a posição nem o motivo. A avaliação da IA nunca cria um pedido.

Só numa entidade privada confirmada: no procedimento concursal, é o júri que aprecia as candidaturas e convoca os candidatos. Quem trata a
fila tem de ter uma função escolhida em cada passo em que uma pessoa decide, com a fila gerida pela equipa.
"""

from __future__ import annotations

from typing import Any, List, Mapping

from pydantic import BaseModel, ConfigDict, StrictBool

#: Os campos que o core escreve no pedido, e mais nenhum.
OWN_FIELDS = ("category", "description", "referencia", "triagem", "decidido_em")


#: Todos os códigos de `problems`.
CODES = ("twice", "public_entity", "entity_unconfirmed", "team_needed", "role_needed")


class QueueCandidate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: StrictBool = False


def is_on(queue: Any) -> bool:
    on = queue.get("onCandidate") if isinstance(queue, Mapping) else None
    return isinstance(on, Mapping) and on.get("enabled") is True


def _open_steps(queue: Mapping[str, Any]) -> List[str]:
    """Os passos em que uma pessoa decide e nenhuma função está escolhida. Uma fila sem passos próprios não pode ter funções: conta como um só."""
    if not queue.get("states"):
        return [""]
    actions = [a for a in queue.get("actions") or [] if isinstance(a, Mapping)]
    out = []
    for s in queue.get("states") or []:
        if not isinstance(s, Mapping) or s.get("kind") == "final":
            continue
        sid = str(s.get("id") or "")
        works = any(sid == a.get("from") or sid in (a.get("from") if isinstance(a.get("from"), list) else []) for a in actions)
        decides = s.get("decides") if isinstance(s.get("decides"), Mapping) else {}
        if works and not decides.get("roles"):
            out.append(sid)
    return out


def problems(queues: Any, *, entity: Any, team_managed: bool) -> List[tuple]:
    """[(fila, código, detalhe)] do que impede. `entity` = o tipo de entidade da frente (`private`, `public` ou None = por confirmar);
    `team_managed` = `queue_questionnaire.queues_managed(principal)`. Todos os códigos travam a gravação."""
    out: List[tuple] = []
    on = [(str(q), cfg) for q, cfg in (queues.items() if isinstance(queues, Mapping) else ()) if is_on(cfg)]
    for i, (qid, cfg) in enumerate(on):
        if i:
            out.append((qid, "twice", on[0][0]))
            continue
        if entity != "private":
            out.append((qid, "public_entity" if entity == "public" else "entity_unconfirmed", ""))
        if not team_managed:
            out.append((qid, "team_needed", ""))
        open_steps = _open_steps(cfg)
        if open_steps:
            out.append((qid, "role_needed", ", ".join(open_steps[:5])))
    return out


__all__ = ["CODES", "OWN_FIELDS", "QueueCandidate", "is_on", "problems"]
