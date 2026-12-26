"""reviewQueues.<fila>.onCaseDecided (v0.1.234): um caso decidido na Verificação Documental cria um pedido na fila."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ProfileReviewQueue


def test_ausente_null_e_desligado():
    assert ProfileReviewQueue().onCaseDecided is None and ProfileReviewQueue(onCaseDecided=None).onCaseDecided is None
    assert ProfileReviewQueue(onCaseDecided={}).onCaseDecided.enabled is False


def test_ligado():
    assert ProfileReviewQueue(onCaseDecided={"enabled": True}).onCaseDecided.enabled is True


@pytest.mark.parametrize("bad", [True, "sim", {"enabled": "true"}, {"enabled": 1}, {"enabled": True, "data": "tudo"}])
def test_outra_forma_recusa(bad):
    with pytest.raises(ValidationError):
        ProfileReviewQueue(onCaseDecided=bad)
