"""
tests/test_channels_teams.py — `channels.outbound.contact.teams` (v0.1.226, passo 11 do épico «Agente colega»).

O QUE ESTES TESTES PROTEGEM:
  • ausente = nada muda (nem uma chave nova no dump); desligado por omissão;
  • ligado só vale com a instrução completa, na versão atual do texto, e com o horário de contacto definido;
  • o TEXTO da instrução não muda sem uma versão nova (o hash está preso aqui);
  • os problemas nunca levam o valor.
"""

import copy

import pytest
from pydantic import ValidationError

from genesis_profile_schema import channels_teams as CT
from genesis_profile_schema.channels import ProfileChannels
from genesis_profile_schema.exposure import exposure_of

INS = {"given_by": "Ana Exemplo", "role": "Diretora", "date": "2026-12-23", "text_version": CT.TEXT_VERSION,
       "reference": "Email de 23/12/2026, «Ligar o Teams»"}


def _profile(teams, hours=True):
    contact = {"teams": teams}
    if hours:
        contact["hours"] = {"start": "09:00", "end": "18:00", "business_days_only": True}
    return {"channels": {"outbound": {"contact": contact}}}


def test_ausente_nao_cria_chaves_novas():
    raw = {"outbound": {"contact": {"answer_max_hours": 24}}}
    out = ProfileChannels.model_validate(raw).model_dump(mode="json")
    assert out["outbound"]["contact"] == {"answer_max_hours": 24}
    assert CT.teams_on({}) is False and CT.teams_on(None) is False and CT.teams_problems({}) == []


def test_ligado_e_completo_vale_e_atravessa_o_modelo():
    prof = _profile({"enabled": True, "free_text": True, "instruction": INS})
    assert CT.teams_problems(prof, today="2026-12-24") == [] and CT.teams_on(prof) and CT.free_text_on(prof)
    dumped = ProfileChannels.model_validate(prof["channels"]).model_dump(mode="json")
    assert CT.teams_on({"channels": dumped})


@pytest.mark.parametrize("campo", ["given_by", "role", "date", "text_version", "reference"])
@pytest.mark.parametrize("valor", [None, "", "   ", "a\nb", 5])
def test_instrucao_incompleta_nunca_vale(campo, valor):
    prof = _profile({"enabled": True, "instruction": dict(INS, **{campo: valor})})
    assert [p["code"] for p in CT.teams_problems(prof)] == [CT.INSTRUCTION_MISSING]
    assert CT.teams_on(prof) is False and CT.free_text_on(prof) is False


def test_versao_antiga_data_futura_e_sem_horario():
    velha = _profile({"enabled": True, "instruction": dict(INS, text_version="2020-01-01")})
    assert [p["code"] for p in CT.teams_problems(velha)] == [CT.INSTRUCTION_OUTDATED] and not CT.teams_on(velha)
    futura = _profile({"enabled": True, "instruction": dict(INS, date="2027-01-01")})
    assert [p["code"] for p in CT.teams_problems(futura, today="2026-12-24")] == [CT.DATE_IN_FUTURE]
    sem = _profile({"enabled": True, "instruction": INS}, hours=False)
    assert [p["code"] for p in CT.teams_problems(sem)] == [CT.HOURS_MISSING] and not CT.teams_on(sem)


def test_desligado_ou_quase_ligado_nao_vale():
    for teams in ({"enabled": False, "instruction": INS}, {"instruction": INS}, {"enabled": "true", "instruction": INS},
                  {"enabled": 1, "instruction": INS}, {"enabled": True}, "x", None, []):
        prof = _profile(copy.deepcopy(teams))
        assert CT.teams_on(prof) is False


@pytest.mark.parametrize("bad", [{"enabled": "yes"}, {"enabled": True, "x": 1}, {"instruction": {"by": "x"}},
                                 {"instruction": {"given_by": "x" * 200}}])
def test_forma_estrita(bad):
    with pytest.raises(ValidationError):
        CT.ContactTeams.model_validate(bad)


def test_o_texto_da_instrucao_nao_muda_sem_versao_nova():
    assert CT.TEXT_VERSION == "2026-12-23" and CT.TEXT_VERSION in CT.ACCEPTED_VERSIONS
    assert (CT.text_sha256("pt"), CT.text_sha256("en")) == (SHA_PT, SHA_EN), \
        "o texto mudou: sobe TEXT_VERSION e decide se a versão anterior ainda vale (ACCEPTED_VERSIONS)"


def test_problemas_sem_valores_e_campos_internos():
    prof = _profile({"enabled": True, "instruction": dict(INS, reference="")})
    assert "Ana" not in repr(CT.teams_problems(prof))
    for f in ("enabled", "free_text", "instruction.given_by", "instruction.reference"):
        assert exposure_of(f"channels.outbound.contact.teams.{f}") == "internal"


SHA_PT = "6b8d327d79986caaaca3700cf287168f531ff43fec5424537032fadcddaf9ed0"
SHA_EN = "336fb59daad47eb71478d854c3432bb8b73ef4872fb6b1f3810537e59518c435"
