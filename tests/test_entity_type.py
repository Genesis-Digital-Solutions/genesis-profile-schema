"""v0.1.229 — tipo de entidade (Pública, Privada, Por confirmar) e as regras que dele dependem (24 Dez 2026)."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from genesis_profile_schema import ClientProfileSchema
from genesis_profile_schema import entity_type as E
from genesis_profile_schema.deletion_trail import missing_info
from genesis_profile_schema.subject_regime import internal_audit_days

CASES = json.loads((Path(__file__).parent / "fixtures" / "entity_type_cases.json").read_text(encoding="utf-8"))


def _p(t=None, special=None, archival=None, **decisions):
    sr = {"controller_type": t}
    if special:
        sr["special_case"] = special
    if decisions:
        sr["rule_decisions"] = {k: ({"value": v} if isinstance(v, str) else {"value": v[0], "reason": v[1]})
                                for k, v in decisions.items()}
    p = {"client_id": "x", "compliance": {"subject_regime": sr}}
    if archival:
        p["intake"] = {"archival_regime": archival}
    return p


def test_empty_is_unconfirmed_and_never_private():
    for p in ({}, None, _p(), _p("municipal"), {"compliance": None}, {"compliance": {"subject_regime": []}}):
        assert E.entity_type(p) is None
        assert E.retention_hold(p) == E.HOLD_TYPE
        for rule in E.FOLLOW_RULES:
            assert E.entity_rule(p, rule) is None


def test_follow_rules_take_the_type_unless_decided():
    assert E.entity_rule(_p("public"), E.RESULTS) == "public"
    p = _p("public", "public_company", results=("private", "prazos de empresa"))
    assert E.entity_rule(p, E.RESULTS) == "private" and E.entity_rule(p, E.MEETINGS) == "public"
    # sem tipo, uma decisão antiga não vale: o tipo é que está por confirmar
    assert E.entity_rule(_p(None, results=("public", "prazos de empresa")), E.RESULTS) is None


def test_own_rules_are_never_read_as_a_type_rule():
    for rule in (*E.OWN_RULES, "x"):
        with pytest.raises(ValueError):
            E.entity_rule(_p("public"), rule)


def test_retention_waits_until_someone_decides():
    why = "decisão do serviço de arquivo"
    assert E.retention_hold(_p("private")) is None
    assert E.retention_hold(_p("public")) == E.HOLD_DECISION
    assert E.retention_hold(_p("private", "concession")) == E.HOLD_DECISION
    assert E.retention_hold(_p("public", case_retention=("private", why))) is None
    assert E.retention_hold(_p("private", "concession", case_retention=("private", why))) is None
    # sem motivo não conta; escolher o regime da AP sem o configurar também espera
    assert E.retention_hold(_p("public", case_retention="private")) == E.HOLD_DECISION
    assert E.retention_hold(_p("private", case_retention="public")) == E.HOLD_DECISION
    # uma decisão nunca vale com o tipo por confirmar
    assert E.retention_hold(_p(None, case_retention=("private", why))) == E.HOLD_TYPE


def test_special_case_only_with_its_type():
    assert E.special_case(_p("public", "public_company")) == "public_company"
    assert E.special_case(_p("private", "public_company")) is None
    assert E.special_case(_p(None, "concession")) is None


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_review_fixture(case):
    """A mesma lista corre no editor do Studio (`entity-type.model.ts`): mudar aqui obriga a mudar lá."""
    got = E.review(case["profile"], keep_service=case["keep_service"], archival=case.get("archival"))
    assert {"type": got["type"], "special_case": got["special_case"], "attention": got["attention"],
            "hold": E.retention_hold(case["profile"]),
            "states": {r["rule"]: r["state"] for r in got["rules"]},
            "values": {r["rule"]: r["value"] for r in got["rules"]}} == case["expected"]


def test_model_keeps_the_blob_of_who_does_not_use_it():
    prof = ClientProfileSchema.model_validate({"client_id": "x", "compliance": {"subject_regime": {"sources": {}}}})
    assert prof.to_blob_dict()["compliance"]["subject_regime"] == {"sources": {}, "controller_type": None}
    full = _p("public", "public_company", results=("private", "prazos  de\nempresa"))
    d = ClientProfileSchema.model_validate(full).to_blob_dict()["compliance"]["subject_regime"]
    assert d["rule_decisions"]["results"]["reason"] == "prazos de empresa" and d["special_case"] == "public_company"


def test_model_refuses_bad_decisions_but_accepts_a_newer_rule():
    for bad in ({"results": {"value": "x"}}, {"results": {"value": "public", "reason": "curto"}},
                {"results": {"value": "public", "reason": "a" * 221}}, {"Bad Key": {"value": "public"}},
                {"results": {"value": "private", "reason": "pedido de ana@x.pt por escrito"}},
                {"results": {"value": "private", "reason": "confirmado pelo NIF 123 456 789"}},
                {"results": {"value": "private", "reason": "\u00ad\u061c" * 10 + "curto"}}, {"results": {"value": "public", "decided_on": "24-12-2026"}},
                {f"r{'a' * i}": {"value": "public"} for i in range(21)}, []):
        with pytest.raises(ValidationError):
            ClientProfileSchema.model_validate({"client_id": "x", "compliance": {"subject_regime": {"rule_decisions": bad}}})
    ClientProfileSchema.model_validate({"client_id": "x", "compliance": {"subject_regime": {
        "rule_decisions": {"future_rule": {"value": "public", "decided_on": "2026-12-24"}, "results": None}}}})


def test_work_record_period_and_lia_follow_the_rule():
    assert internal_audit_days(_p()) == 1095
    assert internal_audit_days(_p("public")) == 1825
    assert internal_audit_days(_p("public", work_record=("private", "prazo acordado"))) == 1095
    assert "entity_type_unconfirmed" in missing_info(_p()) and "lia_missing" not in missing_info(_p())
    assert "lia_missing" in missing_info(_p("private")) and "entity_type_unconfirmed" not in missing_info(_p("private"))
    assert not {"lia_missing", "entity_type_unconfirmed"} & set(missing_info(_p("public")))


def test_a_newer_schema_never_breaks_an_older_reader():
    """Um campo, uma regra ou um caso especial que esta versão não conhece passam e não contam."""
    from genesis_profile_schema.subject_regime import ProfileSubjectRegime
    raw = {"controller_type": "public", "special_case": "future_case",
           "rule_decisions": {"future_rule": {"value": "public", "x": 1}, "results": {"value": "private", "reason": "prazos de empresa", "x": 1}}}
    out = ProfileSubjectRegime.model_validate(raw).model_dump(exclude_none=True)
    assert out["special_case"] == "future_case" and out["rule_decisions"]["results"]["x"] == 1
    p = {"compliance": {"subject_regime": raw}}
    assert E.special_case(p) is None and E.entity_rule(p, "results") == "private" and E.review(p)["type"] == "public"


def test_reason_loses_invisible_characters():
    assert E.clean_reason("a\u061cb\u00ad \u180e\ufff9\U000e0041c\n") == "a b c"


def test_reason_accepts_references_and_refuses_a_huge_text_at_once():
    import time
    for ok in ("ofício 2026.123.456 da entidade", "proposta 2026-123-456 aprovada", "Portaria 112/2023, de 27 de abril",
               "entidade pública/municipal/intermunicipal/regional", "instrução 2026/DSAJ/1234 de 24-12-2026"):
        assert E.EntityRuleDecision(value="public", reason=ok).reason == ok
    start = time.monotonic()
    with pytest.raises(ValueError):
        E.EntityRuleDecision(value="public", reason="a!" * 200_000)
    assert time.monotonic() - start < 1
