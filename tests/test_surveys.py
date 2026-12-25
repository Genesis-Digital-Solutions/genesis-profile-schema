"""Inquéritos de satisfação, fase 1 (`surveys`, v0.1.232): desligados por omissão e as travas ao gravar em código."""
import copy

import pytest
from pydantic import ValidationError

from genesis_profile_schema import surveys as S
from genesis_profile_schema import surveys_terms as T
from genesis_profile_schema.client_profile_schema import ClientProfileSchema
from genesis_profile_schema.i18n_fields import i18n_field_paths

TODAY = "2026-12-25"


def _profile(**over):
    items = copy.deepcopy(list(S.STARTER))
    items[0]["enabled"] = True
    p = {"identity": {"company_name": "Entidade Exemplo"}, "frontend": {"privacyPolicyUrl": "https://www.exemplo.pt/privacidade"},
         "surveys": {"items": items, "workers_informed": {"by": "Ana Exemplo, RH", "date": "2026-12-20"}}}
    p.update(over)
    return p


def _codes(p, **kw):
    return {x["code"] for x in S.survey_problems(p, today=TODAY, **kw)}


def test_ausente_ou_null_nao_muda_nada():
    for doc in ({}, {"surveys": None}):
        assert ClientProfileSchema.model_validate(doc).surveys is None
        assert S.survey_problems(doc) == [] and S.active_surveys(doc) == {}


def test_um_inquerito_nasce_desligado_e_confidencial():
    s = S.SurveyItem.model_validate({"id": "a", "name": "A", "moment": "after_request",
                                     "questions": [{"id": "q", "text": {"pt": "Foi fácil?"}}]})
    assert s.enabled is False and s.mode == "confidential"
    assert all(x["enabled"] is False for x in S.STARTER)


def test_o_modelo_assistente_passa_em_todas_as_regras():
    p = _profile()
    p["surveys"]["items"][1]["enabled"] = True
    assert _codes(p) == set()
    ClientProfileSchema.model_validate(p)
    assert set(S.active_surveys(p, today=TODAY)) == {"after_request", "after_questions"}


def test_vetor_dos_termos():
    for text, after, kind in T.PARITY_VECTOR:
        assert T.refused_kind(text, after_request=after) == kind, text


def test_uma_opcao_que_e_uma_pessoa_e_uma_que_so_parece():
    for text, person in T.OPTION_VECTOR:
        assert (T.refused_kind(text, option=True) == T.WORKER) is person, text


def test_so_desligar_reconhece_se():
    on, off = _profile()["surveys"], _profile()["surveys"]
    off["items"][0]["enabled"] = False
    assert S.only_turns_off(on, off) and not S.only_turns_off(off, on) and not S.only_turns_off(on, on)
    other = copy.deepcopy(off)
    other["items"][0]["questions"][0]["text"]["pt"] = "Ganhe um vale"
    assert not S.only_turns_off(on, other) and not S.only_turns_off(None, off) and not S.only_turns_off(on, {"items": 3})
    swap = copy.deepcopy(off)
    swap["items"][1]["enabled"] = True
    assert not S.only_turns_off(on, swap) and not S.only_turns_off(on, {**off, "items": off["items"][:1]})


def test_a_chave_da_pergunta_nunca_levanta():
    assert len(S.question_key({"id": "q", "type": "scale", "text": {"pt": "\ud800"}})) == 16


@pytest.mark.parametrize("text,code", [
    ("Responda e ganhe um vale", S.PROMO_CODE), ("Qual é o seu nome?", S.SENSITIVE_CODE),
    ("Como avalia o funcionário?", S.WORKER_CODE), ("Ficou resolvido?", S.OUTCOME_CODE),
    ("Veja em www.exemplo.pt", S.LINK_CODE)])
def test_textos_recusados_mesmo_desligado_e_em_qualquer_lingua(text, code):
    p = _profile()
    p["surveys"]["items"][0]["enabled"] = False
    p["surveys"]["items"][0]["questions"][0]["text"]["fr"] = text
    assert code in _codes(p)
    p = _profile()
    p["surveys"]["items"][0]["comment"]["label"]["pt"] = text
    assert code in _codes(p)


def test_o_problema_nunca_traz_o_valor():
    p = _profile()
    p["surveys"]["items"][0]["questions"][0]["text"]["pt"] = "Ganhe um vale segredo123"
    assert "segredo123" not in str(S.survey_problems(p, today=TODAY))


def test_anonimo_com_comentario_recusa():
    p = _profile()
    p["surveys"]["items"][0]["mode"] = "anonymous"
    assert S.ANON_COMMENT in _codes(p)
    del p["surveys"]["items"][0]["comment"]
    assert _codes(p) == set()


@pytest.mark.parametrize("url", ["", "http://exemplo.pt", "https://u:p@exemplo.pt", "https://.", "https://exemplo", "https://exemplo.pt:8443/", "javascript:alert(1)"])
def test_ligado_exige_politica_de_privacidade(url):
    assert S.NO_PRIVACY in _codes(_profile(frontend={"privacyPolicyUrl": url}))


def test_ligado_exige_o_responsavel_identificado():
    assert S.NO_CONTROLLER in _codes(_profile(identity={"company_name": "Genesis Digital Solutions"}))
    assert _codes(_profile(identity={}, compliance={"data_subject_rights": {"controller_name": "Município"}})) == set()


@pytest.mark.parametrize("informed", [None, {}, {"by": "Ana"}, {"date": "2026-12-20"}, {"by": " ", "date": "2026-12-20"}])
def test_ligado_exige_trabalhadores_informados_com_quem_e_quando(informed):
    p = _profile()
    p["surveys"]["workers_informed"] = informed
    assert S.WORKERS_MISSING in _codes(p)
    p["surveys"]["items"][0]["enabled"] = False
    assert _codes(p) == set()


def test_data_no_futuro_recusa():
    p = _profile()
    p["surveys"]["workers_informed"]["date"] = "2027-01-10"
    assert S.WORKERS_FUTURE in _codes(p)


def test_dois_ligados_no_mesmo_momento():
    p = _profile()
    p["surveys"]["items"][1].update(enabled=True, moment="after_request")
    assert S.SAME_MOMENT in _codes(p)


def test_um_problema_e_nenhum_se_mostra():
    p = _profile()
    p["surveys"]["items"][1]["questions"][0]["text"]["pt"] = "Avalie-nos no Google"
    assert S.active_surveys(p, today=TODAY) == {}


@pytest.mark.parametrize("change", [
    lambda i: i.update(questions=[]), lambda i: i.update(questions=i["questions"] * 5), lambda i: i.update(moment="by_email"),
    lambda i: i.update(mode="public"), lambda i: i.update(enabled="sim"), lambda i: i.update(id="A B"),
    lambda i: i["questions"][0].update(type="text"), lambda i: i["questions"][0].update(options=[{"id": "a", "text": {"pt": "A"}}]),
    lambda i: i["questions"][0].update(type="choice", low=None, high=None, options=[{"id": "a", "text": {"pt": "A"}}]),
    lambda i: i["questions"][0]["text"].update(pt="x" * 161), lambda i: i["questions"][0]["text"].update(pt="a\u200bb"),
    lambda i: i["questions"][0].update(text={"pt": ""})])
def test_formas_recusadas(change):
    p = _profile()
    change(p["surveys"]["items"][0])
    with pytest.raises(ValidationError):
        ClientProfileSchema.model_validate(p)
    assert _codes(p) == {S.INVALID} and S.active_surveys(p, today=TODAY) == {}


def test_no_maximo_cinco():
    p = _profile()
    p["surveys"]["items"] = [{**copy.deepcopy(S.STARTER[0]), "id": f"s{i}"} for i in range(6)]
    with pytest.raises(ValidationError):
        ClientProfileSchema.model_validate(p)


def test_camada_partilhada_confere_o_que_vai_valer():
    base = _profile()
    layer = {"surveys": {"items": copy.deepcopy(base["surveys"]["items"])}}
    assert _codes(layer, layer=True, base=base) == set()                       # herda a política e a confirmação
    assert S.LAYER_UNVERIFIED in _codes(layer, layer=True)                     # sem o principal, diz-se
    base["frontend"] = {}
    assert S.NO_PRIVACY in _codes(layer, layer=True, base=base)


def test_politica_com_query_conta_como_publicada():
    assert _codes(_profile(frontend={"privacyPolicyUrl": "https://exemplo.pt/?page_id=3"})) == set()


@pytest.mark.parametrize("name", ["Genesis Digital Solutions", " genesis  digital solutions ", "***", "[]"])
def test_o_subcontratante_ou_um_nome_vazio_nao_e_o_responsavel(name):
    assert S.NO_CONTROLLER in _codes(_profile(identity={}, compliance={"data_subject_rights": {"controller_name": name}}))


def test_camada_gravada_com_o_responsavel_vazio_herda_o_do_principal():
    base = _profile(identity={}, compliance={"data_subject_rights": {"controller_name": "Município"}})
    layer = {"surveys": {"items": copy.deepcopy(base["surveys"]["items"])}, "compliance": {"data_subject_rights": {"controller_name": ""}}}
    assert _codes(layer, layer=True, base=base) == set()


def test_camada_que_so_muda_o_resto_do_bloco_sem_o_principal_fica_por_confirmar():
    assert _codes({"surveys": {"complaint_url": "https://exemplo.pt/r"}}, layer=True) == {S.LAYER_UNVERIFIED}


def test_so_saem_as_chaves_verificadas():
    p = _profile()
    p["surveys"]["items"][0].update(intro={"pt": "Ganhe um vale"})
    p["surveys"]["items"][0]["questions"][0]["hint"] = {"pt": "Ganhe um vale"}
    got = S.active_surveys(p, today=TODAY)["after_request"]
    assert "vale" not in str(got) and "enabled" not in got


def test_uma_opcao_com_o_nome_de_uma_pessoa_recusa_e_um_servico_nao():
    p = _profile()
    q = {"id": "c", "type": "choice", "text": {"pt": "Que serviço procurava?"}, "options": [{"id": "a", "text": {"pt": "Passaporte"}}, {"id": "b", "text": {"pt": "Outro"}}]}
    p["surveys"]["items"][0]["questions"] = [q]
    assert _codes(p) == set()
    q["options"][1]["text"]["pt"] = "Joana"
    assert S.WORKER_CODE in _codes(p)


def test_entradas_hostis_nunca_levantam():
    deep = cur = {}
    for _ in range(3000):
        cur["a"] = {}
        cur = cur["a"]
    for doc in (None, [], 5, {"surveys": 5}, {"surveys": []}, {"surveys": {"items": 5}}, {"surveys": {"items": [None]}}, {"surveys": deep}):
        for kw in ({}, {"layer": True}, {"layer": True, "base": {"surveys": deep}}):
            assert isinstance(S.survey_problems(doc, **kw), list)
        assert S.active_surveys(doc) == {}
    assert isinstance(S.survey_problems(_profile(), today="9999-12-31"), list)
    for q in (None, 5, {"options": 5}, {"type": "choice", "options": [None]}):
        assert isinstance(S.question_key(q), str) and isinstance(S.allowed_values(q), tuple)


def test_textos_enormes_recusam_se_depressa():
    import time
    p = _profile()
    p["surveys"]["items"][0]["questions"][0]["text"]["pt"] = "a " * 5_000_000
    start = time.perf_counter()
    assert _codes(p) == {S.INVALID}
    assert time.perf_counter() - start < 1


def test_camada_separada_nunca_herda():
    base = _profile()
    layer = {"surveys": {"items": copy.deepcopy(base["surveys"]["items"])}}
    assert {S.NO_PRIVACY, S.NO_CONTROLLER, S.WORKERS_MISSING} <= _codes(layer, layer=True, base=base, separate=True)


def test_a_chave_da_pergunta_so_muda_com_o_que_se_pergunta():
    q = copy.deepcopy(S.STARTER[0]["questions"][0])
    key = S.question_key(q)
    q["text"]["en"], q["low"] = "Other", {"pt": "Mau"}
    assert S.question_key(q) == key
    q["text"]["pt"] = "Foi simples?"
    assert S.question_key(q) != key
    c = {"id": "c", "type": "choice", "text": {"pt": "O quê?"}, "options": [{"id": "a", "text": {"pt": "A"}}, {"id": "b", "text": {"pt": "B"}}]}
    k = S.question_key(c)
    c["options"].reverse()
    assert S.question_key(c) == k
    c["options"].append({"id": "d", "text": {"pt": "D"}})
    assert S.question_key(c) != k


def test_valores_de_uma_resposta_sao_uma_lista_fechada():
    assert S.allowed_values({"type": "scale"}) == ("1", "2", "3", "4", "5")
    assert S.allowed_values({"type": "yes_no"}) == ("yes", "no")
    assert S.allowed_values({"type": "choice", "options": [{"id": "a"}, {"id": "../x"}]}) == ("a",)


def test_lingua_com_recurso():
    t = {"pt": "Olá", "en": "Hello", "pt-BR": "Oi"}
    assert [S.in_language(t, x) for x in ("en-GB", "pt-BR", "de", "")] == ["Hello", "Oi", "Olá", "Olá"]
    assert S.in_language({"fr": "Salut"}, "de") == "Salut" and S.in_language(None, "pt") == ""


def test_os_textos_traduzem_se_no_studio():
    paths = set(i18n_field_paths())
    assert {"surveys.items.questions.text", "surveys.items.questions.low", "surveys.items.questions.high",
            "surveys.items.questions.options.text", "surveys.items.comment.label"} <= paths


def test_o_que_falta_nao_vai_para_o_blob():
    dump = S.ProfileSurveys.model_validate({"items": [{"id": "a", "name": "A", "moment": "after_questions", "questions": [
        {"id": "q", "type": "yes_no", "text": {"pt": "Encontrou?"}}]}]}).model_dump()
    assert "workers_informed" not in dump and "complaint_url" not in dump and "comment" not in dump["items"][0]
    assert set(dump["items"][0]["questions"][0]) == {"id", "type", "text"}


@pytest.mark.parametrize("url", ["http://x.pt", "https://a:b@x.pt", "https://x.pt/<script>", "x"])
def test_ligacao_das_reclamacoes_so_https_simples(url):
    with pytest.raises(ValidationError):
        S.ProfileSurveys.model_validate({"items": [], "complaint_url": url})
