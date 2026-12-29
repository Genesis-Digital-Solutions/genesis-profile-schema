"""O percurso dos datasets tabulares num cliente fora do Azure (v0.1.244, 29 Dez 2026).

O servidor que o chart instala (`http://<cliente>-mcp-tabular/mcp`) não tem bloco `erp`: o percurso aparecia por usar. Passa a
contar, sem pedir para sempre o que lá não existe (indexação, curadoria, republicação). No Azure nada muda."""

import pytest

from genesis_profile_schema import module_progress as mp

CHART = {"name": "tabular", "url": "http://acme-dev-mcp-tabular/mcp", "auth": {"type": "bearer", "token_env": "TABULAR_MCP_TOKEN"}}
AZURE = {"name": "tab", "url": "https://mcp-tabular-acme.exemplo.pt/mcp", "erp": {"kind": "tabular", "datasets": {"a": {}}}}


def _run(*servers, enabled=True, module="tabular"):
    r = mp.evaluate_module(module, {"mcp": {"enabled": enabled, "servers": list(servers)}})
    return r, {s["key"]: s for s in r["steps"]}


def test_the_chart_server_counts_and_only_the_connection_is_left_to_confirm():
    for server in (CHART, {**CHART, "url": "http://ACME-dev-mcp-tabular/mcp"}, {**CHART, "erp": {"kind": "tabular"}}):
        r, steps = _run(server)
        assert r["in_use"] and mp.missing_steps(r) == []
        assert (steps["connection"]["state"], steps["connection"]["code"]) == ("unknown", "internal_address")
        assert [k for k, s in steps.items() if s["state"] is not None] == ["connection"]
        # Sem estado e à vista, o Studio dizia que o passo «fica como vem de origem».
        assert [k for k, s in steps.items() if s.get("visible", True)] == ["connection", "review"]
        assert not _run(server, module="erp")[0]["in_use"]


def test_turned_off_it_is_missing():
    assert _run({**CHART, "enabled": False})[1]["connection"]["missing"] == ["mcp.servers.enabled"]
    assert _run(CHART, enabled=False)[1]["connection"]["missing"] == ["mcp.enabled"]


def test_a_leftover_azure_server_does_not_count_next_to_it():
    """A indexação do Azure não corre lá: «não sabe qual atualizar» era falso."""
    for servers in ((CHART, AZURE), (AZURE, CHART), ({**AZURE, "enabled": False}, CHART)):
        assert _run(*servers)[1]["connection"]["code"] == "internal_address"


@pytest.mark.parametrize("url", ["https://acme-mcp-tabular.exemplo.pt/mcp", "http://acme-mcp-tabular.exemplo.pt/mcp", "http://acme-mcp-outro/mcp",
                                 "https://acme-mcp-tabular/mcp", "https://mcp-tabular-acme.exemplo.pt/mcp", "http://[x", "", None, 3])
def test_only_the_address_the_chart_gives(url):
    assert not _run({**CHART, "url": url})[0]["in_use"]


def test_on_azure_nothing_changes():
    r, steps = _run(AZURE)
    assert all(s.get("visible", True) for s in steps.values())
    assert r["in_use"] and steps["connection"]["state"] == "done"
    assert {steps[k]["state"] for k in ("indexing", "curation", "republish")} == {"unknown"}
    assert _run(AZURE, AZURE)[1]["connection"]["code"] == "several_servers"
    assert _run({**AZURE, "erp": {"kind": "tabular"}})[1]["connection"]["code"] == "no_datasets"
