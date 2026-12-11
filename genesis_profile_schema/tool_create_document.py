"""
genesis_profile_schema/tool_create_document.py — `tools.config.create_document`, a tool que gera documentos para
descarregar no chat (v0.1.210, 11 Dez 2026 — CONTEXT_PACK_documentos_no_chat, F2).

Módulo próprio em vez de mais um bloco no `client_profile_schema.py`; o modelo entra no `_KNOWN_TOOL_CONFIG_MODELS`
de lá.

Os valores por omissão são o comportamento do core SEM configuração (`tools/create_document/`): todos os formatos,
Word quando o modelo não diz qual, até 3 documentos por resposta, PDF normal, sem rodapé visível. Um cliente que
nunca configurou nada não nota diferença nenhuma.

A lista de formatos é FECHADA e igual ao `FORMATS` do core (`tools/create_document/formats.py`): um formato que o
core não gera seria uma opção morta no ecrã. O core tem um teste que parte se as duas listas divergirem.

`max_per_turn` tem teto 3 porque é o `MAX_CALLS_PER_TURN` do core (o core usa o mínimo dos dois): pôr mais aqui
prometia o que o core não dá.
"""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, model_validator

__all__ = ["CREATE_DOCUMENT_FORMATS", "CreateDocumentFormat", "MAX_PER_TURN", "ProfileToolCreateDocumentConfig"]

#: A allowlist do core (`tools/create_document/formats.py::FORMATS`), pela mesma ordem.
CREATE_DOCUMENT_FORMATS = ("docx", "pdf", "xlsx", "csv", "md")
CreateDocumentFormat = Literal["docx", "pdf", "xlsx", "csv", "md"]
#: O teto do core (`MAX_CALLS_PER_TURN`).
MAX_PER_TURN = 3


class ProfileToolCreateDocumentConfig(BaseModel):
    """tools.config.create_document — que formatos o assistente pode gerar, em qual por omissão, quantos documentos
    por resposta, e duas opções do documento (PDF/A e rodapé visível «Gerado por IA»). Bloco NOVO: `extra="forbid"`
    (uma chave inventada recusa-se em vez de ficar no blob sem efeito)."""
    model_config = ConfigDict(extra="forbid")

    # Formatos permitidos. Vazio não é aceite (desligar a tool é tirá-la de `tools.enabled`).
    formats: List[CreateDocumentFormat] = Field(default_factory=lambda: list(CREATE_DOCUMENT_FORMATS),
                                                min_length=1, max_length=len(CREATE_DOCUMENT_FORMATS))
    # O formato quando o utilizador não diz qual («um documento com…»). Vazio = Word se for permitido, senão o
    # primeiro de `formats` (assim um bloco que só restringe os formatos nunca fica inválido). Se vier, tem de estar
    # em `formats`.
    default_format: Optional[CreateDocumentFormat] = None
    # Documentos (chamadas à tool) por resposta.
    max_per_turn: int = Field(default=MAX_PER_TURN, ge=1, le=MAX_PER_TURN, strict=True)
    # PDF/A-2b (arquivo de longo prazo) em vez de PDF normal: mesmo tempo de conversão, ficheiro ~60 % maior
    # (medido a 11 Dez 2026). O caminho é o dos pareceres da Verificação Documental, verificado no fim.
    pdf_a: StrictBool = False
    # Rodapé visível «Gerado por IA» dentro do documento (Word, PDF, Markdown; no Excel uma linha no fim de cada
    # folha; no CSV não, para não estragar os dados). A marca legível por máquina existe SEMPRE, com ou sem isto
    # (AI Act art. 50.º, n.º 2).
    ai_footer: StrictBool = False

    @model_validator(mode="after")
    def _coherent(self) -> "ProfileToolCreateDocumentConfig":
        if len(set(self.formats)) != len(self.formats):
            raise ValueError("formats: formatos repetidos")
        if self.default_format is not None and self.default_format not in self.formats:
            raise ValueError("default_format tem de ser um dos formatos permitidos")
        return self
