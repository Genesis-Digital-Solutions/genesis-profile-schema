"""
genesis_profile_schema/tool_doc_verification.py — `tools.config.verify_documents`,
a Verificação Documental (v0.1.100, 8 Out 2026 — épico Verificação Documental,
Fase 4; contrato 101).

Módulo próprio em vez de mais um bloco no `client_profile_schema.py`; o modelo
entra no `_KNOWN_TOOL_CONFIG_MODELS` de lá.

O que NÃO está aqui, de propósito:
  * o login. O genai-core exige-o em todas as rotas `/doc-verification/*`, seja
    qual for o `frontend.auth.mode` — um interruptor no perfil seria a porta para
    o desligar. O editor do Studio avisa quando o perfil não pede login;
  * os nomes dos papéis do Entra (`DOCVER_ROLE_NAMES`) e os tenants permitidos
    (`DOCVER_ALLOWED_TENANTS`): são segurança, e segurança vive na env do
    Container App, nunca no perfil;
  * a deteção de marcas de classificação: é o contrato do módulo, não opção.

Na tabela de exposição todos os campos são INTERNOS (custo, quota e o caso de uso
vendido) e assim ficam: o GAIBO lê essa tabela para o save do perfil, e abri-la
poria estes campos no caminho do `PUT /admin/profile/save`. MAS, desde 7 Nov 2026,
o cliente muda no GAIBO o que é dele — `labels`, `document_templates`, `rules` e, desde 17 Dez 2026,
`bid_documents.company_templates` (os modelos da empresa, carregados pelo `PUT /admin/doc-verification/bid-template`
com o prefixo `docver-`; o `bid_documents.enabled` fica da Genesis) — por rotas PRÓPRIAS do genai-core (`core/handlers/doc_verification_settings_write.py`
e `doc_verification_rules_write.py`, If-Match, por frente, auditadas), que validam
a forma com os modelos daqui. «Interno» na tabela não quer dizer «só a Genesis
escreve»: quer dizer «não passa pelo save genérico».
"""

from __future__ import annotations

from datetime import date
from typing import Annotated, Dict, List, Literal, Optional, Union

from pydantic import (AfterValidator, BaseModel, ConfigDict, Field, StrictBool, StrictFloat, StrictInt, StrictStr,
                      field_validator, model_serializer, model_validator)

from .doc_verification_dossier import NOT_DOSSIER_SCHEMES, DocVerificationDossierOverlay, SafeTerm, SafeText
from .tool_doc_verification_bid import DocVerificationBidDocuments
from .tool_doc_verification_coherence import DocVerificationCoherence
from .field_definition import I18nHelp

__all__ = ["DocVerificationAddedRule", "DocVerificationDocumentTemplate", "DocVerificationLabels",
           "DocVerificationInboundMailboxRegister", "DocVerificationRuleOverride", "DocVerificationRuleSentence", "DocVerificationSchemeRules",
           "ProfileToolDocVerificationConfig", "MAX_LABEL_TEXT", "MAX_DOCUMENT_TEMPLATES", "MAX_RULE_OVERRIDES",
           "MAX_RULE_LIST_ITEMS", "MAX_ADDED_RULES"]

#: Um nome de ecrã (título, nome do caso, exemplo): curto. A frase do subtítulo cabe nisto também.
MAX_LABEL_TEXT = 200


def _short(value: Dict[str, str]) -> Dict[str, str]:
    for lang, text in value.items():
        if len(text) > MAX_LABEL_TEXT:
            raise ValueError(f"texto em {lang!r} com mais de {MAX_LABEL_TEXT} caracteres")
    return value


class DocVerificationLabels(BaseModel):
    """Os nomes do módulo no ecrã desta variante (28 Out 2026) — {língua: texto}, todos opcionais.

    Vazio (ou a língua em falta) = o texto neutro do ESQUEMA (`engine/schemes.py` do core, `display`), que
    nunca nomeia um cliente. Serve para um cliente chamar ao caso «candidatura», «processo», «pedido»…
    - title: o título do módulo («Análise de candidaturas»);
    - subtitle: a frase por baixo do título;
    - case_singular / case_plural: o nome do caso («candidatura» / «candidaturas»), em minúsculas — o
      ecrã põe a maiúscula onde precisa («Nova candidatura», «Candidaturas»);
    - name_example: o exemplo do campo do nome ao criar um caso (sem o «ex.:»)."""
    model_config = ConfigDict(extra="forbid")

    title: Annotated[I18nHelp, AfterValidator(_short)] = Field(default_factory=dict)
    subtitle: Annotated[I18nHelp, AfterValidator(_short)] = Field(default_factory=dict)
    case_singular: Annotated[I18nHelp, AfterValidator(_short)] = Field(default_factory=dict)
    case_plural: Annotated[I18nHelp, AfterValidator(_short)] = Field(default_factory=dict)
    name_example: Annotated[I18nHelp, AfterValidator(_short)] = Field(default_factory=dict)


#: A gramática do esquema (a mesma do `scheme` dos casos novos e do `create_case` do core).
SCHEME_PATTERN = r"^[a-z0-9][a-z0-9_.@-]{0,63}$"
#: Um por documento final de um esquema; a biblioteca tem dois esquemas com um documento cada (3 Nov 2026).
MAX_DOCUMENT_TEMPLATES = 20
# O prazo de conservação dos casos (18 Nov 2026): entre 6 meses e 10 anos; o core usa os mesmos números.
RETENTION_MIN_MONTHS = 6
RETENTION_MAX_MONTHS = 120
RETENTION_SUGGESTED_MONTHS = 24


class DocVerificationDocumentTemplate(BaseModel):
    """O MOLDE DO CLIENTE de um documento final (3 Nov 2026): o parecer no FEM, o relatório de conformidade nos
    concursos… O Word guarda-se no armazenamento do cliente pelo core (`PUT /admin/doc-verification/opinion-template`,
    que o valida e devolve a impressão); aqui fica só a referência que o core usa para o ir buscar.
    - scheme: o esquema do caso («fem», «concursos»; uma versão fixa «fem@2026.10» vale para o esquema base);
    - document: a chave do documento no esquema (`describe().documents[].key` do core, ex. «parecer»);
    - name: o nome do ficheiro no armazenamento (o mesmo contentor dos moldes do Intake, `intake-templates`);
    - sha256: a impressão do molde aprovado — outro conteúdo com o mesmo nome é recusado pelo core (503), nunca o
      molde base em silêncio."""
    model_config = ConfigDict(extra="forbid")

    scheme: str = Field(pattern=SCHEME_PATTERN)
    document: str = Field(pattern=r"^[a-z][a-z0-9_]{1,31}$")
    name: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]{0,99}\.docx$")
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")


#: Regras de um esquema que o cliente mudou (F2 das regras configuráveis, 6 Nov 2026). O FEM tem 21; com folga.
MAX_RULE_OVERRIDES = 200
#: Os 90 municípios do FEM são a lista maior medida; com folga para outros avisos.
MAX_RULE_LIST_ITEMS = 1000
MAX_RULE_TEXT = 200


def _short_items(value: List[str]) -> List[str]:
    for x in value:
        if not x.strip() or len(x) > MAX_RULE_TEXT:
            raise ValueError(f"cada valor da lista tem de ter 1 a {MAX_RULE_TEXT} caracteres")
    return value


#: Um VALOR de uma regra: texto curto (datas ISO incluídas), número, ou lista de textos. Nunca expressões nem código —
#: o core sabe que parâmetros cada tipo de verificação deixa mudar e valida o tipo de cada um (o resto é ignorado e
#: dito no Studio). Estritos: `True` não passa por 1, `"1"` não passa por número.
RuleParamValue = Union[StrictInt, StrictFloat, Annotated[StrictStr, Field(min_length=1, max_length=MAX_RULE_TEXT)],
                       Annotated[List[StrictStr], Field(min_length=1, max_length=MAX_RULE_LIST_ITEMS),
                                 AfterValidator(_short_items)]]


class DocVerificationRuleOverride(BaseModel):
    """O que o cliente mudou numa regra do esquema (6 Nov 2026; `codigo/CONTEXT_PACK_regras_configuraveis_
    verificacao_documental.md`, camada 1). Campo ausente = o do esquema.
    - enabled: ligar/desligar a regra;
    - severity: «critical» (não cumpre) ou «attention» (por esclarecer);
    - params: os VALORES da regra (datas, limites, listas) — só os que o tipo de verificação deixa mudar; onde ler no
      formulário (folhas, colunas) nunca;
    - source: o artigo de onde vem, quando o regulamento muda."""
    model_config = ConfigDict(extra="forbid")

    # Estritos (19 Nov 2026, revisão do contrato do dossiê): o perfil guarda o dict que chegou, e um `"false"` em texto
    # lia-se verdadeiro num `if`; os textos vão para o documento das regras e para o parecer (sem controlos).
    enabled: Optional[StrictBool] = None
    severity: Optional[Literal["critical", "attention"]] = None
    params: Dict[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")], RuleParamValue] = Field(
        default_factory=dict, max_length=20)
    source: Optional[SafeText] = None


#: Regras que o cliente acrescenta a um esquema (F4, 7 Nov 2026). O FEM tem 21 de origem; com folga.
MAX_ADDED_RULES = 50
#: A frase de uma regra (com `{parâmetros}`): uma linha de ecrã, com folga para listas citadas.
MAX_RULE_SENTENCE = 400


class DocVerificationRuleSentence(BaseModel):
    """A frase de uma regra acrescentada, nas duas línguas, com os valores entre chavetas («A data do dano tem de
    estar entre {from} e {to}»). As duas são obrigatórias (o agente do Studio traduz)."""
    model_config = ConfigDict(extra="forbid")

    pt: SafeText
    en: SafeText


class DocVerificationAddedRule(BaseModel):
    """Uma regra que o cliente ACRESCENTA ao esquema (F4 das regras configuráveis, 7 Nov 2026; camada 2): uma
    instância nova de um tipo de verificação que o core já tem (`check`), sem IA — por linha do formulário (`row`) ou
    das fotografias (`photo`); os cruzamentos com os documentos ficam de fora (custam IA por candidatura).
    - id: `c.` + nome curto, único no esquema (nunca colide com as do esquema);
    - table: a tabela do formulário (regras por linha);
    - doc_types: os tipos do índice de documentos que são fotografias (regras de fotografias);
    - params: onde ler (colunas) e os valores; o core confere-os com o mapa do formulário e o tipo de verificação;
    - sentence/source/criterion/severity/enabled: como nas regras do esquema.
    O schema só valida a forma: uma regra que o core não consegue montar é ignorada e dita no Studio."""
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=r"^c\.[a-z0-9][a-z0-9_.]{0,59}$")
    layer: Literal["row", "photo"]
    check: str = Field(pattern=r"^[a-z][a-z0-9_]{1,39}$")
    table: Optional[str] = Field(default=None, pattern=r"^[a-z][a-z0-9_]{0,39}$")
    doc_types: List[Annotated[StrictStr, Field(min_length=1, max_length=MAX_RULE_TEXT)]] = Field(
        default_factory=list, max_length=20)
    params: Dict[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")], RuleParamValue] = Field(
        default_factory=dict, max_length=20)
    sentence: DocVerificationRuleSentence
    source: SafeText
    criterion: str = Field(pattern=r"^[a-z][a-z0-9_]{0,39}$")
    severity: Literal["critical", "attention"] = "attention"
    enabled: StrictBool = True


class DocVerificationSchemeRules(BaseModel):
    """As regras de UM esquema que o cliente mudou (`overrides`, por id da regra do esquema: `fem.territorio`,
    `fem.foto.local`…; uma que o esquema não tem é ignorada pelo core e dita no Studio) e as que acrescentou (`added`,
    F4). `added` é lista, nunca `None` (o blob gravado traz `[]`).
    `dossier` (v0.1.175, 19 Nov 2026): o overlay de um esquema de DOSSIÊ (`doc_verification_dossier.py`) — o que o
    município acrescenta ou decide sobre o pack (checklist, equivalências, ficheiros, prazos). Só existe nos esquemas
    de dossiê; num esquema que não o tem, o core ignora-o e o Studio di-lo."""
    model_config = ConfigDict(extra="forbid")

    overrides: Dict[Annotated[str, Field(pattern=r"^[a-z][a-z0-9_.]{1,79}$")], DocVerificationRuleOverride] = Field(
        default_factory=dict, max_length=MAX_RULE_OVERRIDES)
    added: List[DocVerificationAddedRule] = Field(default_factory=list, max_length=MAX_ADDED_RULES)
    # `None` = sem overlay (o campo ausente). Um `null` ESCRITO é recusado (`_dossier_nunca_null`): o perfil guarda-se
    # como o dict que chegou, e um `"dossier": null` no blob partia um core com o pin anterior (`extra="forbid"`).
    dossier: Optional[DocVerificationDossierOverlay] = None

    @field_validator("added")
    @classmethod
    def _unique_ids(cls, rules: List[DocVerificationAddedRule]) -> List[DocVerificationAddedRule]:
        seen = set()
        for r in rules:
            if r.id in seen:
                raise ValueError(f"duas regras acrescentadas com o id {r.id!r}")
            seen.add(r.id)
        return rules

    @field_validator("dossier", mode="before")
    @classmethod
    def _dossier_nunca_null(cls, value):
        # Só corre quando a chave vem escrita (o valor por omissão não passa aqui): ausente = sem overlay.
        if value is None:
            raise ValueError("sem overlay, tira-se a chave `dossier` (nunca `null`)")
        return value

    @model_serializer(mode="wrap")
    def _dossier_so_com_valor(self, handler):
        # Para os `model_dump` das rotas do core e do Studio que reconstroem o bloco a partir do modelo: sem overlay,
        # a chave não sai (as regras do FEM continuam iguais). O blob do perfil guarda o dict que chegou — a garantia
        # aí é o `_dossier_nunca_null`.
        dados = handler(self)
        if isinstance(dados, dict) and dados.get("dossier") is None:
            dados.pop("dossier", None)
        return dados


#: O regime dos casos no fim do prazo (`ProfileToolDocVerificationConfig.archival_regime`, v0.1.208) — os mesmos
#: valores do `intake.archival_regime`.
DOC_VERIFICATION_ARCHIVAL_REGIMES = ("none", "public_administration")


class DocVerificationInboundMailboxRegister(BaseModel):
    """`tools.config.verify_documents.inbound_mailbox_register` (v0.1.208; parecer jurídico de 9 Dez 2026, V5; decisão do
    Bruno de 9 Dez): «a caixa de correio do canal é o registo de entrada e guarda o original». Só conta com o regime da
    AP ligado na frente. Ligada, um caso por reclamar volta a apagar-se aos 30 dias sem triagem — sempre com o registo
    mínimo de entrada (referência, data, remetente, assunto) e o aviso aos 20 dias. Desligada (ou sem o bloco), o caso
    por reclamar na AP não se apaga sozinho: vai à triagem de um Administrador da VD. Ligar exige o nome do serviço de
    arquivo que o validou e a data (gravados e auditados no save do perfil); a declaração é do cliente."""
    model_config = ConfigDict(extra="forbid")

    enabled: StrictBool = False
    # O serviço que confirmou (ex.: «Serviço de Arquivo Municipal»): uma linha, sem controlos nem invisíveis.
    validated_by: Optional[SafeTerm] = None
    validated_on: Optional[date] = None

    @model_validator(mode="after")
    def _ligar_exige_quem_validou(self):
        if self.enabled and (not self.validated_by or self.validated_on is None):
            raise ValueError("inbound_mailbox_register: ligar exige o serviço que validou e a data")
        return self


class ProfileToolDocVerificationConfig(BaseModel):
    """tools.config.verify_documents — Verificação Documental.

    Os limites são os que o genai-core aplica (`tools/doc_verification/jobs/
    settings.py`): o schema diz o que o core honra, em vez de
    aceitar um valor que o core corta em silêncio.
    - scheme: o esquema dos casos NOVOS («concursos» ou «concursos@2026.10» para
      fixar a versão). Um caso guarda o seu ao nascer — mudar isto não mexe nos
      casos que já existem.
    - parallelism: lotes de cada peça lidos em paralelo pelo modelo. Medido a 8 Out
      2026: 226 páginas em 20 min com 1, 7,8 min com 4. Limitado pela quota de
      tokens por minuto do modelo do cliente.
    - deployment: vazio = o modelo do agente do container (não segue a variante).
    - labels: os nomes do módulo no ecrã desta variante (vazio = os do esquema).
    - document_templates: os moldes do cliente dos documentos finais, um por esquema e documento (vazio = o molde
      base da Genesis em todos). Voltar ao base = tirar a referência.
    - rules: as regras que o cliente mudou, por esquema base («fem»; a versão fixa «fem@2026.10» usa as do «fem»).
      Vazio = as regras do esquema tal como vêm do core. Cada candidatura fica com as regras do dia em que é
      processada pela 1.ª vez — mudar isto não mexe nas já analisadas (só com «Aplicar as regras atuais»).
    - retention_months: o prazo de conservação dos casos DESTA frente (18 Nov 2026, decisão do Bruno; RGPD, art. 5.º,
      n.º 1, e)). Conta da decisão do caso (sem decisão, da última atividade) e o caso apaga-se inteiro no fim
      (`tools/doc_verification/retention/` do core), com aviso no ecrã 30 dias antes e «Reter» por caso para um
      processo que tenha de ficar. `None` = nada se apaga (como antes): os clientes que já usam o módulo só perdem
      casos quando alguém grava um prazo. Sugestão: 24 meses. Escrito pelo cliente (GAIBO), como as `labels`.
    - archival_regime (v0.1.208; parecer jurídico de 9 Dez 2026; decisão do Bruno de 9 Dez): `public_administration` =
      os casos desta frente são informação arquivística (Portaria 112/2023): no fim do prazo (e no termo legal de uma
      candidatura, e num pedido RGPD diferido) o core NÃO apaga sozinho — o caso fica «à espera do destino final» e só
      um Administrador o elimina, com a referência do auto de eliminação submetido na CLAV. `none` = apaga, como
      sempre. `None` (vazio) = o do `intake.archival_regime` do principal, numa frente da mesma entidade (principal
      ou Partilhada); uma Separada não herda. Só a Genesis o grava (Studio); o cliente lê. Com o regime, um caso
      aberto por email e por reclamar também deixa de se apagar aos 30 dias: vai à triagem de um Administrador da VD
      (aviso aos 20 dias, escalada aos 30), que o fecha com um motivo codificado; fica sempre um registo mínimo de
      entrada.
    - inbound_mailbox_register (v0.1.208; V5 do mesmo parecer): `DocVerificationInboundMailboxRegister` — a opção
      do cliente «a caixa do canal é o registo de entrada e guarda o original»; só conta com o regime da AP.
    - bid_documents (v0.1.216): `DocVerificationBidDocuments` — os modelos dos documentos da proposta de um concurso
      (o interruptor e os modelos da empresa); `None` = desligado.
    - coherence (v0.1.227): `DocVerificationCoherence` — a comparação dos documentos de um caso entre si (o interruptor
      e o modelo que confirma cada contradição); `None` = desligada."""
    model_config = ConfigDict(extra="allow")

    # A mesma gramática que o core aceita ao criar um caso (`create_case`). Texto
    # com sugestões (`combobox`; os esquemas da biblioteca do core estão nas
    # `options` do ui_text), NUNCA `Literal`: um esquema novo escrito pelo Studio
    # (pin mais novo) partia o carregamento do perfil inteiro num core com o pin
    # antigo. O core, que conhece a biblioteca, usa o esquema por omissão e
    # regista quando não conhece o pedido.
    scheme: str = Field(default="concursos", pattern=SCHEME_PATTERN)
    parallelism: int = Field(default=4, ge=1, le=8)
    deployment: str = Field(default="", max_length=128)
    # Os nomes do módulo no ecrã (28 Out 2026). `None` (o que o blob gravado traz quando nunca se mexeu) =
    # os textos neutros do esquema.
    labels: Optional[DocVerificationLabels] = None
    # Os moldes do cliente dos documentos finais (3 Nov 2026). Lista, nunca `None`: o core lê `[]` como «o base».
    document_templates: List[DocVerificationDocumentTemplate] = Field(default_factory=list,
                                                                      max_length=MAX_DOCUMENT_TEMPLATES)
    # As regras mudadas pelo cliente (6 Nov 2026, F2). Dicionário, nunca `None`: o blob gravado traz `{}` e o core lê
    # «sem mudanças» (lição de 7 Out: um Optional novo aparece como `null` em toda a frota no save seguinte).
    rules: Dict[Annotated[str, Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,31}$")], DocVerificationSchemeRules] = Field(
        default_factory=dict, max_length=20)
    # O prazo de conservação dos casos desta frente, em meses (18 Nov 2026). `None` de propósito: um perfil sem o campo
    # (ou com `null` depois do save seguinte) quer dizer «nada se apaga», nunca um prazo que ninguém escolheu.
    # 6 a 120 meses; inteiro estrito (um «24.5» ou «"24"» é erro, não um arredondamento em silêncio).
    retention_months: Optional[StrictInt] = Field(default=None, ge=RETENTION_MIN_MONTHS, le=RETENTION_MAX_MONTHS)
    # O regime arquivístico desta frente (v0.1.208). `None` = herda o do Intake (ver o docstring); nunca vai para o blob
    # sem valor (`_regime_so_com_valor`): um core anterior lê o bloco sem a chave, como hoje.
    archival_regime: Optional[Literal[DOC_VERIFICATION_ARCHIVAL_REGIMES]] = None  # type: ignore[valid-type]
    # A caixa do canal como registo de entrada (v0.1.208, V5 do parecer de 9 Dez 2026 — ver a classe). `None` = desligada;
    # nunca vai para o blob sem valor (um core anterior lê o bloco sem a chave, como hoje).
    inbound_mailbox_register: Optional[DocVerificationInboundMailboxRegister] = None
    # Os modelos dos documentos da proposta (v0.1.216, `tool_doc_verification_bid.py`). `None` = desligado (o core lê
    # só `enabled: true`); nunca vai para o blob sem valor (um core anterior lê o bloco sem a chave, como hoje).
    bid_documents: Optional[DocVerificationBidDocuments] = None
    # A coerência entre os documentos de um caso (v0.1.227, `tool_doc_verification_coherence.py`). `None` = desligada (o
    # core lê só `enabled: true`); nunca vai para o blob sem valor (um core anterior lê o bloco sem a chave, como hoje).
    coherence: Optional[DocVerificationCoherence] = None

    @model_serializer(mode="wrap")
    def _regime_so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict):
            for k in ("archival_regime", "inbound_mailbox_register", "bid_documents", "coherence"):
                if dados.get(k) is None:
                    dados.pop(k, None)
        return dados

    @field_validator("rules")
    @classmethod
    def _dossier_so_em_esquemas_de_dossie(cls, rules):
        for scheme, block in rules.items():
            if block.dossier is not None and scheme.split("@")[0] in NOT_DOSSIER_SCHEMES:
                raise ValueError(f"o esquema {scheme!r} não é de dossiê: não leva `dossier`")
        return rules

    @field_validator("document_templates")
    @classmethod
    def _one_per_document(cls, refs: List[DocVerificationDocumentTemplate]) -> List[DocVerificationDocumentTemplate]:
        """Um molde por documento de um esquema: dois para o mesmo deixavam o core escolher o primeiro em silêncio.
        A versão fixa conta como o esquema base (o core compara `fem@2026.10` com `fem`)."""
        seen = set()
        for r in refs:
            key = (r.scheme.split("@")[0], r.document)
            if key in seen:
                raise ValueError(f"dois moldes para o documento {r.document!r} do esquema {key[0]!r}")
            seen.add(key)
        return refs
