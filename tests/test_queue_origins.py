"""reviewQueues.<fila>.onQuestionnaire e .onCandidate (v0.1.242): pedidos que nascem de um questionário ou de um «Avança» na triagem."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema import queue_candidate as C
from genesis_profile_schema import queue_questionnaire as Q
from genesis_profile_schema.client_profile_schema import ProfileReviewQueue
from genesis_profile_schema.intake_schema import INTAKE_USE_CASES


def _definition(use_case="eligibility", rules=False, **more):
    d = {"use_case": use_case, "questions": [{"key": "local", "type": "text"}, {"key": "anexo", "type": "table"}, {"key": "interna", "type": "text", "hidden": True}],
         "review": {"outcomes": [{"key": "aceite", "kind": "positive"}, {"key": "recusado", "kind": "negative"}]}, **more}
    if rules:
        d["methodology"] = {"outcomes": [{"key": "apto", "kind": "positive"}, {"key": "rever", "kind": "review"}]}
    return d


def _codes(entry, definition=None, managed=True, fields=("local",)):
    queues = {"obras": {"fields": [{"key": k} for k in fields], "onQuestionnaire": [{"definition": "q1", **entry}]}}
    return [(p.code, p.detail) for p in Q.problems(queues, {"q1": definition or _definition()}, team_managed=managed)]


def test_desligado_por_omissao_e_forma_fechada():
    assert ProfileReviewQueue().onQuestionnaire is None and ProfileReviewQueue().onCandidate is None
    got = ProfileReviewQueue(onQuestionnaire=[{"definition": "q1"}]).onQuestionnaire[0]
    assert (got.when, got.outcomes, got.answers) == ("decided", [], {})
    assert ProfileReviewQueue(onCandidate={"enabled": True}).onCandidate.enabled is True
    for bad in ([{}], [{"definition": "q1", "x": 1}], [{"definition": "q1", "when": "sempre"}], [{"definition": "q1"}, {"definition": "q1"}],
                [{"definition": "q1", "when": "submitted", "outcomes": ["a"]}], [{"definition": "q1", "answers": {"a": "c", "b": "c"}}],
                [{"definition": "q1", "answers": {"a": "resultado"}}], [{"definition": f"q{i}"} for i in range(11)]):
        with pytest.raises(ValidationError):
            ProfileReviewQueue(onQuestionnaire=bad)
    for bad in ({"enabled": "true"}, {"enabled": True, "x": 1}):
        with pytest.raises(ValidationError):
            ProfileReviewQueue(onCandidate=bad)


def test_fila_gerida_so_com_a_equipa_ligada():
    """Desligar a Equipa deixa `modules.queues` escrito: as respostas ficavam à vista de todos os operadores."""
    on = {"team": {"enabled": True, "modules": {"queues": True}}}
    assert Q.queues_managed(on) is True
    for bad in (None, {}, {"team": None}, {"team": {"modules": {"queues": True}}}, {"team": {"enabled": False, "modules": {"queues": True}}},
                {"team": {"enabled": True}}, {"team": {"enabled": True, "modules": {"queues": "sim"}}}):
        assert Q.queues_managed(bad) is False


def test_uma_frente_de_outro_cliente_nunca_recebe_os_questionarios_do_principal():
    queues = {"a": {"onQuestionnaire": [{"definition": "q1", "when": "submitted"}]}}
    (p,) = Q.problems(queues, {"q1": _definition()}, team_managed=True, foreign=True)
    assert p.code == "other_client" and Q.blocking([p]) == [p]


def test_o_que_impede_uma_entrada_por_questionario():
    ok = {"outcomes": ["aceite"], "answers": {"local": "local"}}
    assert _codes(ok) == []
    assert _codes(ok, managed=False) == [("team_needed", "")]
    assert _codes({"outcomes": ["aceite"]}, managed=False) == []                       # sem respostas, a fila não precisa de ser da equipa
    assert _codes({"when": "submitted"}, _definition(rules=True)) == [("needs_decision", "")]
    assert _codes({"when": "submitted"}, _definition("onboarding")) == [("needs_decision", "")]           # um resultado negativo também criava
    assert _codes({"when": "submitted"}) == [] and _codes({}) == [("no_outcome", "")]
    assert _codes({"outcomes": ["rever"]}, _definition(rules=True)) == [("outcome_missing", "rever")]
    assert _codes({"outcomes": ["aceite"], "answers": {"anexo": "a", "interna": "b", "x": "c", "local": "d"}}) == [
        ("question_kind", "anexo"), ("question_kind", "interna"), ("question_missing", "x"), ("field_missing", "d")]
    assert [p.code for p in Q.problems({"o": {"onQuestionnaire": [{"definition": "nada"}]}}, {}, team_managed=True)] == ["definition_missing"]
    two = {"a": {"onQuestionnaire": [{"definition": "q1", "when": "submitted"}]}, "b": {"onQuestionnaire": [{"definition": "q1", "when": "submitted"}]}}
    (p,) = Q.problems(two, {"q1": _definition()}, team_managed=True)
    assert (p.queue, p.code, p.detail) == ("b", "twice", "a") and Q.blocking([p]) == [p]


@pytest.mark.parametrize("use_case", INTAKE_USE_CASES)
def test_os_tipos_cujas_respostas_nunca_passam(use_case):
    codes = [c for c, _d in _codes({"outcomes": ["aceite"], "answers": {"local": "local"}}, _definition(use_case))]
    assert codes == (["reference_only"] if use_case in Q.REFERENCE_ONLY else [])
    assert ("positive_only" in [c for c, _d in _codes({"outcomes": ["recusado"]}, _definition(use_case))]) is (use_case == "onboarding")


def test_um_tipo_novo_de_questionario_tem_de_ser_classificado():
    """Um tipo acrescentado ao Intake obriga a decidir aqui se as respostas dele podem sair (parecer de 28 Dez 2026, pergunta 1)."""
    assert set(INTAKE_USE_CASES) == Q.REFERENCE_ONLY | {"eligibility", "consent", "supplier_due_diligence"}


def _cv(**more):
    return {"rh": {"onCandidate": {"enabled": True}, "states": [{"id": "novo", "kind": "open", "decides": {"roles": ["rh"]}}, {"id": "fim", "kind": "final"}],
                   "actions": [{"id": "marcar", "from": ["novo"], "to": "fim"}], **more}}


def test_a_triagem_so_numa_entidade_privada_com_funcoes():
    assert C.problems(_cv(), entity="private", team_managed=True) == []
    assert C.problems(_cv(), entity="public", team_managed=True) == [("rh", "public_entity", "")]
    assert C.problems(_cv(), entity=None, team_managed=True) == [("rh", "entity_unconfirmed", "")]
    assert C.problems(_cv(), entity="private", team_managed=False) == [("rh", "team_needed", "")]
    open_step = _cv(states=[{"id": "novo", "kind": "open"}, {"id": "fim", "kind": "final"}])
    assert C.problems(open_step, entity="private", team_managed=True) == [("rh", "role_needed", "novo")]
    assert C.problems({"rh": {"onCandidate": {"enabled": True}}}, entity="private", team_managed=True) == [("rh", "role_needed", "")]   # sem passos próprios
    assert C.problems({"rh": {"onCandidate": {"enabled": False}}}, entity="public", team_managed=False) == []
    assert ("b", "twice", "rh") in C.problems({**_cv(), "b": {"onCandidate": {"enabled": True}}}, entity="private", team_managed=True)
