# -*- coding: utf-8 -*-
"""`ingest.sources[i].enabled` nunca null (v0.1.198, 4 Dez 2026): o core lia null como desligada e o Studio como
ligada. Recusa-se ao gravar; true, false e ausente continuam aceites, e os outros valores livres."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ClientProfileSchema as ClientProfile
from genesis_profile_schema.ingest_source_enabled import sources_problems


def _profile(sources):
    return {"ingest": {"sources": sources}}


def test_null_recusado_com_a_razao_e_o_indice():
    with pytest.raises(ValidationError) as e:
        ClientProfile.model_validate(_profile([{"id": "a", "mailbox": "a@x.pt"},
                                               {"id": "b", "mailbox": "b@x.pt", "enabled": None}]))
    msg = str(e.value)
    assert "ingest.sources[1].enabled" in msg and "null" in msg
    assert "b@x.pt" not in msg          # a razão nunca leva a caixa


@pytest.mark.parametrize("src", [
    {"id": "a", "mailbox": "a@x.pt"},
    {"id": "a", "mailbox": "a@x.pt", "enabled": True},
    {"id": "a", "mailbox": "a@x.pt", "enabled": False},
])
def test_true_false_e_ausente_aceites(src):
    ClientProfile.model_validate(_profile([src]))


def test_so_null_conta_e_formas_estranhas_nao_rebentam():
    from genesis_profile_schema.ingest_source_enabled import WHY
    assert sources_problems(None) == [] and sources_problems("x") == []
    assert sources_problems(["lixo", {"enabled": "false"}, {"enabled": 0}]) == []
    assert sources_problems([{"enabled": None}]) == ["ingest.sources[0].enabled: " + WHY]


def test_varias_fontes_numa_so_mensagem_que_cabe_no_corte_das_respostas():
    # o core e o Studio cortam cada erro a 300 caracteres (validation_errors.safe_msg): nenhuma fonte pode sumir
    probs = sources_problems([{"enabled": None}, {"enabled": True}, {"enabled": None}, {"enabled": None}])
    assert probs == ["ingest.sources[0, 2, 3].enabled: " + __import__(
        "genesis_profile_schema.ingest_source_enabled", fromlist=["WHY"]).WHY]
    with pytest.raises(ValidationError) as e:
        ClientProfile.model_validate(_profile([{"id": "a", "enabled": None}, {"id": "b", "enabled": None}]))
    msg = e.value.errors()[0]["msg"]
    assert "ingest.sources[0, 1].enabled" in msg and len(msg) < 300
