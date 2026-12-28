"""tests/test_flow_documents.py — os nomes, os limites e o índice reservado dos documentos de um fluxo (contrato 519)."""
import pytest
from pydantic import ValidationError

from genesis_profile_schema import flow_documents as F
from genesis_profile_schema.client_profile_schema import ProfileRetrieval

DOC, V1, V2 = "fd_" + "a" * 16, "0" * 12, "1" * 12


@pytest.mark.parametrize("name", [F.INDEX, f" {F.INDEX.upper()} ", F.INDEX + "-obras", F.INDEX + "2"])
def test_o_indice_reservado_nunca_entra_no_perfil(name):
    with pytest.raises(ValidationError, match="reserved_index"):
        ProfileRetrieval(search_index_names=["geral", name])
    assert F.reserved_index_problem(f"geral,{name}") == name.strip()


def test_os_outros_indices_ficam_como_estavam():
    assert ProfileRetrieval(search_index_names=["geral", "genesis-atas"]).search_index_names == ["geral", "genesis-atas"]
    assert F.reserved_index_problem(None) is None and F.reserved_index_problem(["geral", 3]) is None


def test_uma_separada_tem_o_seu_indice():
    assert F.index_name("obras") == F.index_name("") == F.INDEX
    assert F.index_name("obras", own=True) == F.INDEX + "-obras" and F.is_reserved_index(F.index_name("obras", own=True))
    for bad in ("", "Obras", "-obras", "a/b", "a" * 41):
        with pytest.raises(ValueError):
            F.index_name(bad, own=True)


def test_duas_versoes_nunca_partilham_o_caminho():
    a, b = (F.source("", "obras", DOC, v, "Regras.pdf") for v in (V1, V2))
    assert a == f"-/obras/{DOC}/{V1}/Regras.pdf" and a != b and a.startswith(F.prefix("", "obras"))
    # Uma fila não é o começo de outra.
    assert not F.source("", "obras2", DOC, V1, "Regras.pdf").startswith(F.prefix("", "obras"))


@pytest.mark.parametrize("args", [("X", "obras", DOC, V1, "a.pdf"), ("", "../x", DOC, V1, "a.pdf"), ("", "..", DOC, V1, "a.pdf"),
                                  ("", "obras", "fd_x", V1, "a.pdf"), ("", "obras", DOC, "v1", "a.pdf"), ("", "obras", DOC, V1, "a/b.pdf"),
                                  ("", "obras\n", DOC, V1, "a.pdf")])
def test_um_caminho_que_nao_e_deste_modulo_recusa_se(args):
    with pytest.raises(ValueError):
        F.source(*args)


def test_o_nome_do_ficheiro():
    assert F.clean_name("C:\\Documentos\\Tabela  de taxas.XLSX") == "Tabela de taxas.XLSX"
    assert F.clean_name("pasta/Regulamento (2027).pdf") == "Regulamento (2027).pdf"
    for bad in (None, "", ".pdf", "..pdf", "sem extensão", "a.xlsm", "a.exe", "a.pdf.html", "a\u202efdp.docx", "a#b.pdf", "a%2f.pdf",
                "x" * 200 + ".pdf"):
        assert F.clean_name(bad) is None, bad
