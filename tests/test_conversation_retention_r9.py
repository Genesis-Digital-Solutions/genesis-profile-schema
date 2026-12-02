"""R9 (v0.1.194): as conversas autenticadas deixam de ter «sem prazo» por omissão.

Canário: se o default voltar a 0 («nunca»), ou se um 0 sem a escolha consciente
voltar a querer dizer «nunca», a suite parte."""

from genesis_profile_schema.client_profile_schema import ClientProfileSchema
from genesis_profile_schema import conversation_retention as CR


def _ret(**kw):
    return {"compliance": {"retention": kw}}


def test_default_nunca_e_nunca():
    r = ClientProfileSchema().compliance.retention
    assert r.conversations_authenticated_days == CR.DEFAULT_AUTHENTICATED_DAYS == 180
    assert r.conversations_anonymous_days == CR.DEFAULT_ANONYMOUS_DAYS == 180
    assert r.conversations_authenticated_never is False
    assert r.conversations_anonymous_never is False
    eff = CR.effective_conversation_retention(r.model_dump())
    assert eff == {"anonymous_days": 180, "authenticated_days": 180}
    assert all(v > 0 for v in eff.values())


def test_zero_sem_escolha_e_a_transicao():
    eff = CR.effective_conversation_retention({"conversations_authenticated_days": 0,
                                               "conversations_anonymous_days": 0})
    assert eff == {"anonymous_days": 180, "authenticated_days": CR.LEGACY_ZERO_AUTHENTICATED_DAYS}
    assert CR.LEGACY_ZERO_AUTHENTICATED_DAYS == 365


def test_nunca_so_por_escolha_consciente():
    eff = CR.effective_conversation_retention({"conversations_authenticated_days": 365,
                                               "conversations_authenticated_never": True})
    assert eff["authenticated_days"] == 0
    # "true" em texto não liga o «nunca» (StrictBool no modelo; o leitor cru também o ignora)
    assert CR.effective_conversation_retention({"conversations_authenticated_never": "true"})["authenticated_days"] == 180
    import pytest
    with pytest.raises(Exception):
        ClientProfileSchema.model_validate(_ret(conversations_authenticated_never="true"))


def test_valores_explicitos_e_invalidos():
    f = CR.effective_conversation_retention
    assert f({"conversations_authenticated_days": 90})["authenticated_days"] == 90
    assert f({"conversations_authenticated_days": -1})["authenticated_days"] == 180
    assert f({"conversations_authenticated_days": True})["authenticated_days"] == 180
    assert f({"conversations_authenticated_days": "30"})["authenticated_days"] == 30   # como o core
    assert f({"conversations_authenticated_days": "x"})["authenticated_days"] == 180
    assert f({"conversations_authenticated_days": float("inf")})["authenticated_days"] == 180
    assert f(None) == {"anonymous_days": 180, "authenticated_days": 180}


def test_perfil_antigo_valida_e_guarda_o_zero():
    p = ClientProfileSchema.model_validate(_ret(conversations_anonymous_days=180,
                                                conversations_authenticated_days=0, redact_on_expiry=True))
    d = p.to_blob_dict()["compliance"]["retention"]
    assert d["conversations_authenticated_days"] == 0          # o save não reescreve o que estava
    assert d["conversations_authenticated_never"] is False
