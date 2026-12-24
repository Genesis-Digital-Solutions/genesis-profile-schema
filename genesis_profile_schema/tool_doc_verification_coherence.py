"""
genesis_profile_schema/tool_doc_verification_coherence.py — `tools.config.verify_documents.coherence`, a COERÊNCIA entre
os documentos de um caso (v0.1.227, 24 Dez 2026).

O genai-core compara os documentos de um caso entre si e mostra onde se contradizem, com a citação dos dois lados
(`tools/doc_verification/jobs/coherence.py`, que lê o bloco de forma ESTRITA: só `enabled: true` liga). Um achado é uma
sugestão: nunca muda requisitos, regras nem decisões.

- enabled: liga a comparação nos casos de uso que já têm ecrã próprio e a suportam. O esquema `coerencia_documental` É a
  comparação e não precisa dele. Desligado por omissão: a comparação custa modelo em cada caso.
- deployment: o modelo que CONFIRMA cada contradição. Vazio = o modelo da verificação (`verify_documents.deployment`),
  que é sempre quem lê e tria. A qualidade depende dele: medido com um modelo forte a confirmar e um leve a ler.
"""

from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field, StrictBool

__all__ = ["DocVerificationCoherence"]


class DocVerificationCoherence(BaseModel):
    """`tools.config.verify_documents.coherence` — ver o docstring do módulo."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False
    deployment: str = Field(default="", max_length=128)
