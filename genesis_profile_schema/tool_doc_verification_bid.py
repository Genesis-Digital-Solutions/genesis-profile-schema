"""
genesis_profile_schema/tool_doc_verification_bid.py — `tools.config.verify_documents.bid_documents`, os MODELOS DOS
DOCUMENTOS DA PROPOSTA de um concurso (v0.1.216, 17 Dez 2026; handoff `schema/produto/2026-12-17-modelos-documentos-
proposta`).

Para cada documento que as peças pedem, o genai-core escolhe o modelo que se preenche (um anexo das peças, o modelo da
EMPRESA configurado aqui, ou nenhum), a equipa troca-o no ecrã e descarrega um Word por documento. O consumidor é
`tools/doc_verification/jobs/bid_models.py` do core, que lê o bloco de forma ESTRITA: só `enabled: true` liga; sem o
bloco (ou `None`) tudo fica como antes.

- enabled: liga o fluxo na frente (desligado por omissão).
- company_templates: os modelos da empresa, no máximo um por tipo — `price_proposal` (a proposta / declaração de
  preço) e `compliance_matrix` (a matriz de conformidade; sem ele a matriz não existe). O Word guarda-se no
  armazenamento do cliente pelo core (`PUT /admin/doc-verification/bid-template`, que o valida e devolve a
  impressão; carregado pelo Studio ou pelo GAIBO, este com o prefixo `docver-`); aqui fica só a referência, que o
  Studio grava pelo save do perfil e o GAIBO pelo `PUT /admin/doc-verification/settings/profile` (If-Match; o
  `enabled` é só da Genesis). Os mesmos padrões do core (`jobs/bid_models._NAME`/`_SHA`): um nome ou uma
  impressão fora deles o core lê como «perfil ilegível» (503), nunca outro modelo.
"""

from __future__ import annotations

from typing import List, Literal

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator

__all__ = ["BID_COMPANY_KINDS", "DocVerificationBidCompanyTemplate", "DocVerificationBidDocuments"]

#: Os tipos de modelo da empresa que o core conhece (`engine/bid_models.COMPANY_KINDS`).
BID_COMPANY_KINDS = ("price_proposal", "compliance_matrix")


class DocVerificationBidCompanyTemplate(BaseModel):
    """Um modelo da empresa: o tipo, o nome do Word no armazenamento do cliente e a impressão do aprovado."""
    model_config = ConfigDict(extra="forbid")

    kind: Literal[BID_COMPANY_KINDS]  # type: ignore[valid-type]
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.docx$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


class DocVerificationBidDocuments(BaseModel):
    """`tools.config.verify_documents.bid_documents` — ver o docstring do módulo."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False
    # Lista, nunca `None`: o core lê `[]` como «sem modelo da empresa».
    company_templates: List[DocVerificationBidCompanyTemplate] = Field(default_factory=list,
                                                                       max_length=len(BID_COMPANY_KINDS))

    @field_validator("company_templates")
    @classmethod
    def _one_per_kind(cls, refs: List[DocVerificationBidCompanyTemplate]) -> List[DocVerificationBidCompanyTemplate]:
        """Um modelo por tipo: dois do mesmo tipo deixavam o core usar o primeiro em silêncio."""
        seen = set()
        for r in refs:
            if r.kind in seen:
                raise ValueError(f"dois modelos da empresa do tipo {r.kind!r}")
            seen.add(r.kind)
        return refs
