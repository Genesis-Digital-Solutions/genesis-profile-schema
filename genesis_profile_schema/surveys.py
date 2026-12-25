"""
genesis_profile_schema/surveys.py — `surveys` (v0.1.232, 25 Dez 2026): os inquéritos de satisfação, fase 1. Uma a quatro
perguntas no FIM DA CONVERSA (site e widget), sobre o ASSISTENTE. Desenho: `CONTEXT_PACK_inqueritos_de_satisfacao.md`; parecer
`juridico/pareceres/2026-12-25-inqueritos-de-satisfacao-e-duvidas-em-conversas-de-saida.md` (A1 a A22).

  surveys: {
    items: [{id, name, enabled=false, moment, mode, questions: [...], comment?}],   # até 5
    workers_informed?: {by, date},          # quem, do lado do cliente, confirmou que informou os trabalhadores, e quando (A15)
    complaint_url?                          # onde se apresenta uma reclamação (A12)
  }

  moment   after_request    logo que um pedido fica registado na conversa. Ainda ninguém o tratou: pergunta-se se foi fácil
           after_questions  numa conversa só de perguntas, passado um tempo sem mensagens
  mode     confidential     (por omissão) a resposta liga-se à conversa por um código durante 90 dias
           anonymous        só se somam totais: sem comentário e sem nada que ligue a resposta à conversa (A9)
  question {id, type: scale|yes_no|choice, text, low?, high?, options?}
  comment  {label}          a única resposta aberta, opcional; só no modo confidencial

Os `Literal` daqui não crescem: um core com este pin recusava o perfil inteiro com um valor novo. A fase 2 (email e SMS, depois de um
pedido tratado) leva uma chave própria ao lado de `items`.

Um inquérito é um formulário fixo: sem modelo e sem tarefa do agente. Desligado e ausente do blob por omissão.

O QUE SE RECUSA AO GRAVAR (`survey_problems`, a MESMA função no core e no Studio; `{loc, code}`, nunca o valor)
  sempre       promoção, prémio, produto ou avaliação pública; dados sensíveis ou de identificação; avaliar quem atendeu;
               «ficou resolvido?» depois de um pedido; endereços no texto; anónimo com comentário
  ligado       política de privacidade publicada; responsável pelo tratamento identificado; trabalhadores informados, com quem e
               quando; um só inquérito ligado por momento
O core volta a aplicar tudo antes de mostrar um inquérito (`active_surveys`): um perfil que deixe de cumprir deixa de perguntar.

Por frente. Uma Partilhada herda os do principal, com os outros blocos dele; uma Separada nunca herda. Os totais contam-se
por frente.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from datetime import date, datetime, timedelta, timezone
from typing import Any, Dict, List, Literal, Mapping, Optional, Tuple

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_serializer, model_validator

from .surveys_terms import OUTCOME, PROMO, SENSITIVE, WORKER, has_link, refused_kind

#: O mesmo alias dos outros módulos: `{língua: texto}` (o nome é a marca que o `i18n_fields.py` procura).
I18nMap = Dict[str, str]

MAX_SURVEYS = 5
MAX_QUESTIONS = 4
MIN_OPTIONS, MAX_OPTIONS = 2, 6
NAME_MAX, QUESTION_MAX, LABEL_MAX, OPTION_MAX, BY_MAX, URL_MAX = 60, 160, 30, 60, 120, 500
MAX_LANGS = 20
SCALE_MIN, SCALE_MAX = 1, 5

AFTER_REQUEST, AFTER_QUESTIONS = "after_request", "after_questions"
MOMENTS = (AFTER_REQUEST, AFTER_QUESTIONS)
CONFIDENTIAL, ANONYMOUS = "confidential", "anonymous"
MODES = (CONFIDENTIAL, ANONYMOUS)
SCALE, YES_NO, CHOICE = "scale", "yes_no", "choice"
QUESTION_TYPES = (SCALE, YES_NO, CHOICE)
YES_NO_VALUES = ("yes", "no")

#: Prazos e mínimos do parecer (A10, A17). O cliente não os muda na F1; vivem aqui para o core, o ecrã e o texto dizerem o mesmo.
LINK_DAYS, COMMENT_DAYS, NOTES_DAYS = 90, 180, 365
MIN_AVERAGE, MIN_DISTRIBUTION = 5, 10

ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,31}$"
_ID_RE = re.compile(ID_PATTERN)
_LANG_RE = re.compile(r"[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})?")
_DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
#: Um https simples, com um nome de domínio e sem credenciais nem porta (sai no ecrã público). A regra do core para a política de
#: privacidade (`qualify/forms.privacy_url`), que aceita query: há políticas publicadas em `?page_id=3`.
_HTTPS_RE = re.compile(r"https://(?=.{1,190}(?:[/?#]|$))[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?(?:\.[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?)+"
                       r"(?:[/?#][A-Za-z0-9._~%!$&'()*+,;=:@/?#-]*)?")

# Códigos estáveis (o core e o Studio traduzem-nos; nunca levam o valor).
PROMO_CODE = "survey_promotional"
SENSITIVE_CODE = "survey_sensitive"
WORKER_CODE = "survey_about_worker"
OUTCOME_CODE = "survey_outcome_before_handled"
LINK_CODE = "survey_link_in_text"
ANON_COMMENT = "survey_anonymous_with_comment"
NO_PRIVACY = "survey_without_privacy_policy"
NO_CONTROLLER = "survey_without_controller"
WORKERS_MISSING = "survey_workers_not_informed"
WORKERS_FUTURE = "survey_workers_date_in_future"
SAME_MOMENT = "survey_moment_repeated"
INVALID = "survey_invalid"
#: A camada de uma Partilhada, sem o perfil do principal de onde herda: nunca passa calado.
LAYER_UNVERIFIED = "survey_layer_unverified"
CODES = (PROMO_CODE, SENSITIVE_CODE, WORKER_CODE, OUTCOME_CODE, LINK_CODE, ANON_COMMENT, NO_PRIVACY, NO_CONTROLLER, WORKERS_MISSING,
         WORKERS_FUTURE, SAME_MOMENT, INVALID, LAYER_UNVERIFIED)
_KIND_CODE = {PROMO: PROMO_CODE, SENSITIVE: SENSITIVE_CODE, WORKER: WORKER_CODE, OUTCOME: OUTCOME_CODE}

#: O `identity.company_name` de fábrica é o subcontratante: vale como ausente (o mesmo critério do core).
_DEFAULT_COMPANY = "genesis digital solutions"


def _line(v: Any, what: str, max_len: int) -> str:
    """Texto simples numa linha: sem controlo nem invisíveis (um deles escondia um termo recusado)."""
    if not isinstance(v, str):
        raise ValueError(f"{what}: tem de ser texto")
    if len(v) > max_len * 4:
        raise ValueError(f"{what}: no máximo {max_len} caracteres")
    s = v.strip()
    if any(unicodedata.category(c) in ("Cc", "Cf", "Zl", "Zp", "Cs", "Co") for c in s):
        raise ValueError(f"{what}: texto numa linha, sem caracteres de controlo nem invisíveis")
    if len(s) > max_len:
        raise ValueError(f"{what}: no máximo {max_len} caracteres")
    return s


def _i18n(v: Any, what: str, max_len: int, *, required: bool) -> Optional[Dict[str, str]]:
    """`{língua: texto}`; uma língua vazia é uma tradução por fazer e sai."""
    if v is None and not required:
        return None
    if not isinstance(v, Mapping) or len(v) > MAX_LANGS:
        raise ValueError(f"{what}: {{língua: texto}}, até {MAX_LANGS} línguas")
    out: Dict[str, str] = {}
    for lang, text in v.items():
        if not isinstance(lang, str) or not _LANG_RE.fullmatch(lang):
            raise ValueError(f"{what}: código de língua inválido")
        s = _line(text, what, max_len)
        if s:
            out[lang] = s
    if not out:
        if required:
            raise ValueError(f"{what}: obrigatório em pelo menos uma língua")
        return None
    return out


def _drop_none(data: Any, keys: Tuple[str, ...]) -> Any:
    if isinstance(data, dict):
        for k in keys:
            if data.get(k) is None:
                data.pop(k, None)
    return data


class SurveyOption(BaseModel):
    """Uma opção de escolha. O `id` é o que se conta; o texto pode ser traduzido sem mexer na contagem."""
    model_config = ConfigDict(extra="allow")

    id: str = Field(pattern=ID_PATTERN)
    text: I18nMap

    @field_validator("text", mode="before")
    @classmethod
    def _text(cls, v):
        return _i18n(v, "surveys.items.questions.options.text", OPTION_MAX, required=True)


class SurveyQuestion(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(pattern=ID_PATTERN)
    type: Literal["scale", "yes_no", "choice"] = SCALE
    text: I18nMap
    #: As legendas do 1 e do 5 (só na escala).
    low: Optional[I18nMap] = None
    high: Optional[I18nMap] = None
    options: Optional[List[SurveyOption]] = Field(default=None, max_length=MAX_OPTIONS)

    @field_validator("text", mode="before")
    @classmethod
    def _text(cls, v):
        return _i18n(v, "surveys.items.questions.text", QUESTION_MAX, required=True)

    @field_validator("low", "high", mode="before")
    @classmethod
    def _labels(cls, v):
        return _i18n(v, "surveys.items.questions.low/high", LABEL_MAX, required=False)

    @model_validator(mode="after")
    def _by_type(self) -> "SurveyQuestion":
        if self.type == CHOICE:
            ids = [o.id for o in self.options or []]
            if len(ids) < MIN_OPTIONS or len(set(ids)) != len(ids):
                raise ValueError(f"surveys.items.questions.options: {MIN_OPTIONS} a {MAX_OPTIONS} opções, com ids diferentes")
        elif self.options:
            raise ValueError("surveys.items.questions.options: só numa pergunta de escolha")
        if self.type != SCALE and (self.low or self.high):
            raise ValueError("surveys.items.questions.low/high: só numa escala")
        return self

    @model_serializer(mode="wrap")
    def _only_set(self, handler):
        return _drop_none(handler(self), ("low", "high", "options"))


class SurveyComment(BaseModel):
    """A resposta aberta, opcional e sempre no fim."""
    model_config = ConfigDict(extra="allow")

    label: I18nMap

    @field_validator("label", mode="before")
    @classmethod
    def _label(cls, v):
        return _i18n(v, "surveys.items.comment.label", QUESTION_MAX, required=True)


class SurveyItem(BaseModel):
    model_config = ConfigDict(extra="allow")

    id: str = Field(pattern=ID_PATTERN)
    #: Só a equipa o vê.
    name: str
    enabled: StrictBool = False
    moment: Literal["after_request", "after_questions"]
    mode: Literal["confidential", "anonymous"] = CONFIDENTIAL
    questions: List[SurveyQuestion] = Field(min_length=1, max_length=MAX_QUESTIONS)
    comment: Optional[SurveyComment] = None

    @field_validator("name", mode="before")
    @classmethod
    def _name(cls, v):
        s = _line(v, "surveys.items.name", NAME_MAX)
        if not s:
            raise ValueError("surveys.items.name: obrigatório")
        return s

    @field_validator("questions")
    @classmethod
    def _ids(cls, v):
        if len({q.id for q in v}) != len(v):
            raise ValueError("surveys.items.questions: duas perguntas com o mesmo id")
        return v

    @model_serializer(mode="wrap")
    def _only_set(self, handler):
        return _drop_none(handler(self), ("comment",))


class SurveyWorkersInformed(BaseModel):
    """O cliente confirmou que informou os trabalhadores (A15): quem o disse e quando. A completude confere-se ao gravar."""
    model_config = ConfigDict(extra="allow")

    by: str = ""
    date: str = ""

    @field_validator("by", mode="before")
    @classmethod
    def _by(cls, v):
        return "" if v is None else _line(v, "surveys.workers_informed.by", BY_MAX)

    @field_validator("date", mode="before")
    @classmethod
    def _date(cls, v):
        if v in (None, ""):
            return ""
        if _date_of(v) is None:
            raise ValueError("surveys.workers_informed.date: data no formato AAAA-MM-DD")
        return v


class ProfileSurveys(BaseModel):
    """`surveys` — ver o topo. Ausente ou `null` = nenhum inquérito."""
    model_config = ConfigDict(extra="allow")

    items: List[SurveyItem] = Field(default_factory=list, max_length=MAX_SURVEYS)
    workers_informed: Optional[SurveyWorkersInformed] = None
    complaint_url: Optional[str] = None

    @field_validator("items")
    @classmethod
    def _ids(cls, v):
        if len({s.id for s in v}) != len(v):
            raise ValueError("surveys.items: dois inquéritos com o mesmo id")
        return v

    @field_validator("complaint_url", mode="before")
    @classmethod
    def _url(cls, v):
        if v in (None, ""):
            return None
        if not https_ok(v):
            raise ValueError("surveys.complaint_url: um endereço https simples, sem credenciais nem porta")
        return v

    @model_serializer(mode="wrap")
    def _only_set(self, handler):
        return _drop_none(handler(self), ("workers_informed", "complaint_url"))


# ─── Leitura e regras (nunca levantam) ────────────────────────────────────────────────────────────────────────────


def https_ok(v: Any) -> bool:
    return isinstance(v, str) and len(v) <= URL_MAX and bool(_HTTPS_RE.fullmatch(v))


def _date_of(v: Any) -> Optional[date]:
    if not isinstance(v, str) or not _DATE_RE.fullmatch(v):
        return None
    try:
        return date.fromisoformat(v)
    except ValueError:
        return None


def _list(v: Any) -> List[Any]:
    return v if isinstance(v, list) else []


def _map(v: Any) -> Mapping[str, Any]:
    return v if isinstance(v, Mapping) else {}


def _merged(base: Any, layer: Any) -> Dict[str, Any]:
    """A camada de uma Partilhada por cima do principal, como o core a funde: objetos fundem-se, o resto substitui, `null` herda."""
    out = dict(_map(base))
    for k, v in _map(layer).items():
        if v is None:
            continue
        out[k] = _merged(out.get(k), v) if isinstance(v, Mapping) and isinstance(out.get(k), Mapping) else v
    return out


def _effective(base: Any, layer: Any) -> Dict[str, Any]:
    """O que as regras leem de uma Partilhada: só os blocos que contam. Os direitos dos titulares herdam-se campo a campo, também
    quando a camada os tem vazios (core `config/variant_compliance.py`)."""
    b, v = _map(base), _map(layer)
    out: Dict[str, Any] = {k: _merged(b.get(k), v.get(k)) for k in ("identity", "frontend")}
    rights = [_map(_map(x.get("compliance")).get("data_subject_rights")) for x in (b, v)]
    name = next((r["controller_name"] for r in reversed(rights) if _controller(r.get("controller_name"))), "")
    out["compliance"] = {"data_subject_rights": {"controller_name": name}}
    own = v.get("surveys")
    out["surveys"] = b.get("surveys") if own is None else (_merged(b.get("surveys"), own) if isinstance(own, Mapping) else own)
    return out


def _controller(raw: Any) -> str:
    """O nome como o core o mostra (`data_subject_rights.clean_name`); o de fábrica é o do subcontratante e vale como ausente."""
    if not isinstance(raw, str):
        return ""
    s = " ".join(re.sub(r"[\[\]()<>`*_|#\\\r\n\t]", " ", raw[:1000]).split())
    return "" if s.lower() == _DEFAULT_COMPANY else s


def has_controller(profile: Any) -> bool:
    """O responsável pelo tratamento está identificado (A16): o nome próprio, senão o da empresa que não seja o de fábrica."""
    rights = _map(_map(_map(profile).get("compliance")).get("data_subject_rights"))
    return bool(_controller(rights.get("controller_name")) or _controller(_map(_map(profile).get("identity")).get("company_name")))


def _texts(item: Mapping[str, Any]) -> List[Tuple[str, Any]]:
    out: List[Tuple[str, Any]] = []
    for i, q in enumerate(item.get("questions") or []):
        q = _map(q)
        for k in ("text", "low", "high"):
            out.append((f"questions.{i}.{k}", q.get(k)))
        for j, o in enumerate(q.get("options") or []):
            out.append((f"questions.{i}.options.{j}.text", _map(o).get("text")))
    out.append(("comment.label", _map(item.get("comment")).get("label")))
    return out


def _item_problems(item: Mapping[str, Any], loc: str) -> List[Dict[str, str]]:
    out: List[Dict[str, str]] = []
    after = item.get("moment") != AFTER_QUESTIONS
    for where, texts in _texts(item):
        codes = []
        for text in _map(texts).values():
            kind = refused_kind(str(text), after_request=after, option=".options." in where)
            code = _KIND_CODE[kind] if kind else (LINK_CODE if has_link(str(text)) else None)
            if code and code not in codes:
                codes.append(code)
        out += [{"loc": f"{loc}.{where}", "code": c} for c in codes]
    if item.get("mode") == ANONYMOUS and item.get("comment") is not None:
        out.append({"loc": f"{loc}.comment", "code": ANON_COMMENT})
    return out


def survey_problems(profile: Any, **kw: Any) -> List[Dict[str, str]]:
    """Ver `_problems`. Nunca levanta: o que não se consegue ler é inválido."""
    try:
        return _problems(profile, **kw)
    except (AttributeError, KeyError, OverflowError, RecursionError, TypeError, ValueError):
        return [{"loc": "surveys", "code": INVALID}]


def _problems(profile: Any, *, layer: bool = False, base: Any = None, separate: bool = False,
                    today: Optional[str] = None) -> List[Dict[str, str]]:
    """`[{loc, code}]` do bloco `surveys`; vazio = pode gravar-se.

    `layer`: `profile` é a camada de uma variante. Numa Partilhada confere-se o que vai valer, com o principal em `base`; sem ele,
    um inquérito ligado diz-se por confirmar (`survey_layer_unverified`). Uma Separada (`separate`) nada herda."""
    if _map(profile).get("surveys") is None and not (layer and not separate and isinstance(base, Mapping)):
        return []
    inherits = layer and not separate
    if inherits and isinstance(base, Mapping):
        profile = _effective(base, profile)
        if profile["surveys"] is None:
            return []
    # As regras leem o que o modelo validou, nunca o que chegou. A forma inválida tem erro próprio no modelo; aqui diz-se só que o é.
    block = ProfileSurveys.model_validate(_map(profile).get("surveys")).model_dump()
    items = [(i, _map(s)) for i, s in enumerate(block.get("items") or [])]
    out: List[Dict[str, str]] = []
    for i, s in items:
        out += _item_problems(s, f"surveys.items.{i}")
    on = [(i, s) for i, s in items if s.get("enabled") is True]
    seen = set()
    for i, s in on:
        if s.get("moment") in seen:
            out.append({"loc": f"surveys.items.{i}.moment", "code": SAME_MOMENT})
        seen.add(s.get("moment"))
    if inherits and not isinstance(base, Mapping) and not on:
        # Só a camada: os inquéritos ligados podem ser os do principal.
        return out if items else out + [{"loc": "surveys.items", "code": LAYER_UNVERIFIED}]
    if not on:
        return out
    if inherits and not isinstance(base, Mapping):
        return out + [{"loc": "surveys.items", "code": LAYER_UNVERIFIED}]
    if not https_policy(profile):
        out.append({"loc": "frontend.privacyPolicyUrl", "code": NO_PRIVACY})
    if not has_controller(profile):
        out.append({"loc": "compliance.data_subject_rights.controller_name", "code": NO_CONTROLLER})
    informed = _map(block.get("workers_informed"))
    when = _date_of(informed.get("date"))
    if when is None or not str(informed.get("by") or "").strip():
        out.append({"loc": "surveys.workers_informed", "code": WORKERS_MISSING})
    elif when - timedelta(days=1) > (_date_of(today) or datetime.now(timezone.utc).date()):       # um dia de folga: fusos
        out.append({"loc": "surveys.workers_informed.date", "code": WORKERS_FUTURE})
    return out


def only_turns_off(before: Any, after: Any) -> bool:
    """A gravação só DESLIGA inquéritos? Nunca se recusa: uma lista de termos que cresça não pode prender um inquérito ligado."""
    try:
        old, new = (ProfileSurveys.model_validate(b).model_dump() for b in (before, after))
    except (AttributeError, KeyError, RecursionError, TypeError, ValueError):
        return False
    pairs = list(zip(old["items"] or [], new["items"] or []))
    was, now = [a.pop("enabled") for a, _ in pairs], [b.pop("enabled") for _, b in pairs]
    return old == new and was != now and all(a or not b for a, b in zip(was, now))


def https_policy(profile: Any) -> str:
    """`frontend.privacyPolicyUrl` se for um https simples; '' senão."""
    url = _map(_map(profile).get("frontend")).get("privacyPolicyUrl")
    url = url.strip() if isinstance(url, str) else ""
    return url if https_ok(url) else ""


def active_surveys(profile: Any, *, today: Optional[str] = None) -> Dict[str, Dict[str, Any]]:
    """`{momento: inquérito}` do perfil JÁ FUNDIDO da frente. Falha fechada: com um só problema no bloco, nenhum se mostra."""
    if not isinstance(profile, Mapping) or not isinstance(profile.get("surveys"), Mapping):
        return {}
    if survey_problems(profile, today=today):
        return {}
    parsed = ProfileSurveys.model_validate(profile["surveys"])
    return {s.moment: _known(s) for s in parsed.items if s.enabled}


def _known(s: SurveyItem) -> Dict[str, Any]:
    """Só as chaves que este módulo conhece e verificou: uma chave a mais no perfil nunca chega a quem mostra o inquérito.
    `name` é interno (os Resultados e o Studio): o core não o manda a quem responde."""
    questions = [{"id": q.id, "type": q.type, "text": q.text, "low": q.low, "high": q.high,
                  "options": [{"id": o.id, "text": o.text} for o in q.options or []] or None} for q in s.questions]
    return {"id": s.id, "name": s.name, "moment": s.moment, "mode": s.mode, "questions": questions,
            "comment": {"label": s.comment.label} if s.comment else None}


def in_language(texts: Any, lang: str) -> str:
    """O texto na língua pedida; senão a mesma língua de outra região, `pt`, `en` ou a 1.ª que houver."""
    m = {str(k): v for k, v in _map(texts).items() if isinstance(v, str) and v}
    want = str(lang or "")
    root = want.split("-")[0].lower()
    for key in (want, root):
        if key in m:
            return m[key]
    for key in sorted(m):
        if root and key.split("-")[0].lower() == root:
            return m[key]
    return m.get("pt") or m.get("en") or (m[sorted(m)[0]] if m else "")


def question_key(question: Any) -> str:
    """A pergunta que se conta: muda com o texto em português (sem ele, o inglês ou o 1.º), o tipo ou as opções, e recomeça a
    contagem. As outras traduções, as legendas e a ordem não a mudam."""
    q = _map(question)
    options = [[_map(o).get("id"), in_language(_map(o).get("text"), "pt")] for o in _list(q.get("options"))]
    raw = json.dumps([q.get("id"), q.get("type"), in_language(q.get("text"), "pt"), sorted(options, key=lambda o: str(o[0]))],
                     ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(raw.encode("utf-8", "replace")).hexdigest()[:16]


def allowed_values(question: Any) -> Tuple[str, ...]:
    """Os únicos valores que uma resposta pode ter."""
    q = _map(question)
    if q.get("type") == SCALE:
        return tuple(str(n) for n in range(SCALE_MIN, SCALE_MAX + 1))
    if q.get("type") == YES_NO:
        return YES_NO_VALUES
    return tuple(str(_map(o).get("id")) for o in _list(q.get("options")) if _ID_RE.fullmatch(str(_map(o).get("id"))))


#: O modelo «Assistente» (o ponto de partida do Studio): dois inquéritos DESLIGADOS, um por momento.
STARTER: Tuple[Dict[str, Any], ...] = (
    {"id": "pedidos", "name": "Pedidos", "enabled": False, "moment": AFTER_REQUEST, "mode": CONFIDENTIAL,
     "questions": [{"id": "facilidade", "type": SCALE,
                    "text": {"pt": "Foi fácil fazer o pedido?", "en": "Was it easy to make your request?"},
                    "low": {"pt": "Muito difícil", "en": "Very difficult"}, "high": {"pt": "Muito fácil", "en": "Very easy"}}],
     "comment": {"label": {"pt": "Comentário", "en": "Comment"}}},
    {"id": "informacao", "name": "Pedidos de informação", "enabled": False, "moment": AFTER_QUESTIONS, "mode": CONFIDENTIAL,
     "questions": [{"id": "encontrou", "type": YES_NO,
                    "text": {"pt": "Encontrou o que procurava?", "en": "Did you find what you were looking for?"}}],
     "comment": {"label": {"pt": "Comentário", "en": "Comment"}}},
)

__all__ = ["AFTER_QUESTIONS", "AFTER_REQUEST", "ANONYMOUS", "ANON_COMMENT", "CHOICE", "CODES", "COMMENT_DAYS", "CONFIDENTIAL",
           "INVALID", "LAYER_UNVERIFIED", "LINK_CODE", "LINK_DAYS", "MAX_OPTIONS", "MAX_QUESTIONS", "MAX_SURVEYS",
           "MIN_AVERAGE", "MIN_DISTRIBUTION", "MODES", "MOMENTS", "NOTES_DAYS", "NO_CONTROLLER", "NO_PRIVACY", "OUTCOME_CODE",
           "PROMO_CODE", "ProfileSurveys", "QUESTION_TYPES", "SAME_MOMENT", "SCALE", "SENSITIVE_CODE", "STARTER", "SurveyComment",
           "SurveyItem", "SurveyOption", "SurveyQuestion", "SurveyWorkersInformed", "WORKERS_FUTURE", "WORKERS_MISSING",
           "WORKER_CODE", "YES_NO", "YES_NO_VALUES", "active_surveys", "allowed_values", "has_controller", "https_ok",
           "https_policy", "in_language", "only_turns_off", "question_key", "survey_problems"]
