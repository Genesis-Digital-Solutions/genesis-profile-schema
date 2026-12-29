"""checks/connections.py — ligações e pessoas: Servidores MCP, ERP, Datasets tabulares, Regras de ações, Assistente por MCP,
Variantes e Equipa."""

from __future__ import annotations

from typing import Any, List, Mapping, Set
from urllib.parse import unquote, urlsplit

from ..links import rule_in_front
from ..model import MAIN, NOTHING, Ctx, Outcome, decide, done, todo, unknown, worst
from ..values import dicts, dig, items, mapping, text


def servers_of(profile: Any) -> List[Mapping[str, Any]]:
    return dicts(dig(profile, "mcp.servers"))


def _active(profile: Any) -> List[Mapping[str, Any]]:
    return [s for s in servers_of(profile) if s.get("enabled") is not False]


def _address(url: Any) -> str:
    """`https` · `http` a um nome sem domínio (o core só o aceita ao servidor do pacote light dentro do cluster) · "" o resto."""
    try:
        parts = urlsplit(text(url))
        host, _port = parts.hostname, parts.port
    except ValueError:
        return ""
    scheme = parts.scheme.lower()
    return scheme if host and (scheme == "https" or (scheme == "http" and "." not in host)) else ""


def _is_chart_tabular(server: Mapping[str, Any]) -> bool:
    """O servidor tabular que o chart do pacote light instala (`http://<cliente>-mcp-tabular/mcp`), sem bloco `erp`."""
    url = text(server.get("url"))
    return _address(url) == "http" and (urlsplit(url).hostname or "").endswith("-mcp-tabular")


def _is_tabular(server: Mapping[str, Any]) -> bool:
    return mapping(server.get("erp")).get("kind") == "tabular" or _is_chart_tabular(server)


def _path(raw: str) -> str:
    """O caminho como o servidor o resolve (`front_isolation._norm_path` do core)."""
    for _ in range(4):
        plain = unquote(raw)
        if plain == raw:
            break
        raw = plain
    out: List[str] = []
    for seg in (s.split(";", 1)[0].strip() for s in raw.replace("\\", "/").split("/")):
        if seg == "..":
            out = out[:-1]
        elif seg not in ("", "."):
            out.append(seg)
    return "".join(f"/{s}" for s in out).lower()


def _target(url: Any) -> str:
    """host[:porta]/caminho, para comparar dois endereços do mesmo servidor (`_norm_url` do core, sem as formas que só o
    `requests` resolve: essas, a trava do Guardar recusa-as)."""
    raw = text(url)
    try:
        parts = urlsplit(raw if "://" in raw else f"https://{raw}")
        host, port = (parts.hostname or "").lower().rstrip("."), parts.port
    except ValueError:
        return ""
    default = {"http": 80, "https": 443}.get(parts.scheme.lower())
    return f"{host}{'' if port in (None, default) else f':{port}'}{_path(parts.path)}" if host else ""


def _secret_names(profile: Any) -> Set[str]:
    return {text(mapping(s.get("auth")).get(k)).upper() for s in servers_of(profile)
            for k in ("token_env", "client_id_env", "client_secret_env")} - {""}


def _from_main(ctx: Ctx) -> bool:
    """Uma Separada com um servidor, ou o segredo de um, do principal: o core recusa a frente (`isolation_problem`)."""
    if not ctx.front.separate or ctx.front.base is None:
        return False
    targets = [{_target(s.get("url")) for s in servers_of(p)} - {""} for p in (ctx.profile, ctx.front.base)]
    return bool(targets[0] & targets[1] or _secret_names(ctx.profile) & _secret_names(ctx.front.base))


def mcp_server(ctx: Ctx) -> Outcome:
    active = _active(ctx.profile)
    if _from_main(ctx):
        return todo("mcp.servers.url", code="server_of_main")
    if active and ctx.front.separate and ctx.front.base is None:
        return unknown("main_not_read")
    schemes = {_address(s.get("url")) for s in active if text(s.get("name"))}
    if "https" in schemes:
        return done()
    if "http" in schemes:
        return unknown("internal_address")
    return todo("mcp.servers.url" if active else "mcp.servers.enabled")


def _server_auth(server: Mapping[str, Any]) -> Outcome:
    auth = mapping(server.get("auth"))
    kind = text(auth.get("type")) or "none"
    if kind == "none":
        return decide("mcp.servers.auth.type")
    if kind == "oauth2":
        return unknown("account_not_seen")
    needed = ("token_env",) if kind == "bearer" else ("header_name", "token_env")
    bad = [f"mcp.servers.auth.{k}" for k in needed if not text(auth.get(k))]
    return todo(*bad) if bad else done()


def mcp_auth(ctx: Ctx) -> Outcome:
    active = _active(ctx.profile)
    return worst([_server_auth(s) for s in active]) if active else todo("mcp.servers.enabled")


def erp_in_use(ctx: Ctx) -> Outcome:
    """Um servidor com o bloco do ERP (SAP, Cosmos…) que não é o dos datasets tabulares."""
    return done() if any(mapping(s.get("erp")) and not _is_tabular(s) for s in servers_of(ctx.profile)) else todo()


def tabular_in_use(ctx: Ctx) -> Outcome:
    return done() if any(_is_tabular(s) for s in servers_of(ctx.profile)) else todo()


def tabular_on_chart(ctx: Ctx) -> bool:
    """Um cliente fora do Azure: os datasets ligam-se nos valores do chart, sem indexação, curadoria nem catálogo a republicar."""
    return any(_is_chart_tabular(s) for s in servers_of(ctx.profile))


def tabular_connection(ctx: Ctx) -> Outcome:
    """A indexação só escreve no perfil quando há exatamente UM servidor tabular. Os datasets do servidor do chart vivem nos
    valores do chart, que o perfil não mostra: por confirmar, nunca em falta. Com ele, um do Azure que tenha sobrado não conta."""
    servers = servers_of(ctx.profile)
    chart = [s for s in servers if _is_chart_tabular(s)]
    tab = chart or [s for s in servers if _is_tabular(s)]
    if not chart and len(tab) != 1:
        return todo("mcp.servers.erp", code="several_servers" if tab else None)
    if dig(ctx.profile, "mcp.enabled") is not True or all(s.get("enabled") is False for s in tab):
        return todo("mcp.enabled" if dig(ctx.profile, "mcp.enabled") is not True else "mcp.servers.enabled")
    if chart:
        return unknown("internal_address")
    return done() if mapping(mapping(tab[0].get("erp")).get("datasets")) else todo("mcp.servers.erp", code="no_datasets")


def action_rules_rules(ctx: Ctx) -> Outcome:
    from ...action_rules import ERROR, action_rules_problems, known_fronts_of
    rules = [r for r in dicts(dig(ctx.profile, "actionRules.rules"))
             if r.get("log_only") is not True and rule_in_front(r, ctx.front)]
    if not rules:
        return decide("actionRules.rules")
    fronts = known_fronts_of(ctx.front.base) if ctx.front.variant and ctx.front.base is not None else None
    bad = {p["rule_id"] for p in action_rules_problems(ctx.profile, known_fronts=fronts) if p["severity"] == ERROR}
    return done() if any(text(r.get("id")) and r.get("id") not in bad for r in rules) \
        else todo("actionRules.rules", code="invalid_rules")


# ── Assistente por MCP: a app e as aplicações são do principal; ligar é de cada frente ──

def mcp_server_app(ctx: Ctx) -> Outcome:
    if ctx.front.variant:
        return MAIN
    return done() if text(dig(ctx.profile, "mcpServer.app_id")) else todo("mcpServer.app_id")


def _channels_on(profile: Any) -> List[str]:
    """Os canais ligados: `mcp` pelo `mcpServer.enabled`, `a2a` pelo `mcpServer.a2a.enabled`."""
    on = {"mcp": dig(profile, "mcpServer.enabled") is True, "a2a": dig(profile, "mcpServer.a2a.enabled") is True}
    return [ch for ch, v in on.items() if v]


def mcp_server_clients(ctx: Ctx) -> Outcome:
    from ...mcp_server import CHANNELS, admits
    if ctx.front.variant:
        return MAIN
    clients = dicts(dig(ctx.profile, "mcpServer.clients"))
    # Cada canal ligado precisa da sua aplicação; com nenhum ligado ainda, serve uma de qualquer um.
    channels = _channels_on(ctx.profile) or CHANNELS
    served = [ch for ch in channels if any(admits(c, ch) for c in clients)]
    return done() if served and (channels is CHANNELS or served == channels) else todo("mcpServer.clients")


def mcp_server_enable(ctx: Ctx) -> Outcome:
    on = _channels_on(ctx.profile)
    if ctx.front.separate:                                   # nunca é servida: só há o que fazer se estiver ligada
        return todo("mcpServer.enabled", code="separate_never_served") if on else NOTHING
    if not on:
        return todo("mcpServer.enabled")
    login = ctx.fact("mcp_chat_login")                       # a regra do core sobre os emissores: vem de quem chama
    if login == "yes":
        return done()
    return todo("link:login") if login == "no" else unknown("chat_login")


def variants_create(ctx: Ctx) -> Outcome:
    slugs = [s for s in items(dig(ctx.profile, "multiProfile.slugs")) if text(s)]
    return done() if slugs else decide("multiProfile.slugs")


def team_enable_areas(ctx: Ctx) -> Outcome:
    team = mapping(ctx.profile.get("team"))
    if team.get("enabled") is not True:
        return todo("team.enabled")
    return done() if team.get("entry") == "team" or any(v is True for v in mapping(team.get("modules")).values()) \
        else todo("team.modules")


CHECKS = {f.__name__: f for f in (
    mcp_server, mcp_auth, erp_in_use, tabular_in_use, tabular_connection, action_rules_rules, mcp_server_app, mcp_server_clients,
    mcp_server_enable, variants_create, team_enable_areas)}
