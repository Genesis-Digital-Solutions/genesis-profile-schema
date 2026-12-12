"""A-3b (v0.1.212) — `request_priority` por frente, `classifier.extract` na fonte de email e `voice.call_register`.

A validação das regras é a do `priority_rules.parse_rules` do core (o que o core recusava em silêncio, o save
recusa); as mensagens nunca ecoam os valores configurados."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema import ClientProfileSchema
from genesis_profile_schema.ingest_source import IngestClassifier
from genesis_profile_schema.request_priority import (ALLOWED_INPUTS, MAX_RULES, ProfileRequestPriority,
                                                     catalog_errors)
from genesis_profile_schema.voice_call_register import ProfileVoiceCallRegister

CAT = {"subjects": [{"id": "obras", "label": "Obras"}, {"id": "lixo", "label": "Lixo"}],
       "parishes": [{"id": "centro", "label": "Centro"}]}


def _rule(rid="r1", when=None, urgency="Alta"):
    return {"id": rid, "when": when or {"q": "subject", "eq": "obras"}, "urgency": urgency}


def _prof(priority, catalog=CAT):
    return ClientProfileSchema.model_validate({"request_catalog": catalog, "request_priority": priority})


# ── request_priority ────────────────────────────────────────────────────────────────────────────────────────

def test_ausente_e_null_sao_sem_regras():
    assert ClientProfileSchema.model_validate({}).request_priority is None
    assert _prof(None).request_priority is None
    assert ClientProfileSchema.model_validate({}).to_blob_dict()["request_priority"] is None


def test_regras_validas_ida_e_volta():
    pr = {"rules": [_rule(), _rule("r2", {"all": [{"q": "channel", "in": ["email", "voice"]},
                                                  {"q": "incomplete", "contains": "location"},
                                                  {"q": "has_contact", "eq": False},
                                                  {"q": "parish", "answered": True}]}, "Média")],
          "default_urgency": "Normal"}
    blob = _prof(pr).to_blob_dict()
    assert blob["request_priority"] == pr
    assert _prof(blob["request_priority"]).request_priority.urgencies() == ["Normal", "Alta", "Média"]


def test_lista_vazia_de_regras_vale_so_a_por_omissao():
    assert _prof({"rules": [], "default_urgency": "Normal"}).request_priority.rules == []


@pytest.mark.parametrize("pr", [
    {},                                                   # o core desligava o extrator inteiro em silêncio
    {"rules": [_rule()]},                                 # sem por omissão
    {"default_urgency": "Normal"},                        # sem regras
    {"rules": [_rule()], "default_urgency": "Normal", "x": 1},
    {"rules": [{**_rule(), "extra": 1}], "default_urgency": "Normal"},
    {"rules": [{"id": "r1", "when": {"q": "subject", "eq": "obras"}}], "default_urgency": "Normal"},
    {"rules": [_rule(), _rule("R1")], "default_urgency": "Normal"},           # repetido sem maiúsculas
    {"rules": [_rule("tem espaço")], "default_urgency": "Normal"},
    {"rules": [_rule() for _ in range(1)], "default_urgency": ""},
    {"rules": [_rule(urgency="a\nb")], "default_urgency": "Normal"},
    {"rules": [_rule(urgency=" Alta")], "default_urgency": "Normal"},
    {"rules": [_rule(urgency="x" * 61)], "default_urgency": "Normal"},
    {"rules": [_rule(urgency=1)], "default_urgency": "Normal"},
])
def test_formas_recusadas(pr):
    with pytest.raises(ValidationError):
        _prof(pr)


def test_teto_de_regras():
    rules = [_rule(f"r{i}") for i in range(MAX_RULES)]
    assert len(_prof({"rules": rules, "default_urgency": "N"}).request_priority.rules) == MAX_RULES
    with pytest.raises(ValidationError):
        _prof({"rules": rules + [_rule("a_mais")], "default_urgency": "N"})


@pytest.mark.parametrize("when", [
    {"q": "nome", "eq": "x"},                              # fora da allowlist
    {"q": "description", "eq": "x"},                       # texto livre: nunca
    {"q": "channel", "eq": "fax"},                         # canal desconhecido
    {"q": "channel", "contains": "email"},                 # operador que não serve
    {"q": "incomplete", "contains": "nome"},               # fora dos FIELDS
    {"q": "incomplete", "eq": "location"},
    {"q": "has_contact", "eq": "sim"},                     # booleano com texto
    {"q": "has_contact", "in": [True]},
    {"q": "subject", "contains": "obr"},
    {"cmp": {"left": {"q": "subject"}, "op": "eq", "right": {"q": "parish"}}},
    {"score": "x"},
    {"money": "valor", "gte": 1},
    {"sem": "gramática"},
])
def test_when_fora_da_allowlist_ou_da_gramatica(when):
    with pytest.raises(ValidationError):
        _prof({"rules": [_rule(when=when)], "default_urgency": "N"})


def test_assunto_ou_freguesia_fora_do_catalogo_da_frente():
    for when in ({"q": "subject", "eq": "agua"}, {"q": "subject", "in": ["obras", "agua"]},
                 {"q": "parish", "ne": "longe"}, {"q": "subject", "eq": "Obras"}):     # id exato
        with pytest.raises(ValidationError) as e:
            _prof({"rules": [_rule(when=when)], "default_urgency": "N"})
        assert "fora do request_catalog" in str(e.value)
    with pytest.raises(ValidationError):                   # catálogo presente mas vazio
        _prof({"rules": [_rule()], "default_urgency": "N"}, catalog={"subjects": [], "parishes": []})
    # Sem catálogo no documento (camada de uma Partilhada, que o herda do principal): não se cruza aqui.
    ClientProfileSchema.model_validate({"request_priority": {"rules": [_rule()], "default_urgency": "N"}})
    # Sem citar assuntos nem freguesias, o catálogo não é preciso.
    ClientProfileSchema.model_validate({"request_priority": {
        "rules": [_rule(when={"q": "channel", "eq": "voice"})], "default_urgency": "N"}})


def test_erros_nao_ecoam_os_valores():
    with pytest.raises(ValidationError) as e:
        _prof({"rules": [_rule(when={"q": "subject", "eq": "VALOR_SECRETO"})], "default_urgency": "N"})
    assert "VALOR_SECRETO" not in _msgs(e.value)
    with pytest.raises(ValidationError) as e:
        _prof({"rules": [_rule(when={"q": "nome_SEGREDO", "eq": "x"})], "default_urgency": "N"})
    assert "SEGREDO" not in _msgs(e.value)
    with pytest.raises(ValidationError) as e:              # a gramática ecoa o operador desconhecido: não sai
        _prof({"rules": [_rule(when={"q": "subject", "op_SEGREDO": 1})], "default_urgency": "N"})
    assert "SEGREDO" not in _msgs(e.value)


def test_camada_que_so_redefine_os_assuntos_herda_as_freguesias():
    pr = {"rules": [_rule(when={"q": "parish", "eq": "centro"})], "default_urgency": "N"}
    ClientProfileSchema.model_validate({"request_catalog": {"subjects": [{"id": "obras", "label": "Obras"}]},
                                        "request_priority": pr})
    with pytest.raises(ValidationError):                   # as freguesias presentes (vazias) cruzam-se
        _prof(pr, catalog={"subjects": [], "parishes": []})


def _msgs(err: ValidationError) -> str:
    return " ".join(x["msg"] for x in err.errors())


def test_catalog_errors_sem_regras_e_vazio():
    assert catalog_errors(None, None) == []


def test_allowlist_igual_a_do_core():
    # Cópia das do core (`priority_rules.ALLOWED_INPUTS`); o teste espelho do core confirma que batem.
    assert ALLOWED_INPUTS == ("channel", "subject", "parish", "incomplete", "ambiguous", "unsupported",
                              "has_location", "has_occurred_on", "has_contact")


# ── classifier.extract ─────────────────────────────────────────────────────────────────────────────────────

def test_extract_desligado_por_omissao_e_estrito():
    assert IngestClassifier.model_validate({}).extract is False
    assert IngestClassifier.model_validate({"extract": True}).extract is True
    for bad in ("true", 1, None):
        with pytest.raises(ValidationError):
            IngestClassifier.model_validate({"extract": bad})


# ── voice.call_register ────────────────────────────────────────────────────────────────────────────────────

def test_call_register_desligado_por_omissao():
    blob = ClientProfileSchema.model_validate({}).to_blob_dict()
    assert blob["voice"]["call_register"] == {"enabled": False, "info_queue": "", "info_status": ""}


def test_call_register_valido():
    v = ProfileVoiceCallRegister.model_validate({"enabled": True, "info_queue": "atendimento", "info_status": "fechado"})
    assert v.enabled is True and v.info_queue == "atendimento"


@pytest.mark.parametrize("raw", [
    {"enabled": "true"}, {"enabled": 1}, {"enabled": None},
    {"info_queue": " fila"}, {"info_queue": "x" * 81}, {"info_status": "a\nb"},
    {"enabled": True, "outra": 1},
])
def test_call_register_recusado(raw):
    with pytest.raises(ValidationError):
        ProfileVoiceCallRegister.model_validate(raw)
