"""
tests/test_dump_por_omissao_congelado.py — TRAVA: nenhuma chave nova vai para o blob só por ter valor por omissão.

Porquê (auditoria de 5 Dez 2026; a 3.ª vez do mesmo erro — `mcp.servers[]` na v0.1.161, `IntakeArchival.intervention`
na v0.1.200, `intake.archival_regime` + `retention.starts`/`archival` na v0.1.201): o `to_blob_dict` grava TODOS os
campos com o valor por omissão. Um campo novo passa então a estar em TODOS os perfis gravados por um core/Studio com a
versão nova, e um core com a versão anterior (modelos `extra="forbid"`) recusa o save inteiro — numa promoção para um
prod ainda por atualizar, ou depois de repor uma imagem antiga. O chat continua, mas nenhum save passa.

Cobre o que a AMOSTRA instancia (`_sample`): o perfil vazio, um questionário mínimo, um questionário com o regime da
AP e a série (`IntakeArchival`), um servidor MCP, o servidor MCP/A2A do assistente (`mcpServer`) e uma fonte de eventos do agentic. Listas de modelos e `Optional`
vazios fora da amostra não geram caminhos — quem acrescentar um campo a um modelo que só vive numa lista ainda fora
daqui junta um elemento dessa lista à `_sample` (é isso que faz a trava valer para ele).

O que fazer quando isto parte (há uma chave nova na lista):
  1. o mais comum: omitir a chave no dump quando tem o valor por omissão (`@model_serializer(mode="wrap")`, como
     `IntakeRetention._novos_so_com_valor` ou `ProfileMCPServer`) — o core novo lê o mesmo por omissão;
  2. só se o PAI dela aceitar extras em todas as versões ainda na frota (`extra="allow"`/`ignore`) ou se a secção
     for nova (o pai inteiro não existia antes): regenerar a lista com
     `python -m tests.test_dump_por_omissao_congelado` e dizer no commit porquê.
"""

from __future__ import annotations

import json
import pathlib
from typing import Any, Iterable, Set

from genesis_profile_schema import ClientProfileSchema

from tests.test_intake_schema import _definicao

FIXTURE = pathlib.Path(__file__).with_name("dump_por_omissao_chaves.json")


def _paths(value: Any, prefix: str = "") -> Iterable[str]:
    if isinstance(value, dict):
        for k, v in value.items():
            p = f"{prefix}.{k}" if prefix else str(k)
            yield p
            yield from _paths(v, p)
    elif isinstance(value, list):
        for v in value:
            yield from _paths(v, prefix + "[]")


def _sample() -> Set[str]:
    """Os caminhos que o dump grava sem nada escolhido: um perfil vazio e um com um questionário mínimo do Intake."""
    vazio = ClientProfileSchema.model_validate({}).to_blob_dict()
    d = _definicao()
    d["retention"] = {"years": 5}
    com_intake = ClientProfileSchema.model_validate({"intake": {"definitions": {"q": d}}}).to_blob_dict()
    serie = _definicao()
    serie["retention"] = {"years": 5, "archival": {"classification": "450.10.001", "destination": "CP"}}
    com_ap = ClientProfileSchema.model_validate({
        "intake": {"archival_regime": "public_administration", "definitions": {"s": serie}},
        "mcp": {"servers": [{"name": "db", "url": "https://mcp.exemplo"}]},
        "agentic": {"events": {"sources": [{"id": "x"}]}},
        # O servidor MCP/A2A do assistente (v0.1.218/v0.1.220; revisão de 19 Dez 2026): `ProfileMcpServer` e os clientes
        # são `extra="allow"` desde a 1.ª versão, por isso as chaves dele podem entrar na lista — mas ficam vistas.
        "mcpServer": {"app_id": "11111111-2222-3333-4444-555555555555",
                      "clients": [{"id": "c", "app_id": "aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee"}]},
        # Os inquéritos (v0.1.232): secção nova, `extra="allow"` desde a 1.ª versão.
        "surveys": {"items": [{"id": "s", "name": "S", "moment": "after_questions",
                               "questions": [{"id": "q", "text": {"pt": "Encontrou?"}}]}]},
    }).to_blob_dict()
    # O valor escolhido (regime ligado) sai sempre — é um valor, não um default: só o desta amostra não conta. Nas
    # outras a chave continua a contar (se o serializer regredir e gravar `none`, a trava parte).
    return set(_paths(vazio)) | set(_paths(com_intake)) | (set(_paths(com_ap)) - {"intake.archival_regime"})


def test_nenhuma_chave_nova_vai_para_o_blob_por_omissao():
    congelado = set(json.loads(FIXTURE.read_text(encoding="utf-8")))
    novas = sorted(_sample() - congelado)
    assert not novas, (
        "Chave(s) nova(s) gravada(s) no blob só por terem valor por omissão — um core anterior com "
        "extra='forbid' recusa o save inteiro (promoção, rollback). Omite-as no dump quando têm o valor por omissão "
        "ou, se o pai aceita extras na frota, regenera a lista (ver o docstring): " + ", ".join(novas))


def test_as_chaves_da_v0201_nao_saem_por_omissao():
    caminhos = _sample()
    for p in ("intake.archival_regime", "intake.definitions.q.retention.starts",
              "intake.definitions.q.retention.archival"):
        assert p not in caminhos, p


def test_com_valor_saem_e_a_ida_e_volta_mantem_o_comportamento():
    from genesis_profile_schema.intake_schema import ProfileIntake
    d = _definicao()
    d["retention"] = {"years": 7, "starts": "relationship_end"}
    p = ProfileIntake.model_validate({"definitions": {"q": d}})
    dump = p.model_dump(mode="json")
    assert dump["definitions"]["q"]["retention"]["starts"] == "relationship_end"
    assert "archival_regime" not in dump
    de_novo = ProfileIntake.model_validate(dump)
    assert de_novo.archival_regime == "none" and de_novo.definitions["q"].retention.starts == "relationship_end"
    assert de_novo.definitions["q"].retention.archival is None


if __name__ == "__main__":                                   # regenerar a lista (ver o docstring, passo 2)
    FIXTURE.write_text(json.dumps(sorted(_sample()), ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{FIXTURE.name}: {len(_sample())} caminhos")
