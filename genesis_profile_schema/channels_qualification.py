"""
genesis_profile_schema/channels_qualification.py — `channels.outbound.contact.qualification` (v0.1.205, passo 10 do
épico «Agente colega»): as CONVERSAS DE QUALIFICAÇÃO que o agente pode abrir a uma pessoa que contacta.

Em vez de UMA pergunta com uma resposta, o agente manda um link que abre uma conversa curta com o assistente (uma
página do core, a mesma do link de resposta): o assistente conduz a conversa para recolher as respostas de um
FORMULÁRIO definido aqui e, quando as tem, entrega-as à tarefa como dados (cada campo validado pelo tipo). O caso
típico é a pré-qualificação de um pedido de contacto (o que a pessoa procura, orçamento, prazo, zona), para quem a
vai atender já o saber.

Forma:

  qualification: {
    forms: [{id, label, goal?, fields: [{name, label, help?, type, required, choices?}]}],   # 1 a 10 formulários
    max_messages?: 4–30   # mensagens da pessoa por conversa; ausente = o valor do core (12)
    answers_enabled?, answers_front?, …   # v0.1.233: responder também a dúvidas, só no principal — `public_answers.py`
  }

  • `id` — o que o agente escolhe (o modelo nunca inventa campos: só escolhe um formulário daqui);
  • `label` — o nome do formulário para quem configura e para o aprovador;
  • `goal` — para que serve a conversa, em poucas palavras, dito ao assistente («perceber o que o comprador procura
    para marcar uma visita»);
  • cada campo: `name` (chave técnica, minúsculas), `label` (o que se pergunta, na língua base do cliente — o
    assistente pergunta na língua da pessoa), `help` (pista ao assistente: «em euros», «só o concelho»), `type`
    (`text`, `yes_no`, `choice`, `number`, `date` — os mesmos tipos de uma pergunta do agente — e, desde a v0.1.207,
    `slot`: um dos horários livres que o core propõe da agenda, `agentic.calendar`; no máximo um por formulário),
    `required` e, só com `choice`, 2 a 8 opções.

O que NÃO é configurável (constantes do core, menos superfície): o prazo do link (o da pergunta), o tamanho de cada
mensagem, as instruções do assistente (fixas: identifica-se como IA, não promete nada, não pede dados sensíveis,
não tem acesso a nada do cliente) e que a conversa não usa a base de conhecimento interna. As ferramentas são uma lista
fechada no core: a entrega e, com `answers_enabled`, a pesquisa nos documentos confirmados para o público.

Exposição `internal` (a Genesis configura; o GAIBO pelo handoff do fim do épico). Grava-se só com valor.
Ordem de rollout: core com este pin primeiro (os modelos de `channels` são `extra="forbid"`); o Studio só grava
`qualification` quando o core anuncia `contact_qualification`.
"""

from __future__ import annotations

from typing import List, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, StrictBool, StrictInt, field_validator, model_serializer, \
    model_validator

from .public_answers import FIELDS as ANSWERS_FIELDS
from .public_answers import FRONT_PATTERN, MAX_DOCUMENTS, AnswersDocument, HandoffReply, clean_documents, clean_text, \
    clean_topics

#: v0.1.207 (passo 10 F3, D4): `slot` = a pessoa escolhe UM dos horários livres que o core propõe da agenda
#: (`agentic.calendar`); no máximo um por formulário, nunca com opções escritas aqui.
#: ⚠️ ORDEM DE ROLLOUT: um pin ≤ 0.1.206 recusa o PERFIL INTEIRO com um campo `slot` (Literal) — o Studio só o grava
#: num core que anuncie `calendar_mcp`, e os pins do Studio e do GAIBO sobem antes de algum perfil o usar.
QUALIFICATION_FIELD_TYPES = ("text", "yes_no", "choice", "number", "date", "slot")
QualificationFieldType = Literal["text", "yes_no", "choice", "number", "date", "slot"]
MAX_FORMS = 10
MAX_FIELDS = 10
MAX_CHOICES = 8
MAX_CHOICE_CHARS = 80
MAX_MESSAGES_MIN = 4
MAX_MESSAGES_CAP = 30
FORM_ID_PATTERN = r"^[a-z0-9][a-z0-9_-]{0,39}$"
FIELD_NAME_PATTERN = r"^[a-z][a-z0-9_]{0,39}$"


def _ignorable(ch: str) -> bool:
    """Marcas invisíveis que não são Cf (CGJ, seletores de variante, os do mongol): sem uso num texto numa linha e um
    caminho para esconder um termo da lista sensível — recusam-se (igual ao core e ao Studio)."""
    o = ord(ch)
    return o == 0x34F or 0xFE00 <= o <= 0xFE0F or 0x180B <= o <= 0x180F or 0xE0100 <= o <= 0xE01EF


def _uma_linha(v: str, campo: str) -> str:
    """Texto simples numa linha: sem caracteres de controlo nem de formatação invisível (vai para as instruções do
    assistente e para o ecrã do aprovador)."""
    import unicodedata
    s = str(v or "").strip()
    if any(unicodedata.category(ch) in ("Cc", "Cf", "Zl", "Zp") or _ignorable(ch) for ch in s):
        raise ValueError(f"{campo}: texto simples numa linha, sem caracteres de controlo")
    return s


class QualificationField(BaseModel):
    """Um campo do formulário — ver o topo."""
    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=FIELD_NAME_PATTERN)
    label: str = Field(min_length=1, max_length=80)
    help: Optional[str] = Field(default=None, max_length=240)
    type: QualificationFieldType = "text"
    required: StrictBool = True
    choices: Optional[List[str]] = Field(default=None, min_length=2, max_length=MAX_CHOICES)

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        v = _uma_linha(v, "label")
        if not v:
            raise ValueError("label vazio")
        return v

    @field_validator("help")
    @classmethod
    def _help(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else (_uma_linha(v, "help") or None)

    @field_validator("choices")
    @classmethod
    def _opcoes(cls, v: Optional[List[str]]) -> Optional[List[str]]:
        if v is None:
            return v
        out = [_uma_linha(c, "choices") for c in v]
        if any(not c or len(c) > MAX_CHOICE_CHARS for c in out):
            raise ValueError(f"cada opção tem 1 a {MAX_CHOICE_CHARS} caracteres")
        if len(set(out)) != len(out):
            raise ValueError("opções repetidas")
        return out

    @model_validator(mode="after")
    def _nada_sensivel(self) -> "QualificationField":
        """Parecer de 8 Dez 2026 (R7): nada de dados sensíveis, família, rendimentos, documentos ou credenciais —
        `qualification_sensitive.py` (a mesma lista no core e no Studio)."""
        from .qualification_sensitive import sensitive_term
        for txt in (self.name.replace("_", " "), self.label, self.help or "", *(self.choices or [])):
            t = sensitive_term(txt)
            if t:
                raise ValueError(f"«{t}» não se pergunta numa conversa de qualificação (dados sensíveis, família, "
                                 "rendimentos, documentos ou credenciais)")
        return self

    @model_validator(mode="after")
    def _opcoes_so_em_choice(self) -> "QualificationField":
        if self.type == "choice" and not self.choices:
            raise ValueError("um campo de escolha precisa de 2 a 8 opções")
        if self.type != "choice" and self.choices:
            raise ValueError("opções só num campo de escolha")
        return self

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("help", "choices"):
                if dados.get(k) is None:
                    dados.pop(k, None)
        return dados


class QualificationForm(BaseModel):
    """Um formulário de qualificação — ver o topo."""
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=FORM_ID_PATTERN)
    label: str = Field(min_length=1, max_length=80)
    goal: Optional[str] = Field(default=None, max_length=400)
    fields: List[QualificationField] = Field(min_length=1, max_length=MAX_FIELDS)

    @field_validator("label")
    @classmethod
    def _label(cls, v: str) -> str:
        v = _uma_linha(v, "label")
        if not v:
            raise ValueError("label vazio")
        return v

    @field_validator("goal")
    @classmethod
    def _goal(cls, v: Optional[str]) -> Optional[str]:
        return None if v is None else (_uma_linha(v, "goal") or None)

    @model_validator(mode="after")
    def _objetivo_sem_nada_sensivel(self) -> "QualificationForm":
        from .qualification_sensitive import sensitive_term
        for txt in (self.label, self.goal or ""):
            t = sensitive_term(txt)
            if t:
                raise ValueError(f"«{t}» não cabe numa conversa de qualificação (dados sensíveis, família, rendimentos, "
                                 "documentos ou credenciais)")
        return self

    @field_validator("fields")
    @classmethod
    def _nomes(cls, v: List[QualificationField]) -> List[QualificationField]:
        nomes = [f.name for f in v]
        if len(set(nomes)) != len(nomes):
            raise ValueError("dois campos com o mesmo nome")
        if sum(1 for f in v if f.type == "slot") > 1:
            raise ValueError("no máximo um campo de horário (slot) por formulário")
        return v

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict) and dados.get("goal") is None:
            dados.pop("goal", None)
        return dados


class OutboundQualification(BaseModel):
    """`channels.outbound.contact.qualification` — ver o topo."""
    model_config = ConfigDict(extra="forbid")

    forms: List[QualificationForm] = Field(min_length=1, max_length=MAX_FORMS)
    max_messages: Optional[StrictInt] = Field(default=None, ge=MAX_MESSAGES_MIN, le=MAX_MESSAGES_CAP)
    #: v0.1.233: responder também a dúvidas (só no principal; as travas ao gravar são de `public_answers.answers_problems`).
    answers_enabled: Optional[StrictBool] = None
    answers_front: Optional[str] = Field(default=None, pattern=FRONT_PATTERN)
    answers_text: Optional[str] = None
    answers_documents: Optional[List[AnswersDocument]] = Field(default=None, max_length=MAX_DOCUMENTS)
    handoff_topics: Optional[List[str]] = None
    handoff_reply: Optional[HandoffReply] = None
    answers_improve: Optional[StrictBool] = None

    @field_validator("answers_text", mode="before")
    @classmethod
    def _texto(cls, v):
        return clean_text(v)

    @field_validator("handoff_topics", mode="before")
    @classmethod
    def _assuntos(cls, v):
        return clean_topics(v)

    @field_validator("answers_documents")
    @classmethod
    def _documentos(cls, v):
        return clean_documents(v)

    @field_validator("forms")
    @classmethod
    def _ids(cls, v: List[QualificationForm]) -> List[QualificationForm]:
        ids = [f.id for f in v]
        if len(set(ids)) != len(ids):
            raise ValueError("dois formulários com o mesmo id")
        return v

    @model_serializer(mode="wrap")
    def _so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("max_messages", *ANSWERS_FIELDS):
                if dados.get(k) is None:
                    dados.pop(k, None)
        return dados


__all__ = ["OutboundQualification", "QualificationForm", "QualificationField", "QUALIFICATION_FIELD_TYPES",
           "MAX_FORMS", "MAX_FIELDS", "MAX_CHOICES", "MAX_CHOICE_CHARS", "MAX_MESSAGES_MIN", "MAX_MESSAGES_CAP",
           "FORM_ID_PATTERN", "FIELD_NAME_PATTERN"]
