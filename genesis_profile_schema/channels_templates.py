"""
genesis_profile_schema/channels_templates.py — `channels.outbound.contact.templates` (v0.1.206, passo 10 F2b do épico
«Agente colega»; decisão D8 do Bruno, reaberta a 8 Dez 2026 e fechada a 9 Dez 2026): os TEXTOS-MODELO aprovados com
que o agente das tarefas contacta pessoas.

Hoje o 1.º contacto do agente com uma pessoa de fora, e qualquer contacto depois de a tarefa ter lido dados dos
sistemas do cliente, vai sempre a aprovação (decisões de 19 Nov 2026): o agente escreve o texto e uma pessoa tem de o
ler. Com um TEXTO-MODELO aprovado pelo cliente, o agente não escreve texto nenhum — escolhe o modelo e o destinatário, e
o core preenche as variáveis. Numa tarefa que age por uma pessoa (a rotina por pessoa, depois do «sim» dela) com uma
autorização permanente que cubra a ação, essas duas aprovações deixam de ser precisas (o resto das regras fica igual:
«aprovar» continua a pedir aprovação; sem regra não sai).

Forma:

  templates: [{
    id, label,                       # id: o que o agente escolhe; label: o nome para quem configura e aprova
    kind: ask | tell,                # pergunta (espera resposta, leva o link) ou informação
    lang: pt | en | es | fr | de | it | nl | ar,   # um modelo por língua: só serve quando o contacto sai nessa língua
    text,                            # o texto, com `{{variável}}` onde entram os valores
    variables: [{name, source, path?, choices?}],  # 0 a 8
    status: proposed | approved,
    digest?, approved_by?, approved_at?, client_ref?
  }]

As variáveis NUNCA são texto livre escrito pelo modelo:
  • `first_name` — o nome próprio da pessoa contactada (do registo do sistema do cliente ou da ficha do contacto),
    preenchido pelo core;
  • `record` — um campo do registo do sistema do cliente (`record:<servidor>:<id>`), pelo caminho `path` no resultado
    da tool do papel `record` (a mesma leitura do envio), preenchido pelo core; numa linha, até `VALUE_MAX`;
  • `choice` — uma das opções `choices` escritas aqui (2 a 8); o modelo escolhe uma, tal e qual.
Um valor que não se preenche (registo sem o campo, pessoa sem nome, opção fora da lista) = o modelo não sai: o agente
pode escrever o seu próprio texto, que vai a aprovação como hoje.

Aprovação: `status: approved` exige `digest` = `template_digest(...)` (o id, o tipo, a língua, o texto e as
variáveis), `approved_by` e `approved_at`. Mudar o texto ou as variáveis de um modelo aprovado sem o voltar a aprovar é
recusado aqui (o digest deixa de bater) — e o core recalcula-o a cada envio (falha fechada). `client_ref` é a
referência da confirmação do cliente quando a Genesis aprova em nome dele no Studio (ex.: assunto e data do email).
O nome do modelo (`label`) não entra no digest: mudar o nome não muda o que sai.

Os textos fixos (o aviso de IA na 1.ª linha, o link de recusa, o assunto, o link de resposta e o prazo) são do core e
nunca entram no modelo — o cliente edita só a parte dele (parecer de 8 Dez 2026, R6).

Exposição `client_write` (o cliente escreve e aprova no GAIBO, pelo handoff do fim do épico; a Genesis no Studio).
Grava-se só com valor. Ordem de rollout: core com este pin primeiro (os modelos de `channels` são `extra="forbid"`);
o Studio só grava `templates` quando o core anuncia `contact_templates`.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from typing import Any, Dict, List, Literal, Mapping, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictInt, field_validator, model_serializer, model_validator

from .mcp_roles import FIELD_PATH_PATTERN

TEMPLATE_KINDS = ("ask", "tell")
TemplateKind = Literal["ask", "tell"]
#: As línguas do aviso de IA do core (`core/platform/outbound/notice.py`): as únicas em que um contacto sai.
TEMPLATE_LANGS = ("pt", "en", "es", "fr", "de", "it", "nl", "ar")
TemplateLang = Literal["pt", "en", "es", "fr", "de", "it", "nl", "ar"]
VARIABLE_SOURCES = ("first_name", "record", "choice")
VariableSource = Literal["first_name", "record", "choice"]
TEMPLATE_STATUSES = ("proposed", "approved")
TemplateStatus = Literal["proposed", "approved"]

MAX_TEMPLATES = 20
MAX_VARIABLES = 8
MAX_CHOICES = 8
CHOICE_MAX = 80
#: O maior valor que uma variável pode pôr no texto (o core recusa um valor maior — nunca o corta).
VALUE_MAX = 80
LABEL_MAX = 80
CLIENT_REF_MAX = 200
WHO_MAX = 320
#: O texto final (com os valores) cabe no que o core aceita numa pergunta ou numa informação do agente.
TEXT_MAX = {"ask": 1000, "tell": 2000}
TEMPLATE_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,39}$"
VARIABLE_NAME_PATTERN = r"^[a-z][a-z0-9_]{0,29}$"
DIGEST_PATTERN = r"^[0-9a-f]{64}$"

#: Um lugar de variável no texto: `{{nome}}` (sem espaços).
PLACEHOLDER_RE = re.compile(r"\{\{([a-z][a-z0-9_]{0,29})\}\}", re.ASCII)
_BLANK_FILLERS = {"\u115f", "\u1160", "\u3164", "\uffa0"}


def _ignorable(ch: str) -> bool:
    o = ord(ch)
    return o == 0x34F or 0xFE00 <= o <= 0xFE0F or 0x180B <= o <= 0x180F or 0xE0100 <= o <= 0xE01EF


def plain_problem(text: str, *, one_line: bool) -> str:
    """'' se o texto é simples (o que o aprovador e a pessoa leem tal como é); senão o motivo. As mesmas regras do core
    (`core/agent/contact/approval.plain_text`), um pouco mais estritas: sem caracteres de controlo nem de formatação
    invisível (só `\\n` e `\\t` em várias linhas), sem separadores de linha Unicode, preenchimentos Hangul, seletores
    de variante, filas de 12+ espaços, nem as marcas do sistema `[[`/`]]`."""
    s = str(text or "")
    if "[[" in s or "]]" in s:
        return "sem «[[» nem «]]» (são marcas do sistema)"
    run = 0
    for ch in s:
        if ch == "\n" and not one_line:
            run = 0
            continue
        if ch == "\t" and not one_line:
            run += 1
        else:
            cat = unicodedata.category(ch)
            if cat in ("Cc", "Cf", "Zl", "Zp", "Co", "Cs", "Cn") or ch in _BLANK_FILLERS or _ignorable(ch):
                return "texto simples, sem caracteres de controlo nem marcas invisíveis"
            run = run + 1 if cat == "Zs" else 0
        if run >= 12:
            return "sem filas de 12 ou mais espaços"
    return ""


def _one_line(v: Any, campo: str, max_len: int) -> str:
    s = str(v or "").strip()
    why = plain_problem(s, one_line=True)
    if why:
        raise ValueError(f"{campo}: {why}")
    if "{{" in s or "}}" in s:
        raise ValueError(f"{campo}: sem «{{{{» nem «}}}}»")
    if not s or len(s) > max_len:
        raise ValueError(f"{campo}: 1 a {max_len} caracteres")
    return s


class ContactTemplateVariable(BaseModel):
    """Uma variável de um texto-modelo — ver o topo."""
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=VARIABLE_NAME_PATTERN)
    source: VariableSource
    path: Optional[str] = Field(default=None, pattern=FIELD_PATH_PATTERN)
    choices: Optional[List[str]] = Field(default=None, min_length=2, max_length=MAX_CHOICES)

    @field_validator("choices")
    @classmethod
    def _opcoes(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return v
        out = [_one_line(c, "opção", CHOICE_MAX) for c in v]
        if len(set(out)) != len(out):
            raise ValueError("opções repetidas")
        return out

    @model_validator(mode="after")
    def _forma(self) -> "ContactTemplateVariable":
        if self.source == "record" and not self.path:
            raise ValueError(f"variável {self.name}: diga o caminho do campo no registo")
        if self.source != "record" and self.path:
            raise ValueError(f"variável {self.name}: caminho só numa variável do registo")
        if self.source == "choice" and not self.choices:
            raise ValueError(f"variável {self.name}: uma escolha precisa de 2 a {MAX_CHOICES} opções")
        if self.source != "choice" and self.choices:
            raise ValueError(f"variável {self.name}: opções só numa escolha")
        return self

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("path", "choices"):
                if dados.get(k) is None:
                    dados.pop(k, None)
        return dados


def _canon_variables(variables: Any) -> List[Dict[str, Any]]:
    out = []
    for v in variables or []:
        raw = v.model_dump() if isinstance(v, BaseModel) else dict(v or {})
        out.append({"name": str(raw.get("name") or ""), "source": str(raw.get("source") or ""),
                    "path": raw.get("path") or None,
                    "choices": [str(c) for c in raw.get("choices")] if raw.get("choices") else None})
    return out


def template_digest(template: Any) -> str:
    """O hash do que a aprovação prende: id, tipo, língua, texto e variáveis (o nome do modelo fica de fora). O core e
    o Studio usam ESTA função (o core recalcula-o a cada envio). Aceita um dict do perfil ou um `ContactTemplate`."""
    raw = template.model_dump() if isinstance(template, BaseModel) else dict(template or {})
    body = {"id": str(raw.get("id") or ""), "kind": str(raw.get("kind") or ""), "lang": str(raw.get("lang") or ""),
            "text": str(raw.get("text") or ""), "variables": _canon_variables(raw.get("variables"))}
    data = json.dumps(body, sort_keys=True, ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def fill_text(text: str, values: Mapping[str, str]) -> str:
    """O texto com cada `{{nome}}` trocado pelo valor (todos têm de existir — senão `KeyError`). Uma passagem só: um
    valor que traga `{{x}}` nunca é preenchido de novo."""
    return PLACEHOLDER_RE.sub(lambda m: str(values[m.group(1)]), str(text or ""))


def placeholders(text: str) -> List[str]:
    """Os nomes das variáveis usadas no texto, pela ordem e sem repetir."""
    return list(dict.fromkeys(PLACEHOLDER_RE.findall(str(text or ""))))


class ContactTemplate(BaseModel):
    """Um texto-modelo — ver o topo."""
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=TEMPLATE_ID_PATTERN)
    label: str = Field(min_length=1, max_length=LABEL_MAX)
    kind: TemplateKind
    lang: TemplateLang
    text: str = Field(min_length=1, max_length=max(TEXT_MAX.values()))
    variables: List[ContactTemplateVariable] = Field(default_factory=list, max_length=MAX_VARIABLES)
    status: TemplateStatus = "proposed"
    digest: Optional[str] = Field(default=None, pattern=DIGEST_PATTERN)
    approved_by: Optional[str] = Field(default=None, max_length=WHO_MAX)
    approved_at: Optional[StrictInt] = Field(default=None, ge=0)
    client_ref: Optional[str] = Field(default=None, max_length=CLIENT_REF_MAX)

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        return _one_line(v, "nome do modelo", LABEL_MAX)

    @field_validator("approved_by")
    @classmethod
    def _approved_by(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        return _one_line(v, "aprovado por", WHO_MAX)

    @field_validator("client_ref")
    @classmethod
    def _client_ref(cls, v: Optional[str]) -> Optional[str]:
        if v is None or not str(v).strip():
            return None
        return _one_line(v, "referência da confirmação do cliente", CLIENT_REF_MAX)

    @field_validator("text")
    @classmethod
    def _texto(cls, v: str) -> str:
        s = str(v or "").replace("\r\n", "\n").strip()
        why = plain_problem(s, one_line=False)
        if why:
            raise ValueError(f"texto: {why}")
        if not s:
            raise ValueError("texto vazio")
        sem = PLACEHOLDER_RE.sub("", s)
        if "{{" in sem or "}}" in sem:
            raise ValueError("texto: cada variável escreve-se {{nome}} (minúsculas, dígitos e «_», sem espaços)")
        return s

    @model_validator(mode="after")
    def _coerente(self) -> "ContactTemplate":
        nomes = [v.name for v in self.variables]
        if len(set(nomes)) != len(nomes):
            raise ValueError(f"modelo {self.id}: duas variáveis com o mesmo nome")
        usadas = placeholders(self.text)
        a_mais = [n for n in usadas if n not in nomes]
        if a_mais:
            raise ValueError(f"modelo {self.id}: o texto usa variáveis que não existem: {', '.join(a_mais)}")
        sem_uso = [n for n in nomes if n not in usadas]
        if sem_uso:
            raise ValueError(f"modelo {self.id}: variáveis que o texto não usa: {', '.join(sem_uso)}")
        # O pior caso (cada lugar com o maior valor possível) cabe no que o core aceita.
        lugares = len(PLACEHOLDER_RE.findall(self.text))
        pior = len(PLACEHOLDER_RE.sub("", self.text)) + lugares * VALUE_MAX
        if pior > TEXT_MAX[self.kind]:
            raise ValueError(f"modelo {self.id}: com os valores, o texto pode passar de {TEXT_MAX[self.kind]} "
                             f"caracteres (conte {VALUE_MAX} por variável)")
        return self

    @model_validator(mode="after")
    def _aprovado(self) -> "ContactTemplate":
        if self.status != "approved":
            return self
        if not self.digest or self.digest != template_digest(self):
            raise ValueError(f"modelo {self.id}: o texto mudou depois de aprovado — volte a aprovar")
        if not (self.approved_by or "").strip() or not self.approved_at:
            raise ValueError(f"modelo {self.id}: aprovado sem quem nem quando")
        return self

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("digest", "approved_by", "approved_at", "client_ref"):
                if dados.get(k) is None:
                    dados.pop(k, None)
        return dados


def check_templates(v: Optional[List[ContactTemplate]]) -> Optional[List[ContactTemplate]]:
    """A lista inteira: ids únicos, no máximo `MAX_TEMPLATES`."""
    if v is None:
        return v
    if not v or len(v) > MAX_TEMPLATES:
        raise ValueError(f"1 a {MAX_TEMPLATES} textos-modelo")
    ids = [t.id for t in v]
    if len(set(ids)) != len(ids):
        raise ValueError("dois textos-modelo com o mesmo id")
    return v


def is_usable(template: Mapping[str, Any]) -> bool:
    """O core e o Studio: um modelo do perfil serve para contactar SEM aprovação? Só aprovado, com o digest a bater
    e a forma válida (falha fechada: qualquer erro = não serve)."""
    try:
        t = ContactTemplate.model_validate(dict(template or {}))
    except Exception:  # noqa: BLE001
        return False
    return t.status == "approved" and t.digest == template_digest(t)


__all__ = ["ContactTemplate", "ContactTemplateVariable", "template_digest", "fill_text", "placeholders",
           "plain_problem", "check_templates", "is_usable", "TEMPLATE_KINDS", "TEMPLATE_LANGS", "VARIABLE_SOURCES",
           "TEMPLATE_STATUSES", "MAX_TEMPLATES", "MAX_VARIABLES", "VALUE_MAX", "TEXT_MAX", "PLACEHOLDER_RE"]
