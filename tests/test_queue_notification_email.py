"""O canal `email` das mensagens da fila (v0.1.225): destino, assunto e texto validados; SMS e WhatsApp iguais a antes."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import (
    QUEUE_EMAIL_SUBJECT_MAX, QUEUE_EMAIL_TEXT_MAX, ProfileReviewQueue, ProfileReviewQueueNotification as N)


def email(**kw):
    return N(**{"when": "create", "channel": "email", "to": "requester", "text": "Olá", **kw})


@pytest.mark.parametrize("to", ["requester", "payload.email", "payload.citizen.email", "requester,payload.email"])
def test_destinos_aceites(to):
    assert email(to=to, subject="O seu pedido").to == to


@pytest.mark.parametrize("to", ["", "ana@x.pt", "source.from", "payload.", "payload", "payload.a b", "payload.email,requester",
                                "requester,requester", "requester, payload.email", "requester,payload.a,payload.b", "payload.a,payload.b", "requester\n",
                                "payload.email\n"])
def test_destinos_recusados(to):
    with pytest.raises(ValidationError):
        email(to=to)


def test_assunto_e_texto_com_limite():
    email(subject="x" * QUEUE_EMAIL_SUBJECT_MAX, text="y" * QUEUE_EMAIL_TEXT_MAX)
    for bad in ({"subject": "x" * (QUEUE_EMAIL_SUBJECT_MAX + 1)}, {"subject": "a\r\nBcc: b@x.pt"},
                {"text": "y" * (QUEUE_EMAIL_TEXT_MAX + 1)}):
        with pytest.raises(ValidationError):
            email(**bad)


def test_sms_e_whatsapp_como_antes():
    assert N(when="create").channel == "sms"
    assert N(when="x", channel="whatsapp", to="payload.tel", text="t").to == "payload.tel"
    assert N(when="x", to="", text="t" * 9000).text                          # sem as regras do email
    with pytest.raises(ValidationError):
        N(when="x", channel="fax")


def test_numa_fila_sem_perder_chaves():
    q = ProfileReviewQueue(notifications=[{"when": "ok", "channel": "email", "to": "requester", "subject": "A", "text": "B", "x": 1}])
    assert q.model_dump()["notifications"][0]["x"] == 1
