"""reviewQueues.<fila>.gates[].label (v0.1.223): o nome da verificação em linguagem corrente."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ProfileReviewQueue

GATE = {"when": "validar", "call": {"server": "erp", "tool": "erp_get_customers"}, "decide": {"*": "block"}}


def test_nome_guarda_se_e_sem_nome_o_perfil_fica_igual():
    q = ProfileReviewQueue(gates=[{**GATE, "label": "Confirmar o cliente no ERP"}, GATE])
    assert [g.label for g in q.gates] == ["Confirmar o cliente no ERP", ""]
    assert "label" not in q.model_dump(exclude_unset=True)["gates"][1]


@pytest.mark.parametrize("bad", [{"pt": "x"}, 3, None])
def test_so_texto_simples(bad):
    with pytest.raises(ValidationError):
        ProfileReviewQueue(gates=[{**GATE, "label": bad}])
