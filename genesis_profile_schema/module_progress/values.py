"""module_progress/values.py — ler valores de um perfil sem confiar na forma dele (funções puras; nunca levantam)."""

from __future__ import annotations

from typing import Any, Dict, List, Mapping

from ..guide_done import GuideTest

#: O que o schema traz de origem e que descreve a Genesis, não o cliente (`ProfileIdentity`).
GENESIS_NAMES = ("genesis digital solutions", "genesis ai")


def mapping(v: Any) -> Mapping[str, Any]:
    return v if isinstance(v, Mapping) else {}


def items(v: Any) -> List[Any]:
    return v if isinstance(v, list) else []


def dicts(v: Any) -> List[Mapping[str, Any]]:
    return [x for x in items(v) if isinstance(x, Mapping)]


def text(v: Any) -> str:
    return v.strip() if isinstance(v, str) else ""


def dig(obj: Any, path: str) -> Any:
    """O valor de um caminho só de objetos; None se não chega lá."""
    for key in path.split("."):
        obj = mapping(obj).get(key)
    return obj


def filled(v: Any) -> bool:
    """Tem valor: vazio, `null`, objeto só com vazios, `false` e `0` não contam."""
    if v is None or v is False:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, list):
        return len(v) > 0
    if isinstance(v, Mapping):
        return any(present(x) for x in v.values())
    return True


def present(v: Any) -> bool:
    """Está escrito (`false` e `0` contam): a regra de sempre dos passos que aparecem ou não."""
    if v is None:
        return False
    if isinstance(v, str):
        return bool(v.strip())
    if isinstance(v, list):
        return len(v) > 0
    if isinstance(v, Mapping):
        return any(present(x) for x in v.values())
    return True


def values_at(obj: Any, path: str) -> List[Any]:
    """Os valores num caminho, no dialeto do schema (os itens de uma lista atravessam-se sem índice)."""
    cur: List[Any] = [obj]
    for key in [k for k in path.split(".") if k]:
        nxt: List[Any] = []
        for o in cur:
            for it in o if isinstance(o, list) else [o]:
                if isinstance(it, Mapping) and key in it:
                    nxt.append(it[key])
        cur = nxt
    return cur


def flat_values(obj: Any, path: str) -> List[Any]:
    return [x for v in values_at(obj, path) for x in (v if isinstance(v, list) else [v])]


def present_at(obj: Any, path: str) -> bool:
    return any(present(v) for v in values_at(obj, path))


def is_https(v: Any) -> bool:
    from ..surveys import https_ok
    return https_ok(v.strip()) if isinstance(v, str) else False


def _passes(v: Any, test: GuideTest) -> bool:
    if test.equals is not None:
        return type(v) is type(test.equals) and v == test.equals
    if test.https:
        return is_https(v)
    return filled(v) and not (test.not_values and text(v).lower() in {x.lower() for x in test.not_values})


def test_ok(obj: Any, test: GuideTest) -> bool:
    if test.equals is not None or test.not_values:
        return any(_passes(v, test) for v in flat_values(obj, test.path))
    return any(_passes(v, test) for v in values_at(obj, test.path))


def tools_on(profile: Any) -> List[str]:
    return [t for t in items(dig(profile, "tools.enabled")) if isinstance(t, str)]


def tool_config(profile: Any, tool: str) -> Mapping[str, Any]:
    return mapping(mapping(dig(profile, "tools.config")).get(tool))


def feature_on(profile: Any, name: str) -> bool:
    return mapping(dig(profile, "frontend.features")).get(name) is True


def queues_of(profile: Any) -> Mapping[str, Any]:
    return mapping(mapping(profile).get("reviewQueues"))
