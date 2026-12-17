"""`tools.config.verify_documents.bid_documents` (v0.1.216, 17 Dez 2026): os modelos dos documentos da proposta."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema.tool_doc_verification import ProfileToolDocVerificationConfig
from genesis_profile_schema.tool_doc_verification_bid import BID_COMPANY_KINDS

SHA = "a" * 64


def _cfg(**bid):
    return ProfileToolDocVerificationConfig.model_validate({"bid_documents": bid})


def test_sem_bloco_fica_como_antes_e_nao_vai_para_o_blob():
    cfg = ProfileToolDocVerificationConfig()
    assert cfg.bid_documents is None
    assert "bid_documents" not in cfg.model_dump()


def test_ligado_com_os_dois_modelos_da_empresa():
    cfg = _cfg(enabled=True, company_templates=[
        {"kind": "price_proposal", "name": "proposta_v2.docx", "sha256": SHA},
        {"kind": "compliance_matrix", "name": "matriz.docx", "sha256": "b" * 64}])
    dumped = cfg.model_dump()["bid_documents"]
    assert dumped["enabled"] is True
    assert [r["kind"] for r in dumped["company_templates"]] == ["price_proposal", "compliance_matrix"]


def test_os_tipos_sao_os_do_core():
    assert BID_COMPANY_KINDS == ("price_proposal", "compliance_matrix")


@pytest.mark.parametrize("bid", [
    {"enabled": "true"},                                                     # estrito: só bool
    {"enabled": 1},
    {"enabled": True, "outra": 1},                                           # extra recusado
    {"company_templates": [{"kind": "outro", "name": "a.docx", "sha256": SHA}]},
    {"company_templates": [{"kind": "price_proposal", "name": "../a.docx", "sha256": SHA}]},
    {"company_templates": [{"kind": "price_proposal", "name": "a.doc", "sha256": SHA}]},
    {"company_templates": [{"kind": "price_proposal", "name": "a.docx", "sha256": "A" * 64}]},
    {"company_templates": [{"kind": "price_proposal", "name": "a.docx", "sha256": SHA},
                           {"kind": "price_proposal", "name": "b.docx", "sha256": SHA}]},   # um por tipo
])
def test_formas_recusadas(bid):
    with pytest.raises(ValidationError):
        _cfg(**bid)
