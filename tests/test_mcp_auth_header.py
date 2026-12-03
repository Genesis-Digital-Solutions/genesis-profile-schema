"""`mcp.servers[].auth.type: header` + `header_name` (v0.1.196, passo 12 do épico «Agente colega», D7).

A regra completa (cabeçalhos recusados, segredo `MCP-<SERVIDOR>-<PARTE>`, nunca literal) é do genai-core; aqui só o
tipo, a forma do nome e o dump: sem `header_name` a chave NÃO sai (um core anterior, `extra="forbid"`, recusava a
config MCP inteira com um `"header_name": null` em cada servidor)."""
import pytest

from genesis_profile_schema.client_profile_schema import (
    MCP_HEADER_NAME_PATTERN, ClientProfileSchema, ProfileMCPAuth, ProfileMCPServer,
)

SRV = {"name": "acme", "url": "https://api.acme.example/mcp"}


def test_tipo_header_aceite():
    s = ProfileMCPServer.model_validate(dict(SRV, auth={"type": "header", "header_name": "X-API-Key",
                                                         "token_env": "MCP-ACME-API-KEY"}))
    assert s.auth.type == "header" and s.auth.header_name == "X-API-Key"
    assert s.model_dump(mode="json")["auth"]["header_name"] == "X-API-Key"


@pytest.mark.parametrize("name", ["X API", "1abc", "X_KEY", "Chave-é", "a" * 65, "X-Key\r\nHost: x", "Ｘ-Key"])
def test_forma_do_nome(name):
    with pytest.raises(ValueError):
        ProfileMCPAuth.model_validate({"type": "header", "header_name": name})


@pytest.mark.parametrize("auth", [{"type": "bearer", "token_env": "SAP_MCP_TOKEN"}, {"type": "none"},
                                  {"type": "oauth2"}, {"type": "bearer", "header_name": None}, {}])
def test_dump_sem_header_name_vazio(auth):
    d = ProfileMCPServer.model_validate(dict(SRV, auth=auth)).model_dump(mode="json")
    assert "header_name" not in d["auth"]


@pytest.mark.parametrize("vazio", ["", "   "])
def test_vazio_e_ausente(vazio):
    """Um formulário que mande `""` num servidor bearer não parte o perfil inteiro (revisão de 3 Dez 2026)."""
    a = ProfileMCPAuth.model_validate({"type": "bearer", "token_env": "SAP_MCP_TOKEN", "header_name": vazio})
    assert a.header_name is None and "header_name" not in a.model_dump(mode="json")


def test_noutro_tipo_nao_sai_no_dump():
    """Trocar de header para bearer sem limpar o campo: um core anterior recusava a config MCP inteira."""
    a = ProfileMCPAuth.model_validate({"type": "bearer", "token_env": "SAP_MCP_TOKEN", "header_name": "X-API-Key"})
    assert "header_name" not in a.model_dump(mode="json")


def test_caminho_real_do_save():
    prof = ClientProfileSchema.model_validate({"client_id": "acme-dev", "mcp": {"enabled": True, "servers": [
        dict(SRV, auth={"type": "bearer", "token_env": "SAP_MCP_TOKEN"})]}})
    d = prof.model_dump(mode="json")
    assert "header_name" not in d["mcp"]["servers"][0]["auth"]


def test_padrao_publicado():
    assert MCP_HEADER_NAME_PATTERN == r"[A-Za-z][A-Za-z0-9-]{0,63}"
