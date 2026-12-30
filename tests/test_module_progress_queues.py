"""O «feito» das filas e das caixas de email (v0.1.243, F6, 29 Dez 2026): o prazo dos pedidos concluídos, por onde entram os pedidos e a fila
de uma variante. O resto das regras está em `test_module_progress.py`."""
import inspect
import re

import pytest

from genesis_profile_schema import module_guides as mg, module_progress as mp, queue_candidate as QC, queue_questionnaire as QQ
from genesis_profile_schema.module_progress import Front
from genesis_profile_schema.module_progress.checks.requests import ORIGIN_CODES


def _step(module, step, profile, item, **kw):
    rows = mp.evaluate_module(module, profile, item=item, **kw)["items"][0]["steps"]
    return next(s for s in rows if s["key"] == step)


def _keep(profile, **kw):
    s = _step("review_queues", "retention", profile, "pedidos", **kw)
    return s["state"], s.get("code") or s.get("note"), s.get("missing")


def _entity(kind, **more):
    return {"compliance": {"subject_regime": {**({"controller_type": kind} if kind else {}), **more}}}


def _queue(**kw):
    return {"reviewQueues": {"pedidos": {"label": "Pedidos", **kw}}}


REGIME = {"intake": {"archival_regime": "public_administration"}}
CLASS = {"classes": "single", "classification": "150.10", "years": 5, "count_from": "close", "destination": "E"}


# ── quanto tempo se guardam os pedidos ───────────────────────────────────────

def test_numa_entidade_privada_o_prazo_e_uma_decisao_do_cliente():
    p = _entity("private")
    assert _keep({**p, **_queue()}) == ("decide", None, ["expiry"])
    assert _keep({**p, **_queue(expiry={"months": 24})})[0] == "done"
    assert _keep({**p, **_queue(conservation=CLASS)})[0] == "decide"                       # a de uma entidade com o regime não serve aqui


@pytest.mark.parametrize("bad,code", [({"months": 24, "commercial": True}, "expiry_originals"), ({"months": 3}, "invalid"), ({"months": "24"}, "invalid"),
                                      ({"reference": "email"}, "invalid")])
def test_um_prazo_que_o_core_nao_aplica_nao_esta_feito(bad, code):
    assert _keep({**_entity("private"), **_queue(expiry=bad)})[:2] == ("decide", code)


def test_uma_fila_que_grava_noutro_sistema_pede_a_confirmacao_dos_originais():
    erp = {"onValidate": {"server": "erp"}}
    assert _keep({**_entity("private"), **_queue(expiry={"months": 24}, **erp)})[1] == "expiry_originals"
    for ok in ({"months": 132}, {"months": 24, "originals_kept": True}):
        assert _keep({**_entity("private"), **_queue(expiry=ok, **erp)})[0] == "done"


@pytest.mark.parametrize("regime", [REGIME, {"tools": {"config": {"verify_documents": {"archival_regime": "public_administration"}}}}])
def test_com_o_regime_arquivistico_pede_a_classe_o_prazo_e_o_destino(regime):
    for kind in ("public", "private", None):
        p = {**_entity(kind), **regime}
        assert _keep({**p, **_queue()}) == ("decide", None, ["conservation"])
        assert _keep({**p, **_queue(expiry={"months": 24})})[0] == "decide"                # o prazo em meses não vale com o regime
        assert _keep({**p, **_queue(conservation=CLASS)})[0] == _keep({**p, **_queue(conservation={"classes": "mixed"})})[0] == "done"


def test_com_o_tipo_por_confirmar_pergunta_se_primeiro_o_tipo():
    """Quase toda a frota: nada conta como falta aqui, porque o tipo de entidade já o conta e até lá o core não apaga nada."""
    for q in (_queue(), _queue(expiry={"months": 24})):
        assert _keep(q) == (None, "compliance.entity_type", None)
    r = mp.evaluate_module("review_queues", _queue(onIngest={"extractor": "x"}))
    assert mp.missing_steps(r) == [] and mp.missing_steps(mp.evaluate_module("compliance", {}))


def test_uma_publica_sem_o_regime_ligado_diz_que_e_isso_que_falta():
    assert _keep({**_entity("public"), **_queue()})[:2] == ("decide", "archival_regime_off")
    assert _keep({**_entity("private", special_case="concession"), **_queue()})[:2] == ("decide", "archival_regime_off")
    # Escolheu-se por escrito não ter o regime: numa pública o core não apaga pedidos, numa concessionária vale o prazo em meses.
    own = {"rule_decisions": {"case_retention": {"value": "private", "reason": "Decisão da administração de 12/2026"}}}
    assert _keep({**_entity("public", **own), **_queue()})[:2] == (None, "default")
    assert _keep({**_entity("private", special_case="concession", **own), **_queue()}) == ("decide", None, ["expiry"])


def test_so_uma_fila_onde_so_entram_aprovacoes_nao_pergunta_o_prazo():
    """O core decide pedido a pedido: numa fila com outra entrada há pedidos que não são aprovações."""
    rules = {"actionRules": {"enabled": True, "rules": [{"mode": "approve", "approval": {"queue": "pedidos"}}]}}
    p = {**_entity("private"), **rules, **_queue()}
    assert _keep(p) == (None, "approvals_only", None)
    for more in ({"voice": {"enabled": True, "queue": "pedidos"}}, {"ingest": {"sources": [{"id": "cx", "mailbox": "a@exemplo.pt", "queue": "pedidos"}]}},
                 _queue(onIngest={"extractor": "x"}), {"actionRules": {**rules["actionRules"], "enabled": False}}):
        assert _keep({**p, **more})[0] == "decide", more
    # Com o regime arquivístico, uma aprovação também é documento de arquivo.
    assert _keep({**p, **REGIME}) == ("decide", None, ["conservation"])
    # Sem se ler o principal não se sabe se entram emails: não se dá por dispensada.
    assert _keep({**rules, **_queue()}, front=Front("a"))[0] == "unknown"


@pytest.mark.parametrize("half", [{"classes": "single"}, {"classes": "mixed", "years": 5}, {"classes": "single", **{k: v for k, v in CLASS.items() if k != "years"}}])
def test_uma_conservacao_incompleta_nao_esta_feita(half):
    assert _keep({**REGIME, **_queue(conservation=half)})[:2] == ("decide", "invalid")


def test_o_tipo_de_entidade_de_uma_variante():
    q, main = _queue(), _entity("private")
    assert _keep(q, front=Front("a", base=main))[0] == "decide"                                       # Partilhada: o do principal
    assert _keep(q, front=Front("a"))[:2] == ("unknown", "main_not_read")
    assert _keep(q, front=Front("a", separate=True, foreign=None, base=main))[:2] == ("unknown", "front_owner")
    other = Front("a", separate=True, foreign=True, base=main)
    assert _keep(q, front=other)[1] == "compliance.entity_type"                                       # de outro cliente: nunca o do principal
    own = {**main, **_queue(expiry={"months": 24})}
    assert _keep(own, front=other)[:2] == ("todo", "expiry_reference")
    assert _keep({**main, **_queue(expiry={"months": 24, "reference": "email de 28/12"})}, front=other)[0] == "done"
    assert _keep(own, front=Front("a", separate=True, base=main))[0] == "done"


def test_a_pergunta_vai_ao_cliente_sem_sugerir_um_prazo():
    s = next(x for x in mg.get_guide("review_queues")["steps"] if x["key"] == "retention")
    assert s["who"] == "client" and s["after"] == ["compliance.entity_type"] and set(s["essential"]) == {"expiry", "conservation"}
    for lang in ("pt", "en"):
        assert not re.search("[0-9]", s["ask"][lang]), "o cliente escolhe: o pedido não propõe números"


# ── por onde entram os pedidos ───────────────────────────────────────────────

def _sources(profile, **kw):
    return _step("review_queues", "sources", profile, "pedidos", **kw)


def test_uma_fila_sem_entrada_diz_todas_as_formas_de_a_ligar():
    missing = _sources(_queue())["missing"]
    assert {"onIngest", "onCaseDecided", "onQuestionnaire", "onCandidate", "link:ingest_email", "link:chat_ticket"} <= set(missing)
    assert "onCandidate" not in _sources({**_entity("public"), **_queue()})["missing"]                 # numa pública essa entrada não existe


def _forms(use="eligibility", **entry):
    d = {"use_case": use, "questions": [{"key": "nome", "type": "text"}], "review": {"outcomes": [{"key": "ok", "kind": "positive"}]}}
    return {"intake": {"definitions": {"q1": d}}, **_queue(onQuestionnaire=[{"definition": "q1", **entry}])}


ON = {"enabled": True}
BROKEN = [
    (_queue(onCaseDecided=ON), "onCaseDecided", "case_tool_off"),
    ({"tools": {"enabled": ["verify_documents"]}, "reviewQueues": {"outra": {"onCaseDecided": ON}, "pedidos": {"onCaseDecided": ON}}}, "onCaseDecided", "case_twice"),
    (_forms(), "onQuestionnaire", "questionnaire_no_outcome"),
    ({**_forms(outcomes=["ok"]), "intake": {}}, "onQuestionnaire", "questionnaire_definition_missing"),
    (_forms(outcomes=["ok"], answers={"nome": "nome"}), "onQuestionnaire", "questionnaire_team_needed"),
    (_queue(onCandidate=ON), "onCandidate", "candidate_tool_off"),
    ({"tools": {"enabled": ["analyse_cv"]}, **_queue(onCandidate=ON)}, "onCandidate", "candidate_entity_unconfirmed"),
    ({"tools": {"enabled": ["analyse_cv"]}, **_entity("public"), **_queue(onCandidate=ON)}, "onCandidate", "candidate_public_entity"),
    ({"tools": {"enabled": ["analyse_cv"]}, **_entity("private"), **_queue(onCandidate=ON)}, "onCandidate", "candidate_team_needed"),
    ({"tools": {"enabled": ["analyse_cv"]}, **_entity("private"), "team": {"enabled": True, "modules": {"queues": True}}, **_queue(onCandidate=ON)},
     "onCandidate", "candidate_role_needed"),
]


@pytest.mark.parametrize("profile,field,code", BROKEN, ids=[b[2] for b in BROKEN])
def test_uma_entrada_escolhida_que_nao_funciona_diz_qual_e_o_problema(profile, field, code):
    s = _sources(profile)
    assert (s["state"], s["code"], s["missing"]) == ("todo", code, [field]) and code in ORIGIN_CODES
    # Com outra entrada a funcionar a fila recebe pedidos, e o problema continua dito.
    working = {**profile, "voice": {"enabled": True, "queue": "pedidos"}}
    assert (_sources(working)["state"], _sources(working)["code"]) == ("done", code)


def test_uma_entrada_que_funciona_nao_traz_codigo():
    assert "code" not in _sources(_forms(outcomes=["ok"])) and _sources(_forms(outcomes=["ok"]))["state"] == "done"
    assert "code" not in _sources({**_queue(), "voice": {"enabled": True, "queue": "pedidos"}})


def test_todos_os_problemas_das_entradas_estao_na_lista():
    """O Studio escreve uma frase por código: um que falte na lista ficava sem ela."""
    said = set(re.findall(r'say\("([a-z_]+)"', inspect.getsource(QQ))) | set(re.findall(r'return "([a-z_]+)" if question', inspect.getsource(QQ)))
    assert said | {"question_missing"} == set(QQ.CODES) and QQ.BLOCKING <= set(QQ.CODES)
    src = inspect.getsource(QC.problems)
    assert set(QC.CODES) == set(re.findall(r'"(twice|public_entity|entity_unconfirmed|[a-z]+_needed)"', src))
    assert len(ORIGIN_CODES) == len(set(ORIGIN_CODES)) == len(QQ.CODES) + len(QC.CODES) + 3


def test_numa_partilhada_a_fila_herdada_continua_a_ver_se_no_principal():
    base = _queue(onCandidate=ON)
    assert _sources(base, front=Front("a", base=base))["note"] == "main"


# ── a caixa de uma variante ──────────────────────────────────────────────────

BOX = {"id": "cx", "mailbox": "geral@exemplo.pt", "queue": "pedidos", "variant_slug": "Loja"}


FRONTS = {"multiProfile": {"enabled": True, "slugs": ["loja"]}}


def _box(step, owners, **src):
    return _step("ingest", step, {**FRONTS, "ingest": {"sources": [{**BOX, **src}]}}, "cx", front=Front(owners=owners))


def test_a_fila_da_variante_dona_le_se_quando_o_perfil_dela_vem():
    for step in ("mailbox", "extraction"):
        for unread in ({}, {"outra": _queue()}, {"loja": None}):
            assert (_box(step, unread)["state"], _box(step, unread)["code"]) == ("unknown", "queue_in_variant")
    assert _box("mailbox", {"loja": _queue()})["state"] == "done"
    assert _box("mailbox", {"loja": {}})["code"] == "queue_missing"                                    # leu-se, e a fila não existe
    assert _box("extraction", {"loja": _queue()})["state"] == "decide"
    assert _box("extraction", {"loja": _queue(fields=[{"key": "assunto"}])})["note"] == "default"


def test_a_fila_do_principal_com_o_mesmo_nome_nao_serve():
    p = {**FRONTS, "ingest": {"sources": [BOX]}, **_queue()}
    assert _step("ingest", "mailbox", p, "cx", front=Front(owners={"loja": {}}))["code"] == "queue_missing"
    assert _step("ingest", "mailbox", p, "cx")["code"] == "queue_in_variant"


def test_uma_caixa_imap_precisa_da_sua_fila_mesmo_com_uma_rota_que_leva_tudo():
    """O que o IMAP não consegue ler vai sempre para a fila da própria caixa, antes das rotas."""
    p = lambda queues, **src: {"ingest": {"sources": [{"id": "cx", "mailbox": "a@exemplo.pt", "queue": "pedidos", **src}]}, "reviewQueues": queues,          # noqa: E731
                               "channels": {"routes": [{"to": {"module": "doc_verification"}}]}}
    assert _step("ingest", "mailbox", p({}), "cx")["state"] == "done"
    assert _step("ingest", "mailbox", p({}, transport="imap"), "cx")["code"] == "queue_missing"
    assert _step("ingest", "mailbox", p({"pedidos": {}}, transport="imap"), "cx")["state"] == "done"


@pytest.mark.parametrize("mp_block", [{}, {"enabled": False, "slugs": ["loja"]}, {"enabled": True, "slugs": ["outra"]}])
def test_a_caixa_de_uma_variante_que_o_core_nao_serve_nao_esta_feita(mp_block):
    p = {"multiProfile": mp_block, "ingest": {"sources": [BOX]}}
    s = _step("ingest", "mailbox", p, "cx", front=Front(owners={"loja": _queue()}))
    assert (s["state"], s["code"], s["missing"]) == ("todo", "variant_not_served", ["variant_slug"])
    p["multiProfile"] = {"enabled": True, "disabledSlugs": ["loja"]}                                   # desativada: o core lê-lhe a caixa na mesma
    assert _step("ingest", "mailbox", p, "cx", front=Front(owners={"loja": _queue()}))["state"] == "done"


def test_a_ligacao_de_cada_caixa_tem_o_seu_facto():
    p = {"ingest": {"sources": [{**BOX, "id": "a"}, {**BOX, "id": "b"}, {**BOX, "id": "c"}]}}
    facts = {"ingest.connection:a": True, "ingest.connection:b": False}
    states = {i: _step("ingest", "connection", p, i, facts=facts) for i in "abc"}
    assert [states[i]["state"] for i in "abc"] == ["done", "todo", "unknown"] and states["b"]["code"] == "connection_failed"


def test_uma_rota_que_leva_todos_os_emails_dispensa_a_fila_da_caixa():
    """A caixa entrega na Verificação Documental: a fila com o nome dela não existe nem faz falta."""
    to_cases = {"inputs": ["cx"], "to": {"module": "doc_verification"}}
    look = lambda route, step, owners, **src: _step("ingest", step, {**FRONTS, "ingest": {"sources": [{**BOX, "queue": "", **src}]},          # noqa: E731
                                                                     "channels": {"routes": [route]}}, "cx", front=Front(owners=owners))
    for owners in ({"loja": {}}, {}):                                                                  # nem é preciso ler a variante
        assert look(to_cases, "mailbox", owners)["state"] == "done" and look(to_cases, "extraction", owners)["note"] == "default"
    some = {**to_cases, "when": {"any": [{"field": "subject"}]}}                                       # só alguns: os outros vão para a fila
    assert look(some, "mailbox", {"loja": {}})["code"] == "queue_missing" and look({**to_cases, "enabled": False}, "mailbox", {"loja": {}})["state"] == "todo"
    other = {"inputs": ["cx"], "to": {"module": "queue", "queue": "outra"}}
    assert look(other, "mailbox", {"loja": {"reviewQueues": {"outra": {}}}})["state"] == "done"
    assert look(other, "mailbox", {"loja": _queue()}, queue="pedidos")["code"] == "queue_missing"      # a da rota é que tem de existir
    assert look(other, "extraction", {"loja": {"reviewQueues": {"outra": {"fields": [{"key": "a"}]}}}})["note"] == "default"


# ── gravar noutro sistema ────────────────────────────────────────────────────

def _erp(servers, **mcp):
    ov = {"server": "erp", "tool": "criar"}
    s = _step("review_queues", "erp", {"mcp": {"enabled": True, "servers": servers, **mcp}, **_queue(onValidate=ov)}, "pedidos")
    return s["state"], s.get("code")


def test_a_gravacao_so_esta_feita_com_o_servidor_ligado():
    on = {"name": "erp", "url": "https://erp.example.com/mcp"}
    assert _erp([on]) == ("done", None)
    assert _erp([{**on, "enabled": False}]) == ("todo", "erp_server_off")
    assert _erp([on], enabled=False) == ("todo", "erp_server_off")
    assert _erp([{**on, "auth": {"type": "oauth2", "per_user": True}}]) == ("todo", "erp_server_per_user")
    assert _erp([{**on, "auth": {"type": "bearer", "per_user": True}}])[0] == "done"            # só o `oauth2` o usa
    assert _erp([{**on, "name": "outro"}]) == ("todo", "erp_server_unknown")


def test_uma_gravacao_comecada_sem_servidor_conta_como_falta():
    """Antes o passo desaparecia, e a página dava a fila como completa."""
    s = _step("review_queues", "erp", _queue(onValidate={"mapping": {"items": "payload.artigos"}}), "pedidos")
    assert (s["state"], s["code"], s["missing"]) == ("todo", "erp_no_server", ["onValidate.server"])
