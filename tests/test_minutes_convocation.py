"""tests/test_minutes_convocation.py — regras da convocatória e tipos de documento do dossier da reunião na biblioteca
de modelos de ata (v0.1.188, F1a do dossier; valores confirmados no DRE a 28 Nov 2026)."""

import copy

import pytest

from genesis_profile_schema import minutes_library as ml
from genesis_profile_schema.minutes_convocation import CONTENTS, MEANS, check_convocation, check_dossier_kinds


def test_valores_da_lei_por_orgao():
    c = ml.organ_info("assembleia_condominos")["convocation"]
    assert c["min_days"] == 10 and "1432.º" in c["law"]
    assert {m["id"] for m in c["means"]} == {"registered_letter", "receipt_notice", "email"}
    assert "unanimity_items" in c["required_contents"]
    assert c["second_call"] == {"law": "Código Civil, art.º 1432.º, n.ºs 6 e 7", "default_days_after": 7,
                                "same_day_min_minutes": 30}
    assert ml.organ_info("assembleia_geral_sq")["convocation"]["min_days"] == 15
    sa = ml.organ_info("assembleia_geral_sa")["convocation"]
    assert {m["id"]: m.get("min_days") or ("m", m.get("min_months")) for m in sa["means"]} == {
        "publication": ("m", 1), "registered_letter": 21, "email": 21}
    assert sa["second_call"]["days_between_more_than"] == 15
    assert ml.organ_info("assembleia_geral_associacao")["convocation"]["min_days"] == 8
    ipss = ml.organ_info("assembleia_geral_ipss")["convocation"]
    assert ipss["min_days"] == 15 and ipss["nullity"]["contents"] == ["date", "time", "location"]
    assert ipss["nullity"]["convened_by"] is True and "21.º-D" in ipss["nullity"]["law"]
    aut = ml.organ_info("camara_municipal")["convocation"]
    assert (aut["min_days"], aut["days_unit"]) == (2, "business")
    cpa = ml.organ_info("orgao_colegial")["convocation"]
    assert cpa["min_hours"] == 48 and cpa["second_call"]["min_hours_between"] == 24


def test_orgaos_sem_regra_confirmada_nao_tem_convocatoria():
    # Direção, CA, gerência e administração da IPSS: regras dos estatutos — nada inventado.
    for t in ("direcao_associacao", "administracao_ipss", "conselho_administracao", "gerencia"):
        assert ml.organ_info(t)["convocation"] is None


def test_todos_os_modelos_tem_a_convocatoria_e_o_outro():
    for t in ml.organ_types():
        kinds = {k["id"]: k for k in ml.organ_info(t)["dossier_kinds"]}
        assert kinds["convocatoria"]["extract"] == "convocation" and kinds["outro"]["extract"] is None


def test_listas_fechadas_coerentes():
    for t in ml.organ_types():
        c = ml.organ_info(t)["convocation"] or {}
        assert set(c.get("required_contents", [])) <= set(CONTENTS)
        assert {m["id"] for m in c.get("means", [])} <= set(MEANS)


_BASE = {"law": "Lei X, art.º 1.º", "min_days": 10}


@pytest.mark.parametrize("bad", [
    {},                                                          # sem norma
    {**_BASE, "min_hours": 5},                                    # dois mínimos
    {**_BASE, "min_days": 0},
    {**_BASE, "days_unit": "semanas"},
    {**_BASE, "means": [{"id": "pombo"}]},
    {**_BASE, "means": [{"id": "email"}, {"id": "email"}]},
    {**_BASE, "means": [{"id": "email", "min_days": 3, "min_months": 1}]},
    {**_BASE, "required_contents": ["cor"]},
    {**_BASE, "convened_by": ["Presidente"]},                     # maiúsculas
    {**_BASE, "nullity": {"law": "L", "contents": ["date"], "convened_by": True}},   # sem `convened_by` na raiz
    {**_BASE, "unanimity_keywords": ["titulo"]},                  # sem norma
    {**_BASE, "second_call": {"law": "L"}},                       # sem regra
    {**_BASE, "second_call": {"law": "L", "same_day_min_minutes": 0}},
    {**_BASE, "extra": 1},
])
def test_convocatoria_invalida(bad):
    with pytest.raises(ValueError):
        check_convocation(bad, "m.json")


@pytest.mark.parametrize("bad", [
    [],
    [{"id": "convocatoria", "label": {"pt": "a", "en": "b"}, "extract": "convocation"}],          # sem `outro`
    [{"id": "outro", "label": {"pt": "a", "en": "b"}, "extract": "convocation"}],                # outro com motor
    [{"id": "outro", "label": {"pt": "a"}, "extract": None}],
    [{"id": "x", "label": {"pt": "a", "en": "b"}, "extract": "ocr"}, {"id": "outro", "label": {"pt": "a", "en": "b"}}],
])
def test_tipos_invalidos(bad):
    with pytest.raises(ValueError):
        check_dossier_kinds(bad, "m.json")


def test_modelo_com_convocatoria_invalida_rebenta_ao_carregar():
    m = copy.deepcopy(ml.get_model("condominio"))
    m["convocation"]["means"] = [{"id": "pombo"}]
    with pytest.raises(ValueError):
        ml._check(m, "condominio.json")
    m = copy.deepcopy(ml.get_model("sociedade_comercial"))
    m["organs"][0]["convocation"] = {"law": "L", "min_days": 999}
    with pytest.raises(ValueError):
        ml._check(m, "sociedade_comercial.json")
