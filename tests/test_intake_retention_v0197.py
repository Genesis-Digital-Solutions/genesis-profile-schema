"""
tests/test_intake_retention_v0197.py — v0.1.197: o prazo de conservação dos processos é OBRIGATÓRIO no perfil e
pode contar do fim da relação (parecer jurídico de 3 Dez 2026, R7 e adenda; Finding 178, achado A).

O que protege:
  * `intake.definitions.<q>.retention.years` em falta → o perfil não grava (`ProfileIntake`), com a mensagem
    que diz o que falta e onde, sem inventar um número;
  * a definição sozinha (`IntakeDefinition`) continua a aceitar a falta: é também a forma das fotografias dos
    processos já gravados, que nunca podem deixar de abrir;
  * `starts`: `conclusion` (por omissão, a regra de sempre) ou `relationship_end`; outro valor é recusado.
"""

import pytest
from pydantic import ValidationError

from genesis_profile_schema.intake_schema import (INTAKE_RETENTION_STARTS, IntakeDefinition, IntakeRetention,
                                                  ProfileIntake)

from tests.test_intake_schema import _definicao


def _perfil(**retention):
    d = _definicao()
    if retention:
        d["retention"] = retention
    return {"definitions": {"exemplo": d}}


def test_sem_prazo_o_perfil_nao_grava_e_diz_onde():
    with pytest.raises(ValidationError) as e:
        ProfileIntake.model_validate(_perfil())
    assert "retention.years" in str(e.value) and "exemplo" in str(e.value)
    with pytest.raises(ValidationError):
        ProfileIntake.model_validate(_perfil(unevaluated_days=30))          # política sem `years`


def test_com_prazo_grava_e_o_inicio_da_contagem_por_omissao_e_a_conclusao():
    p = ProfileIntake.model_validate(_perfil(years=5))
    assert p.definitions["exemplo"].retention.starts == "conclusion"
    p = ProfileIntake.model_validate(_perfil(years=7, starts="relationship_end"))
    assert p.definitions["exemplo"].retention.starts == "relationship_end"


def test_sem_questionarios_nada_a_exigir():
    assert ProfileIntake.model_validate({"definitions": {}}).definitions == {}


def test_inicio_da_contagem_fora_da_lista_e_recusado():
    assert INTAKE_RETENTION_STARTS == ("conclusion", "relationship_end")
    for bad in ("relationship", "", None, 1):
        with pytest.raises(ValidationError):
            IntakeRetention.model_validate({"years": 5, "starts": bad})


def test_fotografia_antiga_sem_prazo_continua_a_abrir():
    d = _definicao()
    assert IntakeDefinition.model_validate(d).retention.years is None
    d["retention"] = {"years": 5}
    assert IntakeDefinition.model_validate(d).retention.starts == "conclusion"
