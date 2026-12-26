"""O que uma ação decide para fora (`reviewQueues.<fila>.actions[].decision`, v0.1.235)."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ProfileReviewQueue
from genesis_profile_schema.queue_action_decision import DECIDING, deciding


def _queue(**action):
    return ProfileReviewQueue.model_validate({
        "states": [{"id": "novo", "label": "Novo", "kind": "open"}, {"id": "feito", "label": "Feito", "kind": "final"}],
        "actions": [{"id": "aprovar", "from": ["novo"], "to": "feito", **action}]})


def test_os_quatro_sentidos_e_por_classificar():
    for v in (*DECIDING, "none"):
        assert _queue(decision=v).actions[0].decision == v
    assert _queue().actions[0].decision is None and _queue(decision=None).actions[0].decision is None


def test_outro_valor_recusa_se():
    for bad in ("favorável", "yes", "", True, 1):
        with pytest.raises(ValidationError):
            _queue(decision=bad)


def test_so_decide_quem_o_diz():
    assert [deciding(v) for v in ("favourable", "partial", "unfavourable")] == list(DECIDING)
    assert [deciding(v) for v in ("none", None, "", True, ["favourable"], "Favourable")] == [None] * 6
