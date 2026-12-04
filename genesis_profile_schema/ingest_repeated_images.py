"""
genesis_profile_schema/ingest_repeated_images.py — o limiar das «imagens repetidas fora da extração»
POR FONTE de ingestão: `ingest.sources[i].extraction.attachments.skip_repeated_images` (v0.1.193, Dez 2026).

O QUE É
───────
O core (`ingest/repeated_images.py`) deixa fora da extração uma imagem anexada que já apareceu, byte a
byte, em N−1 OUTROS emails (assinaturas e banners do Outlook). Até à v0.1.193 o N vinha de uma env do job
(`INGEST_SKIP_REPEATED_IMAGES`), que valia para todas as fontes do cliente, posta à mão, invisível no
Studio e fora da promoção. Passa a ser um campo da fonte: há filas onde uma imagem repetida É informação
(candidaturas em que a pessoa reenvia o mesmo documento) e outras onde é ruído (encomendas com assinatura).

A REGRA (em código, não em texto)
─────────────────────────────────
Inteiro de 2 a 10, ou ausente/null = desligado (o comportamento de sempre). 1 saltava todas as imagens à
primeira; acima de 10 o core já não reconhece um email reprocessado (guarda só as 10 últimas referências
por imagem) e contaria duas vezes. Booleano, texto ou decimal são recusados: `true` não é um limiar.

Porque é que só este (e, desde a v0.1.198, o `enabled` nunca null — `ingest_source_enabled.py`) é validado dentro de `ingest.sources[]`: as fontes continuam
`List[Dict[str, Any]]` (ver `ingest_source.py`, tipar tudo arrisca recusar perfis de produção com valores
antigos). Este campo nasce agora — nenhum perfil o tem —, por isso validá-lo não recusa nada do que já
está gravado, e um valor mau nunca chega ao job.
"""

from __future__ import annotations

from typing import Any, List, Optional

#: Os limites do core (`ingest/repeated_images.py`: `2 <= n <= MAX_REFS`, `MAX_REFS = 10`).
SKIP_REPEATED_IMAGES_MIN = 2
SKIP_REPEATED_IMAGES_MAX = 10
#: O valor medido num cliente real (1144 emails, Dez 2026): ≥3 emails cortou 54 % das imagens lidas e
#: nenhum email perdeu informação do pedido. Só sugestão do editor — sem o campo continua desligado.
SKIP_REPEATED_IMAGES_SUGGESTED = 3

FIELD = "skip_repeated_images"
PATH = "extraction.attachments." + FIELD


def skip_repeated_images_problem(value: Any) -> Optional[str]:
    """None se o valor é aceite (ausente/null ou inteiro de 2 a 10); senão a razão (sem o valor)."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        return (f"tem de ser um número inteiro de {SKIP_REPEATED_IMAGES_MIN} a {SKIP_REPEATED_IMAGES_MAX} "
                "(ou ausente = desligado)")
    if not SKIP_REPEATED_IMAGES_MIN <= value <= SKIP_REPEATED_IMAGES_MAX:
        return (f"fora do intervalo: aceita {SKIP_REPEATED_IMAGES_MIN} a {SKIP_REPEATED_IMAGES_MAX} "
                "(ou ausente = desligado)")
    return None


def sources_problems(sources: Any) -> List[str]:
    """Problemas do campo em cada fonte de `ingest.sources` (lista vazia = tudo aceite). Fontes, extrações
    ou anexos que não são dicionários não se tocam aqui: a forma do resto da fonte continua livre."""
    if not isinstance(sources, list):
        return []
    out: List[str] = []
    for i, src in enumerate(sources):
        if not isinstance(src, dict):
            continue
        ext = src.get("extraction")
        att = ext.get("attachments") if isinstance(ext, dict) else None
        if not isinstance(att, dict) or FIELD not in att:
            continue
        why = skip_repeated_images_problem(att.get(FIELD))
        if why:
            out.append(f"ingest.sources[{i}].{PATH}: {why}")
    return out


__all__ = [
    "FIELD", "PATH", "SKIP_REPEATED_IMAGES_MAX", "SKIP_REPEATED_IMAGES_MIN", "SKIP_REPEATED_IMAGES_SUGGESTED",
    "skip_repeated_images_problem", "sources_problems",
]
