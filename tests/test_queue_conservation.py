"""reviewQueues.<fila>.conservation (v0.1.239): classe, prazo, contagem e destino final dos pedidos de uma fila."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema import team as T
from genesis_profile_schema.client_profile_schema import ProfileReviewQueue

SINGLE = {"classes": "single", "classification": "950.20.001", "years": 5, "count_from": "close", "destination": "E"}


def test_ausente_e_por_definir():
    assert ProfileReviewQueue().conservation is None and ProfileReviewQueue(conservation=None).conservation is None


@pytest.mark.parametrize("good", [SINGLE, {**SINGLE, "years": 100, "destination": "C"}, {**SINGLE, "count_from": "other"}, {"classes": "mixed"}])
def test_formas_certas(good):
    assert ProfileReviewQueue(conservation=good).conservation.model_dump(exclude_none=True) == good


@pytest.mark.parametrize("bad", [
    True, {}, {"classes": "single"}, *({k: v for k, v in SINGLE.items() if k != drop} for drop in SINGLE),
    {**SINGLE, "years": 0}, {**SINGLE, "years": 101}, {**SINGLE, "years": "5"}, {**SINGLE, "years": True}, {**SINGLE, "years": 2.5},
    {**SINGLE, "destination": "X"}, {**SINGLE, "count_from": "start"}, {**SINGLE, "classification": "com espaço"},
    {**SINGLE, "classification": "a" * 41}, {**SINGLE, "classification": "950\n"}, {**SINGLE, "outro": 1}, {**SINGLE, "classes": "mixed"},
])
def test_outra_forma_recusa(bad):
    with pytest.raises(ValidationError):
        ProfileReviewQueue(conservation=bad)


def test_papel_do_arquivo():
    caps = {r["id"]: r["capabilities"] for r in T.role_templates(T.MODULE_QUEUES)}
    assert caps["arquivo-fila"] == ["queue.archive"]
    # O arquivo é da entidade, não de uma fila: sem alvo.
    assert T.team_problems({"team": {"roles": [{"id": "a", "capabilities": ["queue.archive"]}]}}) == []
    assert T.team_problems({"team": {"roles": [{"id": "a", "capabilities": ["queue.archive:x"]}]}}) != []
