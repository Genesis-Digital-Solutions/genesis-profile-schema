"""v0.1.238 — que fundamento jurídico pode ter a captura de contactos, pelo tipo de entidade (27 Dez 2026)."""

import json
from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from genesis_profile_schema import ClientProfileSchema
from genesis_profile_schema import capture_basis as B
from genesis_profile_schema.exposure import exposure_of

TODAY = date(2026, 12, 27)
#: A mesma lista corre no ecrã do Studio (`frontend/tests/capture-basis.model.test.mjs`).
CASES = json.loads((Path(__file__).parent / "fixtures" / "capture_basis_cases.json").read_text(encoding="utf-8"))
URL = "https://www.exemplo.pt/privacidade"


def _p(kind=None, special=None, on=True, url=URL, **cfg):
    sr = {k: v for k, v in (("controller_type", kind), ("special_case", special)) if v}
    block = {"fields": [{"key": "full_name", "label": "Nome"}], "purpose": "para lhe responder", **cfg}
    return {"compliance": {"subject_regime": sr}, "frontend": {"privacyPolicyUrl": url},
            "tools": {"enabled": [B.TOOL] if on else [], "config": {B.TOOL: block}}}


def _codes(p, **kw):
    return [x["code"] for x in B.capture_problems(p, today=TODAY, **kw)]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_shared_cases(case):
    assert B.options(case["profile"]) == case["options"]
    got = B.capture_problems(case["profile"], today=date.fromisoformat(case["today"]))
    assert got == case["problems"]


def test_every_kind_decides_every_basis():
    assert set(B.TABLE) == set(B.KINDS)
    for row in B.TABLE.values():
        assert set(row) == set(B.BASES) and set(row.values()) <= {B.SHOW, B.WARN, B.REFUSE}
        assert any(s == B.SHOW for s in row.values())              # há sempre uma opção que serve


def test_legitimate_interest_is_refused_to_an_authority_and_to_an_unknown_type():
    ok = {"legal_basis": "legitimate_interest", "legal_basis_assessed_on": "2026-12-01"}
    assert _codes(_p("public", **ok)) == [B.REFUSED_PUBLIC]
    assert _codes(_p(None, **ok)) == [B.REFUSED_UNCONFIRMED]
    assert _codes(_p("municipal", **ok)) == [B.REFUSED_UNCONFIRMED]     # um valor que não se conhece nunca é privada
    assert _codes(_p("public", on=False, **ok)) == [B.REFUSED_PUBLIC]   # também com a ferramenta desligada
    assert _codes(_p("private", **ok)) == [] and _codes(_p("private", "concession", **ok)) == []
    # uma empresa municipal: com motivo escrito
    assert _codes(_p("public", "public_company", **ok)) == [B.REASON_MISSING]
    assert _codes(_p("public", "public_company", legal_basis_reason="loja de merchandising", **ok)) == []


def test_the_type_is_read_from_the_entity_of_the_front():
    layer = _p("private", legal_basis="legitimate_interest", legal_basis_assessed_on="2026-12-01")
    assert _codes(layer) == []
    assert _codes(layer, entity={}) == [B.REFUSED_UNCONFIRMED]
    assert _codes(layer, entity=_p("public")) == [B.REFUSED_PUBLIC]


@pytest.mark.parametrize("when,code", [("", B.ASSESSMENT_MISSING), ("ontem", B.ASSESSMENT_MISSING), (20261201, B.ASSESSMENT_MISSING),
                                       ("2026-02-30", B.ASSESSMENT_MISSING), ("2026-12-29", B.ASSESSMENT_FUTURE)])
def test_the_assessment_needs_a_real_past_date(when, code):
    assert _codes(_p("private", legal_basis="legitimate_interest", legal_basis_assessed_on=when)) == [code]


def test_public_interest_needs_the_law_and_everyone_needs_purpose_and_policy():
    assert _codes(_p("public", legal_basis="public_interest")) == [B.NORM_MISSING]
    assert _codes(_p("public", legal_basis="public_interest", legal_basis_norm=" \u200b. ")) == [B.NORM_MISSING]
    assert _codes(_p("public", legal_basis="public_interest", legal_basis_norm="CPA, art. 11.º")) == []
    for basis in (B.CONSENT, B.CONTRACT):
        assert _codes(_p("private", legal_basis=basis, purpose={"pt": " "})) == [B.PURPOSE_MISSING]
        for url in ("", "http://exemplo.pt", "javascript:alert(1)", "https://exemplo.pt/a b", None, ["x"]):
            assert _codes(_p("private", url=url, legal_basis=basis)) == [B.NO_PRIVACY]
    assert _codes(_p("private", legal_basis="legitimate_interest", legal_basis_assessed_on="0001-01-01")) == []       # não rebenta
    # desligada, um rascunho grava-se sem o que falta preencher
    assert _codes(_p("private", on=False, url="", legal_basis="contract", purpose="")) == []


def test_reading_never_raises():
    for bad in (None, [], "x", {"tools": []}, {"tools": {"config": {B.TOOL: []}}}, {"tools": {"enabled": 3, "config": {B.TOOL: {"fields": 1}}}},
                {"tools": {"enabled": [B.TOOL], "config": {B.TOOL: {"fields": [{"key": "x"}], "legal_basis": ["a"], "purpose": 3}}}}):
        assert isinstance(B.capture_problems(bad), list)
        assert B.is_new_choice(bad, bad) is False
        assert B.options(bad)[-1] == {"value": "legitimate_interest", "state": "refuse"}


def test_only_a_change_to_the_capture_is_a_new_choice():
    old = _p("public", legal_basis="legitimate_interest", retention_days="", notify_on_capture=False)
    same = json.loads(json.dumps(old))
    same["identity"] = {"company_name": "Outra coisa"}
    block = same["tools"]["config"][B.TOOL]
    # o que o editor muda só por abrir: textos passam a mapa por língua, vazios aparecem, o carimbo muda
    block.update(purpose={"pt": "para lhe responder", "en": ""}, notify_emails=[], notify_language="", legal_basis_set_by="x",
                 legal_basis_norm="", legal_basis_assessed_on="")
    block["fields"] = [{"key": "full_name", "label": {"pt": "Nome"}, "hint": "", "required": False}]
    assert B.is_new_choice(old, same) is False
    for change in ({"legal_basis": "contract"}, {"purpose": "outra"}, {"notify_on_capture": True}, {"retention_days": 30},
                   {"fields": [{"key": "email"}]}):
        new = json.loads(json.dumps(old))
        new["tools"]["config"][B.TOOL].update(change)
        assert B.is_new_choice(old, new) is True, change
    # o mesmo prazo escrito como número ou texto
    a, b = _p(legal_basis="contract", retention_days="365"), _p(legal_basis="contract", retention_days=365)
    assert B.is_new_choice(a, b) is False


def test_turning_on_is_a_new_choice_and_turning_off_never_is():
    on, off = _p(legal_basis="contract"), _p(on=False, legal_basis="contract")
    assert B.is_new_choice(off, on) is True and B.is_new_choice({}, on) is True and B.is_new_choice(None, on) is True
    assert B.is_new_choice(on, off) is False and B.is_new_choice(on, {}) is False


def test_an_old_capture_can_be_emptied_or_changed_while_off():
    old = _p("unconfirmed", legal_basis="legitimate_interest")
    for after in (_p("unconfirmed", legal_basis="legitimate_interest", fields=[]), _p("unconfirmed", on=False, legal_basis=""),
                  _p("unconfirmed", on=False, legal_basis="legitimate_interest", purpose="outra", retention_days=30)):
        assert B.is_new_choice(old, after) is False
    off = _p("unconfirmed", on=False, legal_basis="legitimate_interest", purpose="outra")
    assert B.is_new_choice(off, _p("unconfirmed", legal_basis="legitimate_interest", purpose="outra")) is True       # voltar a ligar conta
    assert B.is_new_choice(_p("public", on=False, legal_basis="contract"), _p("public", on=False, legal_basis="legitimate_interest")) is True


def test_a_refused_basis_counts_before_there_are_fields():
    draft = _p("public", legal_basis="legitimate_interest", fields=[])
    assert _codes(draft) == [B.REFUSED_PUBLIC] and B.is_new_choice(_p("public", fields=[]), draft) is True
    assert _codes(_p("public", legal_basis="public_interest", fields=[], purpose="", url="")) == []


def test_a_shared_front_inherits_the_block_and_the_policy():
    base = _p("private", legal_basis="contract")
    got = B.effective(base, {"tools": {"config": {B.TOOL: {"legal_basis": "legitimate_interest"}}}, "frontend": {"privacyPolicyUrl": None}})
    assert B.config(got)["purpose"] == "para lhe responder" and B.privacy_url(got) == URL and B.is_on(got)
    assert base["tools"]["config"][B.TOOL]["legal_basis"] == "contract"
    assert _codes(got, entity=base) == [B.ASSESSMENT_MISSING]


def _save(**cfg):
    return ClientProfileSchema.model_validate({"client_id": "x", "tools": _p(**cfg)["tools"]})


def test_an_old_choice_still_validates_and_the_new_value_needs_its_law():
    """O schema nunca recusa uma configuração antiga: recusava o perfil inteiro."""
    for basis in ("consent", "contract", "legitimate_interest"):
        _save(kind="public", legal_basis=basis)
    _save(kind="public", legal_basis="legitimate_interest", purpose="")
    _save(legal_basis="public_interest", legal_basis_norm="CPA, art. 11.º, n.º 1")
    for bad in ({}, {"legal_basis_norm": "   "}, {"legal_basis_norm": "CPA, art. 11.º", "purpose": {"pt": ""}},
                {"legal_basis_norm": "x" * 301}):
        with pytest.raises(ValidationError):
            _save(legal_basis="public_interest", **bad)


def test_the_choice_stays_internal():
    for f in ("legal_basis", "legal_basis_norm", "legal_basis_reason", "legal_basis_assessed_on"):
        assert exposure_of(f"{B.LOC}.{f}") == "internal"
