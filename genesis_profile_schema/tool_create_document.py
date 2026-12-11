"""
genesis_profile_schema/tool_create_document.py — `tools.config.create_document`, a tool que gera documentos para
descarregar no chat (v0.1.210, 11 Dez 2026 — CONTEXT_PACK_documentos_no_chat, F2; papel do cliente na v0.1.211, F3).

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

import re
from typing import Dict, List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

__all__ = ["CREATE_DOCUMENT_FORMATS", "CreateDocumentFormat", "MAX_PER_TURN", "ProfileToolCreateDocumentConfig",
           "CreateDocumentTemplate", "CreateDocumentLetterhead"]

#: A allowlist do core (`tools/create_document/formats.py::FORMATS`), pela mesma ordem.
CREATE_DOCUMENT_FORMATS = ("docx", "pdf", "xlsx", "csv", "md")
CreateDocumentFormat = Literal["docx", "pdf", "xlsx", "csv", "md"]
#: O teto do core (`MAX_CALLS_PER_TURN`).
MAX_PER_TURN = 3

#: O papel do cliente (v0.1.211, F3 — `tools/create_document/paper.py` do core, as MESMAS gramáticas): os ficheiros
#: vivem no armazenamento do cliente com o nome tirado da impressão SHA-256 (o mesmo nome é sempre o mesmo conteúdo).
TEMPLATE_NAME_PATTERN = r"^chatdoc-[0-9a-f]{24}\.docx$"
SHA256_PATTERN = r"^[0-9a-f]{64}$"
LANG_KEY_PATTERN = re.compile(r"^[a-z]{2,3}(-[A-Za-z0-9]{2,8})?$")
MAX_LINE_CHARS = 200
MAX_LANGS = 20
#: {língua: texto} — o nome do alias é a marca de campo multilíngue (`i18n_fields.py`: ✨ Traduzir no Studio).
I18nMap = Dict[str, str]


class CreateDocumentTemplate(BaseModel):
    """O MOLDE Word do cliente (cabeçalho, rodapé, logótipo e estilos dele). Referência devolvida pelo core ao carregar
    (`PUT /admin/create-document/template`, pelo Studio): `name` = `chatdoc-<24 primeiros hex da impressão>.docx`,
    `sha256` = a impressão aprovada (outro conteúdo → o Word/PDF não sai; nunca o estilo base em silêncio), `label` =
    o nome original do ficheiro, só para o ecrã."""
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=TEMPLATE_NAME_PATTERN)
    sha256: str = Field(pattern=SHA256_PATTERN)
    label: str = Field(default="", max_length=120)

    @model_validator(mode="after")
    def _name_is_the_fingerprint(self) -> "CreateDocumentTemplate":
        if self.name[len("chatdoc-"):len("chatdoc-") + 24] != self.sha256[:24]:
            raise ValueError("template.name tem de ser o da impressão (chatdoc-<24 hex>.docx)")
        return self


def _lines(value: Dict[str, str], field: str) -> Dict[str, str]:
    """{língua: linha}: códigos simples (pt, en, pt-PT), uma linha só, ≤ 200 caracteres, sem caracteres de controlo."""
    if len(value) > MAX_LANGS:
        raise ValueError(f"{field}: no máximo {MAX_LANGS} línguas")
    for k, v in value.items():
        if not LANG_KEY_PATTERN.fullmatch(k):
            raise ValueError(f"{field}: código de língua inválido")
        if len(v) > MAX_LINE_CHARS or any(ord(ch) < 32 for ch in v):
            raise ValueError(f"{field}: uma linha só, até {MAX_LINE_CHARS} caracteres")
    return value


class CreateDocumentLetterhead(BaseModel):
    """O PAPEL TIMBRADO SIMPLES, para quem não tem molde: o logótipo CARREGADO no Studio (`PUT
    /admin/create-document/logo` devolve a impressão da cópia limpa — nunca o `identity.logo_url` por URL, decisão do
    Bruno), uma linha de cabeçalho e uma linha de rodapé, com tradução (`{língua: texto}`; o documento usa a da sua
    língua, depois português, inglês, a primeira). Sem cor de destaque (decisão do Bruno, 11 Dez 2026)."""
    model_config = ConfigDict(extra="forbid")

    logo_sha256: Optional[str] = Field(default=None, pattern=SHA256_PATTERN)
    header: I18nMap = Field(default_factory=dict)
    footer: I18nMap = Field(default_factory=dict)

    @field_validator("header")
    @classmethod
    def _header(cls, v: Dict[str, str]) -> Dict[str, str]:
        return _lines(v, "header")

    @field_validator("footer")
    @classmethod
    def _footer(cls, v: Dict[str, str]) -> Dict[str, str]:
        return _lines(v, "footer")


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
    # O PAPEL DO CLIENTE no Word e no PDF (v0.1.211, F3): o molde Word do cliente OU o papel timbrado simples, nunca
    # os dois. Sem nenhum = o Word sóbrio de sempre. Excel, CSV e Markdown não levam papel.
    template: Optional[CreateDocumentTemplate] = None
    letterhead: Optional[CreateDocumentLetterhead] = None

    @model_validator(mode="after")
    def _coherent(self) -> "ProfileToolCreateDocumentConfig":
        if len(set(self.formats)) != len(self.formats):
            raise ValueError("formats: formatos repetidos")
        if self.default_format is not None and self.default_format not in self.formats:
            raise ValueError("default_format tem de ser um dos formatos permitidos")
        if self.template is not None and self.letterhead is not None:
            raise ValueError("template e letterhead: um ou outro (o molde já traz o cabeçalho e o rodapé)")
        return self
