"""
tests/test_intake_archival_intervention_v0200.py — v0.1.200: a natureza da intervenção da entidade na série
(`IntakeArchival.intervention`; parecer jurídico de 4 Dez 2026 sobre a amostragem do destino CP — Portaria 112/2023,
art. 12.º, n.os 3 e 4; decisão do Bruno: por série).

O que protege:
  * por omissão vazio: as séries gravadas antes carregam iguais (o core trata vazio como «por definir»);
  * só `owner`/`participant`; nunca texto livre.
"""

import pytest
from pydantic import ValidationError

from genesis_profile_schema.intake_schema import INTAKE_ARCHIVAL_INTERVENTIONS, IntakeArchival


def test_por_omissao_por_definir():
    a = IntakeArchival.model_validate({"classification": "450.10.001", "destination": "CP"})
    assert a.intervention is None
    assert INTAKE_ARCHIVAL_INTERVENTIONS == ("owner", "participant")


@pytest.mark.parametrize("value", ["owner", "participant"])
def test_valores_aceites(value):
    a = IntakeArchival.model_validate({"classification": "450.10.001", "destination": "CP", "intervention": value})
    assert a.intervention == value
    assert a.model_dump()["intervention"] == value


@pytest.mark.parametrize("bad", ["dono", "", "OWNER", 1])
def test_valores_recusados(bad):
    with pytest.raises(ValidationError):
        IntakeArchival.model_validate({"classification": "450.10.001", "destination": "CP", "intervention": bad})


def test_vazio_nunca_vai_para_o_blob():
    """Um core com a v0.1.199 (`extra="forbid"`) recusava `intervention: null` — o rollback da imagem não pode partir."""
    a = IntakeArchival.model_validate({"classification": "450.10.001", "destination": "E"})
    assert "intervention" not in a.model_dump() and "intervention" not in a.model_dump(mode="json")
    from genesis_profile_schema.intake_schema import IntakeRetention
    r = IntakeRetention.model_validate({"years": 5, "archival": {"classification": "1.2", "destination": "CP"}})
    assert r.model_dump()["archival"] == {"classification": "1.2", "destination": "CP"}
