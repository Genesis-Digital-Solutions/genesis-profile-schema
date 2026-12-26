"""reviewQueues.<fila>.documents (v0.1.233): o modelo de um documento feito por uma ação da fila."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ProfileReviewQueue
from genesis_profile_schema.queue_documents import (
    MAX_QUEUE_DOCUMENTS, QUEUE_DOCUMENT_TEXT_MAX, QUEUE_DOCUMENT_TITLE_MAX, ProfileReviewQueueDocument)

DOC = {"id": "oficio", "when": "aprovar", "title": "Ofício {business_key}", "text": "Exmo.(a) {payload.nome}\n\n\tDeferido."}


def q(*docs):
    return ProfileReviewQueue(documents=list(docs))


def test_ausente_e_null_sao_nenhum():
    assert ProfileReviewQueue().documents is None and ProfileReviewQueue(documents=None).documents is None


def test_um_documento_fica_como_se_escreveu():
    d = q(DOC, {**DOC, "id": "minuta-2"}).documents
    assert [x.id for x in d] == ["oficio", "minuta-2"] and d[0].text == DOC["text"]
    assert ProfileReviewQueue(documents=[{**DOC, "outro": 1}]).model_dump()["documents"][0]["outro"] == 1


@pytest.mark.parametrize("bad", [
    {"id": ""}, {"id": "Ofício"}, {"id": "a b"}, {"id": "../x"}, {"id": "a\n"}, {"id": "x" * 61}, {"when": ""}, {"when": " "}, {"when": "create"},
    {"title": " "}, {"title": "a\nb"}, {"title": "x" * (QUEUE_DOCUMENT_TITLE_MAX + 1)}, {"title": "a\u2028b"},
    {"text": " \n"}, {"text": "x" * (QUEUE_DOCUMENT_TEXT_MAX + 1)}, {"text": "a\x00b"}, {"text": None}])
def test_recusados(bad):
    with pytest.raises(ValidationError):
        q({**DOC, **bad})


def test_ids_unicos_e_teto():
    with pytest.raises(ValidationError):
        q(DOC, DOC)
    many = [{**DOC, "id": f"d{i}"} for i in range(MAX_QUEUE_DOCUMENTS + 1)]
    assert len(q(*many[:-1]).documents) == MAX_QUEUE_DOCUMENTS
    with pytest.raises(ValidationError):
        q(*many)


@pytest.mark.parametrize("mark", ["{payload._operator_notes}", "{payload.a._x}", "{source._artifacts}", "{payload._a.texto}"])
def test_dados_internos_do_pedido_recusam(mark):
    for k in ("title", "text"):
        with pytest.raises(ValidationError):
            ProfileReviewQueueDocument(**{"id": "a", "when": "aprovar", "title": "t", "text": "x", k: f"Nota: {mark}"})
    ProfileReviewQueueDocument(id="a", when="aprovar", title="t_x", text="{payload.a_b} {payload.a-b} a._b {x} (_nota_)")
