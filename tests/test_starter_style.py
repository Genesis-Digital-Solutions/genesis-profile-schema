"""Starters com cor e descrição (v0.1.191, 29 Nov 2026) — `StarterPrompt.color` / `.description`."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import StarterPrompt
from genesis_profile_schema.exposure import exposure_of
from genesis_profile_schema.home_page import HOME_COLOR_PALETTE


def test_sem_cor_nem_descricao_fica_como_antes():
    sp = StarterPrompt.model_validate({"iconName": "zap", "title": {"pt": "A"}, "prompt": {"pt": "B"}})
    assert sp.color is None and sp.description == {}
    assert sp.iconName == "zap"           # ícone fora da lista do Início continua aceite (todos os do fecore)


@pytest.mark.parametrize("v", ["", "  ", None])
def test_cor_vazia_e_nenhuma(v):
    assert StarterPrompt.model_validate({"color": v}).color is None


@pytest.mark.parametrize("c", [c for c, _ in HOME_COLOR_PALETTE])
def test_paleta_do_inicio_passa(c):
    assert StarterPrompt.model_validate({"color": c}).color == c


@pytest.mark.parametrize("c", ["#FFFF00", "#0D1C2E", "red", "#12345", "javascript:x"])
def test_cor_sem_contraste_ou_mal_formada_recusada(c):
    with pytest.raises(ValidationError):
        StarterPrompt.model_validate({"color": c})


def test_descricao_por_lingua():
    sp = StarterPrompt.model_validate({"description": {"pt": "Os passos e os prazos.", "en": "Steps and deadlines."}})
    assert sp.description["en"] == "Steps and deadlines."


def test_icones_do_inicio_sao_os_do_fecore_menos_home():
    from genesis_profile_schema.home_page import HOME_ICONS
    assert len(HOME_ICONS) == len(set(HOME_ICONS)) == 182 and "home" not in HOME_ICONS
    assert HOME_ICONS[:3] == ("message-square", "messages-square", "bot")   # os 40 de antes primeiro


def test_o_cliente_edita_no_gaibo():
    for f in ("color", "description"):
        assert exposure_of(f"frontend.starterPrompts.{f}") == "client_write", f
