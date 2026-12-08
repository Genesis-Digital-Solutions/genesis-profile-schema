"""`mcp.servers[].roles` (v0.1.206, passo 10 do épico «Agente colega», F2a; D7/D12): os papéis de um servidor MCP.
Ausente, null ou vazio = como hoje — e nunca sai no dump (o core anterior é `extra="forbid"`)."""
import json

import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ClientProfileSchema, ProfileMCPServer
from genesis_profile_schema.exposure import EXPOSURE
from genesis_profile_schema.mcp_roles import ProfileMCPRoles, roles_of

SRV = {"name": "crm", "url": "https://mcp"}
REC = {"tool": "crm_get_lead", "id_param": "lead_id", "email_field": "lead.email", "phone_field": "lead.phone",
       "name_field": "lead.name"}


@pytest.mark.parametrize("raw", [{}, {"roles": None}, {"roles": {}}, {"roles": {"record": None,
                                                                               "acting_for_param": ""}}])
def test_ausente_ou_vazio_nao_sai_no_dump(raw):
    m = ProfileMCPServer.model_validate(dict(SRV, **raw))
    assert "roles" not in m.model_dump(mode="json")
    assert roles_of(m) is None


def test_completo_ida_e_volta_pelo_to_blob_dict():
    perfil = ClientProfileSchema.model_validate(
        {"client_id": "x", "mcp": {"servers": [dict(SRV, trusted_data=True,
                                                    roles={"record": REC, "acting_for_param": "acting_for"})]}})
    srv = perfil.to_blob_dict()["mcp"]["servers"][0]
    assert srv["roles"] == {"record": REC, "acting_for_param": "acting_for"}
    again = ClientProfileSchema.model_validate(json.loads(json.dumps(perfil.to_blob_dict())))
    assert again.to_blob_dict()["mcp"]["servers"][0]["roles"] == srv["roles"]


def test_so_os_campos_com_valor_saem():
    m = ProfileMCPServer.model_validate(dict(SRV, roles={"record": {"tool": " crm_get_lead ", "id_param": "lead_id",
                                                                    "email_field": "email", "phone_field": ""}}))
    assert m.model_dump(mode="json")["roles"] == {"record": {"tool": "crm_get_lead", "id_param": "lead_id",
                                                             "email_field": "email"}}


def test_so_acting_for():
    m = ProfileMCPServer.model_validate(dict(SRV, roles={"acting_for_param": "owner_email"}))
    assert m.model_dump(mode="json")["roles"] == {"acting_for_param": "owner_email"}
    assert roles_of(m).record is None


def test_sem_email_nem_telefone_recusado():
    with pytest.raises(ValidationError):
        ProfileMCPServer.model_validate(dict(SRV, roles={"record": {"tool": "t", "id_param": "id",
                                                                    "name_field": "name"}}))


@pytest.mark.parametrize("campo,valor", [
    ("tool", ""), ("tool", "crm get"), ("tool", "çrm"), ("tool", "x" * 129), ("tool", "-a"), ("tool", 5),
    ("id_param", ""), ("id_param", "1d"), ("id_param", "lead id"), ("id_param", "a" * 65),
    ("email_field", "lead..email"), ("email_field", "lead.*"), ("email_field", "a.b.c.d.e.f.g"),
    ("email_field", "lead[0]"), ("email_field", "$.lead"), ("email_field", "leád"), ("email_field", "a‮b"),
])
def test_formas_invalidas_recusadas(campo, valor):
    rec = dict(REC, **{campo: valor})
    with pytest.raises(ValidationError):
        ProfileMCPRoles.model_validate({"record": rec})


def test_indice_numerico_e_hifen_no_caminho():
    r = ProfileMCPRoles.model_validate({"record": dict(REC, email_field="contact.emails.0", phone_field="x-phone")})
    assert r.record.email_field == "contact.emails.0" and r.record.phone_field == "x-phone"


@pytest.mark.parametrize("valor", ["acting for", "1x", "a" * 65, "çx"])
def test_acting_for_invalido(valor):
    with pytest.raises(ValidationError):
        ProfileMCPRoles.model_validate({"acting_for_param": valor})


def test_id_igual_ao_acting_for_recusado():
    with pytest.raises(ValidationError):
        ProfileMCPRoles.model_validate({"record": REC, "acting_for_param": "lead_id"})


@pytest.mark.parametrize("extra", [{"record": dict(REC, url="https://x")}, {"rest": {"url": "https://x"}},
                                   {"record": dict(REC, method="POST")}])
def test_chaves_desconhecidas_recusadas(extra):
    # D12: nunca um adaptador REST genérico — nada de URL, método ou cabeçalhos no perfil.
    with pytest.raises(ValidationError):
        ProfileMCPRoles.model_validate(extra)


def test_roles_of_invalido_e_none():
    assert roles_of({"roles": {"record": {"tool": "t"}}}) is None
    assert roles_of({"roles": {"record": REC}}).record.tool == "crm_get_lead"


def test_folhas_internas():
    for leaf in ("tool", "id_param", "email_field", "phone_field", "name_field"):
        assert EXPOSURE[f"mcp.servers.roles.record.{leaf}"] == "internal"
    assert EXPOSURE["mcp.servers.roles.acting_for_param"] == "internal"
