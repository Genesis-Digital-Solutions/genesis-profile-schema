"""`tools.config.verify_documents.inbound_mailbox_register` (v0.1.208; parecer jurídico de 9 Dez 2026, V5; decisão do
Bruno de 9 Dez): «a caixa do canal é o registo de entrada e guarda o original» — a opção do cliente, só com o regime da
AP. Ligar exige o serviço que validou e a data."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema.exposure import is_client_writable
from genesis_profile_schema.tool_doc_verification import ProfileToolDocVerificationConfig as Cfg

K = "inbound_mailbox_register"


def test_omissao_desligada_e_nao_vai_para_o_dump():
    assert Cfg().inbound_mailbox_register is None
    assert K not in Cfg().model_dump(mode="json")
    assert K not in Cfg.model_validate({K: None}).model_dump(mode="json")


def test_ligada_com_quem_validou_ida_e_volta():
    c = Cfg.model_validate({K: {"enabled": True, "validated_by": "Serviço de Arquivo Municipal",
                                "validated_on": "2026-12-09"}})
    d = c.model_dump(mode="json")[K]
    assert d == {"enabled": True, "validated_by": "Serviço de Arquivo Municipal", "validated_on": "2026-12-09"}
    assert Cfg.model_validate({K: d}).inbound_mailbox_register.enabled is True


def test_desligada_sem_validacao_aceita():
    assert Cfg.model_validate({K: {"enabled": False}}).inbound_mailbox_register.enabled is False


@pytest.mark.parametrize("v", [
    {"enabled": True},
    {"enabled": True, "validated_by": "Arquivo"},
    {"enabled": True, "validated_on": "2026-12-09"},
    {"enabled": "true", "validated_by": "Arquivo", "validated_on": "2026-12-09"},
    {"enabled": True, "validated_by": "Arquivo\nlinha", "validated_on": "2026-12-09"},
    {"enabled": True, "validated_by": "x" * 121, "validated_on": "2026-12-09"},
    {"enabled": True, "validated_by": "Arquivo", "validated_on": "09/12/2026"},
    {"enabled": False, "outro": 1},
])
def test_recusas(v):
    with pytest.raises(ValidationError):
        Cfg.model_validate({K: v})


def test_o_cliente_escreve():
    for sub in ("", ".enabled", ".validated_by", ".validated_on"):
        assert is_client_writable("tools.config.verify_documents." + K + sub)
