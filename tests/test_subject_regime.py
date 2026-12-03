"""v0.1.194 — regime dos titulares por fonte de identidade e prazo do rasto interno (parecer de 2 Dez 2026)."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema import ClientProfileSchema
from genesis_profile_schema.subject_regime import (
    ProfileSubjectRegime, controller_type, internal_audit_days, internal_days_warnings, is_public_provider,
    source_regime)

ENTRA = {"id": "entra", "issuer": "https://login.microsoftonline.com/t/v2.0", "audience": "api://x"}
CIAM = {"id": "clientes", "issuer": "https://contoso.ciamlogin.com/t/v2.0", "audience": "api://x"}


def _profile(sources=None, providers=None, **ret):
    p = {"client_id": "x", "compliance": {"retention": dict(ret)}}
    if sources is not None:
        p["compliance"]["subject_regime"] = {"sources": sources}
    if providers is not None:
        p["frontend"] = {"auth": {"providers": providers}}
    return p


def test_without_block_everything_is_external_and_profile_validates():
    prof = ClientProfileSchema.model_validate({"client_id": "x"})
    assert prof.compliance.subject_regime is None
    assert prof.compliance.retention.internal_audit_days is None
    d = prof.to_blob_dict()
    assert source_regime(d, "entra") == "external"
    assert source_regime(d, "widget") == "external"
    assert internal_audit_days(d) == 1095


def test_anonymous_is_always_external():
    with pytest.raises(ValidationError):
        ProfileSubjectRegime.model_validate({"sources": {"anonymous": "internal"}})
    assert source_regime({"compliance": {"subject_regime": {"sources": {"anonymous": "internal"}}}},
                         "anonymous") == "external"


def test_widget_is_never_mixed():
    with pytest.raises(ValidationError):
        ProfileSubjectRegime.model_validate({"sources": {"widget": "mixed"}})
    ok = ProfileSubjectRegime.model_validate({"sources": {"widget": "internal"}})
    assert ok.sources == {"widget": "internal"}
    # um blob que o traga à força continua externo
    assert source_regime({"compliance": {"subject_regime": {"sources": {"widget": "mixed"}}}}, "widget") == "external"


def test_public_issuer_refuses_internal_and_mixed():
    for regime in ("internal", "mixed"):
        with pytest.raises(ValidationError):
            ClientProfileSchema.model_validate(_profile({"clientes": regime}, [ENTRA, CIAM]))
    ClientProfileSchema.model_validate(_profile({"clientes": "external", "entra": "mixed"}, [ENTRA, CIAM]))
    assert is_public_provider(CIAM) and not is_public_provider(ENTRA)


def test_ciam_tenant_mode_makes_msal_provider_public():
    p = _profile({"entra": "internal"}, [dict(ENTRA, type="msal")])
    p["frontend"]["auth"]["tenantMode"] = "ciam"
    with pytest.raises(ValidationError):
        ClientProfileSchema.model_validate(p)


def test_bad_source_key_refused():
    with pytest.raises(ValidationError):
        ProfileSubjectRegime.model_validate({"sources": {"a b": "internal"}})


def test_internal_days_defaults_and_range():
    assert internal_audit_days({}) == 1095
    pub = {"compliance": {"subject_regime": {"controller_type": "public"}}}
    assert controller_type(pub) == "public" and internal_audit_days(pub) == 1825
    assert internal_audit_days({"compliance": {"retention": {"internal_audit_days": 400}}}) == 400
    assert internal_audit_days({"compliance": {"retention": {"internal_audit_days": 10}}}) == 180
    assert internal_audit_days({"compliance": {"retention": {"internal_audit_days": True}}}) == 1095
    with pytest.raises(ValidationError):
        ClientProfileSchema.model_validate(_profile(internal_audit_days=100))
    with pytest.raises(ValidationError):
        ClientProfileSchema.model_validate(_profile(internal_audit_days=4000))


def test_warnings():
    assert internal_days_warnings(200) == ["below_one_year", "below_three_years"]
    assert internal_days_warnings(400) == ["below_three_years"]
    assert internal_days_warnings(1095) == []
