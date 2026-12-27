"""
module_progress/login.py — o login de uma frente está configurado? Espelho de `config/login_check.py` e
`core/identity/ms_issuer.py` do genai-core (o que o core valida), com os casos partilhados em `tests/fixtures/`.

O core também valida pelo login definido no servidor (`AZURE_TENANT_ID` + `AZURE_API_AUDIENCE`), que o perfil não mostra:
nesse caso a resposta é `ENV`, por confirmar, e nunca «por fazer».
"""

from __future__ import annotations

import re
from typing import Any, List, Mapping, Optional
from urllib.parse import urlsplit

from .values import dicts, mapping, text

READY, MISSING, ENV = "ready", "missing", "env"

_GUID = re.compile(r"[0-9a-fA-F]{8}-(?:[0-9a-fA-F]{4}-){3}[0-9a-fA-F]{12}")
_CLIENT_ID = re.compile(r"[A-Za-z0-9._:/-]{1,200}")
_MS_TYPES = ("msal", "ms", "azure", "entra", "aad")
_MS_HOSTS = ("login.microsoftonline.com", "sts.windows.net")
_CIAM = ".ciamlogin.com"
#: O nome do segredo da identidade do widget: só esta família (core `core/identity/widget_secret_ref.py`).
_WIDGET_SECRET = re.compile(r"WIDGET-IDENTITY-SECRET(?:-[A-Z0-9]{1,24}){0,2}")


def auth_of(profile: Any) -> Mapping[str, Any]:
    return mapping(mapping(mapping(profile).get("frontend")).get("auth"))


def mode_of(profile: Any) -> str:
    return text(auth_of(profile).get("mode")).lower()


def effective_mode(profile: Any, *, separate: bool = False, server: Any = None) -> Optional[str]:
    """O modo que o core usa: o do perfil, senão o `AUTH_MODE` do servidor (nunca numa Separada), senão o opcional. `server` = o
    `AUTH_MODE` lido por quem chama ("" = o servidor não o define); None = por ler, e sem modo no perfil não se sabe."""
    mode = mode_of(profile)
    if mode or separate:
        return mode or "optional"
    return None if not isinstance(server, str) else server.strip().lower() or "optional"


def _https_host(issuer: str) -> str:
    try:
        parts = urlsplit(issuer)
        host, port = (parts.hostname or "").lower(), parts.port
    except ValueError:
        return ""
    if parts.scheme.lower() != "https" or port not in (None, 443) or parts.username or parts.password:
        return ""
    return host


def _is_ms(issuer: str) -> bool:
    return _https_host(issuer) in _MS_HOSTS


def _is_ciam(issuer: str) -> bool:
    host = _https_host(issuer)
    return len(host) > len(_CIAM) and host.endswith(_CIAM)


def _names_ms(issuer: str) -> bool:
    try:
        return (urlsplit(issuer if "://" in issuer else "https://" + issuer).hostname or "").lower() in _MS_HOSTS
    except ValueError:
        return False


def _usable(p: Mapping[str, Any]) -> bool:
    if not text(p.get("audience")):
        return False
    issuer = text(p.get("issuer"))
    is_ms = text(p.get("type")).lower() in _MS_TYPES or (bool(text(p.get("tenant_id"))) and _names_ms(issuer))
    if is_ms and issuer and not _is_ms(issuer) and not _is_ciam(issuer):
        # Entrada da Microsoft com o emissor de outro: o core ignora o endereço e só a aceita pelo tenant (`_ms_entry_flaws`).
        return bool(_GUID.fullmatch(text(p.get("tenant_id"))))
    return bool(issuer) or (text(p.get("type")).lower() in _MS_TYPES and bool(text(p.get("tenant_id"))))


def usable_issuers(auth: Any) -> List[Mapping[str, Any]]:
    return [p for p in dicts(mapping(auth).get("providers")) if _usable(p)]


def _without_apps(p: Mapping[str, Any]) -> bool:
    """Um emissor fora da Microsoft sem aplicações autorizadas válidas: o core ignora-o."""
    issuer = text(p.get("issuer"))
    if not issuer or not text(p.get("audience")) or text(p.get("type")).lower() not in ("", "oidc") or _is_ciam(issuer):
        return False
    if _is_ms(issuer) or (text(p.get("tenant_id")) and _names_ms(issuer)):
        return False
    apps = p.get("allowed_client_ids")
    return not any(_CLIENT_ID.fullmatch(text(a)) for a in (apps if isinstance(apps, list) else []))


def _first_scope(auth: Mapping[str, Any]) -> str:
    scopes = auth.get("apiScopes")
    return text(scopes[0]) if isinstance(scopes, list) and scopes else ""


def _env_may_serve(auth: Mapping[str, Any]) -> bool:
    """`env_login_serves` do core: o site pede o token ao Entra de empresa e o perfil não monta um emissor próprio."""
    if (auth.get("provider") or "msal") == "msal" and text(auth.get("tenantId")) and _first_scope(auth):
        return False
    provider = (text(auth.get("provider")) or "msal").lower()
    if provider == "msal":
        return (text(auth.get("tenantMode")) or "single").lower() != "ciam" and not _is_ciam(text(auth.get("authority")))
    return provider == "oidc" and _is_ms(text(auth.get("authority")))


def login_problem(profile: Any) -> Optional[str]:
    """`login_problem` do core sem as variáveis do servidor: None = sem login no site, ou um login que o core valida."""
    auth = auth_of(profile)
    if mode_of(profile) == "none" or not text(auth.get("clientId")):
        return None
    provider = (text(auth.get("provider")) or "msal").lower()
    if provider == "oidc" and not text(auth.get("authority")):
        return "oidc_without_authority"
    if any(_without_apps(p) for p in dicts(auth.get("providers"))):
        return "oidc_without_client_ids"
    if usable_issuers(auth):
        return None
    if (provider == "msal" and (text(auth.get("tenantMode")) or "single").lower() != "ciam"
            and _GUID.fullmatch(text(auth.get("tenantId"))) and _first_scope(auth)):
        return None
    return "login_not_validatable"


def login_state(profile: Any, *, separate: bool = False) -> str:
    """`READY` o core valida-o pelo perfil · `ENV` só com o login definido no servidor, que daqui não se vê · `MISSING`.
    Uma Separada nunca usa o login do servidor."""
    auth = auth_of(profile)
    if not text(auth.get("clientId")):
        return MISSING
    problem = login_problem(profile)
    if problem is None:
        return READY
    return ENV if problem == "login_not_validatable" and not separate and _env_may_serve(auth) else MISSING


def issuers_needed(auth: Any) -> bool:
    """O Tenant ID não chega: várias organizações, External ID ou outro fornecedor."""
    a = mapping(auth)
    return text(a.get("provider")).lower() == "oidc" or text(a.get("tenantMode")).lower() in ("multi", "ciam")


def widget_secret_ok(ref: Any) -> bool:
    return bool(_WIDGET_SECRET.fullmatch(text(ref)))


__all__ = ["ENV", "MISSING", "READY", "auth_of", "effective_mode", "issuers_needed", "login_problem", "login_state", "mode_of",
           "usable_issuers", "widget_secret_ok"]
