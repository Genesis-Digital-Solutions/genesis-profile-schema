"""
tests/test_intake_archival_v0198.py — v0.1.198: regime arquivístico da Administração Pública no Intake (parecer
jurídico de 4 Dez 2026, Q5/K7 — Portaria 112/2023; decisão do Bruno: opção por cliente).

O que protege:
  * `intake.archival_regime` por omissão `none`: os perfis de hoje carregam iguais (nada a recusar no core);
  * com `public_administration`, um questionário sem `retention.archival` não grava, e a mensagem diz onde;
  * `retention.archival`: destino só C/CP/E; a classificação é um código copiado da tabela (sem texto livre).
"""

import pytest
from pydantic import ValidationError

from genesis_profile_schema.intake_schema import (INTAKE_ARCHIVAL_REGIMES, INTAKE_FINAL_DESTINATIONS,
                                                  IntakeArchival, IntakeRetention, ProfileIntake)

from tests.test_intake_schema import _definicao


def _perfil(regime=None, archival=None):
    d = _definicao()
    d["retention"] = {**(d.get("retention") or {}), "years": 10}
    if archival is not None:
        d["retention"]["archival"] = archival
    out = {"definitions": {"licenca": d}}
    if regime is not None:
        out["archival_regime"] = regime
    return out


def test_por_omissao_nada_muda():
    p = ProfileIntake.model_validate(_perfil())
    assert p.archival_regime == "none" and p.definitions["licenca"].retention.archival is None
    assert INTAKE_ARCHIVAL_REGIMES == ("none", "public_administration")
    assert INTAKE_FINAL_DESTINATIONS == ("C", "CP", "E")


def test_regime_ap_exige_a_serie_e_diz_onde():
    with pytest.raises(ValidationError) as e:
        ProfileIntake.model_validate(_perfil("public_administration"))
    assert "retention.archival" in str(e.value) and "licenca" in str(e.value)
    ok = ProfileIntake.model_validate(_perfil("public_administration",
                                              {"classification": "450.10.001", "destination": "E"}))
    assert ok.definitions["licenca"].retention.archival.destination == "E"


@pytest.mark.parametrize("bad", [
    {"classification": "450.10.001", "destination": "X"},
    {"classification": "", "destination": "E"},
    {"classification": "450 10 001", "destination": "E"},
    {"classification": "<script>", "destination": "C"},
    {"classification": "4" * 41, "destination": "CP"},
    {"classification": "450.10.001"},
    {"classification": "450.10.001", "destination": "E", "extra": 1},
])
def test_serie_invalida_recusada(bad):
    with pytest.raises(ValidationError):
        IntakeArchival.model_validate(bad)


def test_definicao_gravada_num_processo_continua_a_abrir():
    # A fotografia da definição num processo antigo não tem `archival`: abre sempre.
    assert IntakeRetention.model_validate({"years": 5}).archival is None
    r = IntakeRetention.model_validate({"years": 5, "archival": {"classification": "150.20.002/A", "destination": "CP"}})
    assert r.archival.classification == "150.20.002/A"
