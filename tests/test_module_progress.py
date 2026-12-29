"""O «feito» dos passos e o estado das ligações (v0.1.236): a única regra, usada pelo editor e pelo agente do Studio.

As regras são as aprovadas a 26 Dez 2026 (`codigo/CONTEXT_PACK_F6_cliente_novo.md`, §4.5): cada teste diz uma delas."""

import copy
import json
import pathlib
import time

import pytest

from genesis_profile_schema import ClientProfileSchema
from genesis_profile_schema import module_guides as mg
from genesis_profile_schema import module_progress as mp, shared_cases
from genesis_profile_schema.module_progress import Front
from genesis_profile_schema.module_progress import login as L

GUID = "11111111-2222-3333-4444-555555555555"
LOGIN = {"mode": "required", "clientId": "app", "tenantId": GUID, "apiScopes": ["api://x/access"]}
AREAS = ("biometric", "critical_infra", "education", "employment", "essential_services", "law_enforcement",
         "migration_justice", "health_decisions")


def _step(module, step, profile, *, item=None, **kw):
    r = mp.evaluate_module(module, profile, item=item, **kw)
    rows = r["items"][0]["steps"] if item else r["steps"]
    return next(s for s in rows if s["key"] == step)


def _state(module, step, profile, **kw):
    return _step(module, step, profile, **kw)["state"]


def _link(module, key, profile, *, item=None, **kw):
    r = mp.evaluate_module(module, profile, item=item, **kw)
    return next(lk for lk in (r["items"][0] if item else r)["links"] if lk["key"] == key)["state"]


def _tool(name, cfg=None, **extra):
    return {"tools": {"enabled": [name], "config": {name: cfg or {}}}, **extra}


# ── contrato ─────────────────────────────────────────────────────────────────

def test_todo_o_passo_essencial_de_configuracao_tem_regra():
    for g in mg.list_guides():
        for s in g["steps"]:
            if s["level"] == "essential" and s["kind"] in ("fields", "cases"):
                assert s.get("done"), (g["module"], s["key"])


def test_nenhuma_funcao_por_usar():
    from genesis_profile_schema.module_progress.checks import CHECKS
    used = {s["done"].get("check") for g in mg.list_guides() for s in g["steps"] if s.get("done")}
    used |= {(g.get("used") or {}).get("check") for g in mg.list_guides()}
    assert set(CHECKS) == used - {None}


@pytest.mark.parametrize("change,message", [
    (lambda d: d["steps"][3]["done"].update(check="inventada", all=[]), "não existem"),
    (lambda d: d["steps"][3].pop("done"), "conta como feito"),
    (lambda d: d["steps"][3].update(done={"default_ok": True, "check": "identity_who"}), "exatamente um tipo"),
    (lambda d: d["steps"][3].update(done={"check": "identity_who", "otherwise": "todo"}), "otherwise"),
    (lambda d: d["steps"][3].update(done={"all": [{"path": "domain.descriptio"}]}), "inexistentes"),
    (lambda d: d.update(used={"default_ok": True}), "used"),
])
def test_regra_mal_escrita_parte_ao_carregar(change, message):
    raw = json.loads((pathlib.Path(mg.__file__).parent / "module_guides" / "identity.json").read_text(encoding="utf-8"))
    assert raw["steps"][3]["key"] == "domain"
    change(raw)
    with pytest.raises(ValueError, match=message):
        mg._check(raw, "identity.json")


def _walk(row):
    yield from row["steps"]
    for it in row.get("items") or []:
        yield from it["steps"]


STRANGE = [None, [], "texto", 7, {}, {"tools": "x"}, {"tools": {"enabled": "search_knowledge_base"}},
           {"frontend": {"auth": "x", "features": [], "branding": 3}}, {"frontend": {"auth": {"providers": {"a": 1}, "apiScopes": 5}}},
           {"mcp": {"enabled": "true", "servers": [None, "x", {"erp": "x", "auth": "y"}, {"url": 5, "auth": {"type": []}}]}},
           {"ingest": {"sources": {"a": 1}}}, {"ingest": {"sources": [None, 3, {"id": 5, "extraction": "x", "variant_slug": 3}]}},
           {"channels": {"routes": [{"to": "x", "inputs": 3, "when": []}], "inputs": "x"}},
           {"reviewQueues": {"a": None, "b": {"onIngest": "x", "sla": {"value": 10 ** 400}, "actions": 3}, "": {}}},
           {"intake": {"definitions": {"a": {"use_case": [], "retention": 5, "texts": []}, "b": None}}},
           {"surveys": {"items": [None, {"enabled": True}]}}, {"actionRules": {"enabled": True, "rules": [3, {"id": {}, "approval": 4}]}},
           {"audio": {"municipal_minutes": {"enabled": True, "organ_type": [], "members": [None, {"name": "x", "role": 5}]}}},
           {"compliance": {"classification": {"annex_iii_answers": [], "risk_level": {}}, "data_subject_rights": 3}},
           {"reviewQueues": [{}], "actionRules": {"enabled": True, "rules": [{"variants": 3, "mode": "approve", "approval": {"queue": 4}}]}},
           {"mcpServer": {"enabled": True, "a2a": 3, "clients": [4, {}]}, "voice": {"call_register": 3}},
           {"multiProfile": {"slugs": "x"}, "team": {"enabled": True, "modules": [1]}}, {"voice": {"enabled": True, "web": 3}}]


@pytest.mark.parametrize("profile", STRANGE)
@pytest.mark.parametrize("front", [Front(), Front("a"), Front("a", base={}), Front("a", separate=True, foreign=None)])
def test_nunca_levanta_nem_da_estados_fora_da_lista(profile, front):
    before = copy.deepcopy(profile)
    for g in mg.list_guides():
        r = mp.evaluate_module(g["module"], profile, front=front)
        assert all(s["state"] in (None, *mp.STATES) and s.get("note") in (None, *mp.NOTES) for s in _walk(r))
        assert all(lk["state"] in mp.LINK_STATES for lk in r["links"])
        mp.summary(r)
    mp.evaluate_profile(profile, front=front)
    assert profile == before                                 # só lê


def test_nunca_devolve_valores_do_perfil():
    """Nem segredos, nem nomes deles, nem emails: só caminhos, chaves e códigos (os itens levam o nome da fila)."""
    p = {"identity": {"company_name": "CANARIO"}, "domain": {"description": "CANARIO"},
         "mcp": {"enabled": True, "servers": [{"name": "CANARIO", "url": "https://canario.pt", "auth": {"type": "header", "token_env": "CANARIO", "token": "CANARIO"}}]},
         "frontend": {"privacyPolicyUrl": "http://canario.pt", "auth": {"clientId": "CANARIO", "provider": "oidc", "widget_identity": {"enabled": True, "secret_ref": "CANARIO"}}},
         "ingest": {"sources": [{"id": "cx", "mailbox": "canario@canario.pt", "queue": "CANARIO"}]},
         "voice": {"enabled": True, "queue": "CANARIO"}, "actionRules": {"enabled": True, "rules": [{"id": "CANARIO!", "action": "CANARIO"}]},
         "audio": {"minutes_action_items_queue": "CANARIO"}}
    out = json.dumps([mp.evaluate_module(g["module"], p) for g in mg.list_guides()]).lower()
    assert "canario" not in out


def test_nunca_devolve_nada_do_principal_numa_separada_de_outro_cliente():
    base = {"identity": {"company_name": "CANARIO"}, "retrieval": {"search_index_names": ["CANARIO"]},
            "reviewQueues": {"CANARIO": {}}, "ingest": {"sources": [{"id": "CANARIO", "mailbox": "c@canario.pt", "queue": "CANARIO"}]},
            "mcp": {"servers": [{"name": "CANARIO", "url": "https://canario.pt", "auth": {"token_env": "CANARIO"}}]}}
    own = {**base, "identity": {}, "reviewQueues": {"minha": {}}, "ingest": {}}
    out = [mp.evaluate_module(g["module"], own, front=Front("a", separate=True, foreign=True, base=base)) for g in mg.list_guides()]
    assert "canario" not in json.dumps(out).lower()


def test_o_nome_de_um_item_e_so_um_texto_curto():
    assert mp.evaluate_module("review_queues", {"reviewQueues": {"x" * 5000: {}}})["items"][0]["item"] == "#1"
    p = {"ingest": {"sources": [{"id": {"token": "SEGREDO"}}, {"id": "x" * 500}, {"id": "geral"}]}}
    assert [i["item"] for i in mp.evaluate_module("ingest", p)["items"]] == ["#1", "#2", "geral"]


def test_um_perfil_demasiado_fundo_nao_levanta():
    deep = {}
    for _ in range(3000):
        deep = {"a": deep}
    for p in ({"intake": {"definitions": {"a": {"methodology": deep}}}}, {"reviewQueues": {"a": {"documents": deep}}},
              {"ingest": {"sources": [{"id": "a", "classifier": deep, "extraction": deep}]}}, {"tools": deep}, {"compliance": deep}):
        for f in (Front(), Front("a", base=p), Front("a", separate=True, base=p)):
            mp.evaluate_profile(p, front=f)


def test_o_tempo_cresce_com_o_tamanho_e_nao_com_o_quadrado():
    """2000 filas, caixas, rotas, regras e questionários (um perfil pequeno em bytes) não prendem o servidor."""
    n = 2000
    rule = lambda i: {"id": f"r{i}", "action": "x", "mode": "approve", "approval": {"queue": f"q{i}"}}      # noqa: E731
    p = {"reviewQueues": {f"q{i}": {"label": "x"} for i in range(n)},
         "ingest": {"sources": [_box(id=f"s{i}", queue=f"q{i}") for i in range(n)]},
         "channels": {"routes": [{"when": {"any": [1]}, "inputs": [f"s{i}"], "to": {"module": "queue", "queue": f"q{i}"}} for i in range(50)]},
         "actionRules": {"enabled": True, "rules": [rule(i) for i in range(n)]},
         "intake": {"definitions": {f"d{i}": {"title": "x"} for i in range(n)}}}
    started = time.process_time()
    for module in ("review_queues", "ingest", "intake", "channels"):
        mp.evaluate_module(module, p)
    assert time.process_time() - started < 4


def test_um_perfil_novo_so_mostra_o_que_e_mesmo_preciso():
    """Um módulo por usar não aparece e os valores de origem não contam nem como feito nem como falta."""
    got = {r["module"]: [s["key"] for s in mp.missing_steps(r)] for r in mp.evaluate_profile(ClientProfileSchema().model_dump())}
    assert got == {"identity": ["who", "domain"], "response": [], "tools": [], "orchestration": [], "retrieval": [],
                   "frontend": ["branding", "language_legal"], "auth": ["mode", "app"],
                   "compliance": ["identification", "entity_type", "classification", "data_subject", "annex_iv"], "limits": []}


# ── Identidade, Ecrã e Conformidade ──────────────────────────────────────────

def test_identidade_com_os_nomes_da_genesis_nao_esta_feita():
    p = {"identity": {"company_name": "Genesis Digital Solutions", "assistant_name": "genesis ai "}}
    row = _step("identity", "who", p)
    assert row["state"] == "todo" and row["missing"] == ["identity.company_name", "identity.assistant_name"]
    assert _state("identity", "who", {"identity": {"company_name": "Exemplo", "assistant_name": "Eva"}}) == "done"


def test_lingua_so_dentro_de_uma_lista_precisa_da_lista():
    p = {"language": {"strategy": "restricted", "allowed": ["*"]}}
    assert _state("identity", "language", p) == "decide"
    p["language"]["allowed"] = ["pt-PT"]
    assert _state("identity", "language", p) == "done"
    assert _step("identity", "language", {"language": {"strategy": "auto_detect"}}) == {
        "key": "language", "level": "essential", "state": None, "note": "default"}


def test_marca_e_politica_de_privacidade():
    assert _step("frontend", "branding", {"frontend": {"branding": {"productName": "Eva"}}})["code"] == "no_logo"
    assert _state("frontend", "branding", {"frontend": {"branding": {"logoLight": "x"}}}) == "todo"
    assert _state("frontend", "language_legal", {"frontend": {"privacyPolicyUrl": "http://exemplo.pt"}}) == "todo"
    assert _state("frontend", "language_legal", {"frontend": {"privacyPolicyUrl": "https://exemplo.pt/p"}}) == "done"


def test_tipo_de_entidade_e_do_principal_salvo_na_separada_de_outro_cliente():
    p = {"compliance": {"subject_regime": {"controller_type": "public"}}}
    assert _state("compliance", "entity_type", p) == "done"
    assert _state("compliance", "entity_type", {}) == "decide"
    for front in (Front("a"), Front("a", separate=True)):
        assert _step("compliance", "entity_type", p, front=front)["note"] == "main"
    assert _state("compliance", "entity_type", {}, front=Front("a", separate=True, foreign=True)) == "decide"
    assert _state("compliance", "entity_type", p, front=Front("a", separate=True, foreign=None)) == "unknown"


def test_classificacao_pede_as_oito_respostas_e_o_nivel():
    c = {"annex_iii_answers": {k: False for k in AREAS}, "risk_level": "limited"}
    assert _state("compliance", "classification", {"compliance": {"classification": c}}) == "done"
    assert _state("compliance", "classification", {"compliance": {"classification": {**c, "risk_level": "unclassified"}}}) == "decide"
    c["annex_iii_answers"].pop("education")
    assert _step("compliance", "classification", {"compliance": {"classification": c}})["missing"] == [
        "compliance.classification.annex_iii_answers"]


def test_direitos_dos_titulares_como_o_core_os_resolve():
    p = {"identity": {"company_name": "Exemplo"}, "frontend": {"privacyPolicyUrl": "https://exemplo.pt/p"}}
    assert _state("compliance", "data_subject", p) == "done"          # sem nenhum campo próprio
    p["identity"]["company_name"] = "Genesis Digital Solutions"
    p["frontend"]["privacyPolicyUrl"] = ""
    row = _step("compliance", "data_subject", p)
    assert len(row["missing"]) == 2
    p["compliance"] = {"data_subject_rights": {"controller_name": "Exemplo", "request_channel": "rgpd@exemplo.pt"}}
    assert _state("compliance", "data_subject", p) == "done"


def test_anexo_iv_e_o_documento_gerado_e_nao_o_que_vem_ligado():
    assert _state("compliance", "annex_iv", {"compliance": {"deployer_content_responsibility": True}}) == "todo"
    assert _state("compliance", "annex_iv", {"compliance": {"annex_iv_generated_at": "2026-12-01T10:00:00Z"}}) == "done"


# ── Autenticação e Pesquisa ──────────────────────────────────────────────────

CASES = shared_cases.load()["login"]                      # o core corre os mesmos (`tests/test_schema_shared_cases.py` lá)


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["name"])
def test_login_como_o_core_o_valida(case):
    assert L.login_problem(case["profile"]) == case["expect"]


def _auth(**kw):
    return {"frontend": {"auth": kw}}


def test_login_passos():
    assert _state("auth", "mode", {}) == "decide" and _state("auth", "mode", _auth(mode="optional")) == "done"
    assert _state("auth", "app", _auth(mode="none")) == "done"
    assert _state("auth", "app", _auth(**LOGIN)) == "done"
    assert _state("auth", "app", _auth(mode="optional")) == "todo"
    # validado só pelo login do servidor: o perfil não o mostra
    assert _state("auth", "app", _auth(mode="required", clientId="x")) == "unknown"
    assert _state("auth", "app", _auth(mode="required", clientId="x"), front=Front("a", separate=True)) == "todo"
    assert _state("auth", "app", _auth(mode="required", clientId="x", tenantMode="ciam")) == "todo"
    assert _state("auth", "publish", _auth(**LOGIN)) == "unknown"
    assert _state("auth", "publish", _auth(**LOGIN), facts={"auth.publish": True}) == "done"


def test_a_identidade_do_site_do_cliente_dispensa_a_app_de_login():
    good = {"enabled": True, "secret_ref": "WIDGET-IDENTITY-SECRET"}
    for mode in ("required", "optional"):
        r = mp.evaluate_module("auth", _auth(mode=mode, clientId="", widget_identity=good))
        assert mp.missing_steps(r) == []
    assert _state("auth", "app", _auth(widget_identity=good)) == "done"        # sem modo escrito
    # desligada ou com um segredo que o core recusa não identifica ninguém: continua por fazer
    for bad in ({**good, "enabled": False}, {**good, "secret_ref": "BACKEND-API-KEY"}, None):
        assert _state("auth", "app", _auth(mode="required", widget_identity=bad)) == "todo"
    # só com ela, os módulos que exigem uma conta continuam sem login
    for module in ("team", "doc_verification"):
        links = mp.evaluate_module(module, _auth(mode="required", widget_identity=good))["links"]
        assert [x["state"] for x in links if x["key"] == "login"] == ["off"]


def test_a_identidade_do_site_segue_o_que_o_servidor_valida():
    good, bare = {"enabled": True, "secret_ref": "WIDGET-IDENTITY-SECRET"}, {"enabled": True}

    def app(identity, mode=None, front=None):
        kw = {"front": front} if front else {}
        return _state("auth", "app", _auth(mode="required", widget_identity=identity),
                      facts={"widget_env_mode": mode} if mode else {}, **kw)

    assert app(bare, "jwks") == "done" and app({"enabled": False}, "jwks") == "todo"
    assert app(bare, "hs256") == "todo" and app(bare) == "unknown"             # sem ler o servidor não se diz que falta
    # variáveis do servidor inválidas: o core recusa todos os tokens, com ou sem segredo
    assert app(good, "invalid") == "todo" and app(good, "unknown") == "unknown"
    # numa Separada a chave do site não vale: precisa do segredo dela
    own = Front("a", separate=True)
    assert app(bare, "jwks", own) == app(bare, None, own) == "todo"
    assert all(app(good, m, own) == "done" for m in ("jwks", "invalid", "unknown"))
    row = next(s for s in mp.evaluate_module("auth", _auth(mode="required", widget_identity=bare),
                                             facts={"widget_env_mode": "hs256"})["steps"] if s["key"] == "app")
    assert row["missing"] == ["frontend.auth.widget_identity.secret_ref"]


def test_a_app_escrita_e_o_login_a_meio_da_conversa_nao_se_dispensam():
    good = {"enabled": True, "secret_ref": "WIDGET-IDENTITY-SECRET"}
    # com uma app escrita, é ela que conta: a identidade do site não esconde uma app mal configurada
    assert _state("auth", "app", _auth(mode="required", clientId="x", tenantMode="ciam", widget_identity=good)) == "todo"
    # o core só oferece o login a meio da conversa com a app do site
    assert _state("auth", "step_up", _auth(mode="optional", stepUp=True, widget_identity=good)) == "todo"


def test_login_opcionais_nunca_sao_falta_mas_o_que_nao_funciona_ve_se():
    assert _state("auth", "issuers", _auth(mode="optional")) is None
    assert _state("auth", "issuers", _auth(tenantMode="multi")) == "todo"
    assert _state("auth", "step_up", _auth(mode="required", stepUp=True)) == "todo"
    assert _state("auth", "step_up", _auth(stepUp=True), facts={"server_auth_mode": ""}) == "todo"
    assert _state("auth", "step_up", _auth(**{**LOGIN, "mode": "optional"}, stepUp=True)) == "done"
    w = _auth(widget_identity={"enabled": True, "secret_ref": "CHAVE-QUALQUER"})
    assert _state("auth", "widget", w) == "todo"
    assert _state("auth", "widget", w, facts={"widget_env_mode": "jwks"}) == "done"
    assert _state("auth", "widget", _auth(widget_identity={"enabled": True, "secret_ref": "WIDGET-IDENTITY-SECRET"})) == "done"
    assert _state("auth", "access", {"access": {}}) == "done" and _state("auth", "access", {}) is None
    r = mp.evaluate_module("auth", _auth(mode="required", stepUp=True, clientId="x", tenantId=GUID, apiScopes=["a"]))
    assert mp.missing_steps(r) == []


def test_pesquisa_indice():
    p = _tool("search_knowledge_base")
    assert _state("retrieval", "indexes", p) == "unknown"             # vale o índice do servidor, que daqui não se vê
    assert _state("retrieval", "indexes", p, front=Front("a", separate=True)) == "todo"
    p["retrieval"] = {"search_index_names": ["idx"]}
    assert _state("retrieval", "indexes", p) == "done"
    assert _step("retrieval", "indexes", {"retrieval": p["retrieval"], "tools": {"enabled": []}})["missing"] == ["link:kb_tool"]


# ── Ligações e pessoas ───────────────────────────────────────────────────────

def _mcp(*servers, enabled=True, **extra):
    return {"mcp": {"enabled": enabled, "servers": list(servers)}, **extra}


def _srv(**kw):
    return {"name": "crm", "url": "https://mcp.exemplo.pt/mcp", **kw}


@pytest.mark.parametrize("auth,state", [
    ({"type": "none"}, "decide"), ({}, "decide"), ({"type": "oauth2"}, "unknown"), ({"type": "bearer"}, "todo"),
    ({"type": "bearer", "token_env": "MCP-CRM-TOKEN"}, "done"), ({"type": "header", "token_env": "MCP-CRM-KEY"}, "todo"),
    ({"type": "header", "token_env": "MCP-CRM-KEY", "header_name": "X-API-Key"}, "done")])
def test_mcp_autenticacao_por_tipo(auth, state):
    assert _state("mcp", "auth", _mcp(_srv(auth=auth))) == state


def test_mcp_servidor_e_interruptor():
    assert _state("mcp", "server", _mcp(_srv())) == "done"
    assert _state("mcp", "server", _mcp(_srv(url="https://m.exemplo.pt:8443/mcp"))) == "done"
    assert _state("mcp", "server", _mcp(_srv(url="http://m.exemplo.pt/mcp"))) == "todo"
    assert _step("mcp", "server", _mcp(_srv(url="http://x-mcp-tabular/mcp")))["code"] == "internal_address"   # pacote light
    assert _state("mcp", "server", _mcp(_srv(enabled=False))) == "todo"
    assert _state("mcp", "switch", _mcp(_srv(), enabled=False)) == "todo"
    # um servidor feito não esconde outro por acabar
    p = _mcp(_srv(auth={"type": "bearer", "token_env": "A"}), _srv(name="b", auth={"type": "bearer"}))
    assert _state("mcp", "auth", p) == "todo"


def test_uma_separada_nao_usa_nada_do_principal():
    """O core recusa a frente (`isolation_problem`); o nome do que é do principal nunca se devolve."""
    sep = lambda base: Front("a", separate=True, base=base)                         # noqa: E731
    kb = _tool("search_knowledge_base", retrieval={"search_index_names": ["CANARIO"]})
    assert _state("retrieval", "indexes", kb, front=sep({"retrieval": {"search_index_names": ["outro"]}})) == "done"
    assert _step("retrieval", "indexes", kb, front=sep({}))["code"] == "main_index_not_seen"               # vem do servidor
    assert _step("retrieval", "indexes", kb, front=sep(None))["code"] == "main_not_read"
    row = _step("retrieval", "indexes", kb, front=sep({"retrieval": {"search_index_names": "outro, canario"}}))
    assert row["code"] == "index_of_main" and "canario" not in json.dumps(row).lower()
    mine = _mcp(_srv(url="https://m.exemplo.pt/a/", auth={"type": "bearer", "token_env": "K1"}))
    assert _state("mcp", "server", mine, front=sep({})) == "done"
    assert _step("mcp", "server", mine, front=sep(None))["code"] == "main_not_read"
    for other in (*(_srv(url=u) for u in ("https://M.exemplo.pt:443/a", "http://m.exemplo.pt:80/a", "m.exemplo.pt/a", "https://m.exemplo.pt./a",
                                           "https://m.exemplo.pt//a/.", "https://m.exemplo.pt/x/../%61;p=1?q=2")), _srv(url="https://z.pt", auth={"type": "bearer", "token_env": "k1"})):
        assert _step("mcp", "server", mine, front=sep(_mcp(other)))["code"] == "server_of_main"
    assert _state("mcp", "server", mine, front=Front("a", base=mine)) == "done"            # uma Partilhada usa-os


def test_uma_separada_a_que_o_core_tirou_a_pesquisa():
    r = mp.evaluate_module("retrieval", {"tools": {"enabled": []}}, front=Front("a", separate=True, base={}, kb_dropped=True))
    assert r["in_use"] and mp.missing_steps(r)[0]["missing"] == ["retrieval.search_index_names"]


def test_erp_e_tabular_sao_servidores_diferentes():
    tab = _srv(name="tab", erp={"kind": "tabular", "datasets": {"a": {}}})
    p = _mcp(tab)
    in_use = lambda m: mp.evaluate_module(m, p)["in_use"]                         # noqa: E731
    assert in_use("tabular") and not in_use("erp")
    assert _state("tabular", "connection", p) == "done"
    assert _step("tabular", "connection", _mcp(tab, tab))["code"] == "several_servers"
    assert _state("tabular", "connection", _mcp(_srv(erp={"kind": "tabular"}))) == "todo"
    p = _mcp(_srv(erp={"protocol": "sap"}))
    assert in_use("erp") and not in_use("tabular")
    assert _state("erp", "adapter", p) == "unknown"
    assert _state("erp", "adapter", p, facts={"erp.adapter": True}) == "done"


def test_regras_de_acoes():
    rule = {"id": "r1", "action": "crm.criar", "mode": "confirm"}
    p = _mcp(_srv(), actionRules={"enabled": True, "rules": [rule]})
    assert _state("action_rules", "rules", p) == "done"
    assert _state("action_rules", "rules", {"actionRules": {"enabled": True}}) == "decide"
    p["actionRules"]["rules"] = [{**rule, "log_only": True}]
    assert _state("action_rules", "rules", p) == "decide"             # só regista
    p["actionRules"]["rules"] = [{**rule, "mode": "approve"}]
    assert _state("action_rules", "rules", p) == "todo"               # sem fila nem quem aprove
    p["actionRules"]["rules"] = [{**rule, "variants": ["b"]}]
    assert _state("action_rules", "rules", p, front=Front("b")) == "done"
    assert _state("action_rules", "rules", p, front=Front("a")) == _state("action_rules", "rules", p) == "decide"


def test_assistente_por_mcp():
    p = {"mcpServer": {"enabled": True, "app_id": GUID, "clients": [{"id": "a", "enabled": True}]}}
    assert _state("mcp_server", "app", p) == "done" and _state("mcp_server", "clients", p) == "done"
    assert _state("mcp_server", "enable", p) == "unknown"
    assert _state("mcp_server", "enable", p, facts={"mcp_chat_login": "yes"}) == "done"
    assert _step("mcp_server", "enable", p, facts={"mcp_chat_login": "no"})["missing"] == ["link:login"]
    assert _step("mcp_server", "app", p, front=Front("a"))["note"] == "main"
    # cada aplicação serve o canal ligado
    only_a2a = {"id": "a", "enabled": False, "a2a": True}
    p["mcpServer"]["clients"] = [only_a2a]
    assert _state("mcp_server", "clients", p) == "todo"
    p["mcpServer"].update(a2a={"enabled": True}, clients=[only_a2a, {"id": "b", "enabled": False}])
    assert _state("mcp_server", "clients", p) == "todo"                                                    # falta uma do MCP
    assert mp.evaluate_module("mcp_server", {"mcpServer": {"a2a": {"enabled": True}}})["in_use"]
    p["mcpServer"].update(enabled=False)
    assert _state("mcp_server", "clients", p) == "done"
    assert _state("mcp_server", "enable", p, facts={"mcp_chat_login": "yes"}) == "done"
    # uma Separada nunca é servida: só há o que fazer se estiver ligada
    assert _step("mcp_server", "enable", p, front=Front("s", separate=True))["code"] == "separate_never_served"
    p["mcpServer"].pop("a2a")
    assert _state("mcp_server", "enable", p, front=Front("s", separate=True)) is None


def test_equipa():
    p = {"team": {"enabled": True, "modules": {"queues": True}}}
    assert _state("team", "enable_areas", p) == "done"
    assert _state("team", "enable_areas", {"team": {"enabled": True, "entry": "team"}}) == "done"
    assert _state("team", "enable_areas", {"team": {"enabled": True}}) == "todo"
    assert _state("team", "people", p) == "unknown"
    assert _state("team", "people", p, facts={"team.people": False}) == "todo"
    assert _step("team", "login_first", p) == {"key": "login_first", "level": "essential", "state": None, "note": "follows",
                                              "code": "auth.app"}
    assert _link("team", "login", {**p, **_auth(**LOGIN)}) == "on"
    assert _link("team", "login", p) == "off"
    assert _link("team", "login", {**p, "multiProfile": {"slugs": ["a"]}}) == "unknown"     # pode estar numa variante


# ── Pedidos ──────────────────────────────────────────────────────────────────

def _box(**kw):
    return {"id": "geral", "mailbox": "geral@exemplo.pt", "queue": "pedidos", **kw}


def test_caixa_de_email():
    p = {"ingest": {"sources": [_box()]}, "reviewQueues": {"pedidos": {"label": "Pedidos"}}}
    assert _state("ingest", "mailbox", p) == "done"
    assert _step("ingest", "mailbox", {**p, "reviewQueues": {}})["code"] == "queue_missing"
    assert _state("ingest", "mailbox", {"ingest": {"sources": [_box(mailbox="")]}}) == "todo"
    row = _step("ingest", "connection", p)
    assert row["state"] == "unknown" and row["note"] == "default"
    assert _state("ingest", "extraction", p) == "decide"              # o core extraía os campos de uma encomenda
    p["ingest"]["sources"][0]["extraction"] = {"schema": {"header": [{"key": "assunto"}]}}
    assert _state("ingest", "extraction", p) == "done"
    p["ingest"]["sources"][0].pop("extraction")
    for own in ({"onIngest": {"extractor": "extract_invoice"}}, {"fields": [{"key": "assunto"}]}, {"states": [{"key": "novo"}]}):
        p["reviewQueues"]["pedidos"] = own
        assert _step("ingest", "extraction", p)["note"] == "default", own                  # o core lê os dados da fila
    p["ingest"]["sources"][0]["extraction"] = {"required_fields": ["x"], "attachments": {"enabled": True}}
    assert _state("ingest", "extraction", p) == "decide"              # a caixa diz que extrai, mas não o quê
    p["ingest"]["sources"][0].pop("extraction")
    for order in ({"onValidate": {"server": "erp"}}, {"onIngest": {"channels": ["email"]}}):
        p["reviewQueues"]["pedidos"] = {"fields": [{"key": "assunto"}], **order}
        assert _state("ingest", "extraction", p) == "decide", order
    p["ingest"]["sources"][0]["variant_slug"] = "a"
    assert _state("ingest", "extraction", p) == "unknown"


def test_uma_caixa_desligada_nao_conta():
    p = {"ingest": {"sources": [_box(enabled=False, queue="")]}}
    r = mp.evaluate_module("ingest", p)
    assert not r["in_use"] and mp.missing_steps(r) == [] and r["items"][0]["in_use"] is False
    assert _state("channels", "inputs", {**p, "channels": {"inputs": [{"id": "e"}]}}) == "todo"
    assert _state("channels", "inputs", {"ingest": {"sources": [_box()]}}) == "done"


def test_fila_que_nao_recebe_nada_esta_por_fazer():
    p = {"reviewQueues": {"pedidos": {"label": "Pedidos"}}}
    assert _state("review_queues", "sources", p) == "todo"
    ways = [{"ingest": {"sources": [_box()]}},
            {"tools": {"enabled": ["create_ticket"], "config": {"create_ticket": {"queue": "pedidos"}}}},
            {"voice": {"enabled": True, "queue": "pedidos"}},
            {"channels": {"routes": [{"to": {"module": "queue", "queue": "pedidos"}}]}, "ingest": {"sources": [_box(queue="x")]}},
            {"actionRules": {"enabled": True, "rules": [{"mode": "approve", "approval": {"queue": "pedidos"}}]}},
            _tool("record_contact_details", {"queue": "pedidos", "fields": [{"key": "email"}], "legal_basis": "consent"}),
            {"tools": {"enabled": ["transcribe_audio"]}, "audio": {"minutes_action_items_queue": "pedidos"}},
            {"reviewQueues": {"pedidos": {"onIngest": {"extractor": "extract_invoice"}}}},
            {"reviewQueues": {"pedidos": {"onCaseDecided": {"enabled": True}}}, **_tool("verify_documents")}]
    for w in ways:
        assert _state("review_queues", "sources", {**p, **w}) == "done", w
    only_email = {"reviewQueues": {"pedidos": {"onIngest": {"extractor": "extract_invoice", "channels": ["email"]}}}}
    assert _state("review_queues", "sources", only_email) == "todo"
    # uma ferramenta desligada não entrega nada, e a equipa só trata
    off = {"tools": {"enabled": [], "config": {"create_ticket": {"queue": "pedidos"}}}, "team": {"enabled": True, "modules": {"queues": True}}}
    assert _state("review_queues", "sources", {**p, **off}) == "todo"


def test_uma_entrada_parada_nao_enche_a_fila():
    """A ligação está feita, mas o core não cria pedido nenhum."""
    p = {"reviewQueues": {"pedidos": {"label": "Pedidos"}}}
    to_queue = {"to": {"module": "queue", "queue": "pedidos"}}
    approve = {"mode": "approve", "approval": {"queue": "pedidos"}}
    stopped = [{"ingest": {"sources": [_box(enabled=False)]}},
               {"ingest": {"sources": [_box(mailbox="")]}},
               {"channels": {"routes": [to_queue]}},
               {"channels": {"routes": [to_queue]}, "ingest": {"sources": [_box(queue="x", variant_slug="a")]}},
               {"channels": {"routes": [to_queue], "inputs": [{"channel": "email", "ingest_source": "geral", "enabled": False}]},
                "ingest": {"sources": [_box(queue="x")]}},
               {"actionRules": {"enabled": False, "rules": [approve]}},
               {"actionRules": {"enabled": True, "rules": [{**approve, "log_only": True}]}},
               {"actionRules": {"enabled": True, "rules": [{**approve, "mode": "block"}]}},
               {"actionRules": {"enabled": True, "rules": [{**approve, "variants": ["a"]}]}},
               _tool("record_contact_details", {"queue": "pedidos"}),
               _tool("record_contact_details", {"queue": "pedidos", "fields": [{"key": "email"}]}),
               {"reviewQueues": {"pedidos": {"onCaseDecided": {"enabled": True}}}}]
    for w in stopped:
        assert _state("review_queues", "sources", {**p, **w}) == "todo", w
    off = {**p, **stopped[0]}
    assert _link("review_queues", "ingest_email", off, item="pedidos") == "on"             # a ligação existe
    assert _step("review_queues", "sources", off)["code"] == "input_off"


def test_uma_rota_que_apanha_tudo_esvazia_a_fila_da_caixa():
    p = {"reviewQueues": {"pedidos": {}, "licencas": {}}, "ingest": {"sources": [_box()]}}
    route = {"to": {"module": "queue", "queue": "licencas"}}
    states = lambda r: [next(s for s in i["steps"] if s["key"] == "sources")["state"]                     # noqa: E731
                        for i in mp.evaluate_module("review_queues", {**p, "channels": {"routes": [r]}})["items"]]
    assert states(route) == ["todo", "done"]
    assert states({**route, "when": {"any": [{"field": "subject"}]}}) == ["done", "done"]


def test_so_a_primeira_fila_recebe_os_casos_decididos():
    on = {"onCaseDecided": {"enabled": True}}
    r = mp.evaluate_module("review_queues", _tool("verify_documents", reviewQueues={"x": {}, "a": on, "b": on}))
    assert [next(s for s in i["steps"] if s["key"] == "sources")["state"] for i in r["items"]] == ["todo", "done", "todo"]


def test_uma_fila_que_recebe_questionarios_ou_candidatos_tem_entrada():
    d = {"use_case": "eligibility", "questions": [], "review": {"outcomes": [{"key": "ok", "kind": "positive"}]}}
    q = lambda **e: {"pedidos": {"onQuestionnaire": [{"definition": "q1", **e}]}}                     # noqa: E731
    main = {"intake": {"definitions": {"q1": d}}}
    assert _state("review_queues", "sources", {**main, "reviewQueues": q(outcomes=["ok"])}) == "done"
    assert _state("review_queues", "sources", {**main, "reviewQueues": q()}) == "todo"                # sem resultado escolhido não cria nenhum
    own = {"reviewQueues": q(outcomes=["ok"])}                                                        # os questionários são do principal
    assert _state("review_queues", "sources", own, front=Front("a", separate=True, base=main)) == "done"
    assert _state("review_queues", "sources", own, front=Front("a", separate=True, base={})) == "todo"
    assert _state("review_queues", "sources", own, front=Front("a", separate=True, foreign=True, base=main)) == "todo"       # são de outro cliente
    rh = {"pedidos": {"onCandidate": {"enabled": True}, "states": [{"id": "novo", "kind": "open", "decides": {"roles": ["rh"]}}, {"id": "fim", "kind": "final"}],
                      "actions": [{"id": "marcar", "from": ["novo"], "to": "fim"}]}}
    ok = _tool("analyse_cv", reviewQueues=rh, team={"enabled": True, "modules": {"queues": True}}, compliance={"subject_regime": {"controller_type": "private"}})
    assert _state("review_queues", "sources", ok) == "done"
    assert _state("review_queues", "sources", {**ok, "compliance": {}}) == "todo"
    assert _state("review_queues", "sources", {**ok, "reviewQueues": {"pedidos": {"onCandidate": {"enabled": True}}}}) == "todo"   # sem funções
    assert _state("review_queues", "sources", {**ok, "tools": {}}) == "todo"
    assert _state("review_queues", "sources", {**ok, "team": {"enabled": False, "modules": {"queues": True}}}) == "todo"


def test_a_voz_de_uma_variante_e_do_principal():
    p = {"voice": {"enabled": True, "queue": "pedidos", "deployment": "x"}, "reviewQueues": {"pedidos": {}}}
    for f in (Front("a", base={}), Front("a", separate=True, base={})):
        assert _state("review_queues", "sources", p, front=f) == "todo"
        assert _link("review_queues", "voice_phone", p, item="pedidos", front=f) == "main"
        assert _step("voice", "phone", p, front=f)["note"] == "main"


def test_a_fila_herdada_ve_se_no_principal():
    base = {"reviewQueues": {"pedidos": {"label": "x"}}, "ingest": {"sources": [_box()]}}
    assert _step("review_queues", "sources", base, front=Front("a", base=base))["note"] == "main"
    assert mp.missing_steps(mp.evaluate_module("review_queues", base, front=Front("a", base=base))) == []
    assert _state("review_queues", "sources", base, front=Front("a", separate=True, base=base)) == "todo"   # não herda filas


def test_fila_de_uma_variante_recebe_pelas_caixas_do_principal():
    own = {"reviewQueues": {"pedidos": {"label": "x"}}, "ingest": {"sources": [_box()]}}       # a cópia dela nunca é lida
    assert _state("review_queues", "sources", own, front=Front("a", base={})) == "todo"
    assert _state("review_queues", "sources", own, front=Front("a")) == "unknown"
    fronts = {"multiProfile": {"enabled": True, "slugs": ["a"], "disabledSlugs": ["b"]}}
    base = {"ingest": {"sources": [_box(variant_slug="A")]}, **fronts}
    assert _state("review_queues", "sources", own, front=Front("a", base=base)) == "done"
    assert _state("review_queues", "sources", own, front=Front("b", base=base)) == "todo"
    # o core recusa a caixa de uma variante que já não existe
    gone = {"ingest": {"sources": [_box(variant_slug="z")]}, **fronts}
    assert _state("channels", "inputs", gone) == "todo" and _state("channels", "inputs", base) == "done"


def test_o_passo_do_mapa_vale_o_pior_dos_itens():
    p = {"reviewQueues": {"a": {"label": "A"}, "b": {}}}
    r = mp.evaluate_module("review_queues", p)
    assert next(s for s in r["steps"] if s["key"] == "identity")["state"] == "todo"
    assert [next(s for s in it["steps"] if s["key"] == "identity")["state"] for it in r["items"]] == ["done", "todo"]
    assert "visible" not in next(s for s in r["items"][0]["steps"] if s["key"] == "identity")
    assert next(s for s in r["items"][0]["steps"] if s["key"] == "erp")["visible"] is False
    with pytest.raises(KeyError):
        mp.evaluate_module("review_queues", p, item="c")


def test_intake():
    d = {"title": "x", "questions": [{"id": "q"}], "texts": {"intro": {"text": {"pt": "olá"}}}, "retention": {"years": 5}}
    p = {"intake": {"definitions": {"kyc": d}}}
    r = mp.evaluate_module("intake", p)
    assert mp.missing_steps(r) == [] and mp.summary(r)["done"] == ["purpose", "questions", "texts", "retention"]
    for bad in ({}, {"years": None}, {"years": True}, {"years": 0}):
        assert _state("intake", "retention", {"intake": {"definitions": {"kyc": {**d, "retention": bad}}}}) == "todo"
    assert mp.evaluate_module("intake", p, front=Front("a"))["lives_in_main"]
    empty = mp.evaluate_module("intake", {})
    assert not empty["in_use"] and mp.missing_steps(empty) == [{"key": "purpose", "state": "todo"}]


def test_captura():
    cfg = {"fields": [{"key": "full_name"}], "legal_basis": "consent"}
    assert _state("capture", "fields", _tool("record_contact_details", cfg)) == "done"
    assert _step("capture", "legal_basis", _tool("record_contact_details", cfg))["missing"][0].endswith(".purpose")
    # a finalidade e a política de privacidade, seja qual for o fundamento (v0.1.238)
    assert _step("capture", "legal_basis", _tool("record_contact_details", {**cfg, "legal_basis": "contract"}))["missing"][0].endswith(".purpose")
    full = {**cfg, "purpose": {"pt": "contacto"}}
    private = {"compliance": {"subject_regime": {"controller_type": "private"}}}
    assert _step("capture", "legal_basis", _tool("record_contact_details", full, **private))["missing"] == ["frontend.privacyPolicyUrl"]
    site = {"frontend": {"privacyPolicyUrl": "https://exemplo.pt/p"}}
    assert _state("capture", "legal_basis", _tool("record_contact_details", full, **site, **private)) == "done"
    assert _state("capture", "legal_basis", _tool("record_contact_details", {})) == "decide"
    # um fundamento que a lei exclui volta a ser uma decisão do cliente; o tipo é o da entidade da frente
    li = _tool("record_contact_details", {**full, "legal_basis": "legitimate_interest", "legal_basis_assessed_on": "2026-01-10"}, **site)
    assert _state("capture", "legal_basis", li) == "decide"
    assert _state("capture", "legal_basis", {**li, **private}) == "done"
    assert _state("capture", "legal_basis", li, front=Front("a", base=private)) == "done"
    assert _state("capture", "legal_basis", {**li, **private}, front=Front("a", separate=True, foreign=False, base={})) == "decide"
    assert _state("capture", "legal_basis", {**li, **private}, front=Front("a", separate=True, foreign=True, base={})) == "done"


def test_captura_pede_o_tipo_de_entidade_confirmado():
    """Por confirmar, o Studio recusa ligá-la (`capture_entity_unconfirmed`)."""
    p = _tool("record_contact_details", {"fields": [{"key": "full_name"}], "legal_basis": "consent", "purpose": "contacto"},
              frontend={"privacyPolicyUrl": "https://exemplo.pt/p"})
    typed = {"compliance": {"subject_regime": {"controller_type": "public"}}}
    field = "compliance.subject_regime.controller_type"
    assert _step("capture", "legal_basis", p)["missing"] == [field]
    assert _step("capture", "legal_basis", {**p, "frontend": {}})["missing"] == ["frontend.privacyPolicyUrl", field]
    assert _state("capture", "legal_basis", {**p, **typed}) == "done"
    # o tipo é o da entidade da frente; sem se ler de quem é, não se diz que falta nem que está feito
    assert _state("capture", "legal_basis", p, front=Front("a", base=typed)) == "done"
    for front in (Front("a", base={}), Front("a", separate=True, foreign=False, base={})):       # confirma-se no principal
        assert _step("capture", "legal_basis", {**p, **typed}, front=front)["code"] == "entity_type_in_main"
    assert "code" not in _step("capture", "legal_basis", p, front=Front("a", separate=True, foreign=True, base=typed))
    assert _step("capture", "legal_basis", p, front=Front("a"))["code"] == "main_not_read"
    for base in ({}, typed):
        assert _step("capture", "legal_basis", p, front=Front("a", separate=True, foreign=None, base=base))["code"] == "front_owner"
    li = copy.deepcopy(p)
    li["tools"]["config"]["record_contact_details"].update(legal_basis="legitimate_interest", legal_basis_assessed_on="2026-01-10")
    assert _state("capture", "legal_basis", li, front=Front("a", separate=True, foreign=None, base={})) == "unknown"
    assert _state("capture", "legal_basis", li, front=Front("a")) == "unknown" and _state("capture", "legal_basis", li) == "decide"
    assert next(s for s in mg.get_guide("capture")["steps"] if s["key"] == "legal_basis")["after"] == ["compliance.entity_type"]


@pytest.mark.parametrize("intake,docver,on", [
    (None, None, False), ("none", None, False), ("public_administration", None, True), (None, "public_administration", True),
    ("public_administration", "none", False), ("none", "public_administration", True), ("public_administration", "outro", True),
])
def test_captura_com_o_regime_arquivistico_pede_uma_fila_que_exista(intake, docver, on):
    """A mesma leitura do regime que o core (`archival.regime_of`): a Verificação Documental ganha ao Intake."""
    def prof(queue=None):
        return {"tools": {"enabled": ["record_contact_details"], "config": {
                    "record_contact_details": {"fields": [{"key": "full_name"}], "queue": queue},
                    "verify_documents": {"archival_regime": docver}}},
                "intake": {"archival_regime": intake}, "reviewQueues": {"contactos": {"label": "Contactos"}}}
    for queue in (None, "", "apagada"):
        row = _step("capture", "retention", prof(queue))
        if on:
            assert (row["state"], row["code"]) == ("todo", "capture_queue_missing")
            assert row["missing"] == ["tools.config.record_contact_details.queue"]
        else:
            assert row["state"] is None and row["note"] == "default"
    assert _step("capture", "retention", prof("contactos"))["note"] == "default"
    assert ("retention" in mp.summary(mp.evaluate_module("capture", prof())).get("todo", [])) is on


def test_inqueritos():
    item = {"id": "fim", "name": "Satisfação", "enabled": True, "moment": "after_questions", "mode": "confidential",
            "questions": [{"id": "q1", "type": "scale", "text": {"pt": "Ficou esclarecido?"}}]}
    p = {"surveys": {"items": [item], "workers_informed": {"by": "Ana", "date": "2026-01-10"}},
         "frontend": {"privacyPolicyUrl": "https://exemplo.pt/p"}, "identity": {"company_name": "Exemplo"},
         "compliance": {"subject_regime": {"controller_type": "private"}}}
    ClientProfileSchema.model_validate(p)
    assert _state("surveys", "questions", p) == "done" and _state("surveys", "conditions", p) == "done"
    # com o tipo por confirmar o aviso não sabe que fundamento dizer: o core não mostra o inquérito
    assert _step("surveys", "conditions", {**p, "compliance": {}})["missing"] == ["compliance.subject_regime.controller_type"]
    assert _step("surveys", "conditions", p, front=Front("a", base={}))["code"] == "entity_type_in_main"
    assert _step("surveys", "conditions", p, front=Front("a"))["code"] == "main_not_read"
    off = copy.deepcopy(p)
    off["surveys"]["items"][0]["enabled"] = False
    assert _state("surveys", "questions", off) == "todo" and _state("surveys", "conditions", off) == "done"
    # com um só problema no bloco o core não mostra nenhum inquérito
    http = {**p, "frontend": {"privacyPolicyUrl": "http://exemplo.pt/p"}, "identity": {}}
    assert _step("surveys", "conditions", http)["missing"] == ["frontend.privacyPolicyUrl",
                                                               "compliance.data_subject_rights.controller_name"]
    assert _link("surveys", "privacy", http) == "off" and mp.summary(mp.evaluate_module("surveys", http))["state"] == "todo"
    two = copy.deepcopy(p)
    two["surveys"]["items"].append({**item, "id": "outro", "enabled": False, "questions": []})
    from genesis_profile_schema.surveys import active_surveys
    assert (_state("surveys", "questions", two) == "done") == bool(active_surveys(two))
    p["surveys"].pop("workers_informed")
    assert _state("surveys", "conditions", p) == "todo"
    assert "privacy" in mp.missing_links(mp.evaluate_module("surveys", {"surveys": p["surveys"]}))


def test_voz():
    assert _state("voice", "phone", {"voice": {"enabled": True}}) == "todo"
    assert _step("voice", "phone", {"voice": {"enabled": True, "deployment": "gpt-realtime"}})["code"] == "number_not_seen"
    assert _state("voice", "phone", {"voice": {"web": {"enabled": True}}}) is None         # só a voz do site


# ── Documentos e reuniões ────────────────────────────────────────────────────

def _cv(**auth):
    return _tool("analyse_cv", {}, frontend={"features": {"toolWorkspace": True}, "auth": {**LOGIN, **auth}},
                 compliance={"classification": {"risk_level": "high", "annex_iii_answers": {"employment": True}}, "high_risk": {"enabled": True}})


def test_triagem_de_cvs_pede_login_obrigatorio_e_configurado():
    assert _state("cv_screening", "prepare", _cv()) == "done"
    assert _step("cv_screening", "prepare", _cv(mode="optional"))["missing"] == ["link:login"]
    assert _state("cv_screening", "prepare", _cv(clientId="")) == "todo"
    assert _state("cv_screening", "prepare", _cv(tenantId="", apiScopes=[])) == "unknown"    # só o login do servidor
    p = _cv()
    p["compliance"] = {}
    assert _step("cv_screening", "prepare", p)["missing"] == ["link:high_risk"]


def test_o_modo_do_login_pode_vir_do_servidor():
    """Sem o modo no perfil o core usa o `AUTH_MODE`; uma Separada nunca."""
    p = _cv()
    p["frontend"]["auth"].pop("mode")
    link = lambda **kw: _link("cv_screening", "login", p, **kw)                                       # noqa: E731
    assert link() == "unknown" and _step("cv_screening", "prepare", p)["code"] == "mode_not_read"
    assert link(facts={"server_auth_mode": "required"}) == "on"
    assert link(facts={"server_auth_mode": ""}) == "off" and link(facts={"server_auth_mode": "optional"}) == "off"
    assert link(front=Front("a", separate=True, base={}), facts={"server_auth_mode": "required"}) == "off"
    assert _state("auth", "mode", p) == "decide"                                    # falta escolhê-lo: o site não lê o servidor
    assert _step("auth", "mode", p, facts={"server_auth_mode": "required"})["code"] == "mode_on_server"
    p["frontend"]["auth"] = {"clientId": ""}
    assert link() == "off"                                                          # sem login configurado, falta


def test_so_a_equipa_obriga_o_login():
    """O core força-o no principal e nas Partilhadas, pela equipa do principal; numa Separada não."""
    team = {"team": {"enabled": True, "entry": "team"}}
    p = {**_cv(), **team}
    p["frontend"]["auth"]["mode"] = "optional"
    link = lambda prof, **kw: _link("cv_screening", "login", prof, **kw)                               # noqa: E731
    assert link(p) == "on" and link({**p, "team": {**team["team"], "enabled": False}}) == "off"
    assert link({**p, "team": {}}, front=Front("a", base=team)) == "on" and link(p, front=Front("a", base={})) == "off"
    assert link(p, front=Front("a", separate=True, base=team)) == "off"
    assert _state("auth", "app", {**team, "frontend": {"auth": {"mode": "none"}}}) == "todo"
    assert _state("auth", "step_up", {**p, "frontend": {"auth": {**p["frontend"]["auth"], "stepUp": True}}}) == "todo"


def test_triagem_de_cvs_avisos_so_pedem_empresa_e_contacto():
    p = _tool("analyse_cv", {"candidate_notice": {"contact": "rh@exemplo.pt"}}, identity={"company_name": "Exemplo"})
    assert _state("cv_screening", "notices", p) == "done"
    p["identity"]["company_name"] = "Genesis Digital Solutions"
    assert _state("cv_screening", "notices", p) == "todo"
    assert _step("cv_screening", "domain", p)["note"] == "default"


def _dv(scheme="concursos", **cfg):
    return _tool("verify_documents", {"scheme": scheme, **cfg},
                 frontend={"features": {"toolWorkspace": True}, "auth": dict(LOGIN)})


def test_verificacao_documental():
    p = _dv()
    assert _state("doc_verification", "purpose", p) == "done" and _state("doc_verification", "prepare", p) == "done"
    assert _state("doc_verification", "purpose", _dv("inventado")) == "todo"
    assert _state("doc_verification", "retention", p) == "decide"     # vazio = nada se apaga
    assert _state("doc_verification", "retention", _dv(retention_months=24)) == "done"
    p["frontend"]["auth"]["mode"] = "optional"
    assert _step("doc_verification", "prepare", p)["missing"] == ["link:login"]


def test_verificacao_documental_dossie():
    p = _dv("rjue_pt")
    assert _state("doc_verification", "matrix_decisions", p) == "unknown"
    assert _state("doc_verification", "matrix_decisions", p, facts={"docver_matrix_pending": 2}) == "decide"
    assert _state("doc_verification", "matrix_decisions", p, facts={"docver_matrix_pending": 0}) == "done"
    assert _step("doc_verification", "matrix_decisions", _dv())["visible"] is False
    assert _state("doc_verification", "case_entry", p) is None
    route = {"to": {"module": "doc_verification"}}
    p.update(ingest={"sources": [_box()]}, channels={"routes": [route]})
    assert _state("doc_verification", "case_entry", p) == "done"
    p["channels"]["routes"] = [{"to": {"module": "queue", "queue": "x"}}, route]           # a primeira apanha tudo
    assert _state("doc_verification", "case_entry", p) is None
    assert _step("doc_verification", "case_entry", p, front=Front("a"))["note"] == "main"


def _minutes(members, **kw):
    return _tool("transcribe_audio", {}, frontend={"features": {"toolWorkspace": True}},
                 audio={"live_transcription_enabled": True,
                        "municipal_minutes": {"enabled": True, "organ_name": "Câmara", "organ_type": "camara_municipal", "members": members, **kw}})


def test_reunioes_pedem_quem_preside():
    chair, other = {"name": "Ana", "role": "Presidente da Câmara"}, {"name": "Rui", "role": "Vereador"}
    assert _state("audio", "legal_model", _minutes([chair, other])) == "done"
    assert _step("audio", "legal_model", _minutes([other]))["code"] == "no_chair"
    assert _state("audio", "legal_model", _minutes([chair, {"name": "Rui"}])) == "todo"
    assert _state("audio", "live", _minutes([chair])) == "done"
    unknown = _minutes([chair])
    unknown["audio"]["municipal_minutes"]["organ_type"] = "inventado"                      # o core não faz a ata legal
    assert _step("audio", "legal_model", unknown)["code"] == "organ_unknown"
    assert _step("audio", "legal_model", _tool("transcribe_audio", audio={"live_transcription_enabled": True}))["visible"] is False


def test_reunioes_fila_das_acoes():
    p = {"audio": {"minutes_action_items_queue": "acoes"}, "reviewQueues": {"acoes": {}}}
    assert _state("audio", "actions", p) == "done"
    assert _state("audio", "actions", {"audio": p["audio"]}) == "todo"
    assert _state("audio", "actions", {"audio": p["audio"]}, front=Front("a")) == "unknown"
    assert _state("audio", "actions", {}) is None


# ── Ligações ─────────────────────────────────────────────────────────────────

def test_a_mesma_ligacao_diz_o_mesmo_dos_dois_lados():
    p = {**_cv(), "ingest": {"sources": [_box()]}, "reviewQueues": {"pedidos": {}}, "team": {"enabled": True, "modules": {"cv": True}}}
    for front in (Front(), Front("a", base={}), Front("a", separate=True, base={})):
        for g in mg.list_guides():
            for lk in g["links"]:
                here = _link(g["module"], lk["key"], p, front=front)
                other = {x["key"]: x["state"] for x in mp.evaluate_module(lk["module"], p, front=front)["links"]
                         if x["module"] == g["module"]} if mg.get_guide(lk["module"]) else {}
                assert other.get(lk["key"], here) == here, (g["module"], lk["key"])


def test_ligacao_a_uma_fila_que_nao_existe_esta_partida():
    p = {"ingest": {"sources": [_box()]}}
    assert _link("ingest", "ingest_email", p) == "broken" and _link("ingest", "ingest_email", p, item="geral") == "broken"
    assert _link("ingest", "ingest_email", {**p, "reviewQueues": {"pedidos": {}}}) == "on"


def test_numa_partilhada_a_equipa_e_os_canais_veem_se_no_principal():
    p = {"team": {"enabled": True, "modules": {"cv": True}}}
    assert _link("cv_screening", "recruiters", p, front=Front("a")) == "main"
    assert _link("cv_screening", "recruiters", p, front=Front("a", separate=True)) == "on"      # a equipa dela
    for module in ("team", "channels", "ingest", "intake", "variants"):
        r = mp.evaluate_module(module, p, front=Front("a"))
        assert r["lives_in_main"] and mp.missing_steps(r) == [] and not r["in_use"]
    assert "lives_in_main" not in mp.evaluate_module("team", p, front=Front("a", separate=True))


def test_pre_requisito_desligado_conta_como_falta():
    r = mp.evaluate_module("cv_screening", {"tools": {"enabled": []}})
    assert mp.missing_links(r) == ["tool", "workspace"] and mp.summary(r)["state"] == "todo"


def test_um_modulo_so_esta_feito_com_os_pre_requisitos_confirmados():
    row = {"links": [{"key": "login", "required": True, "state": "unknown"}],
           "steps": [{"key": "a", "level": "essential", "state": "done"}]}
    assert mp.summary(row) == {"state": "unknown", "done": ["a"], "prerequisites_unknown": ["login"]}
    row["links"][0]["state"] = "broken"
    assert mp.summary(row) == {"state": "todo", "done": ["a"], "prerequisites": ["login"]}
    in_main = mp.evaluate_module("channels", {}, front=Front("a", base={}))
    assert mp.summary(in_main) == {"state": None, "lives_in_main": True}


@pytest.mark.parametrize("provider,state", [
    ({"issuer": "https://idp.exemplo.pt"}, L.MISSING), ({"issuer": "https://idp.exemplo.pt", "tenant_id": "exemplo.pt"}, L.MISSING),
    ({"issuer": "http://login.microsoftonline.com/x.pt/v2.0", "tenant_id": "x.pt", "type": "oidc", "allowed_client_ids": ["a"]}, L.MISSING),
    ({"issuer": "https://idp.exemplo.pt", "tenant_id": GUID}, L.READY), ({"tenant_id": GUID}, L.READY),
    ({"issuer": f"https://login.microsoftonline.com/{GUID}/v2.0"}, L.READY)])
def test_emissor_alheio_numa_entrada_da_microsoft(provider, state):
    """O core ignora o endereço (`_ms_entry_flaws`) e só aceita a entrada pelo tenant."""
    auth = {"mode": "required", "clientId": "a", "tenantMode": "multi", "providers": [{"type": "msal", "audience": "api://x", **provider}]}
    assert L.login_state({"frontend": {"auth": auth}}, separate=True) == state


def test_o_wheel_leva_o_pacote():
    text = (pathlib.Path(__file__).parent.parent / "pyproject.toml").read_text(encoding="utf-8")
    root = pathlib.Path(mp.__file__).parent
    for pkg in [root, *(d for d in root.iterdir() if (d / "__init__.py").exists())]:
        name = "genesis_profile_schema." + pkg.relative_to(root.parent).as_posix().replace("/", ".")
        assert f'"{name}"' in text, name
