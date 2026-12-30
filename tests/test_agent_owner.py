"""`compliance.agent_owner` — o responsável pelos agentes de uma frente (passo 13B, v0.1.217)."""

import pytest

from genesis_profile_schema.agent_owner import ProfileAgentOwner, contact_kind, owner_of
from genesis_profile_schema.client_profile_schema import ClientProfileSchema
from genesis_profile_schema.exposure import EXPOSURE


def _profile(owner):
    return {"compliance": {"agent_owner": owner}}


def test_ausente_nao_aparece_no_dump():
    dump = ClientProfileSchema.model_validate({}).model_dump()
    assert "agent_owner" not in dump["compliance"]


def test_null_gravado_vale_ausente_e_nao_volta_como_null():
    dump = ClientProfileSchema.model_validate(_profile(None)).model_dump()
    assert "agent_owner" not in dump["compliance"]


def test_valor_guardado_e_devolvido():
    p = ClientProfileSchema.model_validate(_profile(
        {"name": " Ana Silva ", "role": "Apoio ao cliente", "contact": "ana@exemplo.pt"}))
    assert p.compliance.agent_owner.model_dump() == {
        "name": "Ana Silva", "role": "Apoio ao cliente", "contact": "ana@exemplo.pt"}


@pytest.mark.parametrize("contact,kind", [
    ("ana@exemplo.pt", "email"), ("https://exemplo.pt/contactos", "url"), ("https://exemplo.pt", "url"),
    ("https://apoio.exemplo.pt:8443/a/b", "url"), ("https://município.pt/contactos", "url"), ("+351 912 345 678", "phone"),
    ("", ""),
])
def test_contactos_aceites(contact, kind):
    assert ProfileAgentOwner(name="Ana", contact=contact).contact == contact
    assert contact_kind(contact) == kind


@pytest.mark.parametrize("contact", [
    "http://exemplo.pt", "javascript:alert(1)", "ana", "12", "ana@", "<b>ana@exemplo.pt</b>",
    "https://u:p@exemplo.pt/x", "https://exemplo.pt/?token=abc", "https://exemplo.pt/#t=1", "javascript:x@exemplo.pt",
    "ana@exemplo.12",
    # Sem site, ou com um site que o browser leria de outra maneira.
    "https:///contactos", "https://:443/x", "https://\\exemplo.pt", "https://exemplo.pt\\x", "https://exemplo.pt:abc/x",
    "https://" + "a" * 191,
])
def test_contactos_recusados(contact):
    with pytest.raises(ValueError):
        ProfileAgentOwner(name="Ana", contact=contact)


@pytest.mark.parametrize("field,value", [
    ("name", "Ana\u202eSilva"), ("name", "Ana\nSilva"), ("role", "x" * 121), ("name", "x" * 121), ("name", 5),
])
def test_textos_recusados(field, value):
    with pytest.raises(ValueError):
        ProfileAgentOwner(**{field: value})


def test_campos_desconhecidos_aceites_mas_owner_of_so_le_os_tres():
    # `extra="allow"`: uma chave futura não pode fazer um core com este pin recusar o save do perfil inteiro.
    ProfileAgentOwner(name="Ana", futuro="x")
    assert owner_of({"agent_owner": {"name": "Ana", "futuro": "x"}}) == {"name": "Ana", "role": "", "contact": ""}


@pytest.mark.parametrize("kw", [{"role": "Gestora"}, {"contact": "ana@exemplo.pt"}])
def test_funcao_ou_contacto_sem_nome_recusados(kw):
    with pytest.raises(ValueError):
        ProfileAgentOwner(**kw)
    assert owner_of({"agent_owner": kw}) == {}


def test_owner_of_e_tolerante():
    assert owner_of(None) == {}
    assert owner_of({"agent_owner": None}) == {}
    assert owner_of({"agent_owner": "Ana"}) == {}
    assert owner_of({"agent_owner": {"name": "", "role": "Gestora"}}) == {}
    assert owner_of({"agent_owner": {"name": "Ana", "contact": "javascript:x"}}) == {}
    assert owner_of({"agent_owner": {"name": "Ana"}}) == {"name": "Ana", "role": "", "contact": ""}


def test_exposicao_client_write():
    for leaf in ("name", "role", "contact"):
        assert EXPOSURE[f"compliance.agent_owner.{leaf}"] == "client_write"
