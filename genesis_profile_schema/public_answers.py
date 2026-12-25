"""
genesis_profile_schema/public_answers.py — responder a DÚVIDAS nas conversas de qualificação (v0.1.233, 25 Dez 2026). Campos novos de
`channels.outbound.contact.qualification`, só no perfil do PRINCIPAL. Desenho: `CONTEXT_PACK_conversas_de_saida_com_duvidas.md`; parecer
`juridico/pareceres/2026-12-25-inqueritos-de-satisfacao-e-duvidas-em-conversas-de-saida.md` (B1 a B20).

  answers_enabled?     desligado por omissão
  answers_front?       a variante que guarda os documentos para o público. Serve só de sítio para eles: é Partilhada, tem índice próprio e
                       está DESLIGADA (não abre por link nem widget, porque herda do principal as ferramentas e as instruções)
  answers_text?        «O que dizer a quem está de fora»: uma nota curta do cliente ao assistente
  answers_documents?   [{source, title, version, updated?, valid_until?, confirmed_by, confirmed_at}]   o que alguém leu e confirmou
  handoff_topics?      assuntos que passam sempre a uma pessoa, a JUNTAR aos do produto (`fixed_topics`); nunca tiram nenhum
  handoff_reply?       {who, business_days}   quem responde às perguntas passadas e em que prazo, dito à pessoa
  answers_improve?     guardar as perguntas sem resposta, com nomes e contactos tapados, para melhorar os documentos (instrução do cliente)

A confirmação é do CONTEÚDO: `version` é a impressão do texto que está no índice (calcula-a o core). Um documento novo ou alterado deixa de
responder até ser confirmado outra vez. Sem `valid_until` vale `VALID_DAYS` depois de confirmado.

`answers_problems` é a regra única: chamam-na o core (ao gravar E em cada mensagem) e o Studio (ao gravar e ao promover). Devolve
`{loc, code}`, nunca o valor. Precisa das camadas das variantes como estão nos ficheiros delas, nunca do perfil já misturado: numa
Partilhada sem índice, o perfil misturado mostra o do principal. O que não se conseguiu ler conta como problema (falha fechada).

⚠️ ORDEM DE ROLLOUT: um core com um pin anterior recusa o perfil inteiro (`extra="forbid"`): o Studio só grava estes campos num core que
anuncie `contact_answers`.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, Iterable, List, Mapping, Optional, Set, Tuple

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_serializer

MAX_DOCUMENTS = 200
MAX_TOPICS = 20
TOPIC_MAX, TEXT_MAX, WHO_MAX, TITLE_MAX, SOURCE_MAX, BY_MAX = 80, 400, 60, 160, 1024, 200
MAX_BUSINESS_DAYS = 30
#: Sem data de validade na confirmação (parecer, B4).
VALID_DAYS = 365
VERSION_PATTERN = r"^v1:[0-9a-f]{64}$"
FRONT_PATTERN = r"^[a-z0-9-]{1,40}$"
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")

FIELDS = ("answers_enabled", "answers_front", "answers_text", "answers_documents", "handoff_topics", "handoff_reply", "answers_improve")
LOC = "channels.outbound.contact.qualification"

# Códigos estáveis (o core e o Studio traduzem-nos; nunca levam o valor).
ONLY_MAIN = "answers_only_in_main"
NO_FRONT = "answers_without_front"
FRONT_MISSING = "answers_front_missing"
FRONT_SEPARATE = "answers_front_not_shared"
FRONT_OPEN = "answers_front_open"
FRONT_NO_INDEX = "answers_front_without_index"
INDEX_SHARED = "answers_index_shared"
UNVERIFIED = "answers_index_unverified"
NO_DOCUMENTS = "answers_without_documents"
NO_PRIVACY = "answers_without_privacy_policy"
FRONT_CODES = (NO_FRONT, FRONT_MISSING, FRONT_SEPARATE, FRONT_OPEN, FRONT_NO_INDEX, INDEX_SHARED, UNVERIFIED)
CODES = (ONLY_MAIN, *FRONT_CODES, NO_DOCUMENTS, NO_PRIVACY)

#: Os assuntos que passam SEMPRE a uma pessoa (parecer, tabela B): (código, pt, en). O inglês vai nas instruções do assistente; os dois
#: aparecem no ecrã. A deteção é do modelo, por isso isto não é a trava: as travas são a base só com documentos confirmados, a citação
#: conferida antes de mostrar e não haver ferramentas que decidam ou consultem pedidos.
COMMON_TOPICS: Tuple[Tuple[str, str, str], ...] = (
    ("own_case", "O caso concreto da pessoa e o estado de um pedido", "the person's own case, or the status or data of a request"),
    ("advice", "Aconselhamento jurídico, fiscal, médico ou financeiro", "legal, tax, medical or financial advice"),
    ("complaint", "Reclamações, litígios e indemnizações", "complaints, disputes or compensation"),
    ("others_data", "Dados de saúde ou de outras pessoas", "health data or data about other people"),
)
COMPANY_TOPICS: Tuple[Tuple[str, str, str], ...] = (
    ("negotiate", "Negociar preços, descontos ou condições", "negotiating prices, discounts, availability or conditions"),
    ("purchase_case", "Devolução, garantia ou cancelamento de uma compra concreta", "a refund, warranty or cancellation of a specific purchase"),
    ("credit", "Crédito e capacidade de pagar", "credit or ability to pay"),
    ("product_safety", "Segurança de um produto perigoso", "the safety of a dangerous product"),
)
PUBLIC_TOPICS: Tuple[Tuple[str, str, str], ...] = (
    ("outcome", "Se um pedido vai ser aceite, ou se uma obra é viável", "whether a request will be granted or a building project is viable"),
    ("own_deadline", "Contar um prazo ou calcular uma taxa para o caso da pessoa", "counting a deadline or calculating a fee for the person's case"),
    ("benefits", "Direito a apoios sociais e candidaturas", "entitlement to social support, or applications for funding"),
    ("notices", "Notificações, recursos e denúncias", "official notices, appeals or reports of wrongdoing"),
    ("law", "Impostos e interpretação da lei", "taxes or how the law is interpreted"),
)


def _line(v: Any, what: str, cap: int, *, required: bool = True) -> str:
    """Texto simples numa linha: sem controlo nem invisíveis (vai para as instruções do assistente e para o ecrã)."""
    if not isinstance(v, str):
        raise ValueError(f"{what}: tem de ser texto")
    if len(v) > cap * 4:
        raise ValueError(f"{what}: no máximo {cap} caracteres")
    s = v.strip()
    if any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp", "Cs", "Co") for c in s):
        raise ValueError(f"{what}: texto numa linha, sem caracteres de controlo nem invisíveis")
    if len(s) > cap:
        raise ValueError(f"{what}: no máximo {cap} caracteres")
    if required and not s:
        raise ValueError(f"{what}: vazio")
    return s


def _day(v: Any, what: str) -> Optional[str]:
    if v is None or v == "":
        return None
    if not isinstance(v, str) or not _DATE_RE.fullmatch(v):
        raise ValueError(f"{what}: data no formato AAAA-MM-DD")
    try:
        date.fromisoformat(v)
    except ValueError:
        raise ValueError(f"{what}: data inválida") from None
    return v


class AnswersDocument(BaseModel):
    """Um documento que uma pessoa leu e confirmou para o público, na versão que leu."""
    model_config = ConfigDict(extra="forbid")

    source: str = Field(min_length=1, max_length=SOURCE_MAX)      # o `source_file` do índice, tal e qual
    title: str                                                    # o nome que a pessoa de fora vê
    version: str = Field(pattern=VERSION_PATTERN)
    updated: Optional[str] = None                                 # a data do documento, dita junto da resposta
    valid_until: Optional[str] = None
    confirmed_by: str
    confirmed_at: StrictInt = Field(ge=0, le=4102444800)

    @field_validator("title")
    @classmethod
    def _title(cls, v):
        return _line(v, "answers_documents.title", TITLE_MAX)

    @field_validator("confirmed_by")
    @classmethod
    def _by(cls, v):
        return _line(v, "answers_documents.confirmed_by", BY_MAX)

    @field_validator("updated", "valid_until", mode="before")
    @classmethod
    def _dates(cls, v, info):
        return _day(v, f"answers_documents.{info.field_name}")

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("updated", "valid_until"):
                if dados.get(k) is None:
                    dados.pop(k, None)
        return dados


class HandoffReply(BaseModel):
    """Quem responde às perguntas passadas e em que prazo. Só com os dois se diz à pessoa."""
    model_config = ConfigDict(extra="forbid")

    who: str
    business_days: StrictInt = Field(ge=1, le=MAX_BUSINESS_DAYS)

    @field_validator("who")
    @classmethod
    def _who(cls, v):
        return _line(v, "handoff_reply.who", WHO_MAX)


def clean_text(v: Any) -> Optional[str]:
    return None if v is None else (_line(v, "answers_text", TEXT_MAX, required=False) or None)


def clean_topics(v: Any) -> Optional[List[str]]:
    if v is None:
        return None
    if not isinstance(v, list) or len(v) > MAX_TOPICS:
        raise ValueError(f"handoff_topics: até {MAX_TOPICS} assuntos")
    out = [_line(t, "handoff_topics", TOPIC_MAX) for t in v]
    if len({t.casefold() for t in out}) != len(out):
        raise ValueError("handoff_topics: assuntos repetidos")
    return out or None


def clean_documents(v: Any) -> Any:
    if v is not None and len({d.source for d in v}) != len(v):
        raise ValueError("answers_documents: o mesmo documento duas vezes")
    return v or None


# ─── Leitura (perfis em dicionário: nunca levanta) ───────────────────────────


def qualification(profile: Any) -> Mapping[str, Any]:
    cur = profile
    for key in ("channels", "outbound", "contact", "qualification"):
        cur = cur.get(key) if isinstance(cur, Mapping) else None
    return cur if isinstance(cur, Mapping) else {}


def has_answers(profile: Any) -> bool:
    """O perfil (ou a camada) tem algum dos campos, mesmo desligado? Um core com um pin anterior recusava-o inteiro."""
    q = qualification(profile)
    return any(q.get(k) is not None for k in FIELDS)


def is_on(profile: Any) -> bool:
    return qualification(profile).get("answers_enabled") is True


def valid_until(doc: Mapping[str, Any]) -> Optional[date]:
    """O último dia em que o documento responde. None = sem data que se possa ler (não responde)."""
    try:
        if doc.get("valid_until"):
            return date.fromisoformat(str(doc["valid_until"]))
        return datetime.fromtimestamp(int(doc["confirmed_at"]), timezone.utc).date() + timedelta(days=VALID_DAYS)
    except (KeyError, TypeError, ValueError, OverflowError, OSError):
        return None


def documents(profile: Any, today: date, *, only_valid: bool = True) -> List[Dict[str, Any]]:
    """Os documentos confirmados, já conferidos campo a campo (um mal formado fica de fora); `only_valid` = dentro da validade."""
    raw = qualification(profile).get("answers_documents")
    out: List[Dict[str, Any]] = []
    seen: Set[str] = set()
    for item in raw[:MAX_DOCUMENTS] if isinstance(raw, list) else []:
        try:
            doc = AnswersDocument.model_validate(item).model_dump()
        except Exception:  # noqa: BLE001 — pydantic ou uma forma estranha: não conta como confirmado
            continue
        until = valid_until(doc)
        # Uma confirmação com data futura esticava o prazo: não conta (um dia de folga para os fusos).
        ahead = datetime.fromtimestamp(doc["confirmed_at"], timezone.utc).date() > today + timedelta(days=1)
        if doc["source"] in seen or (only_valid and (ahead or until is None or until < today)):
            continue
        seen.add(doc["source"])
        out.append(doc)
    return out


def fixed_topics(entity: Optional[str]) -> List[Tuple[str, str, str]]:
    """Os assuntos do produto para o tipo de entidade: `public`, `private`, ou por confirmar = os dois conjuntos."""
    extra: Tuple[Tuple[str, str, str], ...] = ()
    if entity != "public":
        extra += COMPANY_TOPICS
    if entity != "private":
        extra += PUBLIC_TOPICS
    return list(COMMON_TOPICS + extra)


# ─── A frente dos documentos ─────────────────────────────────────────────────


def index_names(profile: Any) -> List[str]:
    """`retrieval.search_index_names` como está escrito (lista ou CSV), sem espaços nem repetidos."""
    r = profile.get("retrieval") if isinstance(profile, Mapping) else None
    v = r.get("search_index_names") if isinstance(r, Mapping) else None
    items = v.split(",") if isinstance(v, str) else v if isinstance(v, (list, tuple)) else []
    out: List[str] = []
    for x in items:
        s = x.strip() if isinstance(x, str) else ""
        if s and s.lower() not in {o.lower() for o in out}:
            out.append(s)
    return out


def _slugs(base: Any, key: str) -> List[str]:
    mp = base.get("multiProfile") if isinstance(base, Mapping) else None
    v = mp.get(key) if isinstance(mp, Mapping) else None
    return [s.strip().lower() for s in v if isinstance(s, str) and s.strip()] if isinstance(v, list) else []


def known_fronts(base: Any) -> List[str]:
    """As variantes do principal, ligadas e desligadas: as camadas que `answers_problems` precisa de ler."""
    return list(dict.fromkeys(_slugs(base, "slugs") + _slugs(base, "disabledSlugs")))


def front_problem(slug: Any, base: Any, layers: Optional[Mapping[str, Any]], env_indexes: Iterable[str] = ()) -> Optional[str]:
    """Porque esta variante não serve para guardar os documentos do público, ou None. `layers` = {variante: o ficheiro dela}; None num
    valor (ou no todo) = não se leu. `env_indexes` = os índices do deployment, de quem os sabe (o core)."""
    s = str(slug or "").strip().lower()
    if not s:
        return NO_FRONT
    if s not in known_fronts(base):
        return FRONT_MISSING
    layer = layers.get(s) if isinstance(layers, Mapping) else None
    if not isinstance(layer, Mapping):
        return UNVERIFIED
    if layer.get("variantMode") == "separate":
        return FRONT_SEPARATE
    if s in _slugs(base, "slugs") and s not in _slugs(base, "disabledSlugs"):
        return FRONT_OPEN
    own = {n.lower() for n in index_names(layer)}
    if not own:
        return FRONT_NO_INDEX
    others = {n.lower() for n in index_names(base)} | {str(n).strip().lower() for n in env_indexes if str(n).strip()}
    if own & others:
        return INDEX_SHARED
    for other in known_fronts(base):
        if other == s:
            continue
        theirs = layers.get(other) if isinstance(layers, Mapping) else None
        if not isinstance(theirs, Mapping):
            return UNVERIFIED
        if own & {n.lower() for n in index_names(theirs)}:
            return INDEX_SHARED
    return None


def answers_problems(profile: Any, layers: Optional[Mapping[str, Any]] = None, env_indexes: Iterable[str] = (), *,
                     today: Optional[date] = None, layer: bool = False) -> List[Dict[str, str]]:
    """O que impede de responder a dúvidas. `profile` = o do principal, ou a camada de uma variante com `layer=True` (onde estes campos nunca
    se escrevem). Desligado não tem problemas: prepara-se à vontade."""
    if layer:
        return [{"loc": LOC, "code": ONLY_MAIN}] if has_answers(profile) else []
    if not is_on(profile):
        return []
    out: List[Dict[str, str]] = []
    problem = front_problem(qualification(profile).get("answers_front"), profile, layers, env_indexes)
    if problem:
        out.append({"loc": f"{LOC}.answers_front", "code": problem})
    if not documents(profile, today or datetime.now(timezone.utc).date()):
        out.append({"loc": f"{LOC}.answers_documents", "code": NO_DOCUMENTS})
    from .surveys import https_policy
    if not https_policy(profile):
        out.append({"loc": "frontend.privacyPolicyUrl", "code": NO_PRIVACY})
    return out


__all__ = ["AnswersDocument", "CODES", "COMMON_TOPICS", "COMPANY_TOPICS", "FIELDS", "FRONT_CODES", "FRONT_MISSING", "FRONT_NO_INDEX",
           "FRONT_OPEN", "FRONT_SEPARATE", "HandoffReply", "INDEX_SHARED", "LOC", "MAX_DOCUMENTS", "MAX_TOPICS", "NO_DOCUMENTS", "NO_FRONT",
           "NO_PRIVACY", "ONLY_MAIN", "PUBLIC_TOPICS", "TEXT_MAX", "TOPIC_MAX", "UNVERIFIED", "VALID_DAYS", "answers_problems",
           "clean_documents", "clean_text", "clean_topics", "documents", "fixed_topics", "front_problem", "has_answers", "index_names",
           "is_on", "known_fronts", "qualification", "valid_until"]
