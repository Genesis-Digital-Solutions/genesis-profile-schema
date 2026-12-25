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
- web (v0.1.230): os sites cujas páginas um caso pode juntar (`tool_doc_verification_sources.py`). Só no esquema
  `coerencia_documental`. Ausente = sem sites, e a chave não vai para o blob.
- knowledge_base, monthly (v0.1.231, no mesmo módulo): juntar documentos da base de conhecimento e verificar um caso uma vez por mês. Só
  no mesmo esquema. Ausentes = desligados, e as chaves não vão para o blob.
- applicants (v0.1.231, `tool_doc_verification_applicants.py`): comparar os documentos de uma candidatura a um apoio, com o interruptor e os
  registos exigidos. Só conta num esquema de candidaturas (`fem`), onde o `enabled` de cima não liga nada. Ausente não vai para o blob.
"""

from __future__ import annotations

from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_serializer

from .tool_doc_verification_applicants import CoherenceApplicants
from .tool_doc_verification_sources import CoherenceKnowledgeBase, CoherenceMonthly, CoherenceWeb

__all__ = ["DocVerificationCoherence"]


class DocVerificationCoherence(BaseModel):
    """`tools.config.verify_documents.coherence` — ver o docstring do módulo."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False
    deployment: str = Field(default="", max_length=128)
    web: Optional[CoherenceWeb] = None
    knowledge_base: Optional[CoherenceKnowledgeBase] = None
    monthly: Optional[CoherenceMonthly] = None
    applicants: Optional[CoherenceApplicants] = None

    @field_validator("knowledge_base", "monthly", "applicants", mode="before")
    @classmethod
    def _nunca_null(cls, value):
        """O perfil guarda `tools.config` tal como chega: um `null` escrito ficava no blob, e um core com o pin anterior recusava-o."""
        if value is None:
            raise ValueError("omite a chave para a deixar desligada, em vez de a escrever vazia")
        return value

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("web", "knowledge_base", "monthly", "applicants"):
                if dados.get(k) is None:
                    dados.pop(k, None)              # um core anterior recusa a chave (`extra="forbid"`)
        return dados
