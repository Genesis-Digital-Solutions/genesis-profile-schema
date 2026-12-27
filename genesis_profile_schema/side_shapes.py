"""
genesis_profile_schema/side_shapes.py — os caminhos do perfil cuja FORMA vive num módulo ao lado e não no modelo do
perfil (v0.1.214, 14 Dez 2026; handoff do GAIBO `schema/produto/2026-12-14-registo-de-chamadas-e-listas-por-tipar`).

PORQUÊ
──────
Há folhas que o `ClientProfileSchema` deixa abertas de propósito (`List[Dict[str, Any]]`), com a forma noutro módulo
que NÃO entra na validação do perfil — hoje só `ingest.sources` (`ingest_source.py`: tipar a validação arriscava
recusar o save de perfis de produção com valores antigos). Quem compara duas versões do pacote folha a folha (o GAIBO,
em cada repin) não as via: só por uma lista mantida à mão. Esta é essa lista, publicada no pacote.

  • `SIDE_SHAPES` — `{caminho: "módulo:Modelo"}`;
  • `side_shape_models()` — `{caminho: classe}`;
  • `side_shape_leaves()` — `{caminho.da.folha: {type, items_type, pattern, enum}}` pela MESMA travessia de
    `exposure.leaf_shapes()`, já prefixada pelo caminho — compara-se como as outras folhas.

O canário `tests/test_side_shapes.py` parte a suite quando um modelo novo do pacote não está ligado ao perfil, nem
aqui, nem em `NOT_PROFILE` (modelos que não são perfil): um módulo novo deste género já não passa sem ninguém dar
por ele. Estas folhas NÃO entram na regra «toda a folha tem entrada em EXPOSURE» (a exposição é a do caminho pai).
"""
from __future__ import annotations

import importlib
from functools import lru_cache
from typing import Any, Dict, Tuple

#: Caminho do perfil (dialecto sem índices) → a forma de cada entrada, `módulo:Modelo`.
SIDE_SHAPES: Dict[str, str] = {
    "ingest.sources": "genesis_profile_schema.ingest_source:IngestSource",
}

#: Módulos do pacote com modelos que NÃO são forma de nenhum caminho do perfil (o porquê ao lado).
NOT_PROFILE: Dict[str, str] = {
    "deletion_trail": "DeletionTrailEntry é a entrada do registo de apagamentos (Cosmos do core), não o perfil",
    "module_guides": "percursos de configuração (module_guides/*.json), não o perfil",
    "guide_done": "a regra do «feito» de um passo de um percurso (module_guides/*.json), não o perfil",
    # O contrato do índice do GAIBO (mensagens entre GAIBO, Studio e core), um módulo de cada vez: um modelo de perfil
    # que nasça noutro módulo do `gaibo_index` continua a ser apanhado.
    "gaibo_index.invites": "pedidos e resultados de convites (GAIBO), não o perfil",
    "gaibo_index.outbox": "publicação do índice do GAIBO (pedidos, itens, relatórios), não o perfil",
    "gaibo_index.removals": "avisos de remoção vindos da Genesis, não o perfil",
    "gaibo_index.support_messages": "mensagens de suporte do GAIBO, não o perfil",
}


def _load(ref: str) -> Any:
    mod, _, name = ref.partition(":")
    return getattr(importlib.import_module(mod), name)


def side_shape_models() -> Dict[str, Any]:
    return {path: _load(ref) for path, ref in SIDE_SHAPES.items()}


@lru_cache(maxsize=1)
def _leaves() -> Tuple[Tuple[str, Dict[str, Any]], ...]:
    from genesis_profile_schema.exposure import _walk_json_schema
    out: Dict[str, Dict[str, Any]] = {}
    for path, model in side_shape_models().items():
        out.update(_walk_json_schema(model.model_json_schema(by_alias=True), tuple(path.split(".")))[3])
    return tuple(out.items())


def side_shape_leaves() -> Dict[str, Dict[str, Any]]:
    return {k: dict(v) for k, v in _leaves()}


__all__ = ["SIDE_SHAPES", "NOT_PROFILE", "side_shape_models", "side_shape_leaves"]
