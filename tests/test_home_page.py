"""`frontend.home` (v0.1.189) — personalização do Início do cliente (`home_page.py`)."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema import exposure as exp
from genesis_profile_schema.client_profile_schema import ClientProfileSchema, ProfileFrontend
from genesis_profile_schema.home_page import (
    HOME_COLOR_PALETTE, HOME_ICONS, HOME_SURFACE_DARK, HOME_SURFACE_LIGHT, ProfileFrontendHome,
    contrast_ratio, home_color_readable,
)
from genesis_profile_schema.i18n_fields import i18n_field_paths


def test_nasce_vazio_e_nada_muda_na_frota():
    h = ProfileFrontend().home
    assert h.title == {} and h.lead == {} and h.footer == {} and h.areas == {}


def test_perfil_gravado_pelo_core_com_nulos_valida():
    """A forma do blob depois de um save (`to_blob_dict` não omite nulos)."""
    blob = ClientProfileSchema().to_blob_dict()
    blob["frontend"]["home"]["areas"] = {"base": {"name": {}, "description": {}, "icon": "", "color": None,
                                                  "order": None}}
    p = ClientProfileSchema.model_validate(blob)
    assert p.frontend.home.areas["base"].color is None


def test_area_completa():
    h = ProfileFrontendHome.model_validate({
        "title": {"pt": "Portal interno"}, "lead": {"pt": "Escolha a área."}, "footer": {"pt": "Fale com a DSI."},
        "areas": {"base": {"name": {"pt": "Atendimento"}, "icon": "headphones", "color": "#117A8F", "order": 0},
                  "atas": {"name": {"pt": "Reuniões do Executivo"}, "icon": "landmark", "order": 1}},
    })
    assert h.areas["atas"].icon == "landmark" and h.areas["base"].order == 0


def test_icone_fora_da_lista_recusado():
    with pytest.raises(ValidationError):
        ProfileFrontendHome.model_validate({"areas": {"base": {"icon": "javascript:alert(1)"}}})
    with pytest.raises(ValidationError):
        ProfileFrontendHome.model_validate({"areas": {"base": {"icon": "home"}}})  # é o do próprio Início


@pytest.mark.parametrize("color", ["#FFFF66", "#000000", "#2D5FC4", "red", "#12345", "#1234567"])
def test_cor_ilegivel_ou_mal_formada_recusada(color):
    with pytest.raises(ValidationError):
        ProfileFrontendHome.model_validate({"areas": {"base": {"color": color}}})


def test_icone_nulo_e_nenhum():
    assert ProfileFrontendHome.model_validate({"areas": {"base": {"icon": None}}}).areas["base"].icon == ""


@pytest.mark.parametrize("vazio", ["", "  ", None])
def test_cor_vazia_e_a_da_marca(vazio):
    h = ProfileFrontendHome.model_validate({"areas": {"base": {"color": vazio}}})
    assert h.areas["base"].color is None


def test_paleta_passa_nos_dois_temas():
    for hex_color, _name in HOME_COLOR_PALETTE:
        assert home_color_readable(hex_color), hex_color
        assert contrast_ratio(hex_color, HOME_SURFACE_LIGHT) >= 3 and contrast_ratio(hex_color, HOME_SURFACE_DARK) >= 3


def test_contraste_wcag():
    assert round(contrast_ratio("#000000", "#FFFFFF"), 1) == 21.0
    assert contrast_ratio("#777777", "#777777") == 1.0


@pytest.mark.parametrize("area_id", ["Base", "-x", "a" * 41, "x y", "../x", ""])
def test_id_de_area_invalido(area_id):
    with pytest.raises(ValidationError):
        ProfileFrontendHome.model_validate({"areas": {area_id: {}}})


def test_ordem_negativa_recusada():
    with pytest.raises(ValidationError):
        ProfileFrontendHome.model_validate({"areas": {"base": {"order": -1}}})


def test_icones_sem_repetidos_e_sem_o_do_inicio():
    assert len(set(HOME_ICONS)) == len(HOME_ICONS) and "home" not in HOME_ICONS


def test_cliente_edita_no_gaibo():
    for p in ("frontend.home.title", "frontend.home.lead", "frontend.home.footer", "frontend.home.areas",
              "frontend.home.areas.atas.name"):
        assert exp.is_client_writable(p), p


def test_textos_sao_multilingues():
    assert {"frontend.home.title", "frontend.home.lead", "frontend.home.footer",
            "frontend.home.areas.*.name", "frontend.home.areas.*.description"} <= i18n_field_paths()


# ── v0.1.190: o endereço do GAIBO para o cartão «Administração» ─────────────────────────────────────────────────────

@pytest.mark.parametrize("url,expected", [
    ("", ""), (None, ""), ("https://gaibo-valealto.azurestaticapps.net", "https://gaibo-valealto.azurestaticapps.net"),
    ("  https://Gaibo-ValeAlto.azurestaticapps.net/ ", "https://gaibo-valealto.azurestaticapps.net"),
    ("https://gaibo-valealto.2.azurestaticapps.net", "https://gaibo-valealto.2.azurestaticapps.net"),
])
def test_endereco_do_gaibo_aceite(url, expected):
    assert ProfileFrontendHome.model_validate({"gaiboUrl": url}).gaiboUrl == expected


@pytest.mark.parametrize("url", [
    "http://gaibo.azurestaticapps.net", "javascript:alert(1)", "https://gaibo.azurestaticapps.net/admin",
    "https://user@gaibo.azurestaticapps.net", "https://gaibo.azurestaticapps.net:8443", "https://localhost",
    "https://gaibo.azurestaticapps.net?x=1", "https://gaibo .net", "//gaibo.net",
    "https://backoffice.cm-valealto.pt", "https://azurestaticapps.net.evil.com", "https://xn--gaibo.azurestaticapps.net.x",
    "https://" + "a" * 61 + ".azurestaticapps.net",
])
def test_endereco_do_gaibo_recusado(url):
    with pytest.raises(ValidationError):
        ProfileFrontendHome.model_validate({"gaiboUrl": url})


def test_endereco_do_gaibo_so_a_genesis_escreve():
    assert exp.exposure_of("frontend.home.gaiboUrl") == exp.INTERNAL
    assert not exp.is_client_writable("frontend.home.gaiboUrl")
