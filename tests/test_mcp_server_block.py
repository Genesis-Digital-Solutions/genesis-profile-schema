"""Passo 13 do épico «Agente colega» (v0.1.218): bloco `mcpServer` e cadeia v5 com `via`."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema import action_ledger as al
from genesis_profile_schema.client_profile_schema import ClientProfileSchema
from genesis_profile_schema.mcp_server import ProfileMcpServer, server_of

APP = "11111111-2222-3333-4444-555555555555"
CLAUDE = "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"
COPILOT = "aaaaaaaa-bbbb-cccc-dddd-ffffffffffff"


def _ok(**kw):
    base = {"enabled": True, "app_id": APP,
            "clients": [{"id": "claude", "label": "Claude", "kind": "claude", "app_id": CLAUDE}]}
    base.update(kw)
    return ProfileMcpServer.model_validate(base)


# ── bloco ────────────────────────────────────────────────────────────────────
def test_perfil_sem_bloco_fica_desligado_e_dump_sem_valor():
    p = ClientProfileSchema()
    assert p.mcpServer is None
    assert server_of(p.model_dump()) == {}
    assert server_of({"mcpServer": None}) == {} and server_of({"mcpServer": "x"}) == {} and server_of(None) == {}


def test_bloco_valido_normaliza_guid_e_tem_omissoes_seguras():
    b = _ok(app_id=APP.upper())
    assert b.app_id == APP
    assert b.tools.ask_assistant is True and b.tools.request_status is True and b.tools.queue_read is False
    assert b.clients[0].enabled is True
    assert ProfileMcpServer().enabled is False and ProfileMcpServer().app_id is None


def test_bloco_no_perfil_inteiro_e_null_gravado_vale_desligado():
    p = ClientProfileSchema.model_validate({"mcpServer": {"enabled": True, "app_id": APP}})
    assert p.mcpServer.enabled is True
    assert ClientProfileSchema.model_validate({"mcpServer": None}).mcpServer is None


@pytest.mark.parametrize("bad", ["", "nao-e-guid", "11111111-2222-3333-4444-55555555555", 123,
                                 "11111111-2222-3333-4444-555555555555x"])
def test_app_id_tem_de_ser_guid(bad):
    with pytest.raises(ValidationError):
        _ok(app_id=bad)


@pytest.mark.parametrize("cid", ["Claude", "-x", "x-", "a_b", "a" * 33, "", "a b", "mcp:x"])
def test_id_do_cliente_fechado(cid):
    with pytest.raises(ValidationError):
        _ok(clients=[{"id": cid, "app_id": CLAUDE}])


def test_label_sem_controlo_nem_invisiveis_e_com_teto():
    for bad in ["a\nb", "a\u202eb", "x" * 61]:
        with pytest.raises(ValidationError):
            _ok(clients=[{"id": "c", "label": bad, "app_id": CLAUDE}])


def test_clientes_unicos_e_app_do_servidor_nao_e_cliente():
    with pytest.raises(ValidationError):
        _ok(clients=[{"id": "a", "app_id": CLAUDE}, {"id": "a", "app_id": COPILOT}])
    with pytest.raises(ValidationError):
        _ok(clients=[{"id": "a", "app_id": CLAUDE}, {"id": "b", "app_id": CLAUDE.upper()}])
    with pytest.raises(ValidationError):
        _ok(clients=[{"id": "a", "app_id": APP}])
    with pytest.raises(ValidationError):
        _ok(clients=[{"id": f"c{i}", "app_id": f"aaaaaaaa-bbbb-cccc-dddd-{i:012d}"} for i in range(21)])


def test_cliente_sem_app_id_e_tipo_desconhecido_recusados():
    with pytest.raises(ValidationError):
        _ok(clients=[{"id": "a"}])
    with pytest.raises(ValidationError):
        _ok(clients=[{"id": "a", "app_id": CLAUDE, "kind": "gemini"}])


def test_booleanos_estritos():
    with pytest.raises(ValidationError):
        _ok(enabled="yes")
    with pytest.raises(ValidationError):
        _ok(tools={"queue_read": "true"})


def test_null_gravado_vale_a_omissao():
    b = _ok(tools=None, clients=None)
    assert b.clients == [] and b.tools.ask_assistant is True
    b = _ok(clients=[{"id": "a", "label": None, "app_id": CLAUDE}])
    assert b.clients[0].label == ""


@pytest.mark.parametrize("hidden", ["\u2060", "\u00ad", "\u061c", "\u180e", "\U000E0041", "\ue000", "\u200b"])
def test_label_recusa_invisiveis_de_todas_as_categorias(hidden):
    with pytest.raises(ValidationError):
        _ok(clients=[{"id": "a", "label": f"Cla{hidden}ude", "app_id": CLAUDE}])


def test_guid_nulo_recusado_e_nomes_repetidos_recusados():
    with pytest.raises(ValidationError):
        _ok(app_id="00000000-0000-0000-0000-000000000000")
    with pytest.raises(ValidationError):
        _ok(clients=[{"id": "a", "label": "Claude", "app_id": CLAUDE},
                     {"id": "b", "label": "claude", "app_id": COPILOT}])


def test_chave_futura_nao_parte_o_save():
    b = _ok(futuro=1, tools={"futuro": True}, clients=[{"id": "a", "app_id": CLAUDE, "futuro": 2}])
    assert b.enabled is True


# ── cadeia v5 ────────────────────────────────────────────────────────────────
def _chain(rows):
    prev, out = al.GENESIS_HASH, []
    for i, r in enumerate(rows, start=1):
        e = dict(r, seq=i, client_id="c", prev_hash=prev)
        e["hash"] = al.entry_hash(prev, e)
        prev = e["hash"]
        out.append(e)
    return out


V1 = {"ts": 1, "variant_slug": "", "event": "sent_for_approval", "action": "erp.create",
      "actor": {"kind": "user", "digest": "d"}, "ref": "rq_1", "rule_id": "", "decision": "", "approver": None,
      "result": {"ok": True}, "params_digest": "p"}
V4 = dict(V1, chain_v=4, mission_s256=None, effect_digest=None, why_digest=None, provenance_digest=None)
V5 = dict(V4, chain_v=5, via="mcp:claude")


def test_v5_acrescenta_via_e_cadeias_mistas_verificam():
    assert al.CHAIN_V == 5
    assert al.CHAIN_FIELDS_V5 == al.CHAIN_FIELDS_V4 + ("via",)
    assert "via" in al.CHAIN_FIELDS_ALL and "via" not in al.ERASABLE_FIELDS
    out = al.verify_chain(_chain([V1, V4, V5, dict(V5, via=None)]))
    assert out["ok"] is True and out["checked"] == 4


def test_mexer_no_via_ou_passar_por_v4_parte():
    entries = _chain([V5])
    entries[0]["via"] = "mcp:outro"
    assert al.verify_chain(entries)["reason"] == "hash_mismatch"
    entries = _chain([V5])
    entries[0]["chain_v"] = 4
    assert al.verify_chain(entries)["reason"] == "hash_mismatch"


def test_via_value_so_aceita_a_forma_fechada():
    assert al.via_value("mcp", "claude") == "mcp:claude"
    assert al.via_value("a2a", "parceiro-1") == "a2a:parceiro-1"
    for ch, c in [("chat", "x"), ("mcp", "Claude"), ("mcp", ""), ("mcp", "a" * 33), ("mcp", None), (None, "x"),
                  ("mcp", "x\n"), ("mcp", "a:b")]:
        assert al.via_value(ch, c) is None
