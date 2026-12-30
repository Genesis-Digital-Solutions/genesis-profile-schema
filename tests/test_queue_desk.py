"""reviewQueues.<fila>: fases, nomes e destaques, dados pedidos e escolhas do ERP (v0.1.246, `queue_desk.py`)."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ProfileReviewQueue
from genesis_profile_schema.queue_desk import GROUPS_MAX, HIGHLIGHTS_MAX, OPTIONS_MAX, SYSTEM_NAME_MAX

GROUPS = [{"id": "dados", "label": "Dados", "steps": ["new"]},
          {"id": "transporte", "label": "Entrega e transporte", "steps": ["aguarda_custo", "aguarda_taxa"]}]
DISPLAY = {
    "itemName": {"one": {"pt": "Encomenda", "en": "Order"}, "many": {"pt": "Encomendas", "en": "Orders"}},
    "systemName": "SAP", "title": "cliente", "reference": "num_encomenda", "amount": "valor_total",
    "highlights": ["data_entrega", "total_toneladas"],
    "moreColumns": {"artigos": ["codigo_transporte", "valor_ztr2"]},
    "unitColumns": {"artigos": {"quantidade": ["unidade"], "preco": ["moeda", "preco_unidade"]}},
}


def _dump(**kw):
    return ProfileReviewQueue(**kw).model_dump(exclude_none=True)


def test_as_formas_de_um_cliente_ficam_iguais():
    d = _dump(stepGroups=GROUPS, display=DISPLAY)
    assert d["stepGroups"] == GROUPS and d["display"] == DISPLAY


def test_ausente_e_null_sao_como_hoje():
    for q in (ProfileReviewQueue(), ProfileReviewQueue(stepGroups=None, display=None)):
        assert q.stepGroups is None and q.display is None
    q = ProfileReviewQueue(states=[{"id": "new"}], actions=[{"id": "a", "from": ["new"], "to": "new"}])
    assert q.states[0].attentionColumns is None and q.actions[0].requires is None
    assert q.actions[0].model_dump()["from"] == ["new"]


def test_grupos_vazios_ficam_vazios():
    """Uma variante que desfaz as fases do principal grava a lista vazia: não pode virar «ausente»."""
    assert ProfileReviewQueue(stepGroups=[]).stepGroups == []


def test_um_passo_que_ja_nao_existe_nao_impede_de_gravar():
    ProfileReviewQueue(states=[{"id": "new", "kind": "open"}], stepGroups=GROUPS)


@pytest.mark.parametrize("groups", [
    [{"id": "a", "label": "A", "steps": []}],
    [{"id": "a", "label": " ", "steps": ["x"]}],
    [{"id": "a b", "label": "A", "steps": ["x"]}],
    [{"id": "a", "label": "A", "steps": ["x", "x"]}],
    [{"id": "a", "label": "A", "steps": ["x"]}, {"id": "a", "label": "B", "steps": ["y"]}],
    [{"id": "a", "label": "A", "steps": ["x"]}, {"id": "b", "label": "B", "steps": ["x"]}],
    [{"id": "a", "label": "A", "steps": ["x"], "cor": "azul"}],
    [{"id": "a", "label": "A\u202eB", "steps": ["x"]}],
    [{"id": f"g{i}", "label": "G", "steps": [f"s{i}"]} for i in range(GROUPS_MAX + 1)],
])
def test_fases_partidas_recusadas(groups):
    with pytest.raises(ValidationError):
        ProfileReviewQueue(stepGroups=groups)


@pytest.mark.parametrize("display", [
    {"cor": "azul"},
    {"itemName": {"one": {"pt": "Encomenda"}}},
    {"itemName": {"one": {}, "many": {"pt": "x"}}},
    {"itemName": {"one": {"PT!": "x"}, "many": {"pt": "x"}}},
    {"systemName": "x" * (SYSTEM_NAME_MAX + 1)},
    {"systemName": "S\u200bAP"},
    {"title": "_gate"},
    {"title": "nome do cliente"},
    {"highlights": ["a", "a"]},
    {"highlights": [f"c{i}" for i in range(HIGHLIGHTS_MAX + 1)]},
    {"moreColumns": {"artigos": []}},
    {"moreColumns": {"artigos": ["_motivo"]}},
    {"unitColumns": {"artigos": {}}},
    {"unitColumns": {"artigos": {"preco": ["preco"]}}},
    {"unitColumns": {"artigos": {"preco": ["un"], "quantidade": ["un"]}}},
    {"unitColumns": {"artigos": {"preco": ["a", "b", "c", "d"]}}},
])
def test_destaques_partidos_recusados(display):
    with pytest.raises(ValidationError):
        ProfileReviewQueue(display=display)


def test_o_passo_e_a_acao_dizem_o_que_pedem():
    q = ProfileReviewQueue(
        states=[{"id": "custo", "kind": "parked", "attentionFields": ["transportador"], "attentionColumns": {"artigos": ["valor"]}}],
        actions=[{"id": "confirmar", "from": ["custo"], "to": "custo", "requires": ["transportador"], "requiresColumns": {"artigos": ["valor"]}}])
    assert q.states[0].attentionColumns == {"artigos": ["valor"]}
    assert q.actions[0].requires == ["transportador"] and q.actions[0].requiresColumns == {"artigos": ["valor"]}
    for bad in ({"requires": ["artigos.valor"]}, {"requires": ["_x"]}, {"requires": ["a", "a"]}, {"requiresColumns": {"artigos": []}}):
        with pytest.raises(ValidationError):
            ProfileReviewQueue(actions=[{"id": "a", "from": ["s"], "to": "s", **bad}])


def test_as_escolhas_de_uma_verificacao():
    call = {"server": "erp", "tool": "get_customers", "mapping": {"id": "payload.customer_id"}, "options": {"ship_to_id": "ship_to_options"}}
    assert ProfileReviewQueue(gates=[{"when": "a", "call": call}]).gates[0].call == call
    for bad in ({}, [], "x", {"_x": "y"}, {"payload x": "y"}, {"a": 1}, {f"c{i}": "x" for i in range(OPTIONS_MAX + 1)}):
        with pytest.raises(ValidationError):
            ProfileReviewQueue(gates=[{"when": "a", "call": {**call, "options": bad}}])
    ProfileReviewQueue(gates=[{"when": "a"}, {"when": "a", "call": {**call, "options": None}}])
