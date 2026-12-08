"""`channels.outbound.contact.qualification` (v0.1.205, passo 10 do épico «Agente colega»): formulários das conversas
de qualificação. Forma fechada, só com valor, e um perfil sem o bloco fica igual."""

import pytest
from pydantic import ValidationError

from genesis_profile_schema.channels import OutboundContact
from genesis_profile_schema.channels_qualification import OutboundQualification


def _form(**kw):
    base = {"id": "comprador", "label": "Comprador — o que procura",
            "fields": [{"name": "tipo", "label": "Tipo de imóvel", "type": "choice",
                        "choices": ["Apartamento", "Moradia"]},
                       {"name": "orcamento", "label": "Orçamento máximo", "type": "number", "help": "em euros"},
                       {"name": "prazo", "label": "Quando quer comprar", "required": False}]}
    base.update(kw)
    return base


def test_formulario_valido_e_so_com_valor():
    q = OutboundQualification.model_validate({"forms": [_form()]})
    dump = q.model_dump()
    assert "max_messages" not in dump
    f = dump["forms"][0]
    assert "goal" not in f
    assert f["fields"][2] == {"name": "prazo", "label": "Quando quer comprar", "type": "text", "required": False}
    assert f["fields"][1]["help"] == "em euros" and "choices" not in f["fields"][1]


def test_contacto_sem_bloco_fica_igual():
    c = OutboundContact.model_validate({"answer_max_hours": 48})
    assert c.model_dump() == {"answer_max_hours": 48}
    c2 = OutboundContact.model_validate({"qualification": {"forms": [_form()], "max_messages": 10}})
    assert c2.model_dump()["qualification"]["max_messages"] == 10


@pytest.mark.parametrize("mudar", [
    {"id": "Comprador"},                                   # maiúsculas
    {"id": "a" * 41},
    {"fields": []},
    {"fields": [{"name": "x", "label": "X"}] * 2},         # nome repetido
    {"fields": [{"name": "1x", "label": "X"}]},            # nome a começar por dígito
    {"fields": [{"name": "x", "label": "X", "type": "choice"}]},                       # choice sem opções
    {"fields": [{"name": "x", "label": "X", "choices": ["a", "b"]}]},                 # opções fora de choice
    {"fields": [{"name": "x", "label": "X", "type": "choice", "choices": ["a", "a"]}]},
    {"fields": [{"name": "x", "label": "X‮"}]},       # controlo bidi
    {"fields": [{"name": "x", "label": "linha\nduas"}]},
    {"fields": [{"name": "x", "label": "X", "type": "email"}]},
    {"goal": "a​b"},
    {"extra": 1},
])
def test_formas_recusadas(mudar):
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [_form(**mudar)]})


def test_limites():
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [_form(id=f"f{i}") for i in range(11)]})
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [_form(), _form()]})          # id repetido
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [_form()], "max_messages": 3})
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [_form()], "max_messages": 31})
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": []})
    fields = [{"name": f"c{i}", "label": "X"} for i in range(11)]
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [_form(fields=fields)]})


@pytest.mark.parametrize("campo", [
    {"name": "nacionalidade", "label": "Nacionalidade"},
    {"name": "x", "label": "Rendimento mensal do agregado"},
    {"name": "x", "label": "Estado de saúde"},
    {"name": "x", "label": "Quantos filhos tem?"},
    {"name": "x", "label": "Salary"},
    {"name": "x", "label": "Número do passaporte"},
    {"name": "x", "label": "Religião"},
    {"name": "x", "label": "Dívidas atuais"},
    {"name": "x", "label": "Gehalt"},
    {"name": "x", "label": "الدخل الشهري"},
    {"name": "x", "label": "Tipo", "type": "choice", "choices": ["Português", "Estado civil: casado"]},
    {"name": "x", "label": "Tipo", "help": "pergunte o IBAN"},
])
def test_perguntas_sensiveis_recusadas(campo):
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [_form(fields=[campo])]})


def test_perguntas_normais_passam():
    ok = [{"name": "tipo", "label": "Tipo de imóvel"}, {"name": "orcamento", "label": "Orçamento máximo"},
          {"name": "zona", "label": "Zona ou concelho"}, {"name": "quartos", "label": "Número de quartos"},
          {"name": "prazo", "label": "Quando quer mudar-se"}, {"name": "visita", "label": "Prefere visita presencial?"}]
    OutboundQualification.model_validate({"forms": [_form(fields=ok)]})
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [_form(goal="avaliar o rendimento da família")]})


def test_vetor_de_paridade_da_lista_sensivel():
    """O mesmo vetor corre no core e no Studio (espelhos da lista): aqui prova-se a fonte."""
    from genesis_profile_schema.qualification_sensitive import PARITY_VECTOR, sensitive_term
    errados = [(texto, esperado) for texto, esperado in PARITY_VECTOR if (sensitive_term(texto) is not None) != esperado]
    assert errados == []


@pytest.mark.parametrize("marca", [0x34F, 0xFE0F, 0x180B, 0xE0100])
def test_marcas_invisiveis_recusadas(marca):
    """Uma marca invisível que não é Cf (CGJ, seletor de variante) escondia «Saúde» do backend; o Studio já a recusava."""
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [_form(fields=[{"name": "x", "label": "Tipo" + chr(marca)}])]})
