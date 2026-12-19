"""Passo 13B do épico «Agente colega» (v0.1.220): o assistente servido também por A2A — `mcpServer.a2a`,
`mcpServer.clients[].a2a` e a regra de admissão `admits(cliente, canal)`."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema import exposure
from genesis_profile_schema.client_profile_schema import ClientProfileSchema
from genesis_profile_schema.mcp_server import CLIENT_KINDS, ProfileMcpServer, ProfileMcpServerClient, admits

APP = "11111111-2222-3333-4444-555555555555"
CLIENT = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"


def _client(**kw):
    c = {"id": "copilot", "label": "Copilot Studio", "kind": "copilot_studio", "app_id": CLIENT}
    c.update(kw)
    return c


def test_omissoes_mantem_o_de_hoje():
    """Um perfil gravado antes da v0.1.220: A2A desligado na frente e em todas as aplicações; MCP como estava."""
    b = ProfileMcpServer.model_validate({"enabled": True, "app_id": APP, "clients": [_client()]})
    assert b.a2a.enabled is False
    assert b.clients[0].enabled is True and b.clients[0].a2a is False
    assert ProfileMcpServer().a2a.enabled is False


def test_nulls_gravados_valem_a_omissao():
    b = ProfileMcpServer.model_validate({"a2a": None, "clients": [_client(a2a=None)]})
    assert b.a2a.enabled is False and b.clients[0].a2a is False
    assert ProfileMcpServer.model_validate({"a2a": {"enabled": None}}).a2a.enabled is False


def test_ligar_a2a_numa_frente_sem_mcp():
    b = ProfileMcpServer.model_validate({"enabled": False, "app_id": APP, "a2a": {"enabled": True},
                                         "clients": [_client(enabled=False, a2a=True)]})
    assert b.enabled is False and b.a2a.enabled is True


@pytest.mark.parametrize("bad", ["true", 1, "yes"])
def test_booleanos_estritos(bad):
    with pytest.raises(ValidationError):
        ProfileMcpServer.model_validate({"a2a": {"enabled": bad}})
    with pytest.raises(ValidationError):
        ProfileMcpServer.model_validate({"clients": [_client(a2a=bad)]})


@pytest.mark.parametrize("enabled,a2a,mcp_ok,a2a_ok", [
    (True, False, True, False),      # o de hoje: só MCP
    (True, True, True, True),        # os dois
    (False, True, False, True),      # só A2A — um core anterior (que só lê `enabled`) nunca a deixa entrar no MCP
    (False, False, False, False),    # desligada
])
def test_admits_as_quatro_combinacoes(enabled, a2a, mcp_ok, a2a_ok):
    model = ProfileMcpServerClient.model_validate(_client(enabled=enabled, a2a=a2a))
    raw = _client(enabled=enabled, a2a=a2a)
    for c in (model, raw):
        assert admits(c, "mcp") is mcp_ok
        assert admits(c, "a2a") is a2a_ok


def test_admits_falha_fechado():
    model = ProfileMcpServerClient.model_validate(_client(a2a=True))
    for canal in ("", "MCP", "A2A", "chat", None, 1):
        assert admits(model, canal) is False
    assert admits(None, "mcp") is False and admits("copilot", "a2a") is False
    # Dict gravado: só `True` literal conta; ausente = omissão (MCP sim, A2A não).
    assert admits({"a2a": "true"}, "a2a") is False and admits({"enabled": 1}, "mcp") is False
    assert admits({}, "mcp") is True and admits({}, "a2a") is False


def test_sem_campo_mcp_que_falharia_aberto():
    """Revisão de 19 Dez 2026: um `clients[].mcp: false` seria ignorado por todos os cores com o pin anterior (e em
    qualquer rollback) — a aplicação «só A2A» entrava no MCP. O MCP é o `enabled`, que toda a frota já lê."""
    assert "mcp" not in ProfileMcpServerClient.model_fields
    assert "mcpServer.clients.mcp" not in exposure.EXPOSURE


def test_bloco_no_perfil_inteiro():
    p = ClientProfileSchema.model_validate({"mcpServer": {"app_id": APP, "a2a": {"enabled": True},
                                                          "clients": [_client(a2a=True)]}})
    assert p.mcpServer.a2a.enabled is True and p.mcpServer.clients[0].a2a is True


def test_chave_futura_no_a2a_nao_parte_o_save():
    b = ProfileMcpServer.model_validate({"a2a": {"enabled": True, "futuro": 1}, "clients": [_client(futuro=2)]})
    assert b.a2a.enabled is True


def test_sem_tipos_novos_de_aplicacao():
    """Um valor novo no `Literal` do `kind` fazia um core com o pin anterior recusar o perfil inteiro nas escritas."""
    assert CLIENT_KINDS == ("claude", "chatgpt", "copilot_studio", "m365_copilot", "vscode", "other")
    with pytest.raises(ValidationError):
        ProfileMcpServer.model_validate({"clients": [_client(kind="gemini_enterprise")]})


def test_exposicao_do_a2a():
    """Ligar/desligar na frente é do cliente (GAIBO); que aplicações chamam por A2A é da Genesis (o cliente só vê)."""
    assert exposure.EXPOSURE["mcpServer.a2a.enabled"] == exposure.CLIENT_WRITE
    assert exposure.EXPOSURE["mcpServer.clients.a2a"] == exposure.CLIENT_READ
