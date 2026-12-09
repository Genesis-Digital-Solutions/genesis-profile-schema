"""`tools.config.verify_documents.archival_regime` (v0.1.208; parecer jurídico de 9 Dez 2026; decisão do Bruno de 9 Dez):
o regime arquivístico da AP nos casos da Verificação Documental, por frente."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.exposure import is_client_writable
from genesis_profile_schema.tool_doc_verification import ProfileToolDocVerificationConfig as Cfg


def test_omissao_e_herdar_e_nao_vai_para_o_dump():
    assert Cfg().archival_regime is None
    assert "archival_regime" not in Cfg().model_dump(mode="json")
    assert "archival_regime" not in Cfg.model_validate({"archival_regime": None}).model_dump(mode="json")


@pytest.mark.parametrize("v", ["none", "public_administration"])
def test_valores_aceites_saem_no_dump(v):
    c = Cfg.model_validate({"archival_regime": v})
    assert c.archival_regime == v
    assert c.model_dump(mode="json")["archival_regime"] == v
    assert Cfg.model_validate(c.model_dump(mode="json")).archival_regime == v


@pytest.mark.parametrize("v", ["ap", "PUBLIC_ADMINISTRATION", True, 1, ""])
def test_recusas(v):
    with pytest.raises(ValidationError):
        Cfg.model_validate({"archival_regime": v})


def test_o_cliente_le_mas_nao_escreve():
    assert not is_client_writable("tools.config.verify_documents.archival_regime")
