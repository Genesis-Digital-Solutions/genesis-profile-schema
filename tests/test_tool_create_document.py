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


# ── o papel do cliente (v0.1.211, F3) ───────────────────────────────────────────────────────────────────────────
SHA = "ab" * 32
TPL = {"name": "chatdoc-" + SHA[:24] + ".docx", "sha256": SHA, "label": "Papel.docx"}


def test_template_and_letterhead_accepted():
    assert Cfg.model_validate({"template": TPL}).template.sha256 == SHA
    lh = Cfg.model_validate({"letterhead": {"logo_sha256": SHA, "header": {"pt": "Município", "en": "Council"},
                                            "footer": {"pt-PT": "Rua 1"}}}).letterhead
    assert lh.header["en"] == "Council" and lh.logo_sha256 == SHA
    assert Cfg().template is None and Cfg().letterhead is None


@pytest.mark.parametrize("raw", [
    {"template": {**TPL, "name": "chatdoc-" + "0" * 24 + ".docx"}},     # nome que não é o da impressão
    {"template": {**TPL, "name": "molde.docx"}},
    {"template": {**TPL, "sha256": "XYZ"}},
    {"template": {**TPL, "extra": 1}},
    {"template": TPL, "letterhead": {"header": {"pt": "x"}}},             # um ou outro
    {"letterhead": {"logo_sha256": "nao-hex"}},
    {"letterhead": {"header": {"PT_pt": "x"}}},
    {"letterhead": {"header": {"pt": "x" * 201}}},
    {"letterhead": {"footer": {"pt": "duas\nlinhas"}}},
    {"letterhead": {"logo_url": "https://x"}},                            # nunca por URL
])
def test_paper_rejects(raw):
    with pytest.raises(ValidationError):
        Cfg.model_validate(raw)
