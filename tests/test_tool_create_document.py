"""`tools.config.create_document` (v0.1.210, F2 do CONTEXT_PACK_documentos_no_chat)."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import _KNOWN_TOOL_CONFIG_MODELS, ProfileTools
from genesis_profile_schema.tool_create_document import (
    CREATE_DOCUMENT_FORMATS, MAX_PER_TURN, ProfileToolCreateDocumentConfig as Cfg)


def test_registered_in_known_models():
    assert _KNOWN_TOOL_CONFIG_MODELS["create_document"] is Cfg


def test_defaults_are_the_core_behaviour_without_config():
    c = Cfg()
    assert c.formats == list(CREATE_DOCUMENT_FORMATS) == ["docx", "pdf", "xlsx", "csv", "md"]
    assert c.default_format is None          # = Word quando permitido (regra do core)
    assert c.max_per_turn == MAX_PER_TURN == 3
    assert c.pdf_a is False and c.ai_footer is False


def test_partial_block_restricting_formats_is_valid():
    Cfg.model_validate({"formats": ["pdf"]})
    Cfg.model_validate({"pdf_a": True})


@pytest.mark.parametrize("raw", [
    {"formats": []},
    {"formats": ["html"]},
    {"formats": ["docx", "docx"]},
    {"formats": ["pdf"], "default_format": "docx"},
    {"max_per_turn": 0},
    {"max_per_turn": 4},
    {"max_per_turn": "2"},
    {"pdf_a": "true"},
    {"ai_footer": 1},
    {"unknown": 1},
])
def test_rejects(raw):
    with pytest.raises(ValidationError):
        Cfg.model_validate(raw)


def test_profile_tools_validates_the_block_and_keeps_it_byte_identical():
    raw = {"formats": ["docx", "pdf"], "ai_footer": True}
    t = ProfileTools.model_validate({"enabled": ["create_document"], "config": {"create_document": raw}})
    assert t.config["create_document"] == raw
    with pytest.raises(ValidationError):
        ProfileTools.model_validate({"enabled": [], "config": {"create_document": {"formats": ["svg"]}}})
