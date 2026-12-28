"""
capture_archive.py — o que a captura de contactos precisa para se conservar e eliminar com o regime arquivístico ligado (v0.1.241,
28 Dez 2026; parecer `2026-12-28-capturas-de-contactos-no-regime-arquivistico.md`, C9; contrato 517).

Com o regime ligado, cada captura segue para uma fila de pedidos: é nela que se definem o prazo e o destino final. Quem trava a
escrita é o Studio (`profile_write_guard/capture_archive_guard.py`), só nas escolhas novas; aqui diz-se o que falta, para o percurso.
As leituras nunca levantam.
"""

from __future__ import annotations

from typing import Any, Mapping

from .capture_basis import config

REGIME = "public_administration"


def _map(v: Any) -> Mapping[str, Any]:
    return v if isinstance(v, Mapping) else {}


def regime_on(profile: Any) -> bool:
    """O regime desta frente (perfil EFETIVO), como o core o lê (`archival.regime_of`): o da Verificação Documental, se escrito, ganha
    ao do Intake. Não é o `entity_type.archival_on`, que pergunta se algum dos dois está ligado."""
    p = _map(profile)
    own = _map(_map(_map(p.get("tools")).get("config")).get("verify_documents")).get("archival_regime")
    return (own if own in (REGIME, "none") else _map(p.get("intake")).get("archival_regime")) == REGIME


def queue_missing(profile: Any) -> bool:
    """O regime está ligado e a captura não tem uma fila que exista."""
    queue = config(profile).get("queue")
    name = queue.strip() if isinstance(queue, str) else ""
    return regime_on(profile) and not isinstance(_map(_map(profile).get("reviewQueues")).get(name), Mapping)


__all__ = ["REGIME", "queue_missing", "regime_on"]
