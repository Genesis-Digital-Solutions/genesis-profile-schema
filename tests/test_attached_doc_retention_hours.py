"""`tools.config.read_attached_document.retention_hours` (v0.1.209, 10 Dez 2026): prazo dos anexos do chat em horas.

Vazio = o comportamento de sempre (o core usa a env, 24 h). 1..144: o teto são os 6 dias do item partilhado no core,
porque o payload no Blob expira aos 7 (regra `expire-attached-docs-7d` do Studio, contrato 267). O bloco de
`tools.config` só se VALIDA — o perfil gravado fica byte a byte (nada passa a `null` nos perfis existentes).
"""

import pytest

from genesis_profile_schema.client_profile_schema import (
    ClientProfileSchema, ProfileToolReadAttachedDocumentConfig, _KNOWN_TOOL_CONFIG_MODELS)


def _profile(cfg):
    return ClientProfileSchema.model_validate({"tools": {"config": {"read_attached_document": cfg}}})


def test_sem_a_opcao_fica_vazia_e_o_blob_nao_ganha_a_chave():
    assert ProfileToolReadAttachedDocumentConfig().retention_hours is None
    p = _profile({"top_k": 25})
    assert p.to_blob_dict()["tools"]["config"]["read_attached_document"] == {"top_k": 25}


@pytest.mark.parametrize("hours", [1, 24, 72, 144])
def test_aceita_de_1_a_144(hours):
    p = _profile({"retention_hours": hours})
    assert p.to_blob_dict()["tools"]["config"]["read_attached_document"]["retention_hours"] == hours


@pytest.mark.parametrize("bad", [0, -1, 145, 1000, "24", 2.5, True])
def test_recusa_fora_dos_limites(bad):
    with pytest.raises(Exception) as exc:
        _profile({"retention_hours": bad})
    assert "read_attached_document" in str(exc.value)


def test_null_vale_vazio():
    assert ProfileToolReadAttachedDocumentConfig.model_validate({"retention_hours": None}).retention_hours is None


def test_cliente_ve_mas_nao_grava():
    """Decisão do Bruno (10 Dez 2026): o cliente vê o prazo no GAIBO (RGPD), só a Genesis o grava."""
    from genesis_profile_schema.exposure import exposure_of, is_client_visible, is_client_writable
    path = "tools.config.read_attached_document.retention_hours"
    assert exposure_of(path) == "client_read"
    assert is_client_visible(path) and not is_client_writable(path)
    # Os outros parâmetros da tool continuam internos (herança do mapa `tools.config`).
    assert exposure_of("tools.config.read_attached_document.top_k") == "internal"


def test_modelo_registado():
    assert _KNOWN_TOOL_CONFIG_MODELS["read_attached_document"] is ProfileToolReadAttachedDocumentConfig
