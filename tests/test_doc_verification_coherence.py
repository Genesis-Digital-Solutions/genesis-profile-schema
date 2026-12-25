"""`tools.config.verify_documents.coherence` (v0.1.227, 24 Dez 2026) — a coerência entre os documentos de um caso."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from genesis_profile_schema import module_guides as mg
from genesis_profile_schema.doc_verification_dossier import NOT_DOSSIER_SCHEMES
from genesis_profile_schema.tool_doc_verification import ProfileToolDocVerificationConfig as Cfg


def test_ausente_nao_vai_para_o_blob():
    assert "coherence" not in Cfg().model_dump()                       # um core anterior lê o bloco sem a chave
    assert Cfg(coherence={}).model_dump()["coherence"] == {"enabled": False, "deployment": ""}


@pytest.mark.parametrize("bad", [{"enabled": "true"}, {"enabled": 1}, {"deployment": "x" * 129}, {"modelo": "x"}])
def test_forma_estrita(bad):
    with pytest.raises(ValidationError):
        Cfg(coherence=bad)


def test_o_esquema_nao_e_de_dossie():
    assert "coerencia_documental" in NOT_DOSSIER_SCHEMES
    with pytest.raises(ValidationError):
        Cfg(rules={"coerencia_documental": {"dossier": {}}})


def test_o_percurso_guiado_tem_o_caso_e_a_predefinicao():
    g = mg.get_guide("doc_verification")
    assert "document_consistency" in [c["key"] for c in g["cases"]]
    capacity = next(s for s in g["steps"] if s["key"] == "capacity")
    assert "tools.config.verify_documents.coherence" in capacity["advanced"]
    for lang in ("pt", "en"):
        cfg = mg.get_preset("doc_verification", "document_consistency", lang)["config"]
        assert Cfg(**cfg).scheme == "coerencia_documental"


# ── sites (v0.1.230) ─────────────────────────────────────────────────────────

OWN = {"host": "www.exemplo.pt", "relation": "own", "requested_by": "Gabinete de comunicação", "requested_on": "2026-12-24",
       "verified_by": "Genesis"}
THIRD = {"host": "outra.pt", "requested_by": "Jurídico", "requested_on": "2026-12-24", "verified_by": "Genesis", "basis": "licence",
         "terms_read_by": "Genesis", "terms_read_on": "2026-12-24"}


def _web(*sites, enabled=True):
    return Cfg(coherence={"web": {"enabled": enabled, "sites": list(sites)}}).coherence.web


def test_sites_desligados_por_omissao_e_ausentes_do_blob():
    assert "web" not in Cfg(coherence={}).model_dump()["coherence"]
    assert "web" not in Cfg(coherence={"web": None}).model_dump(mode="json")["coherence"]
    assert _web(OWN, enabled=False).enabled is False
    assert [s.relation for s in _web(OWN, THIRD).sites] == ["own", "third"]         # sem relação = de terceiros


@pytest.mark.parametrize("host", ["pt", "gov.pt", "com.pt", "co.uk", "wordpress.com", "blogspot.com", "https://exemplo.pt", "exemplo.pt/x",
                                  "www.facebook.com", "sites.google.com", "conta.blob.core.windows.net", "s3.amazonaws.com", "app.x.azurecontainerapps.io",
                                  "www.wordpress.com", "www.gov.pt", "westeurope.azurestaticapps.net", "5.azurestaticapps.net",
                                  "westeurope.5.azurestaticapps.net", "westeurope-01.azurewebsites.net", "blogspot.com.br", "eu.org", "github.com", "www.pt", "exemplo.pt:8443", "EXEMPLO.pt", "*.exemplo.pt", "10.0.0.1", "localhost", "u@exemplo.pt", "exemplo.pt\n",
                                  ".exemplo.pt", "exemplo..pt", ""])
def test_um_nome_largo_ou_fora_da_forma_e_recusado(host):
    with pytest.raises(ValidationError):
        _web({**OWN, "host": host})


@pytest.mark.parametrize("host", ["exemplo.pt", "www.cm-exemplo.pt", "balcao.exemplo.gov.pt", "exemplo.com", "ac.exemplo.pt", "gov.exemplo.com", "exemplo.wordpress.com",
                                  "exemplo.azurewebsites.net", "happy-rock-012.westeurope.5.azurestaticapps.net", "happy-rock-012.azurestaticapps.net"])
def test_o_nome_completo_de_um_site_passa(host):
    assert _web({**OWN, "host": host}).sites[0].host == host


@pytest.mark.parametrize("bad", [
    {k: v for k, v in OWN.items() if k != "requested_by"}, {k: v for k, v in OWN.items() if k != "verified_by"},
    {k: v for k, v in OWN.items() if k != "relation"},                              # vale «de terceiros», sem fundamento
    {k: v for k, v in THIRD.items() if k != "basis"}, {k: v for k, v in THIRD.items() if k != "terms_read_on"},
    {**OWN, "basis": "tdm"}, {**OWN, "ai_input_allowed_by": "Direção"}, {**OWN, "ai_input_allowed_on": "2026-12-24"},
    {**THIRD, "ai_input_allowed_by": "Direção", "ai_input_allowed_on": "2026-12-24"}, {**OWN, "outra": 1}])
def test_um_site_sem_o_registo_que_a_lei_pede_e_recusado(bad):
    with pytest.raises(ValidationError):
        _web(bad)


def test_ligar_sem_sites_repetir_ou_passar_do_teto_e_recusado():
    for sites in ([], [OWN, {**OWN, "host": "exemplo.pt"}], [{**OWN, "host": "exemplo.pt"}, {**THIRD, "host": "balcao.exemplo.pt"}], [{**OWN, "host": f"s{i}.pt"} for i in range(21)]):
        with pytest.raises(ValidationError):
            _web(*sites)


# ── base de conhecimento e verificação mensal (v0.1.231) ─────────────────────

@pytest.mark.parametrize("key", ["knowledge_base", "monthly"])
def test_os_interruptores_desligados_ausentes_do_blob_e_estritos(key):
    assert key not in Cfg(coherence={}).model_dump()["coherence"]
    assert Cfg(coherence={key: {}}).model_dump()["coherence"][key] == {"enabled": False}
    assert Cfg(coherence={key: {"enabled": True}}).model_dump()["coherence"][key] == {"enabled": True}
    for bad in ({"enabled": "true"}, {"enabled": 1}, {"outra": True}, True, None):
        with pytest.raises(ValidationError):
            Cfg(coherence={key: bad})


# ── candidaturas (v0.1.231) ──────────────────────────────────────────────────

RECORDS = {"instruction_by": "Presidência", "instruction_on": "2026-12-01", "instruction_ref": "Ofício 12/2026",
           "notice_where": "https://www.exemplo.pt/privacidade", "notice_on": "2026-12-02", "notice_confirmed_by": "Encarregado de proteção de dados",
           "impact_reviewed_on": "2026-12-03", "applies_from": "2027-01-01", "criterion": "Todas as candidaturas do aviso n.º 1/2027"}


def test_os_registos_das_candidaturas_sao_todos_obrigatorios_e_ausentes_nao_vao_para_o_blob():
    assert "applicants" not in Cfg(coherence={"enabled": True}).model_dump()["coherence"]
    out = Cfg(coherence={"enabled": True, "applicants": RECORDS}).model_dump(mode="json")["coherence"]
    assert out["applicants"] == {"enabled": False, **RECORDS}               # escrever os registos não liga; o interruptor é deste bloco
    assert Cfg(coherence={"applicants": {"enabled": True, **RECORDS}}).coherence.applicants.enabled is True
    for bad in ("true", 1, None):
        with pytest.raises(ValidationError):
            Cfg(coherence={"applicants": {"enabled": bad, **RECORDS}})
    for day in (1765324800, "1765324800", "2026-12-10T00:00:00", " 2026-12-10"):
        with pytest.raises(ValidationError):
            Cfg(coherence={"applicants": {**RECORDS, "applies_from": day}})
    for k in RECORDS:
        for bad in ({x: v for x, v in RECORDS.items() if x != k}, {**RECORDS, k: ""}, {**RECORDS, k: None}):
            with pytest.raises(ValidationError):
                Cfg(coherence={"applicants": bad})


@pytest.mark.parametrize("bad", [None, {**RECORDS, "outra": 1}, {**RECORDS, "instruction_on": "2999-01-01"}, {**RECORDS, "notice_on": "2999-01-01"},
                                 {**RECORDS, "impact_reviewed_on": "2999-01-01"}, {**RECORDS, "applies_from": "janeiro"}])
def test_registos_das_candidaturas_recusados(bad):
    with pytest.raises(ValidationError):
        Cfg(coherence={"applicants": bad})
