"""Percursos `erp`, `mcp` e `tabular` num cliente fora do Azure (29 Dez 2026).

A consola MCP do Studio esconde nesses clientes o que cria ou lê recursos do Azure (`backend/mcp_outside_azure.py`). Um passo
que mande carregar num desses botões tem de dizer, nas duas línguas, o que se faz sem eles."""

import pytest

from genesis_profile_schema import module_guides as mg

MODULES = ("erp", "mcp", "tabular")
#: O que só existe (ou só tem efeito) num cliente do Azure, com o nome do ecrã.
AZURE_ONLY = {
    "pt": ("🔌 Ligar ERP", "➕ Adaptador MCP", "Guardar secret no KV", "Verificar tokens MCP", "opção «Datasets Tabulares»",
           "🧭 Semântica dos datasets (curadoria)", "📖 Glossário do cliente", "♻️ Republicar catálogo", "📊 Datasets tabulares (leitura)"),
    "en": ("🔌 Connect ERP", "➕ MCP adapter", "Save secret to KV", "Check MCP tokens", "«Tabular Datasets» option",
           "🧭 Dataset semantics (curation)", "📖 Client glossary", "♻️ Republish catalogue", "📊 Tabular datasets (read-only)"),
}
SAYS = {"pt": "Fora do Azure", "en": "Outside Azure"}


def _text(module, key, lang):
    step = next(s for s in mg.get_guide(module)["steps"] if s["key"] == key)
    parts = [step.get("purpose"), step.get("when"), (step.get("screen") or {}).get("where")]
    return " ".join(p[lang] for p in parts if p)


def _all(lang):
    return {(m, s["key"]): _text(m, s["key"], lang) for m in MODULES for s in mg.get_guide(m)["steps"]}


@pytest.mark.parametrize("lang", ["pt", "en"])
def test_a_step_with_an_azure_button_says_so(lang):
    texts = _all(lang)
    stale = [b for b in AZURE_ONLY[lang] if not any(b in t for t in texts.values())]
    assert stale == [], "nomes que nenhum passo cita: esta lista envelheceu"
    assert [k for k, t in texts.items() if any(b in t for b in AZURE_ONLY[lang]) and SAYS[lang] not in t] == []
    assert all(SAYS[lang] in mg.get_guide(m)["summary"][lang] for m in MODULES)


@pytest.mark.parametrize("lang, add, client, box", [
    ("pt", "«+ Adicionar server»", "<cliente>", "nunca na caixa «Segredos do cluster»"),
    ("en", "«+ Add server»", "<client>", "never in the client page's «Cluster secrets» box"),
])
def test_what_to_do_without_the_buttons(lang, add, client, box):
    for module, key in (("erp", "adapter"), ("mcp", "server"), ("tabular", "connection")):
        assert add in _text(module, key, lang), (module, key)
    # O core lê `<cliente>-secrets`. O `genesis.env` alimenta outro Secret, de onde um agente on-prem anterior ao 0.38.0 só
    # copia as chaves da instalação: indicá-lo para a chave de um servidor MCP deixava-o sem credencial, sem erro.
    auth = _text("mcp", "auth", lang)
    assert f"{client}-secrets" in auth and box in auth and "genesis.env" not in auth
    # Fora do Azure o core não manda o token de um adaptador (`token_binding.py`), salvo o do tabular do chart.
    assert {"pt": "só no Azure, o token do adaptador", "en": "on Azure only, the adapter token"}[lang] in auth
    assert "TABULAR-S3-KEY-ID" in _text("tabular", "indexing", lang)
    connection = _text("tabular", "connection", lang)
    for piece in ("mcpTabular.enabled", "mcpTabular.datasets", "mcpTabular.s3Egress.cidrs", f"http://{client}-mcp-tabular/mcp", "TABULAR_MCP_TOKEN"):
        assert piece in connection, piece
