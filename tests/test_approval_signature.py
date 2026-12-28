"""Aprovação confirmada com chave de acesso (v0.1.229): modos, instrução do cliente, textos e cadeia v6."""
import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from genesis_profile_schema import action_ledger as al
from genesis_profile_schema import action_rules as ar
from genesis_profile_schema import approval_signature as S
from genesis_profile_schema.client_profile_schema import ClientProfileSchema
from genesis_profile_schema.exposure import EXPOSURE

ROOT = Path(S.__file__).parent
SHA = ("659b075d737ca2f475483c7604f2e79e1407985033707f71a8dbb4b8eaf0d659",
       "fe446ed2910379bccb33cdf842c198398e12aaf9b8888d122203049f899adeaf")
V4_HASH = "a15595d67df04b8fdabfcb1844cc28288af63dd71d858578fc3904f94ccb6527"
V5_HASH = "f04d6a5a72ba86dc8105930ddfe2f9d633674d9d62fca43b379736a5b03815cc"
INSTRUCTION = {"given_by": "Ana", "role": "Diretora", "date": "2026-12-24", "text_version": S.TEXT_VERSION,
               "reference": "email de 24 Dez", "mode": "required"}


def _profile(signed=None, rule=None, ledger=True):
    rules = [{"id": "r1", "action": "erp.create", "mode": "approve", "approval": {"queue": "ap", "roles": ["A"], **(rule or {})}}]
    return {"actionLedger": {"enabled": ledger},
            "actionRules": {"enabled": True, "rules": rules, **({"signed_approval": signed} if signed is not None else {})}}


def _codes(p, **kw):
    return [x["code"] for x in S.problems(p, **kw)]


def test_sem_o_bloco_nada_muda():
    p = _profile()
    assert S.approval_signature_mode(p["actionRules"], "r1") == "off" and S.modes_in_use(p["actionRules"]) == []
    assert S.problems(p) == [] and S.problems({}) == [] and S.problems(None) == []
    assert S.approval_signature_mode(None) == "off"
    dumped = ClientProfileSchema.model_validate({"client_id": "x", "actionRules": {"enabled": True}}).model_dump()
    assert dumped["actionRules"]["signed_approval"] is None


@pytest.mark.parametrize("block,rule,want", [
    ({"mode": "optional"}, None, "optional"), ({"mode": "required"}, None, "required"),
    ({"mode": "required"}, {"signature": "off"}, "off"), ({"mode": "off"}, {"signature": "required"}, "required"),
    ({"mode": None}, None, "off"), ({}, None, "off"),
    ({"mode": "Obrigatória"}, None, "required"), ("x", None, "required"), (None, {"signature": 3}, "required"),
])
def test_modo_que_vale(block, rule, want):
    b = _profile(block, rule)["actionRules"]
    assert S.approval_signature_mode(b, "r1") == want


def test_um_pedido_de_uma_regra_que_nao_e_do_cliente_segue_o_bloco():
    b = _profile({"mode": "optional"}, {"signature": "required"})["actionRules"]
    assert S.approval_signature_mode(b, "pkg:genesis/x@1") == "optional"
    assert S.modes_in_use(b) == ["optional", "required"]


def test_ligar_pede_registo_e_instrucao():
    ok = {"mode": "optional", "instruction": INSTRUCTION}
    assert _codes(_profile(ok)) == []
    assert _codes(_profile(ok, ledger=False)) == [S.WITHOUT_LEDGER]
    assert _codes(_profile({"mode": "optional"})) == [S.INSTRUCTION_MISSING]
    assert _codes(_profile({**ok, "instruction": {**INSTRUCTION, "text_version": "2020-01-01"}})) == [S.INSTRUCTION_OUTDATED]
    assert _codes(_profile({**ok, "instruction": {**INSTRUCTION, "date": "2027-02-01"}}), today="2026-12-24") == [S.INSTRUCTION_IN_FUTURE]
    high = {**_profile(ok, ledger=False), "compliance": {"high_risk": {"enabled": True}}}
    assert _codes(high) == []                                    # alto risco regista sempre


def test_obrigatoria_pede_justificacao_em_cada_sitio():
    base = {"mode": "required", "instruction": INSTRUCTION}
    assert _codes(_profile(base)) == [S.REQUIRED_WITHOUT_REASON]
    assert _codes(_profile({**base, "required_reason": "Política interna"})) == []
    off = {"mode": "off", "instruction": INSTRUCTION}
    assert S.problems(_profile(off, {"signature": "required"})) == [{"rule_id": "r1", "code": S.REQUIRED_WITHOUT_REASON}]
    assert _codes(_profile(off, {"signature": "required", "signature_reason": "Pagamentos"})) == []


def test_a_camada_de_uma_partilhada_confere_se_fundida_com_o_principal():
    main = _profile({"mode": "off", "instruction": INSTRUCTION, "required_reason": "Política interna"})
    layer = {"actionRules": {"signed_approval": {"mode": "required"}}}
    assert _codes(layer, layer=True, base=main) == []                        # herda a instrução, a justificação e o registo
    assert _codes(layer, layer=True, base=_profile()) == [S.REQUIRED_WITHOUT_REASON, S.INSTRUCTION_MISSING]
    assert _codes(layer, layer=True, base={**main, "actionLedger": {"enabled": False}}) == [S.WITHOUT_LEDGER]
    assert _codes(layer, layer=True) == [S.LAYER_UNVERIFIED]                  # sem o principal, diz-se
    assert _codes({"actionRules": {"rules": []}}, layer=True) == []           # a camada não fala disto
    assert _codes(_profile({"mode": "x"}), layer=True, base=main) == [S.INVALID_MODE]


def test_a_camada_que_so_mexe_no_papel_tambem_se_confere():
    main = _profile({"mode": "required", "instruction": INSTRUCTION, "required_reason": "Política"})
    for sa, code in (({"instruction": {**INSTRUCTION, "mode": "optional"}}, S.INSTRUCTION_OTHER_MODE),
                     ({"instruction": {"text_version": "2020-01-01"}}, S.INSTRUCTION_OUTDATED), ({"required_reason": ""}, S.REQUIRED_WITHOUT_REASON)):
        layer = {"actionRules": {"signed_approval": sa}}
        assert _codes(layer, layer=True) == [S.LAYER_UNVERIFIED] and _codes(layer, layer=True, base=main) == [code]
    assert _codes({"actionRules": {"signed_approval": {"mode": None, "instruction": None}}}, layer=True) == []


def test_a_lista_da_variante_nao_deixa_cair_a_confirmacao_do_principal():
    main = _profile({"mode": "off", "instruction": INSTRUCTION}, {"signature": "required", "signature_reason": "Pagamentos"})
    layer = {"actionRules": {"rules": [{"id": "r1", "action": "erp.create", "mode": "approve", "approval": {"queue": "ap"}}],
                             "signed_approval": {"mode": "off"}}}
    assert S.problems(layer, layer=True, base=main) == [{"rule_id": "r1", "code": S.WEAKER_THAN_MAIN}]
    silent = {"actionRules": {"rules": layer["actionRules"]["rules"]}}         # sem uma palavra sobre isto na camada
    assert S.problems(silent, layer=True, base=main) == [{"rule_id": "r1", "code": S.WEAKER_THAN_MAIN}]
    assert S.problems(silent, layer=True, base=main, separate=True) == S.problems(silent, layer=True) == []
    layer["actionRules"]["rules"][0]["approval"]["signature"] = "off"          # escolhido
    assert S.problems(layer, layer=True, base=main) == []


def test_uma_separada_nao_herda_a_instrucao():
    main = _profile({"mode": "required", "instruction": INSTRUCTION, "required_reason": "Política"})
    layer = {"actionRules": {"signed_approval": {"mode": "optional"}}}
    assert _codes(layer, layer=True, base=main, separate=True) == [S.INSTRUCTION_MISSING]
    assert [p["code"] for p in ar.action_rules_problems(layer, layer_slug="loja", layer_base=main, layer_separate=True)] == [S.INSTRUCTION_MISSING]
    assert [p["code"] for p in ar.action_rules_problems(layer, layer_slug="loja", layer_base=main)] == []


def test_uma_camada_gravada_pelo_schema_nunca_tapa_o_principal():
    """`null` herda; um `off`/`false` por omissão desligava, na variante, o que o principal exige."""
    for sent in ({"refuse_synced": True}, {"mode": "required"}, {}):
        out = ClientProfileSchema.model_validate({"client_id": "x", "actionRules": {"signed_approval": sent}}).to_blob_dict()
        got = out["actionRules"]["signed_approval"]
        assert {k: v for k, v in got.items() if v is not None} == sent


def test_duas_regras_da_mesma_acao_e_ids_repetidos():
    p = _profile({"mode": "off"})
    p["actionRules"]["rules"] = [{"id": "a", "approval": {}}, {"id": "b", "approval": {"signature": "required"}},
                                 {"id": "a", "approval": {"signature": "optional"}}, {"approval": {"signature": "required"}}]
    b = p["actionRules"]
    assert [S.rule_signature_mode(b, r) for r in b["rules"]] == ["off", "required", "optional", "required"]
    assert S.approval_signature_mode(b, "a") == "optional" and S.approval_signature_mode(b, "") == "required"
    assert S.approval_signature_mode(b, "outra") == "off"


def test_a_instrucao_diz_para_que_modo_foi_dada():
    ok = {"mode": "required", "required_reason": "Política"}
    assert _codes(_profile({**ok, "instruction": {**INSTRUCTION, "mode": "optional"}})) == [S.INSTRUCTION_OTHER_MODE]
    assert _codes(_profile({"mode": "optional", "instruction": {**INSTRUCTION, "mode": "optional"}})) == []
    assert _codes(_profile({"mode": "optional", "instruction": {k: v for k, v in INSTRUCTION.items() if k != "mode"}})) == [S.INSTRUCTION_OTHER_MODE]


def test_recusar_sincronizaveis_nao_falha_aberto():
    for raw, want in ((None, False), (False, False), (True, True), ("true", True), (1, True)):
        assert S.refuses_synced({"signed_approval": {"refuse_synced": raw}}) is want


def test_sem_regras_tambem_se_confere():
    for rules in ({}, {"rules": None}):
        found = ar.action_rules_problems({"actionRules": {"enabled": True, "signed_approval": {"mode": "required"}, **rules}})
        assert {p["code"] for p in found} == {S.REQUIRED_WITHOUT_REASON, S.INSTRUCTION_MISSING, S.WITHOUT_LEDGER}


def test_a_data_da_instrucao_confere_se_no_validador_das_regras():
    late = _profile({"mode": "optional", "instruction": {**INSTRUCTION, "date": "2099-01-01"}})
    assert S.INSTRUCTION_IN_FUTURE in [p["code"] for p in ar.action_rules_problems(late)]


def test_um_perfil_antigo_vai_e_volta_sem_a_opcao():
    out = ClientProfileSchema.model_validate({"client_id": "x", **_profile()}).to_blob_dict()["actionRules"]
    assert out["signed_approval"] is None and out["rules"][0]["approval"]["signature"] is None
    assert S.modes_in_use(out) == [] and S.problems({"actionRules": out}) == []


def test_o_validador_das_regras_recusa_e_nunca_diz_valores():
    out = ar.action_rules_problems(_profile({"mode": "required", "required_reason": " "}))
    mine = [p for p in out if p["code"] in S.CODES]
    assert {p["code"] for p in mine} == {S.REQUIRED_WITHOUT_REASON, S.INSTRUCTION_MISSING}
    assert all(p["severity"] == ar.ERROR for p in mine)


def test_formas_erradas_nao_gravam():
    for bad in ({"mode": "sim"}, {"refuse_synced": "sim"}, {"instruction": {"nome": "x"}}, {"required_reason": "x" * 501}):
        with pytest.raises(ValidationError):
            ClientProfileSchema.model_validate({"client_id": "x", "actionRules": {"signed_approval": bad}})
    with pytest.raises(ValidationError):
        ClientProfileSchema.model_validate({"client_id": "x", "actionRules": {"rules": [{"approval": {"signature": "sim"}}]}})


def test_o_cliente_ve_o_modo_e_nunca_o_escreve():
    mine = {k: v for k, v in EXPOSURE.items() if "signed_approval" in k or k.startswith("actionRules.rules.approval.signature")}
    assert len(mine) == 11 and set(mine.values()) == {"client_read", "internal"}


def test_o_texto_da_instrucao_nao_muda_sem_versao_nova():
    assert (S.text_sha256("pt"), S.text_sha256("en")) == SHA, "mudaste o texto: nova TEXT_VERSION (e ACCEPTED_VERSIONS) e novo hash"


def test_nenhum_texto_promete_mais_do_que_e():
    texts = list(S.INSTRUCTION_TEXT.values())
    for loc in ("pt-PT", "en-GB"):
        ui = json.loads((ROOT / "ui_text" / f"{loc}.json").read_text(encoding="utf-8"))["fields"]
        texts.append(json.dumps({k: v for k, v in ui.items() if k.startswith("actionRules.")}, ensure_ascii=False))
    guide = json.loads((ROOT / "module_guides" / "action_rules.json").read_text(encoding="utf-8"))
    texts.append(json.dumps(guide, ensure_ascii=False))
    assert [S.forbidden_claims(t) for t in texts] == [[]] * len(texts)


@pytest.mark.parametrize("text,bad", [
    ("Assinatura digital", True), ("assinatura eletrónica qualificada", True), ("assinatura eletrónica não qualificada", False),
    ("a qualified signature", True), ("non-qualified electronic signature", False), ("tem valor legal", True),
    ("It is legally binding", True), ("confirmada com chave de acesso", False), ("eIDAS compliant", True),
    ("não substitui uma assinatura qualificada", True), ("prova quem aprovou", True),
    ("assinaturas digitais", True), ("assinada digitalmente", True), ("digitally signed", True), ("assinaturas qualificadas", True),
    ("conforme o eIDAS", True), ("cumpre o AI Act", True), ("não substitui a assinatura do ato", False),
])
def test_palavras_proibidas(text, bad):
    assert bool(S.forbidden_claims(text)) is bad


def test_cadeia_v6_so_nas_entradas_com_assinatura():
    base = {f: None for f in al.CHAIN_FIELDS_V5}
    v5 = {**base, "seq": 1, "chain_v": al.CHAIN_V}
    assert al.CHAIN_V == 5 and al.CHAIN_V_SIGNED == 6
    glued = {**v5, "prev_hash": al.GENESIS_HASH, "hash": al.entry_hash(al.GENESIS_HASH, v5), "approval_digest": "x"}
    assert al.uncovered_approval(glued) and al.verify_chain([glued])["reason"] == "hash_mismatch"      # colada numa v5
    v6 = {**base, "seq": 2, "chain_v": 6, "approval_digest": "a" * 64}
    e1 = {**v5, "prev_hash": al.GENESIS_HASH, "hash": al.entry_hash(al.GENESIS_HASH, v5)}
    e2 = {**v6, "prev_hash": e1["hash"], "hash": al.entry_hash(e1["hash"], v6)}
    assert al.verify_chain([e1, e2])["ok"]
    assert al.verify_chain([e1, {**e2, "approval_digest": "b" * 64}])["reason"] == "hash_mismatch"
    assert al.verify_chain([e1, {**e2, "chain_v": 5}])["reason"] == "hash_mismatch"
    # Valores fixos: uma mudança nos campos de uma versão antiga partia a verificação do que já está gravado.
    assert al.entry_hash(al.GENESIS_HASH, {**v5, "chain_v": 4}) == V4_HASH and e1["hash"] == V5_HASH
    assert "approval_digest" in al.CHAIN_FIELDS_ALL and {"approval", "approval_shown"} <= set(al.ERASABLE_FIELDS)
    assert al.EVENTS[15:17] == ("approval_key_added", "approval_key_removed")      # a ordem nunca muda: só cresce no fim
