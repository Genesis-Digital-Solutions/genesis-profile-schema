"""A-3b (Dez 2026) — `request_catalog` (assuntos e freguesias por frente) e `request.subject` nas rotas.

Só dados sintéticos. As regras de forma espelham o `parse_choices` do core: o que o core recusa, o save recusa.
"""

import pytest
from pydantic import ValidationError

from genesis_profile_schema import ClientProfileSchema
from genesis_profile_schema.channels import ROUTE_FIELDS, ChannelCondition
from genesis_profile_schema.request_catalog import (MAX_CHOICES, MAX_LABEL, ProfileRequestCatalog, RequestChoice,
                                                    request_choices)


def _profile(**catalog):
    return {"client_id": "x", "request_catalog": catalog}


def _fails(catalog, where):
    with pytest.raises(ValidationError) as e:
        ClientProfileSchema.model_validate(_profile(**catalog))
    return [x for x in e.value.errors() if where in ".".join(str(p) for p in x["loc"])]


def test_without_block_the_profile_validates_and_nothing_is_set():
    prof = ClientProfileSchema.model_validate({"client_id": "x"})
    assert prof.request_catalog is None
    assert request_choices(prof.to_blob_dict(), "subjects") == ()
    assert request_choices(prof.to_blob_dict(), "parishes") == ()


def test_valid_lists_round_trip_in_order():
    cat = {"subjects": [{"id": "iluminacao", "label": "Iluminação pública"}, {"id": "Lixo.2", "label": "Lixo"}],
           "parishes": [{"id": "f1", "label": "Freguesia Um"}]}
    prof = ClientProfileSchema.model_validate(_profile(**cat))
    assert prof.to_blob_dict()["request_catalog"] == cat
    assert request_choices(prof.to_blob_dict(), "subjects") == (("iluminacao", "Iluminação pública"), ("Lixo.2", "Lixo"))
    assert request_choices(prof.to_blob_dict(), "parishes") == (("f1", "Freguesia Um"),)


def test_empty_lists_and_empty_block_are_valid():
    assert ProfileRequestCatalog().subjects == []
    ClientProfileSchema.model_validate({"client_id": "x", "request_catalog": {}})
    ClientProfileSchema.model_validate(_profile(subjects=[], parishes=[]))


@pytest.mark.parametrize("bad_id", ["", " ", "a b", "a" * 65, "-a", "á", "a/b", "a" + chr(10)])
def test_invalid_ids_are_refused(bad_id):
    assert _fails({"subjects": [{"id": bad_id, "label": "Ok"}]}, "subjects")


@pytest.mark.parametrize("bad_id", [1, None, True, ["a"]])
def test_non_string_ids_are_refused(bad_id):
    assert _fails({"parishes": [{"id": bad_id, "label": "Ok"}]}, "parishes")


def test_ids_are_unique_ignoring_case_within_each_list_only():
    assert _fails({"subjects": [{"id": "Buraco", "label": "A"}, {"id": "buraco", "label": "B"}]}, "subjects")
    assert _fails({"subjects": [{"id": "buraco", "label": "A"}, {"id": "BURACO", "label": "B"}]}, "subjects")
    # a mesma chave numa lista e noutra não é repetição
    ClientProfileSchema.model_validate(_profile(subjects=[{"id": "x1", "label": "A"}],
                                                parishes=[{"id": "x1", "label": "B"}]))


@pytest.mark.parametrize("label", [
    "", "   ", "x" * (MAX_LABEL + 1),
    "duas" + chr(10) + "linhas", "com" + chr(9) + "tab", "duplo  espaço", " a frente", "atrás ",
    "nbsp" + chr(0xA0) + "aqui", "zw" + chr(0x200B) + "x", "rlo" + chr(0x202E) + "x", "bom" + chr(0xFEFF) + "x",
    "nul" + chr(0) + "x", "ls" + chr(0x2028) + "x",
])
def test_labels_must_be_one_clean_line(label):
    assert _fails({"subjects": [{"id": "a", "label": label}]}, "label")


def test_label_at_the_limit_is_valid_and_non_string_is_refused():
    RequestChoice(id="a", label="x" * MAX_LABEL)
    assert _fails({"subjects": [{"id": "a", "label": 5}]}, "label")


def test_extra_keys_are_refused_so_a_queue_cannot_hide_in_the_list():
    assert _fails({"subjects": [{"id": "a", "label": "A", "queue": "fila"}]}, "subjects")
    with pytest.raises(ValidationError):
        ClientProfileSchema.model_validate(_profile(routes=[]))


def test_at_most_max_choices_per_list():
    ok = [{"id": f"s{i}", "label": f"S {i}"} for i in range(MAX_CHOICES)]
    ClientProfileSchema.model_validate(_profile(subjects=ok))
    assert _fails({"subjects": ok + [{"id": "extra", "label": "E"}]}, "subjects")


def test_error_messages_never_echo_the_configured_values():
    secret = "SEGREDO-123"
    for cat in ({"subjects": [{"id": secret + " x", "label": "A"}]},
                {"subjects": [{"id": "a", "label": secret + chr(10)}]},
                {"parishes": [{"id": secret, "label": "A"}, {"id": secret.lower(), "label": "B"}]}):
        errs = _fails(cat, "")
        assert errs and all(secret not in x["msg"] and secret.lower() not in x["msg"] for x in errs)


@pytest.mark.parametrize("profile", [None, {}, {"request_catalog": None}, {"request_catalog": []},
                                     {"request_catalog": {"subjects": "x"}}, {"request_catalog": {"subjects": [1, None]}},
                                     {"request_catalog": {"subjects": [{"id": 1, "label": "A"}, {"id": "a"}]}}, "texto"])
def test_request_choices_never_raises_and_gives_nothing_for_a_malformed_block(profile):
    assert request_choices(profile, "subjects") == ()
    assert request_choices(profile, "parishes") == ()


def test_request_choices_unknown_key_is_empty():
    block = {"subjects": [{"id": "a", "label": "A"}], "queues": [{"id": "q", "label": "Q"}]}
    assert request_choices({"request_catalog": block}, "queues") == ()
    assert request_choices({"request_catalog": block}, "subjects") == (), "chave a mais: o bloco inteiro é inválido"
    assert request_choices({"request_catalog": {"subjects": block["subjects"]}}, "queues") == ()


# ── request.subject nas rotas ──────────────────────────────────────────────────────────────────────────────

def test_request_subject_is_a_key_route_field():
    # Revisão Genesis (8 Dez): é um id de lista fechada, não texto livre.
    assert ROUTE_FIELDS["request.subject"] == "key"


@pytest.mark.parametrize("op,value", [("equals", "iluminacao"), ("in_list", ["a", "b"]),
                                      ("exists", True), ("exists", False)])
def test_request_subject_accepts_key_operators(op, value):
    ChannelCondition(field="request.subject", op=op, value=value)


def test_request_subject_refuses_contains_on_ids():
    # `contains "lixo"` casava `lixo_verde`: num id isso é uma armadilha.
    with pytest.raises(ValidationError):
        ChannelCondition(field="request.subject", op="contains", value="lixo")


@pytest.mark.parametrize("code", [0x00AD, 0x061C, 0x180E, 0xFFF9, 0xE0041, 0xE007F, 0xFE0F, 0xE0100, 0x034F,
                                  0x3164, 0x115F, 0xFFA0, 0xE000, 0x0378, 0x2800, 0x17B4, 0x17B5, 0x180B, 0x180D,
                                  0x180F])
def test_invisible_characters_are_refused_in_a_label(code):
    # Revisão Genesis (8 Dez): «tags» e afins escondiam instruções no prompt do extrator e no ecrã do operador.
    assert _fails({"subjects": [{"id": "a", "label": "Lixo" + chr(code) + " verde"}]}, "label")


def test_stacked_combining_marks_are_refused_but_decomposed_portuguese_is_valid():
    acute, tilde = chr(0x0301), chr(0x0303)
    assert _fails({"subjects": [{"id": "a", "label": "Lixo" + acute * 3}]}, "label")          # «zalgo»
    RequestChoice(id="a", label="Iluminac" + chr(0x0327) + "a" + tilde + "o")                 # «ç», «ã» decompostos
    RequestChoice(id="b", label="Vie" + chr(0x0323) + chr(0x0302) + "t")                       # duas marcas: o teto


def test_portuguese_labels_with_accents_and_punctuation_stay_valid():
    RequestChoice(id="a", label="Iluminação pública — S. João da Madeira (n.º 2), «urgente»")
    RequestChoice(id="b", label="Ação social: apoio à família & idosos")


@pytest.mark.parametrize("op,value", [("gte", 1), ("lte", 1)])
def test_request_subject_refuses_numeric_operators(op, value):
    with pytest.raises(ValidationError):
        ChannelCondition(field="request.subject", op=op, value=value)


def test_a_route_on_request_subject_validates_in_a_whole_profile():
    prof = {"client_id": "x", "channels": {
        "inputs": [{"id": "i1", "channel": "email", "ingest_source": "s"}],
        "routes": [{"id": "r1", "to": {"module": "queue", "queue": "fila"},
                    "when": {"all": [{"field": "request.subject", "op": "equals", "value": "iluminacao"}]}}]}}
    out = ClientProfileSchema.model_validate(prof).to_blob_dict()
    assert out["channels"]["routes"][0]["when"]["all"][0]["field"] == "request.subject"


# ── revisão independente (A-3b): casos em falta ────────────────────────────────────────────────────────────

def test_null_list_is_an_empty_list_like_the_core():
    cat = ProfileRequestCatalog.model_validate({"subjects": None, "parishes": None})
    assert cat.subjects == [] and cat.parishes == []


@pytest.mark.parametrize("code", [0x7F, 0x80, 0x9F, 0x200E, 0x200F, 0x2029, 0x2060, 0x2066, 0x2069])
def test_each_control_range_edge_is_refused_in_a_label(code):
    assert _fails({"parishes": [{"id": "a", "label": "x" + chr(code) + "y"}]}, "label")


def test_parishes_have_the_same_limits_and_uniqueness_as_subjects():
    ok = [{"id": f"p{i}", "label": f"P {i}"} for i in range(MAX_CHOICES)]
    ClientProfileSchema.model_validate(_profile(parishes=ok))
    assert _fails({"parishes": ok + [{"id": "extra", "label": "E"}]}, "parishes")
    assert _fails({"parishes": [{"id": "Aa", "label": "A"}, {"id": "aA", "label": "B"}]}, "parishes")


def test_request_choices_fails_closed_on_one_bad_item():
    good = {"id": "a", "label": "A"}
    for bad in (1, {"id": "bad id", "label": "x"}, {"id": "b", "label": "x" + chr(10) + "x"},
                {"id": "A", "label": "dup"}, {"id": "q", "label": "Q", "queue": "f"}):
        assert request_choices({"request_catalog": {"subjects": [good, bad]}}, "subjects") == ()
    too_many = [{"id": f"s{i}", "label": "S"} for i in range(MAX_CHOICES + 1)]
    assert request_choices({"request_catalog": {"subjects": too_many}}, "subjects") == ()


def test_request_subject_works_in_when_any_and_literal_matches_route_fields():
    from typing import get_args
    from genesis_profile_schema import channels as C
    assert set(get_args(C.RouteField)) == set(C.ROUTE_FIELDS)
    route = {"id": "r1", "to": {"module": "queue", "queue": "fila"},
             "when": {"any": [{"field": "request.subject", "op": "in_list", "value": ["a", "b"]}]}}
    ClientProfileSchema.model_validate({"client_id": "x", "channels": {
        "inputs": [{"id": "i1", "channel": "email", "ingest_source": "s"}], "routes": [route]}})
