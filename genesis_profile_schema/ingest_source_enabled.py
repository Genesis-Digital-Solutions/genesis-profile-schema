"""
genesis_profile_schema/ingest_source_enabled.py — `ingest.sources[i].enabled` nunca `null` (v0.1.198, 4 Dez 2026).

O PROBLEMA
──────────
O mesmo `"enabled": null` numa fonte de email lia-se de duas formas:
  - o core (`ingest/pipeline.py`, `ingest/source_scope.py`, `core/platform/inbound/today.py`) faz
    `source.get("enabled", True)`: a chave AUSENTE vale ligada, mas `null` gravado vale DESLIGADA;
  - este schema (`IngestSource.enabled: Optional[bool]`) e o ecrã da Ingestão do Studio diziam «só `false`
    desliga», ou seja, `null` = ligada.
Uma fonte com `null` aparecia ativa no Studio e o job não lia a caixa, sem aviso.

A REGRA (decisão do Bruno, 4 Dez 2026 — em código, não em texto)
─────────────────────────────────────────────────────────────────
`enabled` numa fonte é `true`, `false` ou ausente (= ligada). `null` é recusado ao gravar, com a razão. Nenhum
perfil legível da frota o tinha (lidos a 4 Dez 2026: todas as fontes com `true`/`false`); só aparecia escrito à
mão no JSON. O core continua a ler um `null` antigo como desligada (falha fechada) — este campo deixa de o poder
receber num perfil novo. Outros valores (texto, números) continuam livres: as fontes são `List[Dict]` (ver
`ingest_source.py`) e tipar mais arrisca recusar perfis de produção com valores antigos.

A mensagem é UMA só, com todos os índices, e curta: o core e o Studio cortam cada erro de validação a 300
caracteres (`validation_errors.safe_msg`) e uma fonte não pode desaparecer da mensagem a meio.
"""

from __future__ import annotations

from typing import Any, List

FIELD = "enabled"
WHY = "não pode ser null: true, false ou sem a chave (= ligada)"


def sources_problems(sources: Any) -> List[str]:
    """`ingest.sources[i].enabled` gravado a `null`, numa só mensagem com os índices (lista vazia = tudo
    aceite). Fontes que não são dicionários e os outros valores de `enabled` não se tocam aqui."""
    if not isinstance(sources, list):
        return []
    idx = [str(i) for i, src in enumerate(sources) if isinstance(src, dict) and FIELD in src and src[FIELD] is None]
    return [f"ingest.sources[{', '.join(idx)}].{FIELD}: {WHY}"] if idx else []


__all__ = ["FIELD", "WHY", "sources_problems"]
