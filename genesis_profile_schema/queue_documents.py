"""
genesis_profile_schema/queue_documents.py — os documentos que uma ação de uma fila faz (`reviewQueues.<fila>.documents`,
v0.1.233, módulo de fluxos).

Cada documento é um modelo de texto escrito pela entidade: um título e um texto com os dados do pedido entre chavetas
(`{payload.morada}`, `{business_key}`). Quando a ação `when` se conclui, o core preenche-o e o texto fica fixo no pedido; quem
trata a fila descarrega-o em Word, no papel da entidade. Nenhuma parte é escrita por IA.

Só depois de uma ação: o momento «o pedido é criado» não faz documentos. Sem o bloco (`null` ou ausente), nada muda.
"""

from __future__ import annotations

import re
from typing import Annotated, List

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator

MAX_QUEUE_DOCUMENTS = 20
QUEUE_DOCUMENT_TITLE_MAX = 150
QUEUE_DOCUMENT_TEXT_MAX = 12_000
_ID_RE = re.compile(r"[a-z0-9][a-z0-9_-]{0,59}")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u2028\u2029]")
#: Um dado interno do pedido (`_…`: notas internas, propostas de agentes, extração) nunca entra num documento.
_INTERNAL_RE = re.compile(r"\{[A-Za-z0-9_.-]{0,200}\._")


def _no_internal(v: str) -> str:
    if _INTERNAL_RE.search(v):
        raise ValueError("um documento não pode usar dados internos do pedido (começados por «_»)")
    return v


class ProfileReviewQueueDocument(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str
    #: A ação que o faz. Um core sem `queue_documents` ignora o bloco: o Studio só o grava num que o anuncie.
    when: str
    title: str
    text: str

    @field_validator("id")
    @classmethod
    def _id(cls, v: str) -> str:
        if not _ID_RE.fullmatch(v):
            raise ValueError("id: letras minúsculas, algarismos, `-` e `_`, até 60")
        return v

    @field_validator("when")
    @classmethod
    def _when(cls, v: str) -> str:
        v = v.strip()
        if not v or v == "create":
            raise ValueError("um documento faz-se depois de uma ação da fila")
        return v

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        v = v.strip()
        if not v or len(v) > QUEUE_DOCUMENT_TITLE_MAX or any(ord(c) < 32 for c in v) or _CONTROL_RE.search(v):
            raise ValueError(f"o título tem 1 a {QUEUE_DOCUMENT_TITLE_MAX} carateres, numa só linha")
        return _no_internal(v)

    @field_validator("text")
    @classmethod
    def _text(cls, v: str) -> str:
        if not v.strip() or len(v) > QUEUE_DOCUMENT_TEXT_MAX or _CONTROL_RE.search(v):
            raise ValueError(f"o texto do documento tem 1 a {QUEUE_DOCUMENT_TEXT_MAX} carateres")
        return _no_internal(v)


def _unique_ids(value: List[ProfileReviewQueueDocument]) -> List[ProfileReviewQueueDocument]:
    ids = [d.id for d in value]
    if len(set(ids)) != len(ids):
        raise ValueError("documentos da fila com o mesmo id")
    return value


QueueDocuments = Annotated[List[ProfileReviewQueueDocument], Field(max_length=MAX_QUEUE_DOCUMENTS), AfterValidator(_unique_ids)]

__all__ = ["MAX_QUEUE_DOCUMENTS", "QUEUE_DOCUMENT_TITLE_MAX", "QUEUE_DOCUMENT_TEXT_MAX", "ProfileReviewQueueDocument", "QueueDocuments"]
