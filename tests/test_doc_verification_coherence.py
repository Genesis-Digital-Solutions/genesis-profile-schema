"""`tools.config.verify_documents.coherence` (v0.1.227, 24 Dez 2026) — a coerência entre os documentos de um caso."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from genesis_profile_schema import module_guides as mg
from genesis_profile_schema.doc_verification_dossier import NOT_DOSSIER_SCHEMES
from genesis_profile_schema.tool_doc_verification import ProfileToolDocVerificationConfig as Cfg


def test_ausente_nao_vai_para_o_blob():
    assert "coherence" not in Cfg().model_dump()                       # um core anterior lê o bloco sem a chave
    assert Cfg(coherence={}).model_dump()["coherence"] == {"enabled": False, "deployment": ""}


@pytest.mark.parametrize("bad", [{"enabled": "true"}, {"enabled": 1}, {"deployment": "x" * 129}, {"modelo": "x"}])
def test_forma_estrita(bad):
    with pytest.raises(ValidationError):
        Cfg(coherence=bad)


def test_o_esquema_nao_e_de_dossie():
    assert "coerencia_documental" in NOT_DOSSIER_SCHEMES
    with pytest.raises(ValidationError):
        Cfg(rules={"coerencia_documental": {"dossier": {}}})


def test_o_percurso_guiado_tem_o_caso_e_a_predefinicao():
    g = mg.get_guide("doc_verification")
    assert "document_consistency" in [c["key"] for c in g["cases"]]
    capacity = next(s for s in g["steps"] if s["key"] == "capacity")
    assert "tools.config.verify_documents.coherence" in capacity["advanced"]
    for lang in ("pt", "en"):
        cfg = mg.get_preset("doc_verification", "document_consistency", lang)["config"]
        assert Cfg(**cfg).scheme == "coerencia_documental"
