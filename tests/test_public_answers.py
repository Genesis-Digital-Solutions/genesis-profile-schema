"""Responder a dúvidas nas conversas de qualificação (v0.1.233): a forma dos campos e a regra única `answers_problems`."""

import copy
from datetime import date

import pytest
from pydantic import ValidationError

from genesis_profile_schema import public_answers as PA
from genesis_profile_schema.channels_qualification import OutboundQualification

TODAY = date(2026, 12, 25)
V1 = "v1:" + "a" * 64
FORM = {"id": "formacao", "label": "Formação", "fields": [{"name": "pessoas", "label": "Quantas pessoas", "type": "number"}]}


def doc(**kw):
    return {**{"source": "publico/guia.pdf", "title": "Guia da formação", "version": V1, "confirmed_by": "Ana Exemplo",
               "confirmed_at": 1797000000}, **kw}                                         # 11 Dez 2026


def base(**answers):
    q = {"forms": [FORM], "answers_enabled": True, "answers_front": "exterior", "answers_documents": [doc()], **answers}
    return {"channels": {"outbound": {"contact": {"qualification": q}}}, "frontend": {"privacyPolicyUrl": "https://exemplo.pt/p"},
            "retrieval": {"search_index_names": ["interno"]}, "multiProfile": {"slugs": ["apoio"], "disabledSlugs": ["exterior"]}}


LAYERS = {"exterior": {"retrieval": {"search_index_names": ["publico"]}}, "apoio": {}}


def codes(profile, layers=LAYERS, env=("interno",), **kw):
    return [p["code"] for p in PA.answers_problems(profile, layers, env, today=TODAY, **kw)]


def test_sem_os_campos_o_bloco_fica_igual():
    out = OutboundQualification.model_validate({"forms": [FORM]}).model_dump()
    assert set(out) == {"forms"}
    assert not PA.has_answers({"channels": {"outbound": {"contact": {"qualification": out}}}})


def test_completo_grava_e_passa():
    q = base(answers_text=" Falar com simplicidade. ", handoff_topics=["prazos de entrega"], answers_improve=True,
             handoff_reply={"who": "a equipa comercial", "business_days": 2})["channels"]["outbound"]["contact"]["qualification"]
    out = OutboundQualification.model_validate(q).model_dump()
    assert out["answers_text"] == "Falar com simplicidade." and out["handoff_reply"]["business_days"] == 2
    assert codes(base()) == []


@pytest.mark.parametrize("campo,valor", [
    ("answers_enabled", "sim"), ("answers_front", "Exterior"), ("answers_front", "a/b"), ("answers_text", "x" * 401),
    ("answers_text", "linha\nduas"), ("answers_text", "a" + chr(0x202E) + "b"), ("handoff_topics", ["a"] * 21), ("handoff_topics", ["Preços", "preços"]),
    ("handoff_topics", [""]), ("handoff_reply", {"who": "x"}), ("handoff_reply", {"who": "x", "business_days": 0}),
    ("answers_documents", [doc(version="abc")]), ("answers_documents", [doc(), doc()]), ("answers_documents", [doc(valid_until="2026-02-31")]),
    ("answers_documents", [doc(confirmed_by="")]), ("answers_documents", [doc(extra=1)]),
    ("answers_documents", [doc(source=f"d{i}") for i in range(201)]),
])
def test_formas_recusadas(campo, valor):
    with pytest.raises(ValidationError):
        OutboundQualification.model_validate({"forms": [FORM], campo: valor})


def test_desligado_prepara_se_a_vontade():
    assert codes(base(answers_enabled=False, answers_documents=None, answers_front=None)) == []


def test_numa_variante_nunca():
    assert codes(base(answers_enabled=False), layer=True) == [PA.ONLY_MAIN]
    assert codes({"retrieval": {}}, layer=True) == []


def _changed(fn):
    p, layers = base(), copy.deepcopy(LAYERS)
    fn(p, layers)
    return codes(p, layers)


@pytest.mark.parametrize("fn,code", [
    (lambda p, ly: p["channels"]["outbound"]["contact"]["qualification"].pop("answers_front"), PA.NO_FRONT),
    (lambda p, ly: p["multiProfile"].update(disabledSlugs=[]), PA.FRONT_MISSING),
    (lambda p, ly: ly["exterior"].update(variantMode="separate"), PA.FRONT_SEPARATE),
    (lambda p, ly: p["multiProfile"].update(slugs=["apoio", "exterior"], disabledSlugs=[]), PA.FRONT_OPEN),
    (lambda p, ly: ly["exterior"].pop("retrieval"), PA.FRONT_NO_INDEX),
    (lambda p, ly: ly["exterior"].update(retrieval={"search_index_names": [" ", ""]}), PA.FRONT_NO_INDEX),
    (lambda p, ly: ly["exterior"].update(retrieval={"search_index_names": "publico, INTERNO "}), PA.INDEX_SHARED),
    (lambda p, ly: ly["apoio"].update(retrieval={"search_index_names": ["outro", "Publico"]}), PA.INDEX_SHARED),
    (lambda p, ly: ly.update(apoio=None), PA.UNVERIFIED),
    (lambda p, ly: ly.update(exterior=None), PA.UNVERIFIED),
    (lambda p, ly: ly.pop("apoio"), PA.UNVERIFIED),
    (lambda p, ly: p["frontend"].clear(), PA.NO_PRIVACY),
])
def test_o_que_impede(fn, code):
    assert _changed(fn) == [code]


def test_indice_so_do_deployment_e_leitura_falhada():
    p = base()
    p["retrieval"] = {}
    assert codes(p, env=("Publico",)) == [PA.INDEX_SHARED]
    assert codes(p, layers=None) == [PA.UNVERIFIED]


def test_validade():
    p = base(answers_documents=[doc(valid_until="2026-12-24")])
    assert codes(p) == [PA.NO_DOCUMENTS]
    assert codes(base(answers_documents=[doc(valid_until="2026-12-25")])) == []
    old = doc(confirmed_at=1766500000)                                                      # 23 Dez 2025: passaram mais de 365 dias
    assert PA.documents(base(answers_documents=[old]), TODAY) == []
    assert len(PA.documents(base(answers_documents=[old]), TODAY, only_valid=False)) == 1


def test_documento_mal_formado_nunca_conta():
    p = base(answers_documents=[doc(version="x"), "lixo", doc(source="b")])
    assert [d["source"] for d in PA.documents(p, TODAY)] == ["b"]


def test_assuntos_do_produto_por_tipo_de_entidade():
    def ids(e):
        return {t[0] for t in PA.fixed_topics(e)}
    assert "negotiate" in ids("private") and "outcome" not in ids("private")
    assert "outcome" in ids("public") and "negotiate" not in ids("public")
    assert ids(None) == ids("private") | ids("public")                                      # por confirmar = os dois
    assert all("own_case" in ids(e) for e in ("private", "public", None))


@pytest.mark.parametrize("lixo", [None, [], "x", {"channels": []}, {"channels": {"outbound": {"contact": {"qualification": "x"}}}}])
def test_perfis_estranhos_nao_levantam(lixo):
    assert not PA.is_on(lixo) and PA.documents(lixo, TODAY) == [] and PA.known_fronts(lixo) == [] and PA.index_names(lixo) == []
    assert PA.answers_problems(lixo) == []


def test_sem_null_e_sem_confirmacoes_no_futuro():
    from datetime import datetime, timezone
    doc = {"source": "guia.pdf", "title": "Guia", "version": "v1:" + "a" * 64, "confirmed_by": "Ana Exemplo",
           "confirmed_at": int(datetime(2026, 12, 25, 12, tzinfo=timezone.utc).timestamp())}
    assert PA.AnswersDocument.model_validate(doc).model_dump() == doc                  # nada de `updated: null`
    profile = {"channels": {"outbound": {"contact": {"qualification": {"answers_documents": [doc]}}}}}
    assert len(PA.documents(profile, date(2026, 12, 25))) == 1 and PA.documents(profile, date(2026, 12, 20)) == []
