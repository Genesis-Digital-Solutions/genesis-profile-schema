"""v0.1.193 — `ingest.sources[].extraction.attachments.skip_repeated_images`: o único campo da fonte
validado no save (inteiro 2..10 ou ausente). O resto da fonte continua livre."""
from __future__ import annotations

import pytest
from pydantic import ValidationError

from genesis_profile_schema.client_profile_schema import ClientProfileSchema, ProfileIngest
from genesis_profile_schema.ingest_repeated_images import (
    SKIP_REPEATED_IMAGES_MAX, SKIP_REPEATED_IMAGES_MIN, skip_repeated_images_problem, sources_problems,
)
from genesis_profile_schema.ingest_source import IngestSource


def _src(value=..., **extra):
    att = {"enabled": True}
    if value is not ...:
        att["skip_repeated_images"] = value
    return {"id": "encomendas", "mailbox": "x@empresa.pt", "extraction": {"attachments": att}, **extra}


def test_limites_iguais_aos_do_core():
    # core `ingest/repeated_images.py`: 2 <= n <= MAX_REFS (10)
    assert (SKIP_REPEATED_IMAGES_MIN, SKIP_REPEATED_IMAGES_MAX) == (2, 10)


@pytest.mark.parametrize("v", [2, 3, 10, None])
def test_aceita(v):
    ing = ProfileIngest(sources=[_src(v)])
    assert ing.sources[0]["extraction"]["attachments"]["skip_repeated_images"] == v


@pytest.mark.parametrize("v", [0, 1, 11, -3, True, False, "3", 3.0, [3], {"n": 3}])
def test_recusa(v):
    with pytest.raises(ValidationError) as e:
        ProfileIngest(sources=[_src(v)])
    assert "ingest.sources[0].extraction.attachments.skip_repeated_images" in str(e.value)


def test_mensagem_nao_ecoa_o_valor():
    why = skip_repeated_images_problem("valor-secreto-de-teste")
    assert why and "valor-secreto-de-teste" not in why


def test_sem_o_campo_nada_muda():
    # O resto da fonte continua livre: valores antigos de produção (numbers_rule: true, reconcile em dict,
    # chaves que o schema não conhece) passam como antes.
    src = _src(classifier={"hints": "x"}, inventado={"a": 1})
    src["extraction"]["numbers_rule"] = True
    src["extraction"]["reconcile"] = {"tol": 1}
    ing = ProfileIngest(sources=[src, {"extraction": "lixo"}, {"extraction": {"attachments": None}}])
    assert ing.sources[0] == src
    assert sources_problems(None) == [] and sources_problems("x") == [] and sources_problems(["lixo"]) == []


def test_indice_da_fonte_no_erro():
    with pytest.raises(ValidationError) as e:
        ProfileIngest(sources=[_src(3), _src(1)])
    assert "ingest.sources[1]" in str(e.value) and "ingest.sources[0]" not in str(e.value)


def test_perfil_inteiro_valida_e_grava_igual():
    blob = ClientProfileSchema(ingest={"sources": [_src(3)]}).to_blob_dict()
    assert blob["ingest"]["sources"][0]["extraction"]["attachments"]["skip_repeated_images"] == 3
    with pytest.raises(ValidationError):
        ClientProfileSchema(ingest={"sources": [_src(1)]})


def test_forma_descrita_na_fonte():
    # o modelo descritivo (percurso, ecrã) conhece o campo com os mesmos limites
    att = IngestSource.model_validate(_src(4)).extraction.attachments
    assert att.skip_repeated_images == 4
    with pytest.raises(ValidationError):
        IngestSource.model_validate(_src(11))
    for errado in ("4", True, 4.0):  # inteiro estrito, como o save e o core
        with pytest.raises(ValidationError):
            IngestSource.model_validate(_src(errado))
