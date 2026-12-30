"""«O que falta» responde como o core (v0.1.244): os casos de `genesis_profile_schema/shared_cases` contra o `module_progress`. O core corre os
MESMOS casos, do pacote que instala, contra as funções dele (`tests/test_schema_shared_cases.py` lá)."""
import ast
import json
import re
from pathlib import Path

import pytest

from genesis_profile_schema import module_progress as mp, shared_cases as SC
from genesis_profile_schema.module_progress import Front, evaluate_module, mailboxes as MB
from genesis_profile_schema.module_progress.cases import queues_of_source
from genesis_profile_schema.module_progress.checks import assistant, connections, documents, requests as RQ
from genesis_profile_schema.module_progress.links import rule_in_front
from genesis_profile_schema.module_progress.model import Ctx

CASES = SC.load()
ROOT = Path(mp.__file__).parent


def each(section):
    return pytest.mark.parametrize("case", CASES[section], ids=lambda c: c["name"])


def _step(module, step, profile, item, front=Front()):
    got = evaluate_module(module, profile, front=front)
    row = next(i for i in got["items"] if i["item"] == item)
    return next(s for s in row["steps"] if s["key"] == step)


@each("served")
def test_a_caixa_de_uma_variante(case):
    assert MB._front_known({"multiProfile": case["multiProfile"]}, case["slug"].strip().lower()) is case["expect"]


@each("source_queues")
def test_as_filas_de_uma_caixa(case):
    assert list(dict.fromkeys(queues_of_source(case["source"]))) == case["expect"]


@each("ingest_channels")
def test_por_onde_a_fila_aceita_ficheiros(case):
    assert MB.on_ingest_channels({"onIngest": case["on_ingest"]}) == case["expect"]


@each("routes")
def test_para_onde_vai_um_email_qualquer(case):
    """Um email a que nenhuma condição serve: só uma rota sem condições o apanha."""
    fronts = {"multiProfile": {"enabled": True, "slugs": ["loja"]}}
    src = {"mailbox": "a@exemplo.pt", **case["source"]}
    caught = MB._entries({**fronts, "channels": case["channels"], "ingest": {"sources": [src]}}).caught.get(src["id"])
    assert (dict(zip(("module", "queue"), caught)) if caught else None) == case["expect"]


@each("case_queue")
def test_a_fila_dos_casos_decididos(case):
    assert RQ._case_queue(Ctx(module="review_queues", step="sources", profile={"reviewQueues": case["reviewQueues"]})) == case["expect"]


@each("erp_writes")
def test_a_fila_grava_mesmo_noutro_sistema(case):
    profile = {"mcp": {"enabled": True, "servers": [{"name": "erp", "url": "https://erp.example.com/mcp"}]}, "reviewQueues": {"a": case["queue"]}}
    assert (_step("review_queues", "erp", profile, "a")["state"] == "done") is case["expect"]


@each("email_data")
def test_o_que_se_le_de_um_email(case):
    src = {"id": "cx", "mailbox": "a@exemplo.pt", "queue": "pedidos", **({"extraction": case["extraction"]} if case["extraction"] else {})}
    assert _step("ingest", "extraction", {"ingest": {"sources": [src]}, "reviewQueues": {"pedidos": case["queue"]}}, "cx")["state"] == case["state"]
    assert not (case["own"] and case["state"] == "decide"), "o core lê os dados da fila: não há nada a decidir"


def kept_profile(case):
    kind = {"compliance": {"subject_regime": {"controller_type": case["entity"], **case.get("subject", {})}}} if case["entity"] else {}
    regime = {"intake": {"archival_regime": "public_administration"}} if case["regime"] else {}
    return {**kind, **regime, "reviewQueues": {"pedidos": case["queue"]}}


@each("kept_requests")
def test_durante_quanto_tempo_se_guardam_os_pedidos(case):
    front = Front("loja", separate=True, foreign=True, base={}) if case.get("foreign") else Front()
    assert _step("review_queues", "retention", kept_profile(case), "pedidos", front)["state"] == case["state"]
    # «Feito» é só o que o core conta mesmo. Numa frente de outro cliente desativada a decisão está tomada; o prazo espera que ela volte.
    assert (case["state"] == "done") is bool(case["months"] or case["schedule"] or case.get("off"))


@each("rule_fronts")
def test_a_regra_vale_nesta_frente(case):
    assert rule_in_front({"variants": case["variants"]}, Front(case["slug"])) is case["expect"]


@each("capture")
def test_a_captura_grava(case):
    p = {"tools": {"enabled": ["record_contact_details"], "config": {"record_contact_details": case["config"]}}}
    assert RQ._captures(Ctx(module="capture", step="fields", profile=p)) is case["expect"]


@each("rights_channel")
def test_o_canal_dos_titulares(case):
    assert assistant.channel_ok(case["value"]) is case["expect"]


@each("rights_contact")
def test_a_quem_se_pedem_os_dados(case):
    got = assistant.compliance_data_subject(Ctx(module="compliance", step="data_subject", profile=case["profile"]))
    bad = {m.rsplit(".", 1)[1] for m in got.missing or ()}
    assert ("controller_name" not in bad, "request_channel" not in bad) == (case["controller"], case["channel"])


@each("login")
def test_o_login_que_vale(case):
    from genesis_profile_schema.module_progress.login import login_problem
    assert login_problem(case["profile"]) == case["expect"]


@each("login_mode")
def test_o_login_obrigatorio(case):
    from genesis_profile_schema.module_progress.links import login_mode
    p = {"frontend": {"auth": {"mode": case["mode"]}}, "team": {"enabled": True, "entry": "team" if case["team_only"] else "any"}}
    front = Front("loja", separate=True, base=p) if case["separate"] else Front()
    got = login_mode(Ctx(module="auth", step="mode", profile=p, front=front, facts={"server_auth_mode": case["server"]}))
    assert (got == "required") is case["required"]


@each("server_login")
def test_o_login_definido_no_servidor(case):
    from genesis_profile_schema.module_progress import login
    assert login._env_may_serve(case["auth"]) is case["serves"]


@each("widget_secret")
def test_o_nome_do_segredo_do_widget(case):
    from genesis_profile_schema.module_progress import login
    assert login.widget_secret_ok(case["value"]) is case["expect"]


@each("server_scheme")
def test_o_endereco_de_um_servidor(case):
    assert (connections._address(case["url"]) == "https") is case["expect"]


@each("separate_front")
def test_uma_separada_nao_usa_nada_do_principal(case):
    front = Front("loja", separate=True, foreign=False, base=case["base"])
    codes = {s.get("code") for m in ("retrieval", "mcp") for s in evaluate_module(m, {"tools": {"enabled": ["search_knowledge_base"]}, **case["variant"]}, front=front)["steps"]}
    want = {"separate_uses_base_index": "index_of_main", "separate_uses_base_mcp": "server_of_main", "separate_uses_base_mcp_secret": "server_of_main"}
    assert codes & {"index_of_main", "server_of_main"} == ({want[case["problem"]]} if case["problem"] else set())


@each("who_presides")
def test_quem_preside(case):
    assert documents.has_chair(case["minutes"]) is case["expect"]


@each("candidate_contact")
def test_o_contacto_para_os_candidatos(case):
    p = {"tools": {"config": {"analyse_cv": {"candidate_notice": {"company": "Exemplo", "contact": case["value"]}}}}}
    assert (documents.cv_notices(Ctx(module="cv_screening", step="notices", profile=p)).state == "done") is case["expect"]


@each("server_address")
def test_o_mesmo_servidor(case):
    assert (connections._target(case["a"]) == connections._target(case["b"])) is case["same"]


@each("person_name")
def test_a_mesma_pessoa(case):
    assert (documents._key(case["a"]) == documents._key(case["b"])) is case["same"]


# ── nenhuma regra repetida fica sem casos ────────────────────────────────────

_NAMES_CORE = re.compile(r"\bcore\b")


def _mentions():
    """`ficheiro:função` de cada sítio do `module_progress` que fala do core, com as linhas, e todas as funções que há."""
    out, every = {}, set()
    for path in sorted(ROOT.rglob("*.py")):
        text = path.read_text(encoding="utf-8")
        body = ast.parse(text).body
        spans = [(n.lineno, n.end_lineno, n.name) for n in body if isinstance(n, (ast.FunctionDef, ast.ClassDef))]
        # Uma constante conta com o comentário de cima: «#: a mesma do core» diz respeito à linha seguinte.
        first = max([n.end_lineno for n in body if isinstance(n, (ast.Import, ast.ImportFrom))], default=0) + 1
        for n in body:
            if isinstance(n, (ast.Assign, ast.AnnAssign)):
                target = n.targets[0] if isinstance(n, ast.Assign) else n.target
                if isinstance(target, ast.Name):
                    before = max([m.end_lineno for m in body if m.end_lineno < n.lineno], default=0) + 1
                    spans.append((max(before, first), n.end_lineno, target.id))
        rel = path.relative_to(ROOT).as_posix()
        every |= {f"{rel}:<module>", *(f"{rel}:{n}" for _a, _b, n in spans)}
        for i, line in enumerate(text.splitlines(), 1):
            if _NAMES_CORE.search(line):
                name = next((n for a, b, n in spans if a <= i <= b), "<module>")
                out.setdefault(f"{rel}:{name}", []).append(i)
    return out, every


def test_uma_regra_do_core_repetida_tem_casos_partilhados():
    found, every = _mentions()
    assert set(found) - set(SC.MIRRORS) == set(), "regra do core repetida sem entrada em `shared_cases.MIRRORS`: juntar casos, ou escrever a razão"
    assert set(SC.MIRRORS) - every == set(), "entrada a mais em `shared_cases.MIRRORS`: a regra já não existe com esse nome"
    sections = {v for v in SC.MIRRORS.values() if not v.startswith("sem casos: ")}
    assert sections <= set(CASES) and set(CASES) == sections, "secção sem regra, ou regra sem secção"
    assert all(len(v) > 40 for v in SC.MIRRORS.values() if v.startswith("sem casos: "))


def test_os_casos_vao_no_pacote():
    """O core lê-os do pacote instalado: fora dele, o teste de lá não corria."""
    text = (ROOT.parents[1] / "pyproject.toml").read_text(encoding="utf-8")
    assert '"shared_cases/*.json"' in text and '"genesis_profile_schema.shared_cases"' in text
    assert SC.load() is not SC.load() and all(CASES.values())


def test_o_repositorio_e_publico_nenhum_identificador_real():
    """Os identificadores e os domínios destes ficheiros são inventados: um novo entra na lista."""
    made_up = re.compile(r"(?i)^(?:([0-9a-f])\1{7}-|0b1c2d3e-|11111111-|aaaaaaaa-|550e8400-e29b-41d4-a716-446655440000$)")
    root = ROOT.parents[1]
    files = [f for d in ("genesis_profile_schema", "tests") for f in (root / d).rglob("*") if f.suffix in (".py", ".json", ".md")]
    found = {g for f in files for g in re.findall(r"(?i)\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b", f.read_text(encoding="utf-8"))}
    assert {g for g in found if not made_up.match(g)} == set()
    # Qualquer domínio dos casos, com ou sem `https://`, em maiúsculas ou não.
    domains = {d.lower() for d in re.findall(r"(?i)\b(?:[a-z0-9-]+\.)+(?:pt|com|net|org|eu|io|ai|es|fr|br|uk)\b", json.dumps(CASES))}
    ours = r"(?:^|\.)(?:exemplo\.pt|empresa\.pt|exemplo\.ciamlogin\.com|login\.microsoftonline\.com|sts\.windows\.net|contoso\.com|contoso\.onmicrosoft\.com|example\.(?:com|org))$"
    assert domains and {d for d in domains if not re.search(ours, d)} == set()
