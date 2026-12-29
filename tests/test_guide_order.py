"""Por que ordem se configura e quem trata de cada passo (`guide_order.py`, v0.1.237): o ecrã «O que falta» do Studio e o agente
leem daqui."""

import copy
import json
from importlib import resources

import pytest

from genesis_profile_schema import guide_order as go
from genesis_profile_schema import module_guides as mg
from genesis_profile_schema.module_progress import Front, evaluate_module


def _raw(module):
    folder = resources.files("genesis_profile_schema").joinpath("module_guides")
    return json.loads(folder.joinpath(f"{module}.json").read_text(encoding="utf-8"))


def _step(doc, key):
    return next(s for s in doc["steps"] if s["key"] == key)


def _refs():
    return {f"{g['module']}.{s['key']}": s for g in mg.list_guides() for s in g["steps"]}


def test_todo_o_passo_essencial_diz_quem_o_trata():
    for ref, s in _refs().items():
        if (s["level"] == "essential" and s["kind"] != "review") or s.get("decision"):
            assert s["who"] in go.WHO, ref


def test_o_que_nao_e_da_genesis_e_pode_faltar_tem_pedido_nas_duas_linguas():
    for ref, s in _refs().items():
        done = s.get("done") or {}
        if s["level"] == "essential" and s.get("who") in ("client", "client_it") and not (done.get("default_ok") or done.get("follows")):
            assert s["ask"]["pt"].strip() and s["ask"]["en"].strip(), ref


def test_um_pedido_nao_leva_nomes_nossos_nem_pede_segredos():
    """Quem recebe não conhece o Studio, o perfil nem os nomes internos."""
    ours = ("Studio", "GAIBO", "perfil", "profile", "tab ", "MCP", "Genesis", "core", "Key Vault", "slug", "«", "“", "\"")          # as aspas são de quem cita o pedido noutro
    for ref, s in _refs().items():
        for ask in [s.get("ask") or {}, *(s.get("ask_for") or {}).values()]:
            assert not [w for w in ours for text in ask.values() if w in text], ref
    for bad in ("a palavra-passe da caixa", "as palavras passe", "a senha", "as credenciais", "the client secret", "a cadeia de ligação",
                "the connection string", "uma chave de acesso", "o token"):
        with pytest.raises(ValueError, match="pede um segredo"):
            go.check_ask({"pt": f"Envie-nos {bad}.", "en": "x"})


def test_o_pedido_afinado_e_do_que_o_passo_pode_dizer():
    """`ask_for` responde por um código ou por um campo que a regra do passo dá mesmo: uma chave com gralha nunca se usava."""
    from pathlib import Path
    src = "".join(p.read_text(encoding="utf-8") for p in (Path(mg.__file__).parent / "module_progress").rglob("*.py"))
    found = {(ref, k) for ref, s in _refs().items() for k in s.get("ask_for") or {}}
    assert {("ingest.connection", "connection_failed"), ("review_queues.retention", "expiry_reference"), ("review_queues.retention", "expiry"), ("review_queues.retention", "conservation")} <= found
    assert not [k for _ref, k in found if f'"{k}"' not in src]


def test_as_areas_seguem_a_ordem_e_as_filas_vem_antes_das_caixas():
    guides = mg.list_guides()
    seen = [g["area"] for g in guides]
    assert [a for i, a in enumerate(seen) if i == 0 or seen[i - 1] != a] == list(go.AREA_KEYS)
    order = [g["module"] for g in guides]
    assert order.index("review_queues") < order.index("ingest") < order.index("channels")
    for a in go.GUIDE_AREAS:
        assert set(a["title"]) == set(a["hint"]) == {"pt", "en"}


@pytest.mark.parametrize("module,key,change,match", [
    ("auth", "mode", lambda s: s.pop("who"), "quem o trata"),
    ("auth", "mode", lambda s: s.pop("ask"), "texto do pedido"),
    ("auth", "publish", lambda s: s.update(ask={"pt": "a", "en": "b"}), "pedido ao cliente"),
    ("auth", "publish", lambda s: s.update(ask_for={"x": {"pt": "a", "en": "b"}}), "precisa do `ask`"),
    ("auth", "app", lambda s: s.update(after=["auth"]), "módulo.passo"),
    ("auth", "app", lambda s: s.update(after=["auth.mode", "auth.mode"]), "repetições"),
])
def test_um_percurso_incompleto_nao_carrega(module, key, change, match):
    doc = _raw(module)
    change(_step(doc, key))
    with pytest.raises(ValueError, match=match):
        mg._check(doc, f"{module}.json")


def _docs():
    return copy.deepcopy(mg.list_guides())


def test_o_que_vem_antes_existe_e_nao_anda_em_roda():
    docs = _docs()
    auth = next(d for d in docs if d["module"] == "auth")
    _step(auth, "mode")["after"] = ["auth.nada"]
    with pytest.raises(ValueError, match="não existem"):
        go.check_guides(docs)
    _step(auth, "mode")["after"] = ["auth.publish"]
    with pytest.raises(ValueError, match="em roda"):
        go.check_guides(docs)


def test_a_ordem_tem_de_seguir_as_areas():
    docs = _docs()
    next(d for d in docs if d["module"] == "ingest")["order"] = 11
    with pytest.raises(ValueError, match="ordem das áreas"):
        go.check_guides(docs)
    docs = _docs()
    docs[1]["order"] = docs[0]["order"]
    with pytest.raises(ValueError, match="mesma `order`"):
        go.check_guides(docs)


# ── os dois factos novos ─────────────────────────────────────────────────────

def _state(module, key, profile, front=None, facts=None):
    s = _step(evaluate_module(module, profile, front=front, facts=facts), key)
    return s["state"], s.get("code")


def test_o_indice_do_servidor_vale_sem_nenhum_no_perfil():
    p = {"tools": {"enabled": ["search_knowledge_base"]}}
    assert _state("retrieval", "indexes", p) == ("unknown", "server_index")
    assert _state("retrieval", "indexes", p, facts={"server_index": True}) == ("done", "index_on_server")
    assert _state("retrieval", "indexes", p, facts={"server_index": False}) == ("todo", "no_index")
    shared = Front("a", base=p)
    assert _state("retrieval", "indexes", p, shared, {"server_index": True})[0] == "done"


def test_uma_separada_nunca_vale_se_do_indice_do_servidor():
    p = {"tools": {"enabled": ["search_knowledge_base"]}, "variantMode": "separate"}
    assert _state("retrieval", "indexes", p, Front("b", separate=True, base={}), {"server_index": True})[0] == "todo"


def test_a_rota_do_telefone_confirmada_tira_a_nota():
    p = {"voice": {"enabled": True, "deployment": "gpt-realtime"}}
    assert _state("voice", "phone", p) == ("done", "number_not_seen")
    assert _state("voice", "phone", p, facts={"voice.route": True}) == ("done", None)
    assert _state("voice", "phone", {"voice": {"enabled": True}}, facts={"voice.route": True})[0] == "todo"
