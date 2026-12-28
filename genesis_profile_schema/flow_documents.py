"""
flow_documents.py — os documentos de um fluxo (contrato 519): o que o Studio, o GAIBO e o core têm de dizer da mesma maneira.

Um documento de um fluxo serve só os agentes desse fluxo. Vive num índice à parte, com um nome RESERVADO: o chat, a voz, a pesquisa de
fontes e as atas só abrem os índices de `retrieval.search_index_names`, e o perfil recusa este nome (`reserved_index_problem`, chamado pelo
validador do campo). O core volta a recusar quando alguém o abre (`core/platform/search/reserved.py`).

Aqui estão os nomes, os limites e o caminho de cada versão. O registo (que documentos há, que versão vale) é do core, em
`GET/POST /admin/flow-documents`: não há nada disto no perfil.
"""
from __future__ import annotations

import re
import unicodedata
from typing import Any, List, Optional

#: O nome reservado. Tudo o que comece assim é deste módulo.
INDEX = "genesis-flow-docs"
#: Os originais e o texto extraído, em contentores privados e só destes documentos: a indexação do assistente lista os dela por inteiro.
CONTAINER = "flow-documents"
TEXT_CONTAINER = "flow-documents-text"

MAX_DOCUMENTS = 200                      # por fluxo
MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_CHUNKS = 5000                        # por versão: acima disto é um arquivo, não um documento de trabalho
MAX_NAME = 180
#: Sem macros e sem os formatos antigos do Office: a verificação do conteúdo faz-se sobre estes.
EXTENSIONS = ("pdf", "docx", "pptx", "xlsx", "txt", "md", "csv")

PRINCIPAL = "-"
_QUEUE = re.compile(r"[A-Za-z0-9_.\-]{1,120}")
_FRONT = re.compile(r"[a-z0-9](?:[a-z0-9-]{0,38}[a-z0-9])?")
_DOC = re.compile(r"fd_[0-9a-f]{16}")
_VERSION = re.compile(r"[0-9a-f]{12}")


def is_reserved_index(name: Any) -> bool:
    return isinstance(name, str) and name.strip().lower().startswith(INDEX)


def reserved_index_problem(names: Any) -> Optional[str]:
    """O primeiro nome reservado de uma lista (ou CSV) de índices, ou None."""
    items = names.split(",") if isinstance(names, str) else names if isinstance(names, (list, tuple)) else []
    return next((str(n).strip() for n in items if is_reserved_index(n)), None)


def index_name(front: str = "", *, own: bool = False) -> str:
    """O índice de uma frente. `own` = uma Separada, ou de outro cliente: tem o seu; as outras partilham o do principal."""
    if not own:
        return INDEX
    if not valid_front(front) or not front:
        raise ValueError("front")
    return f"{INDEX}-{front}"


def valid_front(front: Any) -> bool:
    """'' = o principal."""
    return isinstance(front, str) and (front == "" or bool(_FRONT.fullmatch(front)))


def valid_queue(queue: Any) -> bool:
    return isinstance(queue, str) and bool(_QUEUE.fullmatch(queue)) and queue.strip(".") != ""


def valid_document_id(value: Any) -> bool:
    return isinstance(value, str) and bool(_DOC.fullmatch(value))


def valid_version(value: Any) -> bool:
    return isinstance(value, str) and bool(_VERSION.fullmatch(value))


def clean_name(raw: Any) -> Optional[str]:
    """O nome de um ficheiro, sem pastas nem caracteres que enganem a vista. None = não serve."""
    if not isinstance(raw, str):
        return None
    name = unicodedata.normalize("NFC", raw).replace("\\", "/").rsplit("/", 1)[-1]
    if any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp") for c in name):
        return None
    name = " ".join(name.split())
    stem, dot, ext = name.rpartition(".")
    if not dot or not stem.strip(" .") or ext.lower() not in EXTENSIONS or len(name) > MAX_NAME or re.search(r'[<>:"|?*#%]', name):
        return None
    return name


def prefix(front: str, queue: str) -> str:
    """A pasta de um fluxo nos contentores, e o começo do `source_file` de cada pedaço dele."""
    if not valid_front(front) or not valid_queue(queue):
        raise ValueError("flow")
    return f"{front or PRINCIPAL}/{queue}/"


def source(front: str, queue: str, document: str, version: str, name: str) -> str:
    """O caminho de UMA versão: é o nome do ficheiro no contentor e o `source_file` dos pedaços. Duas versões nunca se misturam."""
    if not valid_document_id(document) or not valid_version(version) or clean_name(name) != name:
        raise ValueError("version")
    return f"{prefix(front, queue)}{document}/{version}/{name}"


__all__: List[str] = ["INDEX", "CONTAINER", "TEXT_CONTAINER", "MAX_DOCUMENTS", "MAX_FILE_BYTES", "MAX_CHUNKS", "MAX_NAME", "EXTENSIONS",
                      "PRINCIPAL", "is_reserved_index", "reserved_index_problem", "index_name", "valid_front", "valid_queue",
                      "valid_document_id", "valid_version", "clean_name", "prefix", "source"]
