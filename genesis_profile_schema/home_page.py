"""
home_page.py — a personalização do Início do cliente (`frontend.home`, v0.1.189, épico Plataforma de Módulos §4.1,
fase 2 item 1).

O Início (`frontend.features.enableHome`, v0.1.186) mostra a cada pessoa as áreas a que ELA tem acesso. Este bloco
muda só COMO aparece — nunca quem vê o quê (isso é o `access` de cada frente e o papel «Entrar na frente», decididos
no genai-core `core/home/fronts.py`):

  • `title`, `lead`, `footer` — os textos da página, por língua. Vazio = o texto padrão do produto (o fecore tem-no
    nas 8 línguas); `title` vazio = a saudação automática («Bom dia, Ana»).
  • `areas` — por área: `name`, `description` (por língua), `icon` (lista fechada), `color` e `order`. A chave é o id
    da área: `base` (o perfil principal), o slug de uma variante e, mais tarde, `gaibo` e os módulos (itens 2 e 3 da
    fase 2 usam a mesma chave). Campo vazio = o que já sai do perfil da área.

Só conta no perfil PRINCIPAL (o core lê o base, como o `enableHome`). Sem `max_length` nos textos (regra do schema): os
tetos do que sai para o browser vivem no core, e o Studio mostra o contador.

Cor: tem de se ler sobre o fundo dos cartões nos dois temas do fecore — contraste ≥ 3:1 (WCAG 1.4.11, elementos
gráficos) contra `HOME_SURFACE_LIGHT` E `HOME_SURFACE_DARK`, os `--bg-surface` por omissão do fecore
(`src/styles/tokens.css`). Contra superfícies FIXAS de propósito: um tema mudado mais tarde nunca faz um perfil gravado
deixar de validar (o Studio avisa, sem bloquear, quando o tema do próprio cliente não chega ao contraste).
"""

from __future__ import annotations

import re
from typing import Dict, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, field_validator

# Mapa {língua: texto} — o NOME do alias é o que marca o campo como multilíngue (`i18n_fields.py`).
I18nMap = Dict[str, str]

#: Id da área do perfil principal e (fase 2, item 2) do GAIBO. As variantes usam o slug.
HOME_AREA_BASE = "base"
HOME_AREA_GAIBO = "gaibo"
#: O mesmo formato dos slugs das variantes (`action_rules._FRONT_SLUG`), que também cobre `base` e `gaibo`.
HOME_AREA_ID_PATTERN = r"^[a-z0-9][a-z0-9-]{0,39}$"

#: Endereço do GAIBO do cliente para o cartão «Administração» do Início (v0.1.190, fase 2 item 2): só `https://` e o
#: nome do servidor — sem caminho, porta, utilizador nem query (o fecore abre-o noutra janela). É o mesmo no dev e
#: no prod (um GAIBO por cliente; na promoção só se re-associa), por isso vive no perfil. Escreve-o o Studio a partir
#: da instalação do GAIBO; `internal` no `exposure` — o cliente não o muda (seria um link para qualquer site). Só
#: `*.azurestaticapps.net` — o mesmo que a instalação aceita (`RE_SWA_HOST` do Studio): nem a Genesis aponta o
#: cartão para outro site por engano (revisão de segurança de 29 Nov 2026). Domínio próprio = alargar aqui primeiro.
GAIBO_URL_PATTERN = r"^(https://[a-z0-9-]{1,60}(?:\.[0-9]{1,3})?\.azurestaticapps\.net)?$"
_AREA_ID = re.compile(HOME_AREA_ID_PATTERN, re.ASCII)

#: Os ícones que uma área (e um starter, no Studio) pode ter — TODOS os do `app-icon` do fecore, para haver
#: variedade (29 Nov 2026, Bruno; antes eram 40), menos `home` (o do próprio botão «Início»). Os 40 de antes vêm
#: primeiro (são os que o seletor mostra no topo). Continua uma lista FECHADA: só nomes que o fecore sabe desenhar
#: chegam ao browser (há teste no fecore). Ícone novo no fecore = acrescentar aqui no fim.
HOME_ICONS: Tuple[str, ...] = (
    "message-square", "messages-square", "bot", "sparkles", "inbox", "clipboard-list", "clipboard-check",
    "file-text", "file-search", "folder", "archive", "scroll-text", "mic", "headphones", "phone", "mail",
    "megaphone", "calendar", "landmark", "building", "building-2", "users", "user-check", "briefcase", "scale",
    "gavel", "shield-check", "euro", "receipt", "calculator", "chart-bar", "book-open", "graduation-cap",
    "heart-pulse", "stethoscope", "leaf", "truck", "wrench", "map-pin", "globe", "panel-left", "square-pen",
    "search", "history", "ellipsis", "pencil", "pin", "pin-off", "file-down", "trash", "copy", "refresh-ccw",
    "rotate-ccw", "thumbs-up", "thumbs-down", "volume-1", "volume-2", "volume-off", "volume-x", "share-2",
    "mic-off", "square", "paperclip", "arrow-up", "send", "trophy", "circle-help", "brain", "search-check",
    "lightbulb", "cpu", "check-circle", "loader", "zap", "check", "x", "expand", "shrink", "chevron-left",
    "chevron-right", "chevron-up", "chevron-down", "log-out", "log-in", "sun", "moon", "help", "banknote",
    "coins", "credit-card", "wallet", "chart-line", "chart-pie", "trending-up", "trending-down", "percent",
    "dollar-sign", "target", "award", "badge-check", "handshake", "key-round", "ruler", "hammer", "bed", "map",
    "compass", "heart", "pill", "activity", "thermometer", "cross", "user", "user-plus", "smile", "at-sign",
    "bell", "calendar-days", "clock", "timer", "hourglass", "folder-open", "book", "newspaper", "bookmark",
    "database", "server", "cloud", "download", "upload", "code", "settings", "sliders-horizontal", "shield",
    "shield-alert", "lock", "unlock", "wifi", "smartphone", "laptop", "monitor", "printer", "link", "layers",
    "shopping-cart", "shopping-bag", "package", "store", "tag", "gift", "ticket", "plane", "car", "utensils",
    "coffee", "umbrella", "mountain", "factory", "gauge", "plug", "battery", "flame", "droplet", "languages",
    "flask", "atom", "star", "flag", "info", "alert-triangle", "eye", "camera", "image", "video", "music",
    "play", "rocket", "filter", "list", "crown", "gem", "palette",
)

#: Paleta sugerida no Studio — todas passam o contraste nos dois temas (há teste). Uma cor livre também é aceite, se
#: passar o mesmo teste.
HOME_COLOR_PALETTE: Tuple[Tuple[str, str], ...] = (
    ("#117A8F", "Petróleo"), ("#3A6CD4", "Azul"), ("#8358D6", "Violeta"), ("#17805F", "Verde"),
    ("#A86A0A", "Âmbar"), ("#C0522E", "Terracota"), ("#C2407A", "Framboesa"), ("#557392", "Ardósia"),
    ("#5E7F1F", "Oliva"), ("#5867DB", "Índigo"),
)

HOME_SURFACE_LIGHT = "#FFFFFF"
HOME_SURFACE_DARK = "#172334"
HOME_MIN_CONTRAST = 3.0
_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def _luminance(hex_color: str) -> float:
    def ch(v: int) -> float:
        c = v / 255
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color[i:i + 2], 16) for i in (1, 3, 5))
    return 0.2126 * ch(r) + 0.7152 * ch(g) + 0.0722 * ch(b)


def contrast_ratio(a: str, b: str) -> float:
    """Contraste WCAG 2 entre duas cores `#RRGGBB`."""
    la, lb = _luminance(a), _luminance(b)
    hi, lo = max(la, lb), min(la, lb)
    return (hi + 0.05) / (lo + 0.05)


def home_color_readable(color: str, light: str = HOME_SURFACE_LIGHT, dark: str = HOME_SURFACE_DARK) -> bool:
    """A cor lê-se sobre as duas superfícies (≥ 3:1 em cada). Uma cor mal formada nunca passa."""
    if not isinstance(color, str) or not _HEX.fullmatch(color):
        return False
    return all(contrast_ratio(color, s) >= HOME_MIN_CONTRAST for s in (light, dark))


class ProfileFrontendHomeArea(BaseModel):
    """Como uma área aparece no Início. Tudo opcional: vazio = o que vem do perfil da área."""
    model_config = ConfigDict(extra="allow")

    name: I18nMap = Field(default_factory=dict)
    description: I18nMap = Field(default_factory=dict)
    icon: str = ""
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")
    order: Optional[int] = Field(default=None, ge=0)

    @field_validator("icon", mode="before")
    @classmethod
    def _icon_nulo_e_nenhum(cls, v):
        return "" if v is None else v

    @field_validator("icon")
    @classmethod
    def _icon_da_lista(cls, v: str) -> str:
        v = (v or "").strip()
        if v and v not in HOME_ICONS:
            raise ValueError("ícone fora da lista do Início (HOME_ICONS)")
        return v

    @field_validator("color", mode="before")
    @classmethod
    def _cor_vazia_e_nenhuma(cls, v):
        return None if v is None or (isinstance(v, str) and not v.strip()) else v

    @field_validator("color")
    @classmethod
    def _cor_legivel(cls, v: Optional[str]) -> Optional[str]:
        if v is None:
            return None
        if not home_color_readable(v):
            raise ValueError("cor sem contraste suficiente nos temas claro e escuro (mínimo 3:1)")
        return v


class ProfileFrontendHome(BaseModel):
    """Personalização do Início do cliente — só no perfil principal."""
    model_config = ConfigDict(extra="allow")

    title: I18nMap = Field(default_factory=dict)
    lead: I18nMap = Field(default_factory=dict)
    footer: I18nMap = Field(default_factory=dict)
    areas: Dict[str, ProfileFrontendHomeArea] = Field(default_factory=dict)
    #: Vazio = sem cartão do GAIBO. Quem o vê: quem tem «Gerir a equipa» (`team.manage`) — decide o core.
    gaiboUrl: str = Field(default="", max_length=253, pattern=GAIBO_URL_PATTERN)

    @field_validator("gaiboUrl", mode="before")
    @classmethod
    def _gaibo_url_normalizado(cls, v):
        if v is None:
            return ""
        if isinstance(v, str):
            v = v.strip()
            return v[:-1].lower() if v.endswith("/") else v.lower()
        return v

    @field_validator("areas")
    @classmethod
    def _ids_validos(cls, v: Dict[str, ProfileFrontendHomeArea]) -> Dict[str, ProfileFrontendHomeArea]:
        bad = [k for k in v if not isinstance(k, str) or not _AREA_ID.fullmatch(k)]
        if bad:
            raise ValueError("id de área inválido no Início (base, gaibo ou o slug de uma variante)")
        return v
