"""`channels.outbound.contact.templates` (v0.1.206, passo 10 F2b do épico «Agente colega», decisão D8): textos-modelo
aprovados. Forma fechada, só com valor, aprovação presa ao texto por digest e um perfil sem o bloco fica igual."""

import time

import pytest
from pydantic import ValidationError

from genesis_profile_schema import exposure as exp
from genesis_profile_schema.channels import OutboundContact
from genesis_profile_schema.channels_templates import (ContactTemplate, fill_text, is_usable, placeholders,
                                                        template_digest)


def _tpl(**kw):
    base = {"id": "pedido-visita", "label": "Resposta a um pedido de visita", "kind": "ask", "lang": "pt",
            "text": "Olá {{nome}}. Recebemos o seu pedido sobre o imóvel {{imovel}}.\n{{proposta}}",
            "variables": [{"name": "nome", "source": "first_name"},
                          {"name": "imovel", "source": "record", "path": "lead.property_ref"},
                          {"name": "proposta", "source": "choice",
                           "choices": ["Quer marcar uma visita?", "Prefere que lhe liguemos?"]}]}
    base.update(kw)
    return base


def _aprovado(**kw):
    t = _tpl(**kw)
    t.update(status="approved", digest=template_digest(t), approved_by="ana@cliente.pt", approved_at=int(time.time()))
    return t


def test_modelo_valido_e_so_com_valor():
    dump = ContactTemplate.model_validate(_tpl()).model_dump()
    assert dump["status"] == "proposed"
    for k in ("digest", "approved_by", "approved_at", "client_ref"):
        assert k not in dump
    assert dump["variables"][0] == {"name": "nome", "source": "first_name"}
    assert dump["variables"][1] == {"name": "imovel", "source": "record", "path": "lead.property_ref"}


def test_contacto_sem_bloco_fica_igual():
    c = OutboundContact.model_validate({"answer_max_hours": 48})
    assert c.model_dump() == {"answer_max_hours": 48}
    c2 = OutboundContact.model_validate({"templates": [_tpl()]})
    assert c2.model_dump()["templates"][0]["id"] == "pedido-visita"


def test_aprovado_com_digest_certo_serve():
    t = _aprovado()
    ContactTemplate.model_validate(t)
    assert is_usable(t) is True


def test_texto_mudado_depois_de_aprovado_e_recusado():
    t = _aprovado()
    t["text"] = t["text"] + " Obrigado."
    with pytest.raises(ValidationError, match="mudou depois de aprovado"):
        ContactTemplate.model_validate(t)
    assert is_usable(t) is False


def test_variavel_mudada_depois_de_aprovado_e_recusada():
    t = _aprovado()
    t["variables"][1]["path"] = "lead.email"
    assert is_usable(t) is False


def test_nome_do_modelo_nao_entra_no_digest():
    t = _aprovado()
    t["label"] = "Outro nome"
    assert is_usable(t) is True


def test_aprovado_sem_quem_e_recusado():
    t = _aprovado()
    t.pop("approved_by")
    with pytest.raises(ValidationError, match="sem quem nem quando"):
        ContactTemplate.model_validate(t)


def test_proposto_nunca_serve():
    t = _tpl(digest=template_digest(_tpl()))
    assert is_usable(t) is False


@pytest.mark.parametrize("mudar,erro", [
    ({"text": "Olá {{outro}}"}, "não existem"),
    ({"text": "Olá {{ nome }} {{imovel}} {{proposta}}"}, "escreve-se"),
    ({"text": "Olá {{nome}} [[reply_link]] {{imovel}} {{proposta}}"}, "marcas do sistema"),
    ({"text": "Olá {{nome}}\u202e {{imovel}} {{proposta}}"}, "controlo"),
    ({"text": "Olá {{nome}}\u2028 {{imovel}} {{proposta}}"}, "controlo"),
    ({"text": "Olá {{nome}}" + " " * 12 + "{{imovel}} {{proposta}}"}, "espaços"),
    ({"text": "Olá {{nome}}."}, "não usa"),
    ({"id": "Pedido"}, "id"),
    ({"kind": "notify"}, "kind"),
    ({"lang": "pt-PT"}, "lang"),
])
def test_textos_e_formas_invalidos(mudar, erro):
    with pytest.raises(ValidationError, match=erro):
        ContactTemplate.model_validate(_tpl(**mudar))


@pytest.mark.parametrize("var,erro", [
    ({"name": "x", "source": "record"}, "caminho"),
    ({"name": "x", "source": "first_name", "path": "a.b"}, "caminho só"),
    ({"name": "x", "source": "choice"}, "opções"),
    ({"name": "x", "source": "choice", "choices": ["a", "a"]}, "repetidas"),
    ({"name": "x", "source": "choice", "choices": ["a", "{{b}}"]}, "«"),
    ({"name": "x", "source": "record", "path": "a b"}, "path"),
    ({"name": "x", "source": "free_text"}, "source"),
])
def test_variaveis_invalidas(var, erro):
    with pytest.raises(ValidationError, match=erro):
        ContactTemplate.model_validate(_tpl(text="Olá {{x}}", variables=[var]))


def test_o_pior_caso_cabe_no_limite_do_core():
    texto = "a" * (1000 - 79) + "{{nome}}"
    with pytest.raises(ValidationError, match="pode passar"):
        ContactTemplate.model_validate(_tpl(text=texto, variables=[{"name": "nome", "source": "first_name"}]))
    # Uma informação aceita o dobro.
    ContactTemplate.model_validate(_tpl(kind="tell", text=texto, variables=[{"name": "nome", "source": "first_name"}]))


def test_lista_ids_unicos_e_teto():
    with pytest.raises(ValidationError, match="mesmo id"):
        OutboundContact.model_validate({"templates": [_tpl(), _tpl()]})
    with pytest.raises(ValidationError):
        OutboundContact.model_validate({"templates": [_tpl(id=f"m{i}") for i in range(21)]})


def test_preencher_numa_passagem():
    assert fill_text("Olá {{a}} e {{b}}", {"a": "{{b}}", "b": "X"}) == "Olá {{b}} e X"
    with pytest.raises(KeyError):
        fill_text("Olá {{a}}", {})
    assert placeholders("{{a}} {{b}} {{a}}") == ["a", "b"]


def test_arabe_no_texto():
    t = _tpl(lang="ar", text="مرحبا {{nome}} {{imovel}} {{proposta}}")
    assert ContactTemplate.model_validate(t).lang == "ar"


def test_folhas_escritas_pelo_cliente():
    for leaf in ("id", "text", "variables.path", "status", "approved_by", "digest", "client_ref"):
        assert exp.exposure_of(f"channels.outbound.contact.templates.{leaf}") == exp.CLIENT_WRITE


def test_aprovado_por_numa_linha():
    t = _aprovado()
    t["approved_by"] = "ana@cliente.pt" + chr(10) + "aprovado: sim"
    with pytest.raises(ValidationError, match="aprovado por"):
        ContactTemplate.model_validate(t)
