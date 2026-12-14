"""
tests/test_side_shapes.py — nenhum modelo do pacote fica fora do perfil sem estar registado (v0.1.214; handoff do
GAIBO de 14 Dez 2026; `genesis_profile_schema/side_shapes.py`).

O que trava: cada modelo pydantic do pacote (subpacotes incluídos) é alcançável a partir do `ClientProfileSchema` ou
dos blocos tipados de `tools.config`, ou é a forma de um caminho em `SIDE_SHAPES`, ou vive num módulo/pacote de
`NOT_PROFILE`. A comparação é por CLASSE (duas classes com o mesmo nome em módulos diferentes não se confundem). Cada
caminho de `SIDE_SHAPES` é uma folha aberta do perfil (lista de objetos ou mapa) e as folhas dele saem prefixadas.
"""
from __future__ import annotations

import importlib
import inspect
import pkgutil
import typing

from pydantic import BaseModel

import genesis_profile_schema as pkg
from genesis_profile_schema import exposure
from genesis_profile_schema.client_profile_schema import ClientProfileSchema, _KNOWN_TOOL_CONFIG_MODELS
from genesis_profile_schema.side_shapes import NOT_PROFILE, SIDE_SHAPES, side_shape_leaves, side_shape_models


def _reachable(roots) -> set:
    """As classes alcançáveis pelos tipos dos campos (identidade, não nome)."""
    seen: set = set()
    stack = list(roots)

    def types_in(ann):
        if inspect.isclass(ann) and issubclass(ann, BaseModel):
            yield ann
        for a in typing.get_args(ann):
            yield from types_in(a)

    while stack:
        m = stack.pop()
        if m in seen:
            continue
        seen.add(m)
        for f in m.model_fields.values():
            stack.extend(types_in(f.annotation))
    return seen


def _excluded(modname: str) -> bool:
    rel = modname[len(pkg.__name__) + 1:]
    return any(rel == k or rel.startswith(k + ".") for k in NOT_PROFILE)


def test_todo_o_modelo_do_pacote_esta_ligado_ou_registado():
    reached = _reachable([ClientProfileSchema, *_KNOWN_TOOL_CONFIG_MODELS.values(), *side_shape_models().values()])
    loose = []
    for info in pkgutil.walk_packages(pkg.__path__, pkg.__name__ + "."):
        if _excluded(info.name):
            continue
        mod = importlib.import_module(info.name)
        for name, obj in vars(mod).items():
            if (inspect.isclass(obj) and issubclass(obj, BaseModel) and obj.__module__ == mod.__name__
                    and obj not in reached):
                loose.append(f"{info.name}.{name}")
    assert not loose, (
        f"modelos fora do perfil e sem registo: {loose} — se são a forma de um caminho aberto do perfil, entram em "
        "side_shapes.SIDE_SHAPES (o GAIBO compara-os nos repins); se não são perfil, o módulo vai para NOT_PROFILE")


def test_cada_caminho_registado_e_uma_folha_aberta():
    shapes = exposure.leaf_shapes()
    for path in SIDE_SHAPES:
        s = shapes.get(path)
        assert s is not None, path
        assert s["type"] == "object" or (s["type"] == "array" and s["items_type"] == "object"), path


def test_folhas_prefixadas_pelo_caminho():
    leaves = side_shape_leaves()
    assert leaves and all(k.startswith("ingest.sources.") for k in leaves)
    assert "ingest.sources.imap.folder" in leaves
