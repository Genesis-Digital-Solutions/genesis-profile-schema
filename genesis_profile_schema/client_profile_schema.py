"""
client_profile_schema.py — Schema Pydantic do ClientProfile (contrato partilhado).

FONTE DE VERDADE ÚNICA do perfil de cliente (backend + frontend num só JSON).
Deste schema derivam: (a) o perfil base (`ClientProfileSchema().to_blob_dict()`),
(b) o conversor da migração, (c) o editor de perfis do Console (via
`model_json_schema()`). NUNCA manter uma 2ª cópia à mão — gera-se tudo daqui.

Pacote partilhado: importado pelo genai-core (data plane) e pelo Console
backend (control plane). Auto-contido — só depende de `pydantic` e `typing`.

Filosofia:
  - 1 modelo único e plano, fiel ao JSON real do Blob.
  - `extra='allow'` em todos os submodels (evolução sem migrações).
  - Sem max_length em textos livres e sem max_items em listas (exceção: as
    imagens do /client-config público, PUBLIC_IMAGE_MAX_CHARS).
  - Sem limites superiores (le) em knobs de qualidade/contexto — na dúvida,
    aumentar; nunca cortar por poupança.
  - Defaults seguros: um perfil vazio validado é um perfil funcional.

v0.1.38 (Jul 2026) — captura: `notify_language` (língua do email de aviso — a
do CLIENTE que o recebe, não a do visitante).

v0.1.37 (Jul 2026) — captura: `notify_emails` / `notify_subject` (notificação
ao consultor quando entra uma captura completa).

v0.1.36 (Jul 2026) — épico Capture: `tools.config.record_contact_details`
(ProfileToolCaptureConfig) com campos fechados, base legal obrigatória e
recusa de campos avaliativos / categorias especiais no próprio contrato.

Convenção de metadata para o editor (json_schema_extra):
  - "requires_tool": <nome>   → feature/flag só coerente com essa tool ligada.
  - "requires_field": <path>  → flag depende de outro campo estar preenchido.
  O editor lê estes hints para avisar e impedir combinações incoerentes.
"""

import re
import warnings

# Suprimir warning Pydantic do campo `register` em ProfileIdentity — o nome
# do campo é fixado pelo JSON do Blob (compat com client_profile.py legacy),
# não pode ser renomeado. Não afecta funcionamento.
warnings.filterwarnings(
    "ignore",
    message=r'Field name "register".*shadows an attribute in parent "BaseModel"',
    category=UserWarning,
)

from typing import Annotated, Any, Dict, List, Literal, Optional, Union
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, field_validator, model_serializer, model_validator, StrictBool, StrictInt


# ─────────────────────────────────────────────────────────────────────────────
# Defaults reutilizáveis
# ─────────────────────────────────────────────────────────────────────────────

_DEFAULT_TONE_INSTRUCTIONS: Dict[str, str] = {
    "professional": (
        "Professional, helpful, natural tone. Clear and precise without "
        "being robotic. Adapt to the user's level — technical when they "
        "are, simple when they are."
    ),
    "formal": (
        "Strictly formal and neutral. Corporate customer-support style. "
        "No emojis. No colloquial language."
    ),
    "friendly": (
        "Friendly and approachable, still professional. Warm and "
        "conversational."
    ),
    "technical": (
        "Technical and precise. Use correct terminology. Assume domain "
        "expertise. Include specifications and references when available."
    ),
    "commercial": (
        "Solution-oriented and persuasive. Highlight benefits, "
        "practical applications, differentiators."
    ),
}

_DEFAULT_LANGUAGE_FALLBACK = "Portuguese (European Portuguese - pt-PT)"
_DEFAULT_LANGUAGE_ALIASES: Dict[str, str] = {"pt-BR": "pt-PT"}

# Tools ligadas por defeito num cliente "normal" (bot RAG documental).
# Backend é agente, RAG-agnostic — projetos atípicos mudam isto no editor.
# `request_clarification` é auto-incluída pelo backend quando há outras tools.
_DEFAULT_TOOLS_ENABLED: List[str] = [
    "search_knowledge_base",
    "recall_past_conversations",
    "render_diagram",
    "render_chart",
    "render_table",
    "render_formula",
]

# Vozes Azure Speech por locale (default). O editor mostra um dropdown do
# catálogo real de vozes; estes são os pontos de partida.
_DEFAULT_VOICES_BY_LOCALE: Dict[str, str] = {
    "pt-PT": "pt-PT-FernandaNeural",
    "pt-BR": "pt-BR-FranciscaNeural",
    "en-US": "en-US-JennyNeural",
    "en-GB": "en-GB-SoniaNeural",
    "es-ES": "es-ES-ElviraNeural",
    "fr-FR": "fr-FR-DeniseNeural",
}

_DEFAULT_AI_DISCLOSURE = "Está a comunicar com um assistente de inteligência artificial."

# Mapa i18n data-driven: { "pt": "...", "en": "...", "fr": "..." }. As chaves
# sao codigos de lingua; para suportar uma nova lingua basta acrescentar a chave.
I18nMap = Dict[str, str]


# ─────────────────────────────────────────────────────────────────────────────
# Sub-modelos: lado backend
# ─────────────────────────────────────────────────────────────────────────────

class ProfileIdentity(BaseModel):
    model_config = ConfigDict(extra="allow", protected_namespaces=())

    company_name: str = "Genesis Digital Solutions"
    assistant_name: str = "Genesis AI"
    # Papel/função do assistente no system prompt (ex.: "assistente de RH").
    # Vazio = sem papel explícito. O core aceita ainda o alias legacy `role`
    # (fora do schema, só retrocompat). Formalizado v0.1.43 (era fantasma).
    assistant_role: str = ""
    # ⚠️ DEPRECADO (v0.1.51) — NENHUM consumidor o lê. Verificado a 1 Set 2026
    # nos três repos: o `prompt_builder` do core lê deste bloco só company_name,
    # assistant_name, assistant_role e register; a língua da resposta vem de
    # `language.*` (o orquestrador constrói a LanguagePolicy com
    # strategy/allowed/aliases/fallback) e o frontend usa
    # `frontend.language.default`. Este campo é um TERCEIRO campo de língua que
    # não decide nada — ligá-lo criava ambiguidade sobre qual ganha, que é pior
    # do que o silêncio. Mantido por retrocompat (a frota tem-no no blob);
    # nunca mostrar em UI. Classificado `internal` em exposure.py.
    default_language: str = Field(default="auto", json_schema_extra={"deprecated": True})
    # O fuso do cliente (nome IANA). O core lê-o em `core/agent/clock.py::resolve_timezone`:
    # perfil > env `TZ` > Europe/Lisbon (nome inválido → aviso no log e cai no seguinte). Manda
    # nas datas e horas do prompt, nos limites por período das regras de ações, nos prazos das
    # filas e nos documentos (Intake, VD, convites das reuniões). Editável no Studio (Identidade).
    timezone: str = "Europe/Lisbon"
    logo_url: str = ""
    register: Literal["formal", "informal", "mirror"] = "formal"


class ProfilePersonality(BaseModel):
    model_config = ConfigDict(extra="allow")

    tone: Literal["professional", "formal", "friendly", "technical", "commercial"] = "professional"
    tone_instructions: Dict[str, str] = Field(default_factory=lambda: dict(_DEFAULT_TONE_INSTRUCTIONS))
    response_length: Literal["short", "balanced", "detailed"] = "balanced"


class ProfileDomain(BaseModel):
    model_config = ConfigDict(extra="allow")

    description: str = ""


class ProfileResponse(BaseModel):
    model_config = ConfigDict(extra="allow")

    show_sources: bool = True
    show_images: bool = True
    # Imagens do KB por resposta (v0.1.73, 26 Set 2026 — core
    # `tools/knowledge_base/image_selection.py`): só as dos chunks RELEVANTES
    # dos documentos citados, das mais relevantes para as menos, até este
    # máximo. É um tecto, não uma quota: sem imagem relevante não sai nenhuma.
    # Default 2 = o comportamento de antes (env MAX_INJECTED_IMAGES).
    max_images: int = Field(default=2, ge=1, le=5)
    # Nota mínima do reranker do AI Search (0–4) do chunk de onde vem a imagem
    # para ela acompanhar a resposta. 2 = "moderadamente relevante" na escala
    # da Azure. Lever interno de calibração (Genesis), não do cliente.
    image_min_score: float = Field(default=2.0, ge=0, le=4)
    # Gate REAL dos follow-ups (a flag frontend `enableFollowupSuggestions` era
    # morta — o componente nunca a lia). Off por defeito.
    suggest_followups: bool = False
    followup_count: int = Field(default=3, ge=0)
    extractive_mode: bool = False
    # Explainability summary (EU AI Act — transparência/Art. 13 p/ deployments
    # de risco; diferenciador de confiança nos restantes): fase opcional
    # pós-geração em que o INTERNAL_MODEL consome o pipeline_trace e explica em
    # 2-3 frases como a resposta foi produzida. Emitido por SSE separado
    # ({"explainability": ...}) — não atrasa a resposta. Off por defeito.
    explainability_summary: bool = False


class ProfileGuardrails(BaseModel):
    model_config = ConfigDict(extra="allow")

    competitor_brands: List[str] = Field(default_factory=list)
    blocked_words: List[str] = Field(default_factory=list)
    allow_general_knowledge: bool = False
    # v0.1.73 — já lido pelo core (runtime `_maybe_force_web_preventive`) e
    # até aqui só via extra="allow": numa pergunta temporal ("hoje", "atual")
    # em que a KB não respondeu, força a pesquisa web no turno seguinte. Off
    # por defeito (= ausente); a env FORCE_WEB_ON_TEMPORAL=1 liga por cima.
    force_web_on_temporal: bool = Field(
        default=False, json_schema_extra={"requires_tool": "search_web"},
    )

    @field_validator("force_web_on_temporal", mode="before")
    @classmethod
    def _force_web_null_is_off(cls, v):
        # O campo viveu sem tipo (extra="allow"): um `null` antigo gravado à mão
        # não pode chumbar o próximo save — vale o mesmo que ausente.
        return False if v is None else v
    # v0.1.48 — o aviso ao utilizador do verificador de citações
    # (core/agent/citation_support.py) é decisão de PRODUTO por cliente: em
    # bots documentais onde se age sobre números o aviso é diferenciador; num
    # bot público de site é embaraço quando erra. False = modo sombra (a
    # deteção corre SEMPRE — traces, spans, dumps — só a nota ao utilizador é
    # suprimida). O padrão do mercado é nem verificar; a sombra dá-nos a
    # medição sem o custo. Kill-switch total continua no env
    # (CITATION_SUPPORT_CHECK=0), fora do perfil, como manda a regra.
    citation_support_warning: bool = False
    # v0.1.104 — interruptor GERAL dos avisos do guard de alucinação ao
    # utilizador (core/agent/guard_visibility.py): figuras sem suporte,
    # afirmações sem suporte, resposta sem consulta, nota genérica e o aviso
    # das citações. False = modo sombra para todos: a deteção corre igual
    # (traces, `_guard_warning_reason`, telemetria) e o utilizador não vê o
    # «⚠️». As CORREÇÕES em prosa (dígito trocado, soma errada, parâmetro
    # assumido, tabela ambígua) continuam visíveis: corrigem a resposta, não
    # a põem em dúvida. Default True = comportamento de sempre. O
    # `citation_support_warning` continua a valer só para o aviso das
    # citações e só tem efeito com este a True.
    guard_warnings_visible: bool = True


class ProfileProductIdentification(BaseModel):
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    patterns: List[str] = Field(default_factory=list)
    stopwords: List[str] = Field(default_factory=list)
    internal_prefixes: List[str] = Field(default_factory=list)
    strict_mode: bool = True


class ProfileBrandSafety(BaseModel):
    model_config = ConfigDict(extra="allow")

    blocked_brands: List[str] = Field(default_factory=list)
    level: Literal["soft_redirect", "hard_block", "post_filter"] = "soft_redirect"
    redirect_to: str = ""


# ── Configs tipadas de tools conhecidas (v0.1.26) ────────────────────────────
# `tools.config` continua um Dict aberto (cada tool define o seu — nunca
# restringimos tools novas), mas as tools com config CONHECIDA ganham um model
# tipado, usado pelo validator de ProfileTools para apanhar formatos errados
# no /admin/profile/validate ANTES de irem para o Blob. extra="allow" em todos:
# campos novos de versões futuras do genai-core passam sem migração.

class ProfileToolSearchWebConfig(BaseModel):
    """tools.config.search_web — agente de pesquisa web (Azure AI Foundry)."""
    model_config = ConfigDict(extra="allow")

    project_endpoint: str = ""
    web_agent_id: str = ""
    web_agent_name: str = ""
    mode: Literal["agent", "native", ""] = "agent"  # "" tolerado (editor antigo); native = web_search da Responses API
    # Deployment da lane nativa (mode="native"). Vazio = deployment do agente.
    # Formalizado v0.1.43 (era fantasma).
    native_deployment: str = ""
    temperature: Union[float, str] = ""            # "" = default do agente
    allowed_domains: List[str] = Field(default_factory=list)
    # v0.1.136 (29 Out 2026) — tecto de chamadas `search_web` por resposta
    # (core `tools/web_search/turn_limit.py`). Antes só o orçamento global de
    # tools (20) travava: medido num cliente, 7 chamadas / 26 pesquisas / 86 s
    # num turno. Ao atingir o tecto a tool sai do schema e o modelo é mandado
    # responder com o que tem (nunca corte em silêncio).
    max_calls_per_turn: int = Field(default=2, ge=1)
    # Leitura das páginas e PDFs encontrados (core `tools/web_page_reader`,
    # tool companheira `read_web_page`): só nos `allowed_domains` — sem eles
    # não nasce. OFF por omissão: cada leitura acrescenta tempo e tokens.
    read_pages: bool = False
    # Páginas lidas da rede por resposta (reler da cache não conta).
    max_page_reads_per_turn: int = Field(default=3, ge=1)

    @field_validator("read_pages", mode="before")
    @classmethod
    def _read_pages_null_is_off(cls, v):
        # Um `null` (campo opcional gravado vazio) vale o mesmo que ausente.
        return False if v is None else v

    @field_validator("max_calls_per_turn", "max_page_reads_per_turn", mode="before")
    @classmethod
    def _caps_null_is_default(cls, v, info):
        if v is None or v == "":
            return 2 if info.field_name == "max_calls_per_turn" else 3
        return v


class ProfileToolGenerateImageConfig(BaseModel):
    """tools.config.generate_image — modelo de geração de imagem por cliente."""
    model_config = ConfigDict(extra="allow", protected_namespaces=())

    model: str = ""                                # ex: "gpt-image-1"; "" = default do core


class ProfileLegalExtractFieldSpec(BaseModel):
    """Um campo do schema de extração legal: label (cartão) + hint (instrução
    de extração para o LLM). A key é a chave do dict em `schema`.

    v0.1.27 (i18n das tools): o label aceita string simples OU mapa
    multilingue {lang: texto} (ex: {"pt": "Partes", "ar": "الأطراف"}) — o
    genai-core resolve pela língua detetada do utilizador com fallback
    lang → en → pt → primeiro valor."""
    model_config = ConfigDict(extra="allow")

    label: Union[str, Dict[str, str]] = ""
    hint: str = ""


class ProfileToolLegalExtractConfig(BaseModel):
    """tools.config.extract_legal_terms — motor de extração documental com
    schema por perfil (épico BOQ+Legal, Jul 2026). Cada campo é extraído com
    saída {value, reference} (referência de página/cláusula).

    `schema` aceita, por campo, o objeto {label, hint} OU a forma abreviada
    string (só o hint) — normalizada pelo genai-core. Vazio = schema default
    da tool (termos de contrato).

    Overlay de domínio (tool_playbooks): prompt_preset (preset do produto) +
    prompt_custom (instruções livres do cliente), APENDADOS ao contrato base do
    LLM legal — nunca o substituem.
    """
    model_config = ConfigDict(extra="allow")

    title: str = ""                                # título do cartão; "" = default da tool
    field_schema: Dict[str, Union[ProfileLegalExtractFieldSpec, str]] = Field(
        default_factory=dict,
        alias="schema",
        json_schema_extra={"requires_tool": "extract_legal_terms"},
    )
    prompt_preset: str = ""                         # "" | "contracts" (catálogo tool_playbooks)
    prompt_custom: str = ""                         # instruções de domínio livres (apendadas)


class ProfileToolBoqRateRule(BaseModel):
    """Uma regra da tabela de preços do BOQ (tools.config.generate_boq.rates).
    Casa linhas SEM preço da fonte: se `match` (substring, case-insensitive)
    ocorre na descrição da linha e (se indicada) `unit` coincide, aplica `price`.
    Fonte explícita de custos — o genai-core nunca inventa preços."""
    model_config = ConfigDict(extra="allow")

    match: str = ""
    unit: str = ""
    price: Union[float, str] = ""                   # "" tolerado (linha em branco no editor)
    label: str = ""


class ProfileToolBoqScale(BaseModel):
    """tools.config.generate_boq.scale — travões de plausibilidade da calibração
    de escala do parser PDF (épico BOQ v2, passo 3b). São afinações de
    COMPORTAMENTO por cliente (não env): raramente se tocam — no fluxo normal a
    escala é confirmada pelo carimbo/cadeia de cotagem e a afinação caso-a-caso
    faz-se por calibração ao agente. Só fazem sentido para clientes com desenhos
    sistematicamente atípicos (obras civis de vários km → subir max_drawing_span_mm;
    pormenores de peças pequenas → descer min_drawing_span_mm; PDFs sempre muito
    reescalados com cotas fiáveis → subir max_corrob_printed_ratio). Vazio/ausente
    = defaults do genai-core. extra=allow → round-trip byte-fiel."""
    model_config = ConfigDict(extra="allow")

    max_corrob_printed_ratio: Optional[float] = None  # divergência máx. cotas/carimbo p/ descartar o carimbo (default 2.5)
    min_drawing_span_mm: Optional[float] = None        # extensão real mínima plausível do desenho, em mm (default 500 = 0,5 m)
    max_drawing_span_mm: Optional[float] = None        # extensão real máxima plausível do desenho, em mm (default 2 000 000 = 2 km)


class ProfileToolBoqConfig(BaseModel):
    """tools.config.generate_boq — Bill of Quantities (épico BOQ v2, Jul 2026).
    - prompt_preset: norma de medição (overlay tool_playbooks): "" | "pronic_pt" | "pomi_gcc" | "cesmm_civil" | "nrm2_building".
    - prompt_custom: instruções de domínio livres do cliente (apendadas ao contrato base).
    - rates: tabela de preços editável pelo cliente (fonte explícita de custos).
    - scale: travões de plausibilidade da escala (avançado; vazio = defaults).
    Vazio = tool no comportamento default. extra=allow → round-trip byte-fiel."""
    model_config = ConfigDict(extra="allow")

    prompt_preset: str = ""
    prompt_custom: str = ""
    rates: List[ProfileToolBoqRateRule] = Field(
        default_factory=list,
        json_schema_extra={"requires_tool": "generate_boq"},
    )
    scale: Optional[ProfileToolBoqScale] = None


# ── Captura estruturada (v0.1.36 — épico Capture, Jul 2026) ─────────────────
# Regra central do épico: CAMPOS FECHADOS, MOMENTO ABERTO. O schema que o modelo
# vê tem EXACTAMENTE os campos configurados aqui; o LLM decide QUANDO preencher,
# nunca O QUÊ. É isto que torna a minimização de dados declarável — o aviso de
# privacidade pode listar os campos porque são finitos e conhecidos.

# Tokens proibidos em `key`/`label` de um campo de captura. Os dois grupos têm
# fundamentos distintos e ambos são ERRO (não aviso), porque o custo de os
# deixar passar não é técnico:
#
#  • AVALIAÇÃO — a tool CAPTURA, nunca AVALIA. Pontuar/classificar/ranquear
#    candidatos faz o sistema entrar no anexo de emprego do AI Act (alto risco).
#    Um perfil de recrutamento com um campo "score" muda o enquadramento
#    regulatório do deployment inteiro. Se um dia houver scoring: tool separada,
#    avaliação de risco separada, decisão própria.
#  • CATEGORIAS ESPECIAIS (RGPD Art. 9) — não há base legal montada para as
#    tratar num formulário de contacto. Bloqueadas no contrato E na tool
#    (defesa em profundidade: o Studio não deixa configurar, o core não grava).
_CAPTURE_FORBIDDEN_EVALUATIVE = (
    "score", "scoring", "rating", "ranking", "rank", "probability",
    "likelihood", "propensity", "fit", "suitability", "qualification_level",
    "classification", "grade", "tier", "priority_level",
    "pontuacao", "pontuação", "classificacao", "classificação",
    "avaliacao", "avaliação", "probabilidade", "adequacao", "adequação",
)

_CAPTURE_FORBIDDEN_SPECIAL_CATEGORY = (
    "health", "medical", "diagnosis", "disability", "ethnicity", "ethnic",
    "race", "racial", "religion", "religious", "belief", "political",
    "party", "union", "sexual", "sexuality", "orientation", "biometric",
    "genetic", "criminal", "conviction", "pregnan",
    "saude", "saúde", "medico", "médico", "diagnostico", "diagnóstico",
    "deficiencia", "deficiência", "etnia", "raca", "raça", "religiao",
    "religião", "politic", "sindicato", "sindical", "orientacao_sexual",
    "orientação_sexual", "biometric", "genetic", "criminal", "gravidez",
)


class ProfileCaptureField(BaseModel):
    """Um campo configurado da captura.

    `key` é o nome técnico (EN, snake_case) — é a chave gravada em `fields` no
    Cosmos e o nome do parâmetro que o modelo vê. `label` é o rótulo humano
    (string ou mapa i18n {lang: texto}) para a lista no Studio e para o aviso
    de privacidade. `hint` é a instrução de preenchimento dada ao LLM.

    `required` NÃO bloqueia a gravação (uma captura parcial vale mais do que
    nenhuma) — só entra no cálculo de `completeness` do registo.
    """
    model_config = ConfigDict(extra="allow")

    key: str = ""
    label: Union[str, Dict[str, str]] = ""
    hint: str = ""
    required: bool = False


class ProfileToolCaptureConfig(BaseModel):
    """tools.config.record_contact_details — captura estruturada via tool.

    Desacoplada do Guião de propósito: apanha tanto a resposta a uma pergunta
    de qualificação como a oferta espontânea de dados ("sou o João, 91x xxx xxx,
    quero vender um T3"). Serve chat, voz e widget sem código por canal.

    INERTE por defeito: sem `fields` ou sem `legal_basis` a tool não chega a
    aparecer ao modelo (is_available False) — padrão da casa.
    """
    model_config = ConfigDict(extra="allow")

    # Tipo de negócio do registo. FIXO por perfil/variante (não escolhido pelo
    # modelo — menos não-determinismo). Distingue `lead_venda` de `candidatura`
    # de `pedido_orcamento`: custo zero agora, evita uma tabela chamada "leads"
    # cheia de candidaturas de recrutamento.
    capture_type: str = ""

    # Fundamento jurídico do tratamento — decisão do CLIENTE (responsável pelo
    # tratamento), nunca do código. Guarda-se o valor SEMÂNTICO e não o rótulo
    # de UI ("interno"/"externo") para não obrigar a migração quando aparecer o
    # terceiro caso: uma candidatura é de gente externa mas com base diferente
    # de uma lead comercial, e um portal de fornecedores é externo e recolhe ao
    # abrigo de contrato.
    #   consent             → a tool PEDE consentimento e respeita a recusa.
    #   contract            → recolhe sem pedir; informa no disclaimer.
    #   legitimate_interest → idem.
    #   public_interest     → idem (v0.1.238): funções de interesse público, com a norma em `legal_basis_norm`.
    # Que fundamento serve a cada tipo de entidade: `capture_basis.TABLE`. Não se valida aqui: recusava o perfil
    # inteiro de um cliente com uma escolha antiga. Quem trava uma escolha nova é o Studio.
    # NOTA (contexto laboral): `consent` é normalmente a base ERRADA para
    # colaboradores — o desequilíbrio de poder faz com que o consentimento não
    # seja "livremente prestado". Pedir a um trabalhador é pior do que não
    # pedir: cria escolha ilusória e, se recusar, fica-se sem base legal.
    legal_basis: Literal["", "consent", "contract", "legitimate_interest", "public_interest"] = ""

    # A norma que atribui a função ao cliente (diploma, artigo, função): obrigatória com `public_interest`.
    legal_basis_norm: str = Field(default="", max_length=300)
    # Interesse legítimo: a data da avaliação (AAAA-MM-DD) e, numa empresa pública ou municipal, porque é que a recolha
    # está fora das funções públicas. Conferidos em `capture_basis.capture_problems`.
    legal_basis_assessed_on: str = Field(default="", max_length=10)
    legal_basis_reason: str = Field(default="", max_length=300)

    # A conta do Studio que registou a escolha e quando (carimbo do Studio ao
    # gravar). Não é quem decidiu no cliente.
    legal_basis_set_by: str = ""
    legal_basis_set_at: str = ""

    # Finalidade ESPECÍFICA, na voz do cliente. Entra no pedido de
    # consentimento e no aviso que o core mostra antes do primeiro registo. "Recolher dados para melhorar a sua experiência" NÃO é
    # finalidade válida e mina a base legal; "para que um consultor o contacte
    # sobre a venda do seu imóvel" é. Aceita mapa i18n.
    purpose: Union[str, Dict[str, str]] = ""

    # Os campos. Vazio = tool inerte.
    fields: List[ProfileCaptureField] = Field(
        default_factory=list,
        json_schema_extra={"requires_tool": "record_contact_details"},
    )

    # Conservação do registo, em dias. "" / 0 = 365 dias (o default do core,
    # `captures_store._default_capture_retention_days`), nunca «sem prazo».
    # ATENÇÃO à semântica: o Cosmos conta o TTL a partir da ÚLTIMA
    # modificação, e a captura faz upsert incremental por conversa — a
    # retenção é "N dias após o último contacto", não após a criação.
    retention_days: Union[int, str] = ""

    # Notificar por email quando entra uma captura. Enviada UMA vez por
    # conversa, quando o registo fica completo (todos os campos essenciais
    # preenchidos) — não a cada campo novo, senão o consultor recebe três
    # emails para a mesma pessoa. Ver core/managers/captures_notify.py.
    notify_on_capture: bool = False
    # Destinatários. Vazio com notify_on_capture=True → nada é enviado (fica
    # registado no audit_log). Não se reutiliza `ingest.alerts.email`: aquele é
    # para alertas operacionais da fila e tem outro dono.
    notify_emails: List[str] = Field(default_factory=list)
    # Assunto do email. {capture_type} e {client} são substituídos.
    notify_subject: str = ""
    # Língua do EMAIL de aviso — a do CLIENTE, não a do visitante: quem lê é o
    # consultor que vai ligar de volta. Vazio = usa `language.fallback` do
    # perfil. Um visitante árabe num cliente português gera email em português
    # com os dados em árabe.
    notify_language: Literal["", "pt", "en", "es", "ar"] = ""
    # Lead → pedido numa fila (v0.1.111, I24, 14 Out 2026): com uma fila
    # (`reviewQueues.<fila>`), cada captura COMPLETA cria um pedido nessa fila
    # (um por conversa, com dono/estado/prazo da fila). Vazio por omissão = só
    # o email, como antes.
    queue: str = ""

    @model_validator(mode="after")
    def _validate_capture(self) -> "ProfileToolCaptureConfig":
        fields = list(self.fields or [])
        if not fields:
            return self          # inerte — nada a validar

        # O fundamento é OBRIGATÓRIO a partir do momento em que há campos.
        # Sem ela não há como declarar o tratamento, e a tool ficaria a
        # recolher dados pessoais sem fundamento documentado.
        if not (self.legal_basis or "").strip():
            raise ValueError(
                "legal_basis é obrigatório quando há campos configurados "
                "(consent | contract | legitimate_interest | public_interest)"
            )
        # O valor novo não tem perfis antigos: pode exigir-se já no modelo.
        if self.legal_basis == "public_interest":
            from .capture_basis import has_purpose, written_text
            if not written_text(self.legal_basis_norm):
                raise ValueError(
                    "legal_basis='public_interest' exige `legal_basis_norm` — "
                    "a lei ou o regulamento que atribui a função ao cliente"
                )
            if not has_purpose({"purpose": self.purpose}):
                raise ValueError(
                    "legal_basis='public_interest' exige `purpose` — a "
                    "finalidade específica que é apresentada ao utilizador"
                )
        # Notificação ligada sem destinatários é uma armadilha silenciosa:
        # o cliente pensa que está a ser avisado e não está.
        if self.notify_on_capture and not [
            e for e in (self.notify_emails or []) if (e or "").strip()
        ]:
            raise ValueError(
                "notify_on_capture=True exige pelo menos um endereço em "
                "notify_emails"
            )
        # `consent` sem finalidade específica = aviso vago = base minada.
        if self.legal_basis == "consent" and not self.purpose:
            raise ValueError(
                "legal_basis='consent' exige `purpose` — a finalidade "
                "específica que é apresentada ao utilizador"
            )

        seen = set()
        for f in fields:
            key = (f.key or "").strip()
            if not key:
                raise ValueError("campo de captura sem `key`")
            if key in seen:
                raise ValueError(f"campo de captura duplicado: '{key}'")
            seen.add(key)

            haystack = f"{key} {f.label if isinstance(f.label, str) else ' '.join((f.label or {}).values())}".lower()
            for token in _CAPTURE_FORBIDDEN_EVALUATIVE:
                if token in haystack:
                    raise ValueError(
                        f"campo '{key}': a captura registra o que o utilizador "
                        f"disse, nunca juízos do modelo ('{token}'). Pontuar ou "
                        f"classificar candidatos torna o sistema alto risco no "
                        f"AI Act — exige tool e avaliação de risco próprias."
                    )
            for token in _CAPTURE_FORBIDDEN_SPECIAL_CATEGORY:
                if token in haystack:
                    raise ValueError(
                        f"campo '{key}': categoria especial de dados (RGPD "
                        f"Art. 9, '{token}') não pode ser recolhida por esta "
                        f"tool."
                    )
        return self


class ProfileToolCreateTicketConfig(BaseModel):
    """tools.config.create_ticket — fila de destino e dicas de categorização.
    `queue` vazio desativa a tool (is_available). Formalizado v0.1.43."""
    model_config = ConfigDict(extra="allow")

    queue: str = ""                     # chave de reviewQueues
    category_hints: List[str] = Field(default_factory=list)
    # v0.1.119 (15 Out 2026) — interruptores das duas coisas que vêm junto com
    # o create_ticket. None (chave ausente ou null) = comportamento de antes
    # (ligado sempre que a tool está disponível) — é o que os clientes que já
    # a têm continuam a ver; `false`/`true` explícitos mandam. O Studio escreve
    # `false` nos clientes novos e ao configurar a tool pela primeira vez.
    #   status_lookup — `check_ticket_status` (I19): «como está o pedido X?» no
    #     chat/voz web. A env TICKET_STATUS_WITH_CREATE=0 do core continua a
    #     ser teto (desliga mesmo com `true`).
    #   no_info_offer — chip «Quero abrir um pedido sobre isto» numa resposta
    #     «não sei» (I20).
    status_lookup: Optional[bool] = None
    no_info_offer: Optional[bool] = None


class ProfileToolQueueConfig(BaseModel):
    """tools.config das tools que só leem a FILA (31 Out 2026), cada uma com `str(config.get("queue")
    or "").strip()` no core. Vazio ou ausente: as três do email original (`tools/ticket_documents`:
    `get_email_content`, `list_email_files_names`, `get_email_file_content`) ficam inertes; o
    `extract_invoice` (`tools/invoice`) revê a fatura no chat, como sempre; o `check_ticket_status`
    (`tools/ticket_status`) usa a fila do `create_ticket`. Até aqui sem modelo — só se mudavam
    escrevendo JSON à mão."""
    model_config = ConfigDict(extra="allow")

    queue: Optional[str] = None         # chave de reviewQueues


class ProfileToolReadAttachedDocumentConfig(BaseModel):
    """tools.config.read_attached_document — knobs do retrieval híbrido sobre
    documentos anexados (defaults = fallbacks do core). Nunca reduzir por
    poupança. Formalizado v0.1.43."""
    model_config = ConfigDict(extra="allow")

    top_k: int = Field(default=25, ge=1)          # chunks entregues ao LLM
    k_semantic: int = Field(default=20, ge=1)     # candidatos do ranker semântico (RRF)
    k_bm25: int = Field(default=20, ge=1)         # candidatos do BM25 (RRF)
    head_n: int = Field(default=2, ge=0)          # chunks do início do doc
    tail_n: int = Field(default=2, ge=0)          # chunks do fim do doc
    per_file_cap: int = Field(default=12, ge=1)   # cap por ficheiro em multi-doc
    # Prazo dos documentos anexados ao chat, em horas, contado desde o upload (v0.1.209, 10 Dez 2026). Vazio = o
    # de sempre (env ATTACHED_DOC_TTL_SECONDS do core, 24 h). Piso 1 h (abaixo disso o documento desaparecia a meio
    # de uma conversa); teto 144 h = 6 dias, porque o payload no Blob expira aos 7 pela regra `expire-attached-docs-7d`
    # do Studio (contrato 267) — subir o teto exige mudar primeiro essa regra. Core: tools/attached_document/retention.py.
    retention_hours: Optional[int] = Field(default=None, ge=1, le=144, strict=True)  # estrito: o core só lê inteiros


class ProfileToolRecallPastConversationsConfig(BaseModel):
    """tools.config.recall_past_conversations — memória de conversas passadas.
    Formalizado v0.1.43."""
    model_config = ConfigDict(extra="allow")

    max_results: int = Field(default=5, ge=1)
    min_similarity: float = Field(default=0.3, ge=0.0, le=1.0)


class ProfileToolRunCodeConfig(BaseModel):
    """tools.config.run_code — análise com código (v0.1.67, 22 Set 2026; F3 do
    parecer GPT-6 Astra). A tool corre Python numa sandbox do Azure OpenAI
    (`code_interpreter` da Responses API) sobre os anexos da conversa e os
    dados que o modelo lhe passa; devolve números calculados, gráficos e
    ficheiros. OFF por omissão: a tool só existe quando `run_code` está em
    `tools.enabled` — os dados do anexo SAEM para o container do fornecedor,
    é decisão por cliente.

    Tectos com piso (nunca reduzir abaixo): uma sessão de código factura-se
    à parte dos tokens, por minuto com mínimo de 5 minutos, e o container
    expira ao fim de 20 minutos sem uso."""
    model_config = ConfigDict(extra="allow")

    # Deployment que corre a sandbox. Vazio = o do agente quando é GPT-5.x/6
    # (a hosted tool é exclusiva da Responses API), senão o modelo interno.
    deployment: str = ""
    # Espera máxima por uma execução (a Responses espera indefinidamente
    # pelo Python; sem tecto a conversa fica pendurada).
    timeout_s: int = Field(default=120, ge=60)
    # Execuções por turno: cada uma pode abrir uma sessão facturada.
    max_runs_per_turn: int = Field(default=2, ge=1)
    # Memória do container (preço por sessão cresce com ela).
    memory: Literal["1g", "4g", "16g", "64g"] = "1g"
    # Ficheiros gerados que se trazem para o blob do cliente por execução.
    max_output_files: int = Field(default=5, ge=1)
    # Os anexos da conversa podem ir para a sandbox (False = só cálculo puro
    # sobre dados passados no pedido).
    allow_attachments: bool = True


from genesis_profile_schema.tool_cv_analysis import ProfileToolCvAnalysisConfig  # noqa: E402
from genesis_profile_schema.tool_doc_verification import ProfileToolDocVerificationConfig  # noqa: E402
from genesis_profile_schema.tool_workspace import ProfileToolWorkspaceConfig  # noqa: E402
from genesis_profile_schema.tool_create_document import ProfileToolCreateDocumentConfig  # noqa: E402
from genesis_profile_schema.queue_fields import QueueFields  # noqa: E402
from genesis_profile_schema.queue_summaries import (  # noqa: E402
    QueueSummaryTables, QueueSummaryTotals, check_summary_references)
from genesis_profile_schema.queue_line_amounts import QueueLineAmounts  # noqa: E402
from genesis_profile_schema.queue_column_display import QueueColumnPlaceholders, QueueLeadColumns  # noqa: E402
from genesis_profile_schema.queue_desk import QueueDisplay, QueueStepGroups, RequiredFields, TableColumns, check_call_options  # noqa: E402
from genesis_profile_schema.queue_action_decision import QueueActionDecision  # noqa: E402
from genesis_profile_schema.queue_case_decided import QueueCaseDecided  # noqa: E402
from genesis_profile_schema.queue_candidate import QueueCandidate  # noqa: E402
from genesis_profile_schema.queue_questionnaire import MAX_QUESTIONNAIRES, QueueQuestionnaire, one_each  # noqa: E402
from genesis_profile_schema.queue_conservation import QueueConservation  # noqa: E402
from genesis_profile_schema.queue_documents import QueueDocuments  # noqa: E402
from genesis_profile_schema.queue_expiry import CONFIRMATION_TEXT, QueueExpiry, problem as expiry_problem  # noqa: E402
from genesis_profile_schema.queue_team_tools import QueueAttachments, check_template  # noqa: E402
from genesis_profile_schema.intake_schema import ProfileIntake  # noqa: E402
from genesis_profile_schema.action_rules import ProfileActionRules  # noqa: E402
from genesis_profile_schema.team import ProfileTeam  # noqa: E402
from genesis_profile_schema.action_ledger import ProfileActionLedger  # noqa: E402
from genesis_profile_schema.deletion_trail import ProfileDeletionTrail  # noqa: E402
from genesis_profile_schema.agent_owner import ProfileAgentOwner  # noqa: E402
from genesis_profile_schema.mcp_server import ProfileMcpServer  # noqa: E402
from genesis_profile_schema.subject_regime import (  # noqa: E402
    MAX_INTERNAL_AUDIT_DAYS, MIN_INTERNAL_AUDIT_DAYS, ProfileSubjectRegime, public_source_errors)
from genesis_profile_schema.agentic import ProfileAgentic  # noqa: E402
from genesis_profile_schema.channels import ProfileChannels  # noqa: E402
from genesis_profile_schema.request_catalog import ProfileRequestCatalog  # noqa: E402
from genesis_profile_schema.request_priority import ProfileRequestPriority, catalog_errors as _priority_catalog_errors  # noqa: E402
from genesis_profile_schema.voice_call_register import ProfileVoiceCallRegister  # noqa: E402
from genesis_profile_schema.surveys import ProfileSurveys  # noqa: E402
from genesis_profile_schema.error_summary import error_summary_without_values  # noqa: E402
from genesis_profile_schema import ingest_repeated_images as _ingest_repeated_images  # noqa: E402
from genesis_profile_schema import ingest_source_enabled as _ingest_source_enabled  # noqa: E402

# Mapa key de tools.config → model tipado. Tools fora deste mapa passam sem
# validação estrutural (estrutura aberta, como sempre).
_KNOWN_TOOL_CONFIG_MODELS: Dict[str, Any] = {
    "run_code": ProfileToolRunCodeConfig,
    "create_document": ProfileToolCreateDocumentConfig,
    "search_web": ProfileToolSearchWebConfig,
    "generate_image": ProfileToolGenerateImageConfig,
    "extract_legal_terms": ProfileToolLegalExtractConfig,
    "generate_boq": ProfileToolBoqConfig,
    "record_contact_details": ProfileToolCaptureConfig,
    "create_ticket": ProfileToolCreateTicketConfig,
    "get_email_content": ProfileToolQueueConfig,
    "list_email_files_names": ProfileToolQueueConfig,
    "get_email_file_content": ProfileToolQueueConfig,
    "extract_invoice": ProfileToolQueueConfig,
    "check_ticket_status": ProfileToolQueueConfig,
    "read_attached_document": ProfileToolReadAttachedDocumentConfig,
    "recall_past_conversations": ProfileToolRecallPastConversationsConfig,
    "analyse_cv": ProfileToolCvAnalysisConfig,
    "verify_documents": ProfileToolDocVerificationConfig,
    "workspace": ProfileToolWorkspaceConfig,
}


class ProfileTools(BaseModel):
    model_config = ConfigDict(extra="allow")

    # Baseline RAG documental. O catálogo vivo do backend (/tools) é a lista
    # completa; o editor pré-seleciona estas e mostra as restantes como toggles.
    enabled: List[str] = Field(default_factory=lambda: list(_DEFAULT_TOOLS_ENABLED))
    # config por tool — estrutura aberta (cada tool define o seu)
    config: Dict[str, Dict[str, Any]] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_known_tool_configs(self) -> "ProfileTools":
        """Valida os blocos de tools.config com model conhecido, SEM alterar o
        conteúdo gravado (o Blob mantém exatamente o que o editor enviou —
        round-trip byte-fiel; o model tipado serve só de guarda de formato)."""
        for key, model in _KNOWN_TOOL_CONFIG_MODELS.items():
            raw = (self.config or {}).get(key)
            if raw is None:
                continue
            try:
                model.model_validate(raw)
            except Exception as e:
                # `from None` e resumo sem valores: o `str()` do erro interno traz
                # `input_value=` de cada campo e a config de uma tool pode ter
                # segredos (Finding 62 do core / F-S56 do Studio).
                raise ValueError(
                    f"tools.config.{key} inválido: {error_summary_without_values(e)}"
                ) from None
        return self


class ProfileSourcePriority(BaseModel):
    """
    Priorização de fontes por nível de autoridade (interno → legal → externo),
    montando o contexto por prioridade de tier em vez de só por score. OFF por
    defeito (paridade total com a frota actual).

    Como se obtém o tier de cada chunk — `strategy`:
      - "field": lê um campo de metadados do índice (`tier_field`, ex.: "tier").
                 Via limpa para clientes novos que etiquetam autoridade na
                 ingestão. Degrada em segurança se o campo não existir (sem-tier).
      - "path":  deriva o tier do caminho da fonte (campo `source`) — `internal_markers`
                 marcam interno; `legal_allowlist` marca legal; o resto é externo.
                 NÃO exige reindexação (lê o `source` que já está no índice). É a
                 via usada por clientes legacy migrados sem mexer no índice.

    O motor a jusante (reordenação por tier) é o MESMO nas duas estratégias; só
    muda a forma de obter o tier de cada chunk. Preferir peso suave a filtro duro:
    o externo é deprioritizado, não removido.
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    strategy: Literal["field", "path"] = "field"

    # strategy="field"
    tier_field: str = "tier"            # campo de metadados que traz o nível de autoridade

    # strategy="path"
    internal_markers: List[str] = Field(default_factory=list)      # ex.: ["/01_documentos/", "/02_modelos/"]
    legal_allowlist: List[str] = Field(default_factory=list)       # caminhos/prefixos de fontes legais/reguladoras
    label_overrides: Dict[str, str] = Field(default_factory=dict)  # entrada da allowlist → rótulo legível

    # Salvaguarda de relevância (escala reranker 0–4): fontes de nível superior
    # com score abaixo do piso são adiadas para depois das de nível inferior que
    # estejam acima do piso. None/0 = desativado. Sem limite superior (na dúvida, subir).
    reranker_floor: Optional[float] = Field(default=None, ge=0.0)


class ProfileLatestVersion(BaseModel):
    """
    Routing "última versão de X" — para perguntas pela versão mais recente de
    uma família de documentos (ex.: "qual o último RASARP?"), restringe o
    contexto à versão mais recente em vez de misturar anos. OFF por defeito.

    Como se determina a data/versão — `strategy`:
      - "field": lê um campo datetime/string do índice (`date_field`/`version_field`).
                 O indexer do Studio já escreve `source_last_modified` e
                 `doc_version`, pelo que esta via funciona sem trabalho de ingestão
                 adicional. "A mais recente" é resolvida deterministicamente pelo
                 retrieval — o modelo NÃO adivinha datas.
      - "path":  deriva o ano do caminho da fonte via `year_segment_regex`
                 (ex.: "/2025/"). Via para clientes legacy cuja estrutura de
                 pastas codifica o ano; não exige reindexação.

    `intent_patterns` deteta a intenção de "última versão" na pergunta (regex,
    qualquer estratégia). `family_field` (strategy="field") agrupa por família de
    documento; vazio = derivar da própria pergunta/categoria.
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    strategy: Literal["field", "path"] = "field"

    intent_patterns: List[str] = Field(default_factory=list)   # ex.: "últim[oa]s?", "mais recentes?", "latest"

    # strategy="field"
    date_field: str = "source_last_modified"   # campo datetime no índice (já escrito pelo indexer)
    version_field: str = "doc_version"         # campo de versão no índice (já escrito pelo indexer)
    family_field: str = ""                     # campo de família/série; vazio = derivar

    # strategy="path"
    year_segment_regex: str = r"/(19\d{2}|20\d{2})/"   # extrai o ano de um segmento do caminho


class ProfileNeighborExpansion(BaseModel):
    """
    Expansão de vizinhos por cliente (antes só env vars de frota:
    KB_EXPAND_NEIGHBORS/KB_NEIGHBOR_*). Traz os chunks adjacentes
    (chunk_index ±window) das melhores âncoras, para respostas que
    atravessam fronteiras de chunk (tabelas, cláusulas, procedimentos).
    Campos a None = fallback às envs (comportamento de frota intacto).
    Alto valor em contratos/manuais/tabelas; ruído potencial em FAQs curtas.
    """
    model_config = ConfigDict(extra="allow")

    enabled: Optional[bool] = None      # None = env KB_EXPAND_NEIGHBORS (default ON)
    window: Optional[int] = Field(default=None, ge=1)       # KB_NEIGHBOR_WINDOW (1)
    top_anchors: Optional[int] = Field(default=None, ge=1)  # KB_NEIGHBOR_TOP_ANCHORS (5)
    max_added: Optional[int] = Field(default=None, ge=0)    # KB_NEIGHBOR_MAX_ADDED (12)


class ProfileRetrievalIndex(BaseModel):
    """Config por-índice (multi-índice). Rede de segurança: lista vazia →
    comportamento atual (todos os índices tratados igual). `weight` escala o
    reranker_score dos chunks do índice no merge (corrige a incomparabilidade
    de scores entre índices heterogéneos e permite preferir o autoritativo);
    `rerank_mode` decide se os chunks desse índice tornam o GPT rerank elegível
    (`llm`) ou se basta o reranker semântico do Azure (`semantic_only`).
    Índice não listado = `llm` (default)."""
    # allow_inf_nan=False (v0.1.54): `ge=0.0` deixava passar `inf` — e um
    # `weight: 1e400` no blob virava `inf`, com `0.0 * inf = nan` a contaminar
    # os scores no merge (azure_search_client) e a ordenação a ficar
    # arbitrária. `nan` já era recusado pelo `ge`; `inf` não era.
    model_config = ConfigDict(extra="allow", allow_inf_nan=False)

    name: str
    weight: float = Field(default=1.0, ge=0.0)
    rerank_mode: Literal["llm", "semantic_only"] = "llm"


class ProfileRetrieval(BaseModel):
    """
    Knobs de RAG/retrieval por cliente. Antes só env vars (KB_*, RAG_*) — logo
    invisíveis e não-afináveis por cliente no Console. Agora no perfil.

    **Regra de limites** (revista Set 2026; substitui "sem limites superiores —
    na dúvida, subir", que se estava a ler como "nunca pôr tecto nenhum"):

      1. Não se BAIXA um limite por parecer grande. Baixa-se com prova de que
         não piora a resposta — medida no Agent Tester, nunca por intuição.
      2. Um limite que o pipeline não honra não é generosidade, é mentira.
         O `top_k` satura em 50: o semantic reranker do Azure tem hard limit
         de 50 docs/query e o core corta lá (`AZURE_SEMANTIC_RERANK_MAX_K`).
         Configurar 200 entrega 50 e deixa o operador a acreditar noutra coisa.
      3. Os tectos aqui existem para apanhar o ZERO A MAIS, não para poupar.
         Ficam muito acima de qualquer uso legítimo (a frota vive em 5–35);
         quem precisar de mais sobe o tecto de propósito — isso é uma decisão,
         não um acidente de digitação.
      4. Qualidade acima de custo continua a valer. Mas gastar tokens que
         comprovadamente não melhoram a resposta não é qualidade, é desperdício:
         a p90 de chunk medida na frota (~1130 tokens), ir de `top_k` 20 → 50
         leva o contexto de ~22k para ~57k tokens POR TURNO.
    """
    model_config = ConfigDict(extra="allow")

    # Índices AI Search por perfil (Épico Multi-Perfil — Julho 2026, v0.1.34).
    # Lista de nomes de índices; vazia → fallback às envs AZURE_SEARCH_INDEX_NAMES/
    # AZURE_SEARCH_INDEX_NAME (comportamento da frota, byte a byte). Perfil-primeiro
    # permite: (a) índice próprio por VARIANTE multi-perfil; (b) mudar o índice de
    # qualquer cliente via Studio com efeito em ≤TTL, sem redeploy do CA.
    search_index_names: List[str] = Field(default_factory=list)

    @field_validator("search_index_names")
    @classmethod
    def _reserved_index(cls, v: List[str]) -> List[str]:
        # O índice dos documentos dos fluxos (contrato 519) nunca se pesquisa a partir do perfil.
        from .flow_documents import reserved_index_problem
        if reserved_index_problem(v):
            raise ValueError("reserved_index: o índice dos documentos dos fluxos não pode ser um índice do assistente")
        return v

    # Tecto 200 (v0.1.54) — ver regra 3 no docstring. NÃO é o limite útil (esse
    # é 50, onde o reranker satura); é a rede que apanha o zero a mais. 200 é
    # ~6× o máximo da frota (35) e 4× a saturação, logo não estorva ninguém.
    # Vale sobretudo pelo caminho degradado: quando o semantic reranker falha,
    # o core cai em `hybrid` e o `raw_k` passa SEM corte — com `top_k` de 4
    # dígitos, o custo dispara no pior momento possível. Acima de 50 o core
    # avisa no arranque da tool que o valor não vai ser honrado.
    top_k: int = Field(default=20, ge=1, le=200)               # KB_TOP_K
    # Corte final de contexto: nº de chunks (ordenados por reranker_score,
    # determinístico) que passam ao modelo ANTES da expansão de vizinhos.
    # 0 = OFF (passa todos, comportamento histórico). Opt-in por cliente para
    # matar variância por excesso de contexto. Distinto de top_k (recall) e
    # rerank_top_k (cap do GPT rerank, só em force_diversity).
    context_top_k: int = Field(default=0, ge=0)                # KB_CONTEXT_TOP_K
    # Injeta no contexto de cada chunk as linhas Source:/Url:/Page:/Tier:/
    # Entity: (estilo legacy format_docs), ANTES do Content:. Alimenta as
    # custom_instructions do cliente que formatam o CAMINHO da fonte como
    # link (num cliente). False = contexto da frota intacto (comportamento
    # histórico). Opt-in por cliente. Tier/Entity vêm do classify_source
    # (mesma lógica do source_priority).
    context_include_source_fields: bool = False               # KB_CONTEXT_SOURCE_FIELDS
    # Filtro da pesquisa por `document_category` (o core v1 chamava-lhe
    # gatekeeper): o LLM pode restringir a KB a uma categoria e a menção de uma
    # categoria na mensagem restringe-a sozinha. Feito para categorias que são
    # PASTAS do cliente ("internos", "publicos", "2025"). False por omissão
    # desde v0.1.162 (11 Nov 2026): na frota as categorias são rótulos de tema
    # gerados por LLM na indexação e uma frase comum ("emprego público")
    # reduzia a KB a 0,24% do índice. Ligar só em clientes com pastas a sério.
    category_filter: bool = False
    # DEPRECADO (26 Dez 2026): nenhum consumidor o lê; fica por retrocompat (está nos perfis gravados).
    min_score: float = Field(default=0.15, ge=0.0, le=1.0, json_schema_extra={"deprecated": True})
    enable_rerank: bool = True                                  # KB_ENABLE_RERANK
    chars_per_chunk: int = Field(default=5000, ge=0)           # KB_CHARS_PER_CHUNK
    rerank_chars_per_source: int = Field(default=3000, ge=0)   # RAG_PHASE1_CHARS_PER_SOURCE
    topicality_gate: bool = True                               # KB_TOPICALITY_GATE
    force_diversity: bool = False                              # KB_FORCE_DIVERSITY
    # GPT re-rank largo (só em broad/diversity): um LLM re-ordena os candidatos
    # por relevância antes do corte. Custo extra por query; ganho de qualidade
    # em corpora ruidosos. Antes só env — agora por cliente e afinável.
    gpt_rerank_broad: bool = False                             # RAG_ENABLE_GPT_RERANK_BROAD
    fuzzy_correction: bool = False                             # KB_FUZZY_CORRECTION_ENABLED
    faithfulness_overlap_skip: float = Field(default=0.65, ge=0.0, le=1.0)  # FAITHFULNESS_JUDGE_OVERLAP_SKIP
    # Gate de recusa PRÉ-GERAÇÃO (OOD), escala do reranker 0–4: com o top score
    # abaixo disto, o bot recusa em vez de gerar sobre grounding fraco.
    # Formalizado a 19 Ago 2026 (v0.1.42) — antes vivia via extra="allow" e o
    # default era o hardcoded do core (1.5). 1.6 é decisão de produto (Bruno):
    # a 1.5 o bot às vezes respondia o que não devia (caso real).
    # 0 = desativado; o core aplica clamp a [1.0, 3.0] para valores > 0.
    refuse_pregen_min_score: float = Field(default=1.6, ge=0.0, le=3.0)  # KB_REFUSE_PREGEN_MIN_SCORE
    # Teto da ZONA FRACA de grounding (par do refuse_pregen): entre o gate de
    # recusa e este teto, o preamble do tool result declara a relevância como
    # BAIXA e proíbe resposta por conhecimento paramétrico. 0 = desligado.
    # O core clampa a [refuse_pregen_min_score, 3.0]. Formalizado v0.1.43
    # (era fantasma consumido só via extra="allow"/env).
    weak_grounding_ceiling: float = Field(default=2.0, ge=0.0, le=3.0)  # KB_WEAK_GROUNDING_CEILING
    # Cap de chunks que o GPT rerank entrega ao modelo (só atua em
    # force_diversity). Subir junto com top_k, senão o rerank estrangula o
    # pool alargado. Formalizado v0.1.43 (era fantasma; toda a frota já o
    # tinha explícito no blob).
    rerank_top_k: int = Field(default=10, ge=1)                # RAG_GPT_RERANK_TOP_K

    # TTL (dias) do SAS de leitura anexado aos URLs das fontes. Os containers
    # `input` e `vision-images` passaram a privados a 29 Ago 2026 — sem
    # assinatura o browser leva 403 ao abrir uma citação.
    # 30 é o teto de vida de uma conversa partilhada (core: MAX_EXPIRY_DAYS),
    # por isso nenhuma partilha sobrevive ao seu próprio link de fontes. Passado
    # o prazo, repetir a pergunta devolve a fonte ATUAL — que é melhor do que um
    # link eterno a servir uma versão que entretanto mudou. O fecore mostra o
    # estado "fonte expirada" em vez de um link partido.
    # 0 = sem assinatura (só para cliente que mantenha os containers públicos).
    source_url_sas_ttl_days: int = Field(default=30, ge=0)     # KB_SOURCE_SAS_TTL_DAYS

    # Expansão de vizinhos por cliente. Campos None = envs de frota.
    neighbor_expansion: ProfileNeighborExpansion = Field(
        default_factory=ProfileNeighborExpansion,
        json_schema_extra={"requires_tool": "search_knowledge_base"},
    )

    # Priorização por tier e routing de "última versão" — capacidades de
    # retrieval por cliente, OFF por defeito (paridade com a frota). Só
    # coerentes com a tool de KB ligada.
    source_priority: ProfileSourcePriority = Field(
        default_factory=ProfileSourcePriority,
        json_schema_extra={"requires_tool": "search_knowledge_base"},
    )
    latest_version: ProfileLatestVersion = Field(
        default_factory=ProfileLatestVersion,
        json_schema_extra={"requires_tool": "search_knowledge_base"},
    )
    # Config por-índice (multi-índice). Vazio = comportamento atual (rede de
    # segurança): todos os índices com peso 1.0 e rerank elegível.
    indexes: List[ProfileRetrievalIndex] = Field(
        default_factory=list,
        json_schema_extra={"requires_tool": "search_knowledge_base"},
    )


class ProfileOrchestration(BaseModel):
    """Estratégia de orquestração de tools por cliente.

    Traduzida em texto pelo prompt_builder (`_build_tools_guidance_block`),
    SEMPRE por capability (grounded source / web) — nunca por nome de tool.
    `grounded_first` = comportamento histórico (KB primeiro, web fallback);
    é o default, garante paridade com perfis que não definam esta secção.
    """
    model_config = ConfigDict(extra="allow")

    # grounded_first: KB primeiro, web só como fallback/temporal (default)
    # web_first:      web primeiro, KB a complementar (ex. cliente de notícias)
    # parallel:       KB e web em paralelo, resultados combinados
    retrieval_strategy: Literal["grounded_first", "web_first", "parallel"] = "grounded_first"

    # Permite a tool de web na orquestração. False = web nunca entra no guidance.
    allow_web: bool = True

    # Planner leve: um passo pré-loop classifica pedidos multi-passo e gera um
    # plano curto (3-6 passos) injetado no prompt. OFF por defeito. Custo de 1
    # internal-LLM call quando dispara. Antes só env — agora por cliente.
    agent_planner: bool = False                                 # AGENT_PLANNER_ENABLED
    # Execução paralela de tools quando o batch tem 2+ chamadas independentes.
    # OFF por defeito. Reduz latência multi-tool; validar por cliente. Antes só env.
    parallel_tools: bool = False                                # AGENT_PARALLEL_TOOLS


class ProfileRuntime(BaseModel):
    """Runtime do agente. Antes env vars (AGENT_*, SUMMARY_*)."""
    model_config = ConfigDict(extra="allow")

    max_turns: int = Field(default=5, ge=1)                    # AGENT_MAX_TURNS
    # `model_timeout_s` saiu na v0.1.204 (8 Dez 2026, decisão do Bruno): o core nunca o leu — o tempo limite é a
    # env AGENT_MODEL_TIMEOUT de cada deployment (`config/llm_http.py`). Um perfil antigo que o traga continua a
    # validar (`extra="allow"`) e um core anterior lê o default se faltar; não o voltar a declarar.
    max_history_items: int = Field(default=20, ge=0)          # AGENT_MAX_HISTORY_ITEMS
    summary_every_n_turns: int = Field(default=10, ge=0)      # SUMMARY_EVERY_N_TURNS

    # ── Modelos servidos pelo perfil (substituem AGENT_MODEL / INTERNAL_MODEL) ──
    # Resolução no genai-core: perfil → env → default. Vazio = comportamento
    # actual intacto (lê das env vars). Os nomes TÊM de corresponder a
    # deployments reais no OpenAI/Foundry do cliente (o Console garante isso).
    # Embeddings NUNCA são geridos aqui (parte o índice AI Search).
    agent_model: str = ""        # deployment GPT-5.x do agent (ex.: "gpt-5.4"); AGENT_MODEL
    internal_model: str = ""     # deployment do mini interno (ex.: "gpt-5.4-mini"); INTERNAL_MODEL

    # Esforço de raciocínio DEFAULT do agent, usado quando o request não traz
    # um modo do LLM picker. Tabela FIXA no genai-core
    # (core/managers/effort_modes.py, 16 Set 2026) — o mesmo vocabulário é o
    # último segmento dos ids do picker (`azure:<modelo>:<modo>`):
    #   fast → low (o agente nunca corre no floor do modelo) · balanced → medium
    #   · thinking → high · max → max (só 5.6+/6 na Responses API; o core
    #   baixa-o para xhigh/high nas outras famílias)
    # "auto": reservado para Azure Model Router — pressupõe que `agent_model` é
    # um deployment de router; o genai-core passa-lhe um effort base e deixa o
    # router escolher o modelo subjacente. Só aplicável ao agent (o interno é
    # sempre tratado como "fast").
    agent_mode: Literal["auto", "fast", "balanced", "thinking", "max"] = "balanced"


class ProfileMemoryOnboardingQuestion(BaseModel):
    """Uma pergunta do questionário "Criar o meu perfil" (T2 da memória,
    schema v0.1.58, Set 2026). O mecanismo é do produto; o CONTEÚDO é do
    cliente — nada aqui sabe de imobiliário, emprego ou água.

    `key`: identificador estável da resposta (slug); reformular a pergunta
    mantém a resposta do utilizador. `options` vazio = resposta livre.
    `usage_hint`: como o assistente deve usar a resposta (vai para o prompt,
    junto da resposta; ex. "prefere a rua → puxar angariações").
    """
    model_config = ConfigDict(extra="allow")

    key: str = Field(default="", pattern=r"^(?:[a-z][a-z0-9_]{0,39})?$")
    question: Union[str, I18nMap] = ""
    options: List[str] = Field(default_factory=list)
    usage_hint: str = ""


class ProfileMemory(BaseModel):
    """Memória de utilizador (factos). Antes env vars (USER_MEMORY_*).

    v0.1.56 (T0 da memória, Set 2026): os três knobs que só existiam em env
    por deployment passam a ser por cliente — `min_confidence`
    (USER_MEMORY_MIN_CONFIDENCE), `extraction_mode` (USER_MEMORY_AGGRESSIVE=1
    equivale a "always") e `seed_from_identity` (JWT_SEED_ENABLED). O core lê
    perfil › env › default.
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = True                                       # USER_MEMORY_ENABLED
    # 150 desde v0.1.58 (T2): 30 era um default herdado; com seleção por
    # relevância o teto deixou de ditar o tamanho do prompt.
    max_facts: int = Field(default=150, ge=0)                 # USER_MEMORY_MAX_FACTS
    # Confiança mínima (0-1) para um facto entrar no prompt.
    min_confidence: float = Field(default=0.4, ge=0.0, le=1.0)
    # gated = só quando o utilizador fala de si (gate de 1.ª pessoa, 8 línguas);
    # always = em todos os turnos autenticados; off = nunca aprende (lê o que já tem).
    extraction_mode: Literal["gated", "always", "off"] = "gated"
    # Semear nome/domínio do login na primeira sessão autenticada.
    seed_from_identity: bool = True
    # v0.1.57 (T1): não aprender categorias especiais RGPD art. 9 (saúde,
    # religião, política, orientação sexual, sindicato, etnia, genética/
    # biometria, registo criminal). Ligado por defeito.
    exclude_special_categories: bool = True
    # v0.1.58 (T2 — memória DECLARADA): duas camadas que o utilizador escreve
    # ele próprio, por oposição aos factos inferidos em conversa.
    #   1) "Sobre mim e como quero as respostas": texto livre no painel de
    #      memória (agnóstico ao cliente, sem configuração).
    #   2) Questionário de perfil configurado pelo cliente (card no ecrã
    #      inicial para utilizadores identificados; respostas no painel).
    about_me_enabled: bool = True
    about_me_max_chars: int = Field(default=1500, ge=0)
    onboarding_title: Union[str, I18nMap] = ""
    onboarding_intro: Union[str, I18nMap] = ""
    onboarding: List[ProfileMemoryOnboardingQuestion] = Field(default_factory=list)
    # v0.1.58 (T2, 2.ª fatia): factos de contexto ("em curso"/"outros") que
    # entram no prompt por parecença com a pergunta; identidade, profissional
    # e preferências entram sempre. 0 = sem seleção (todos os ativos).
    relevance_top_k: int = Field(default=10, ge=0)


from genesis_profile_schema.attached_inline import ProfileAttachedInline  # noqa: E402
from genesis_profile_schema.home_page import ProfileFrontendHome, home_color_readable  # noqa: E402


class ProfileToolLimits(BaseModel):
    """
    Limites de input/output. Sempre visíveis (nunca esconder/baixar limites).
    Os caps de render (diagram/chart/table/formula) juntam-se a este bloco com
    os defaults reais de código quando essas tools forem ligadas ao perfil.
    """
    model_config = ConfigDict(extra="allow")

    max_user_prompt_chars: int = Field(default=12000, ge=0)   # MAX_USER_PROMPT_CHARS
    # v0.1.72 (C5, decisão D3 do Bruno, 25 Set 2026): 250 000 → 800 000, para
    # um documento de ~190k tokens (o tecto do attached_inline) caber inteiro
    # (~4,2 chars/token em PT). O texto vive no Blob do shared store do core
    # (o item Cosmos só guarda metadata), por isso não bate no limite de 2 MB.
    max_attached_doc_chars: int = Field(default=800000, ge=0) # MAX_ATTACHED_DOC_CHARS

    # Imagens que o modelo VÊ por turno (C4 do parecer GPT-6 Astra, 16 Set 2026):
    # quantas imagens anexadas entram na mensagem e quantos MB no total. Antes
    # eram só env (MULTIMODAL_MAX_IMAGES_PER_TURN / MULTIMODAL_MAX_TOTAL_MB);
    # o core lê perfil > env > default. 0 = o cliente não envia imagens ao
    # modelo (fica o texto extraído no upload) — é o gancho para créditos.
    max_images_per_turn: int = Field(default=10, ge=0)        # MULTIMODAL_MAX_IMAGES_PER_TURN
    max_image_total_mb: int = Field(default=40, ge=0)         # MULTIMODAL_MAX_TOTAL_MB
    # v0.1.73 — PDF anexado VISTO pelo modelo (core/agent/multimodal_pdf.py):
    # num modelo com visão e pela Responses API, um PDF com até N páginas vai
    # como ficheiro (texto + imagem de cada página — gráficos, tabelas
    # desenhadas, digitalizações). 0 = desligado (só o texto extraído, como
    # antes). Custa tokens de imagem por página em CADA turno com o PDF anexado.
    pdf_native_max_pages: int = Field(default=0, ge=0, le=100)  # PDF_NATIVE_MAX_PAGES
    # v0.1.73 — ONDE vão as imagens e os PDFs vistos pelo modelo
    # (core/agent/visual_attachments.py): "last" = na mensagem do utilizador
    # de cada turno (como até aqui; nunca entram no prompt cache); "start" =
    # numa mensagem FIXA no início da conversa, em ordem de upload — a partir
    # do 2.º turno pagam a preço de cache. Validar com uma run antes de mudar.
    visual_attachments_position: Literal["last", "start"] = "last"
    # v0.1.73 — RESOLUÇÃO com que o modelo vê as imagens anexadas (o `detail`
    # da API; core/agent/multimodal_input.py). "auto" = o de sempre (no
    # GPT-5.6/6 = resolução original: uma foto de 12 MP ≈ 14 400 tokens);
    # "high" = a API reduz a ~2 048 px (até ~3 000 tokens, −80 %) — risco no
    # texto miúdo de fotos de documentos. Medir antes de mudar.
    image_detail: Literal["auto", "high"] = "auto"

    # C5 (v0.1.72): documento anexado INTEIRO no contexto — attached_inline.py.
    attached_inline: ProfileAttachedInline = Field(default_factory=ProfileAttachedInline)


class ProfileQueryCache(BaseModel):
    """
    Cache de RESPOSTAS a perguntas IGUAIS: exact-match do hash da pergunta
    normalizada (minúsculas, sem pontuação, espaços colapsados) — sem
    embeddings nem semelhança (core `core/agent/query_cache.py`). Off por
    defeito — pode servir respostas menos afinadas. (O cache de resultados de tools e o prompt caching do
    Azure OpenAI são sempre-on internos, não vivem no perfil.)
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    # Auditoria Jul 2026: lido pelo backend (chave de invalidação do cache de
    # queries — bump manual invalida tudo sem apagar docs).
    index_version: int = 1
    ttl_seconds: int = Field(default=86400, ge=0)


class ProfileAiDisclosure(BaseModel):
    """
    Aviso de IA — Art. 50(1) do EU AI Act (transparência, aplicável 02/08/2026):
    o utilizador tem de saber que comunica com um sistema de IA. On por defeito.
    Renderização (início da conversa / rodapé) é detalhe do frontend.
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = True
    # Vazio (v0.1.98) = texto AUTOMÁTICO do frontend, na língua do utilizador e
    # com o género do assistente. Até v0.1.97 o default era a frase fixa em PT
    # (`_DEFAULT_AI_DISCLOSURE`), que aparecia igual em todas as línguas.
    text: str = ""
    textI18n: I18nMap = Field(default_factory=dict)   # mapa {lang:texto}; prevalece sobre `text`


# ─────────────────────────────────────────────────────────────────────────────
# Audio — Configuração da tool transcribe_audio por cliente
# ─────────────────────────────────────────────────────────────────────────────

class ProfileMunicipalMember(BaseModel):
    """Um membro do órgão autárquico — a lista OFICIAL de onde a ata tira nomes,
    cargos e partidos (regra R4 do pack da transcrição: nunca da fala).
    `substitute` = entra em substituição de um efetivo.
    `email` (2 Nov 2026, F2.4 do épico «Reuniões e atas»): para onde o espaço das reuniões
    envia a convocatória, a minuta e a ata aprovadas — sempre com quem lavra a confirmar o
    envio; vazio = o membro não aparece pré-marcado (escreve-se à mão em cada envio).
    PII: nunca vai para o prompt nem para a ata."""
    model_config = ConfigDict(extra="allow")

    name: str = Field(default="", max_length=120)
    role: str = Field(default="", max_length=80)     # «Presidente», «Vereador», «1.º Secretário»…
    party: str = Field(default="", max_length=60)    # sigla/lista; vazio = sem filiação declarada
    substitute: bool = False
    email: str = Field(default="", max_length=254)
    # v0.1.146 (3 Nov 2026, F4): o PESO do voto nos órgãos em que se vota por peso (o `weight` do modelo
    # da `minutes_library`): a permilagem da fração no condomínio, o valor nominal da quota/das ações nas
    # sociedades. Dado do cliente (do título constitutivo, do registo comercial), NUNCA inventado; vazio
    # = por confirmar (a ata diz o resultado em pessoas e marca a contagem a confirmar).
    weight: Optional[float] = Field(default=None, ge=0, le=1_000_000_000_000)

    @field_validator("email")
    @classmethod
    def _email_ok(cls, v: str) -> str:
        from genesis_profile_schema.intake_schema import _EMAIL_RE
        v = (v or "").strip().lower()
        if v and not re.fullmatch(_EMAIL_RE, v):
            raise ValueError("email inválido")
        return v


class ProfileMunicipalMinutes(BaseModel):
    """v0.1.76 (30 Set 2026) — modelo de ATA DE ÓRGÃO AUTÁRQUICO (Lei 75/2013,
    Anexo I, art. 57.º; CPA art. 34.º). Com `enabled`, a transcrição de reuniões
    gera a MINUTA e a ATA integral no formato legal (cabeçalho, presenças, ordem
    do dia por ponto, votações, deliberações, encerramento, assinaturas em
    branco) em vez da ata genérica. O órgão e a lista de membros do mandato vêm
    DAQUI; o que muda em cada reunião (tipo, número, local, ordem do dia,
    presenças e substituições) entra no ecrã da reunião. A IA é apoio a quem
    lavra: o valor legal vem da aprovação e da assinatura.
    Desde a v0.1.146 (F4) serve também os órgãos privados (condomínio, sociedades, associações, IPSS): o
    `organ_type` é um órgão da `minutes_library`, que diz o regime de cada um; o nome do bloco ficou.
    Consumidores: core `tools/transcribe_audio/municipal/`, `/client-config`
    (`transcription.municipal`) e o ecrã de transcrição do fecore."""
    model_config = ConfigDict(extra="allow")

    enabled: bool = Field(default=False, json_schema_extra={"requires_tool": "transcribe_audio"})
    # `orgao_colegial` (2 Nov 2026, épico «Reuniões e atas», R7): «Órgão da Administração
    # Pública» (conselho, júri, comissão) — ata pelas regras do CPA, art.ºs 34.º e 35.º, sem edital.
    # v0.1.146 (3 Nov 2026, F4): os órgãos privados — condomínio, sociedades, associações e IPSS. Cada
    # valor é o `id` de um órgão da `minutes_library` (é ela que diz o regime, quem preside, os cargos,
    # quem assina e o peso dos votos); um teste prova que esta lista e a biblioteca são as mesmas.
    organ_type: Literal["camara_municipal", "assembleia_municipal", "junta_freguesia",
                        "assembleia_freguesia", "orgao_colegial",
                        "assembleia_condominos",
                        "assembleia_geral_sq", "assembleia_geral_sa", "conselho_administracao", "gerencia",
                        "assembleia_geral_associacao", "direcao_associacao",
                        "assembleia_geral_ipss", "administracao_ipss"] = "camara_municipal"
    organ_name: str = Field(default="", max_length=200)   # «Câmara Municipal de …»
    mandate: str = Field(default="", max_length=40)       # «2025–2029»
    recorder: str = Field(default="", max_length=120)     # quem lavra por omissão (trabalhador designado)
    members: List[ProfileMunicipalMember] = Field(default_factory=list, max_length=80)


class ProfileAudio(BaseModel):
    """Configuração da tool `transcribe_audio` por cliente (STT).

    v0.1.69 (23 Set 2026, bloco 7 do `CONTEXT_PACK_voz_gpt_live_B.md` §9):
    `live_transcription_enabled` liga a transcrição de REUNIÕES em tempo real
    pelo microfone no widget (Azure Speech `ConversationTranscriber` no
    browser, diarização em tempo real, phrase list desta secção). **OFF por
    defeito** — é gravação de pessoas (RGPD: aviso/consentimento no ecrã, DPA)
    e custa ~1,30–1,60 USD por hora de reunião (STT 1,00 + diarização 0,30 +
    LID contínuo 0,30, verificados na API de preços do Azure). Consumidores:
    `core/handlers/meeting_transcript.py` (`POST /transcripts/live`) e o
    `/client-config` (`transcription.live`); o fecore só arranca o transcritor
    quando o core o diz. `live_max_duration_min` é o tecto de UMA reunião —
    4 h por defeito e **nunca abaixo** (`ge=240`, decisão do pack).
    """
    model_config = ConfigDict(extra="allow")

    phrase_list: List[str] = Field(default_factory=list)
    phrase_bias: float = Field(default=5.0, ge=1.0, le=20.0)
    glossary: List[str] = Field(default_factory=list)
    disfluency_removal: bool = True
    max_speakers: int = Field(default=10, ge=1, le=36)
    # ⚠️ DEPRECADO (v0.1.149, 4 Nov 2026) — NENHUM consumidor o lê. O core aplica
    # um teto FIXO de 4 h por ficheiro (`transcribe_audio.MAX_FILE_DURATION_MIN`,
    # decisão do Bruno a 30 Set 2026) e deixou de ler este campo; o Studio deixou
    # de o editar. Mantido por retrocompat (a frota tem-no no blob desde a
    # v0.1.95, que o pôs a 240 — era 120 e dizia o contrário do que o core faz).
    # Nunca mostrar em UI; `internal` em exposure.py.
    max_duration_min: int = Field(default=240, ge=1, le=240, json_schema_extra={"deprecated": True})
    speech_locale: str = Field(default="pt-PT")
    live_transcription_enabled: bool = Field(
        default=False,
        json_schema_extra={"requires_tool": "transcribe_audio"},
    )
    live_max_duration_min: int = Field(
        default=240, ge=240,
        json_schema_extra={"requires_tool": "transcribe_audio"},
    )
    # v0.1.74 (30 Set 2026) — retenção das ACTAS Word e dos ÁUDIOS carregados no
    # storage do cliente (`upload/audio-transcripts/`, `upload/audio-uploads/`).
    # Até aqui ficavam para sempre. None = a das conversas do perfil
    # (`compliance.retention.*`), com TECTO de 180 dias (decisão do Bruno). Quem
    # aplica é a lifecycle da conta de storage (Studio, `lifecycle_policy.py`),
    # no provisioning e em cada rollout. O apagamento RGPD apaga-os sempre.
    files_retention_days: Optional[int] = Field(
        default=None, ge=1, le=180,
        json_schema_extra={"requires_tool": "transcribe_audio"},
    )
    # v0.1.144 (3 Nov 2026, M2/R5 do épico «Reuniões e atas») — dias que se guarda o ÁUDIO de uma
    # reunião gravada no espaço «Reuniões» (`upload/meeting-audio/`), para identificar quem fala no
    # fim (diarização) e ouvir um excerto ao rever. 0 = não se guarda (sem «quem fala» no fim).
    # 30 por omissão (decisão do Bruno, 2 Nov); nunca acima da retenção das atas — o core e o
    # Studio usam o MENOR dos dois. Quem apaga: a lifecycle da conta (Studio) e o core (apagamento
    # RGPD de qualquer pessoa da reunião apaga o áudio dela inteiro).
    meeting_audio_retention_days: int = Field(
        default=30, ge=0, le=180,
        json_schema_extra={"requires_tool": "transcribe_audio"},
    )
    # v0.1.147 (3 Nov 2026, épico «Reuniões e atas» — o modo «Rápido», decisão do Bruno): o espaço
    # «Reuniões» abre no essencial — «Começar já» transcreve logo, sem preparar a reunião (convocatória,
    # ordem do dia, presenças); no fim, a ata simples, as ações e o envio. Só sem a ata legal (com ela o
    # core e os ecrãs ignoram-no: a ata legal precisa das presenças e da ordem do dia). Escolha do
    # cliente no dia a dia (GAIBO) e nossa no Studio.
    meetings_quick_mode: bool = Field(
        default=False,
        json_schema_extra={"requires_tool": "transcribe_audio"},
    )
    # v0.1.150 (4 Nov 2026, R18 do épico «Reuniões e atas»): importar a transcrição de uma reunião Teams para
    # uma reunião do espaço, pelo conector Microsoft Graph do core (`core/msgraph`, app registration própria no
    # tenant do cliente, com consentimento de administrador). Só o organizador da reunião Teams, com sessão
    # Entra do mesmo tenant. OFF por defeito: liga-se depois do consentimento (matéria de DPA, como a transcrição).
    teams_import_enabled: bool = Field(
        default=False,
        json_schema_extra={"requires_tool": "transcribe_audio"},
    )
    # v0.1.76 (30 Set 2026) — ata de órgão autárquico (ver a classe).
    municipal_minutes: ProfileMunicipalMinutes = Field(
        default_factory=ProfileMunicipalMinutes,
        json_schema_extra={"requires_tool": "transcribe_audio"},
    )
    # v0.1.118 (15 Out 2026, I30) — das atas aos pedidos: a fila
    # (`reviewQueues.<chave>`) onde o DONO da ata pode transformar as ações
    # combinadas (o quê, quem, prazo) em pedidos, escolhendo quais. Vazio por
    # omissão = desligado. Uma fila que já não existe também desliga (o core
    # verifica-a, ciente da variante). Quem a pessoa disse ser responsável
    # fica no pedido como texto — nunca vira atribuição.
    minutes_action_items_queue: str = Field(
        default="",
        json_schema_extra={"requires_tool": "transcribe_audio",
                           "requires_field": "reviewQueues"},
    )

    @field_validator("max_duration_min", mode="before")
    @classmethod
    def _deprecated_duration_never_blocks(cls, v):
        """Campo deprecado (v0.1.149): um valor antigo fora de 1–240 (ou lixo) normaliza para 240 em vez
        de fazer o perfil inteiro responder 422 por um campo que ninguém lê. Os limites ficam no JSON Schema."""
        try:
            n = int(v)
        except (TypeError, ValueError):
            return 240
        return n if 1 <= n <= 240 and not isinstance(v, bool) else 240


# ─────────────────────────────────────────────────────────────────────────────
# MCP — Model Context Protocol
# ─────────────────────────────────────────────────────────────────────────────

#: Forma do nome do cabeçalho de `auth.type: header` (v0.1.196, passo 12 do épico, D7). A regra completa (lista de
#: cabeçalhos recusados, segredo só `MCP-<SERVIDOR>-<PARTE>`, nunca literal) é do genai-core
#: (`core/agent/mcp/header_auth.py`, no save e no runtime); o core tem um canário que exige esta forma igual à dele.
MCP_HEADER_NAME_PATTERN = r"[A-Za-z][A-Za-z0-9-]{0,63}"
_MCP_HEADER_NAME_RE = re.compile(MCP_HEADER_NAME_PATTERN, re.ASCII)


class ProfileMCPAuth(BaseModel):
    """Auth strategy de um MCP server. Segredos por NOME de env var / KV — nunca
    literais no perfil (env-agnostic, promove dev→prod sem expor segredos)."""
    model_config = ConfigDict(extra="allow")

    type: Literal["none", "bearer", "oauth2", "header"] = "none"

    # Cabeçalho próprio (v0.1.196, passo 12 do épico, D7): com `type: header` a chave segue no cabeçalho
    # `header_name` (ex.: `X-API-Key`) com o valor do segredo `token_env`. Interno.
    # ⚠️ ORDEM DE ROLLOUT (a do `signing`): o `MCPServerConfig` do core é `extra="forbid"` — escrever SÓ num core
    # que anuncie `mcp_auth_header`; vazio = omitir a chave (o dump não a leva).
    header_name: Optional[str] = None

    @field_validator("header_name")
    @classmethod
    def _header_name_na_forma(cls, v):
        if isinstance(v, str):
            v = v.strip()
        if v is None or v == "":
            return None                      # vazio = ausente (um formulário que mande "" num bearer)
        if not isinstance(v, str) or not _MCP_HEADER_NAME_RE.fullmatch(v):
            raise ValueError("header_name: só letras sem acentos, algarismos e «-», a começar por letra (até 64)")
        return v

    @model_serializer(mode="wrap")
    def _header_name_so_quando_existe(self, handler):
        # Sem `header_name` a chave NÃO sai no dump: um core anterior ao passo 12 (`extra="forbid"`) recusava a
        # config MCP inteira com um `"header_name": null` em cada servidor (o `to_blob_dict` do save).
        dados = handler(self)
        if isinstance(dados, dict) and (not self.header_name or self.type != "header"):
            dados.pop("header_name", None)   # noutro tipo não serve e um core anterior recusava-o
        return dados

    # Bearer
    token_env: Optional[str] = None  # preferido: nome de env var / secret KV
    # Literal: RECUSADO pelo genai-core ao gravar desde 12 Nov 2026 (Finding 37 — `config/profile_secret_guard.py`;
    # o Studio também, `profile_write_guard/secret_literal_guard.py`). Usar `token_env`.
    token: Optional[str] = None

    # OAuth 2.1 + PKCE
    client_id: Optional[str] = None
    client_id_env: Optional[str] = None
    client_secret: Optional[str] = None   # literal: recusado ao gravar (como o `token`) — usar `client_secret_env`
    client_secret_env: Optional[str] = None
    scopes: List[str] = Field(default_factory=list)
    authorize_url: Optional[str] = None
    token_url: Optional[str] = None
    revocation_url: Optional[str] = None
    issuer: Optional[str] = None
    audience: Optional[str] = None       # Atlassian-specific
    per_user: bool = False               # default per-tenant
    # v0.1.72: token da conta partilhada POR VARIANTE (chave "variant:<slug>")
    # em vez de um para o cliente inteiro — frentes do mesmo cliente ligadas a
    # contas diferentes do mesmo provider. Sem variante no pedido: sem token.
    variant_scope: bool = False


from genesis_profile_schema.mcp_roles import ProfileMCPRoles  # noqa: E402


class ProfileMCPSigning(BaseModel):
    """`mcp.servers[].signing` (v0.1.154, épico «Agente colega», I3)."""
    model_config = ConfigDict(extra="forbid")

    enabled: bool = False


#: Nomes de servidor RESERVADOS (v0.1.174, passo 6 do épico): `contact` é o das ferramentas nativas do agente
#: (`contact.ask`/`contact.tell` no passo do agente, no mandato e nas regras de ação) — um servidor MCP com esse nome
#: confundia as duas coisas (uma regra «permitir» de um dava o outro). Verificado na frota a 19 Nov 2026: nenhum.
#: `calendar` (v0.1.226, passo 10 F4): o das ações da agenda Microsoft 365 (`agentic_calendar.CALENDAR_ACTIONS`).
#: Verificado a 23 Dez 2026 nos 24 perfis legíveis da frota: nenhum.
RESERVED_MCP_SERVER_NAMES = frozenset({"contact", "calendar"})

#: Chaves de `reviewQueues` reservadas (2 Dez 2026): `routine` é o prefixo dos principais das rotinas no core.
RESERVED_QUEUE_KEYS = frozenset({"routine"})


class ProfileMCPServer(BaseModel):
    """Um MCP server configurado no profile do cliente."""
    model_config = ConfigDict(extra="allow")

    name: str = Field(..., min_length=1, max_length=50)

    @field_validator("name")
    @classmethod
    def _name_not_reserved(cls, v: str) -> str:
        if str(v or "").strip().lower() in RESERVED_MCP_SERVER_NAMES:
            raise ValueError("nome reservado: «contact» e «calendar» são os das ferramentas de contacto e da agenda do "
                             "agente — escolha outro")
        return v
    url: str = Field(..., min_length=1)
    auth: ProfileMCPAuth = Field(default_factory=ProfileMCPAuth)
    tool_prefix: Optional[str] = None  # default = name
    timeout_seconds: int = Field(default=30, ge=5, le=300)
    enabled: bool = True
    # chat — False = server SÓ para automações (Set 2026, genai-core): o
    # registry não o descobre nem o põe no chat e a voz não o anuncia;
    # triggers, gates e resolver chamam-no pelo invoker como sempre. Tipado em
    # v0.1.80 (pedido da revisão do PR #2 do core). Default True = o
    # comportamento de sempre. As forks ainda não o declaram e
    # são `extra="forbid"`: ficam por sincronizar com o base (decisão do
    # Bruno, 2 Out 2026).
    chat: bool = True
    # trusted — o operador declara confiança neste server. A spec MCP trata
    # descrições/annotations do server como não-confiáveis salvo server de
    # confiança; quando True, a description de cada tool é exposta ao modelo
    # (higienizada); quando False (default seguro), usa-se descrição neutra.
    # Consumido no genai-core (tool_loader) ao construir as MCPTool.
    trusted: bool = False

    # trusted_data (v0.1.158, 5 Nov 2026, decisão do Bruno) — o que ESTE servidor devolve
    # é fonte de verdade dos valores (o ERP, o sistema de registo do cliente): um IBAN,
    # NIF ou email lido aqui pode ser escrito pelo agente operador sem contar como
    # «valor de origem não confiável» (`core/agent/provenance`). À parte do `trusted`
    # (que só expõe as descrições): um servidor de correio ou de tickets pode ter
    # descrições de confiança e devolver texto do atacante. Omissão False.
    trusted_data: bool = False
    # erp — metadata OPCIONAL: declara que este server desempenha o papel de
    # ERP para uma fila (ex.: {"lookup_tool": "erp_get_customer_history"}). Lido
    # pelo resolver/gates; forma livre (extra="allow") enquanto estabiliza.
    erp: Optional[Dict[str, Any]] = None
    # protocol_era — era do protocolo MCP que este server fala (Set 2026):
    #   `auto` (default)  arranca no caminho legacy (`initialize`, o que a frota
    #                     fala) e sobe para `2026-07-28` só quando o servidor
    #                     PROVA que é moderno, com um erro do range reservado da
    #                     spec (-32020/-32021/-32022);
    #   `legacy`          força o handshake e nunca sobe;
    #   `modern`          força `2026-07-28` (stateless, `_meta` por pedido, sem
    #                     handshake) — para um servidor modern-only conhecido,
    #                     poupando a tentativa legacy.
    # ⚠️ ORDEM DE ROLLOUT OBRIGATÓRIA: o `MCPServerConfig` do genai-core é
    # `extra="forbid"` e o bloco `mcp` do perfil é validado DIRETAMENTE contra
    # ele. Um perfil com este campo lido por um core que ainda não o conhece faz
    # a config MCP INTEIRA ser rejeitada — o cliente fica sem uma única tool, em
    # silêncio. Escrever este campo (Studio/GAIBO) SÓ depois de a frota ter o
    # core que o aceita.
    protocol_era: Literal["auto", "legacy", "modern"] = "auto"
    # read_tools — leituras DECLARADAS PELA ORGANIZAÇÃO (v0.1.136, revisão
    # externa, risco 3, 29 Out 2026): nomes brutos das tools deste server (sem o
    # prefixo) que a Genesis confirma serem só-leitura. No genai-core o
    # fail-safe de nome passou a valer também em servers `trusted`; uma tool
    # desta lista fica isenta dele (ex.: `db_run_sql`, `erp_get_sales_order`).
    # Nunca baixa uma escrita declarada pelo servidor. Interno.
    # ⚠️ ORDEM DE ROLLOUT (a do `protocol_era`): o `MCPServerConfig` do core é
    # `extra="forbid"` — escrever este campo SÓ depois de a frota ter o core
    # que o aceita, e nunca vazio (lista vazia = omitir a chave). As forks
    # não o conhecem: não escrever nos perfis delas.
    read_tools: List[str] = Field(default_factory=list, max_length=500)
    # signing — «Assinar os pedidos do agente» (v0.1.154, épico «Agente colega»,
    # I3, 4 Nov 2026): no genai-core cada POST a este servidor leva uma assinatura
    # RFC 9421 (ES256, a chave não exportável do cliente, `keyid` do JWKS público
    # do core) e, com um agente a agir, `Genesis-Agent`/`Genesis-Mission`
    # assinados. Ao lado da credencial (bearer/OAuth), nunca em vez dela. O
    # servidor verifica se quiser (genesis-mcp: `MCP_SIGNATURE_JWKS_URL`). Interno.
    # ⚠️ ORDEM DE ROLLOUT (a do `read_tools`): o `MCPServerConfig` do core é
    # `extra="forbid"` — escrever SÓ num core que anuncie `mcp_request_signing`,
    # e só ligado (desligado = omitir a chave). As forks não o conhecem.
    signing: Optional[ProfileMCPSigning] = None
    # chat_tools_off — interruptor POR TOOL do chat (v0.1.167, F-20 do genesis-mcp,
    # decisão do Bruno a 13 Nov 2026): nomes brutos das tools deste server (sem o
    # prefixo) que NÃO chegam ao agente do chat. Vazio, `null` ou ausente = todas
    # as tools chegam, como sempre (não há «lista vazia = nenhuma»: para isso é o
    # `chat: false`). Só decide o que o chat vê: as automações (gates da fila,
    # gatilhos, resolver, agente operador) chamam a tool pelo `invoker` como
    # antes, e o gate de confirmação das escritas não depende disto. Interno.
    # ⚠️ ORDEM DE ROLLOUT (a do `read_tools`): o `MCPServerConfig` do core é
    # `extra="forbid"` — escrever SÓ num core que anuncie `mcp_chat_tools_off`,
    # e nunca vazio (lista vazia = omitir a chave). As forks não o conhecem.
    chat_tools_off: List[str] = Field(default_factory=list, max_length=500)
    # roles — os PAPÉIS deste servidor para o core (v0.1.206, passo 10 do épico «Agente colega», F2a; D7/D12): que
    # tool lê UM registo (e onde estão o email, o telefone e o nome) para o agente contactar `record:<servidor>:<id>`,
    # e o parâmetro «por quem se age» das tools. Ver `mcp_roles.py`. Interno.
    # ⚠️ ORDEM DE ROLLOUT (a do `read_tools`): o `MCPServerConfig` do core é `extra="forbid"` — escrever SÓ num core
    # que anuncie `mcp_roles`; vazio = omitir a chave. As forks não o conhecem.
    roles: Optional[ProfileMCPRoles] = None

    @field_validator("chat_tools_off", mode="before")
    @classmethod
    def _chat_tools_off_limpos(cls, v):
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("chat_tools_off tem de ser uma lista de nomes de tools")
        out: List[str] = []
        for item in v:
            if not isinstance(item, str):
                raise ValueError("chat_tools_off: cada nome de tool tem de ser texto")
            name = item.strip()
            if not name or len(name) > 128:
                raise ValueError("chat_tools_off: nome de tool vazio ou com mais de 128 caracteres")
            if name not in out:
                out.append(name)
        return out

    @field_validator("read_tools", mode="before")
    @classmethod
    def _read_tools_limpos(cls, v):
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("read_tools tem de ser uma lista de nomes de tools")
        out: List[str] = []
        for item in v:
            name = str(item or "").strip()
            if not name or len(name) > 128:
                raise ValueError("read_tools: nome de tool vazio ou com mais de 128 caracteres")
            if name not in out:
                out.append(name)
        return out

    @model_validator(mode="after")
    def _agenda_nunca_leitura_declarada(self):
        # v0.1.207 (revisão de 9 Dez 2026): a tool que CRIA o evento da agenda nunca entra em `read_tools` — seria uma
        # escrita declarada leitura pela organização (fora do portão de confirmação do core).
        cal = self.roles.calendar if self.roles is not None else None
        if cal is not None and cal.create_event.tool in (self.read_tools or []):
            raise ValueError("read_tools: a ferramenta que cria o evento da agenda é uma escrita, nunca uma leitura")
        return self

    @model_serializer(mode="wrap")
    def _signing_so_ligado(self, handler):
        # `signing` desligado ou `None` NÃO sai no dump (revisão de 4 Nov 2026): o
        # `to_blob_dict` do perfil gravava `"signing": null` em TODOS os servidores, e
        # um core anterior a `mcp_request_signing` (`extra="forbid"`) recusava então a
        # config MCP inteira — num rollback ou numa promoção para um prod atrás.
        dados = handler(self)
        if isinstance(dados, dict) and not (self.signing and self.signing.enabled):
            dados.pop("signing", None)
        # O mesmo para os três campos com «ordem de rollout» que o `MCPServerConfig` do
        # core já tira do dump dele (v0.1.161, 8 Nov 2026): MEDIDO num cliente — uma
        # gravação pelo `/admin/profile/save` (aprovação do Studio) escreveu
        # `"chat": true, "read_tools": [], "trusted_data": false` num servidor que não os
        # tinha. Mesmo comportamento hoje (são os defaults), mas um core anterior a
        # `trusted_data` (v0.1.158) recusava a config MCP inteira numa promoção.
        if isinstance(dados, dict):
            if self.chat:
                dados.pop("chat", None)
            if not self.read_tools:
                dados.pop("read_tools", None)
            if self.trusted_data is not True:
                dados.pop("trusted_data", None)
            if not self.chat_tools_off:
                dados.pop("chat_tools_off", None)
            if self.roles is None or self.roles.is_empty():
                dados.pop("roles", None)
        return dados


class ProfileMCP(BaseModel):
    """Secção 'mcp' — lista de servers + cache de discovery. OFF por default."""
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    discovery_cache_ttl_seconds: int = Field(default=3600, ge=60, le=86400)
    servers: List[ProfileMCPServer] = Field(default_factory=list)
    # Auditoria Jul 2026 (fase 2/B do Multi-Perfil, já em produção no backend):
    # numa VARIANTE, desliga por NOME servers herdados do base (listas
    # substituem, não subtraem — isto resolve "o base tem, a persona não quer").
    disabledServers: List[str] = Field(default_factory=list)
    # Gate de confirmação de ações MCP. Lido pelo runtime do genai-core
    # (_confirm_actions_policy). Só há um valor: "all_writes" = pede confirmação em
    # qualquer tool que não seja só-leitura (escritas e apagamentos, sempre).
    # Valores RETIRADOS, que um perfil antigo pode trazer e se leem "all_writes",
    # nunca falham: "never" (v0.1.137, revisão externa, risco 4, 29 Out 2026) e
    # "destructive_only" (v0.1.167, decisão do Bruno a 13 Nov 2026 com o F-20:
    # deixava correr sem confirmação as escritas não destrutivas; medido nesse
    # dia, nenhum perfil o usava).
    confirm_actions: Literal["all_writes"] = "all_writes"

    @field_validator("confirm_actions", mode="before")
    @classmethod
    def _valores_retirados(cls, v):
        if v is None or (isinstance(v, str) and v.strip().lower() in ("never", "destructive_only")):
            return "all_writes"
        return v


class ProfileLanguage(BaseModel):
    model_config = ConfigDict(extra="allow")

    strategy: Literal["auto_detect", "restricted", "frontend_locked"] = "auto_detect"
    allowed: List[str] = Field(default_factory=lambda: ["*"])
    aliases: Dict[str, str] = Field(default_factory=lambda: dict(_DEFAULT_LANGUAGE_ALIASES))
    # ⚠️ NÃO é um código de língua — é o NOME CANÓNICO, que vai como INSTRUÇÃO
    # para o modelo. `allowed` e `aliases` falam ISO; este fala prosa, e são
    # dois espaços de valores no mesmo bloco.
    # Verificado no core: `prompt_builder` constrói com ele o bloco de língua
    # injectado no system prompt, e `language_detector` resolve o ISO por
    # `_CANONICAL_TO_ISO[verdict.language]` — um "pt-PT" seco dá instrução
    # pior E `iso_code` vazio, em silêncio.
    # Por isso é `client_read` em exposure.py: quem o escreve somos nós.
    fallback: str = _DEFAULT_LANGUAGE_FALLBACK
    # v0.1.192 (1 Dez 2026): traduções das respostas CURADAS (correções,
    # entradas de Guião e de Martelos) para a língua do visitante. O core
    # traduz na 1.ª vez que alguém pergunta noutra língua.
    #   serve_draft      — serve logo a tradução automática (o de sempre).
    #   require_approval — só serve a tradução que uma pessoa aprovou; até lá
    #                      serve a formulação base com uma nota fixa da
    #                      plataforma, e a tradução fica por aprovar no Studio
    #                      (clientes regulados: municípios, AI Act).
    # Omissão = o de sempre: a frota não muda sem alguém o ligar.
    curated_translations: Literal["serve_draft", "require_approval"] = "serve_draft"


class ProfileVoices(BaseModel):
    """
    Vozes TTS por locale (Azure Speech). Antes env vars (TTS_VOICE_*) — logo
    não-afináveis por cliente. O core (`core/speech/voices.py`) lê PRIMEIRO
    `frontend.ttsVoiceMap`/`ttsPhoneticMap` (tab TTS do Studio, que as edita);
    `by_locale` é a reserva das línguas sem voz lá e `phonetic_map` soma-se
    (a tab ganha na mesma palavra). `max_tts_chars` (teto de cada leitura pelo
    servidor; ≤ 0 ignorado) tem campo na tab TTS; as reservas mostram-se lá só
    para leitura (6 Dez 2026).
    """
    model_config = ConfigDict(extra="allow")

    by_locale: Dict[str, str] = Field(default_factory=lambda: dict(_DEFAULT_VOICES_BY_LOCALE))
    max_tts_chars: int = Field(default=8000, ge=0)   # MAX_TTS_CHARS
    phonetic_map: Dict[str, str] = Field(default_factory=dict)  # TTS_PHONETIC_MAP

    @field_validator("by_locale")
    @classmethod
    def _by_locale_sao_vozes(cls, v):
        from genesis_profile_schema.voice_names import check_voice_map
        return check_voice_map(v)


# ─────────────────────────────────────────────────────────────────────────────
# Sub-modelos: lado frontend (consumido pelo endpoint /client-config)
# ─────────────────────────────────────────────────────────────────────────────

_HEX_COLOR_REGEX = r"^#[0-9A-Fa-f]{6}$"


class ProfileFrontendThemeMode(BaseModel):
    """Sub-tema light ou dark. Cores em hex `#RRGGBB`."""
    model_config = ConfigDict(extra="allow")

    bgPage: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    bgSurface: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    bgSubtle: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textPrimary: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textSecondary: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textTertiary: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    userBubble: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    codeBg: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    codeText: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)

    # ── Tokens de COMPONENTE (override fino; None = herda do semântico) ──
    headerBg: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    inputBg: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    traceBubbleBg: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    sourcesBubbleBg: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    sourceCardBg: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    welcomeCardBg: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    bgSidebarCollapsed: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    iconSidebarColor: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    iconHeaderColor: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    iconInputColor: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)

    bgSidebar: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    bgSidebarSubtle: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textSidebarPrimary: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textSidebarSecondary: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textSidebarTertiary: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)

    # Cor de destaque POR MODO (v0.1.98). `branding.primaryColor` é uma só para
    # os dois modos; um preto que fica bem no claro desaparece no escuro. Vazio
    # = usa `branding.primaryColor` / `primaryTextColor` (frota intacta).
    accent: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textOnAccent: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)


class ProfileFrontendTheme(BaseModel):
    """Tema completo: sidebar, fundo e cabeçalho (aplicam a ambos os modos) + light + dark."""
    model_config = ConfigDict(extra="allow")

    # Valem para os dois modos quando o modo não tem valor (v0.1.245): o fecore já os lia (`theme-accent.ts`,
    # `accentTokensByMode`), mas sem declaração o GAIBO não os podia mostrar.
    bgPage: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    headerBg: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    bgSidebar: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    bgSidebarSubtle: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textSidebarPrimary: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textSidebarSecondary: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    textSidebarTertiary: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)

    # Acabamento do cabeçalho e da barra lateral (v0.1.98). Opções FECHADAS —
    # o fecore traduz cada uma em CSS feito a partir das cores do tema; nunca
    # CSS livre no perfil (injeção). "flat" = liso, o comportamento de sempre.
    finish: Literal["flat", "gradient", "metallic", "glass"] = "flat"

    light: ProfileFrontendThemeMode = Field(default_factory=ProfileFrontendThemeMode)
    dark: ProfileFrontendThemeMode = Field(default_factory=ProfileFrontendThemeMode)


# Teto das imagens que viajam no /client-config público (20 Nov 2026):
# logótipos, favicon e ícone da bolha do widget. Cada visitante descarrega o
# /client-config em cada página (app e widget), por isso um data URI sem teto
# pesa em todas as visitas — um cliente chegou a 605 KB por página, com um
# logoLight de 427 298 caracteres. 220 000 caracteres ≈ 160 KB de imagem — o
# máximo que o GAIBO já aceita no upload (160 KiB descodificados = 218 482
# caracteres com o prefixo de um SVG), para nada que ele grave hoje dar 422. É a
# exceção deliberada à regra «sem max_length em textos livres»: não é texto,
# é peso servido ao público. O Studio comprime e avisa antes de chegar aqui.
PUBLIC_IMAGE_MAX_CHARS = 220_000

# Formatos aceites nessas imagens (20 Nov 2026, revisão de segurança): vazio,
# https://, um data URI de imagem em base64 ou um ficheiro do próprio fecore
# (`assets/…`). Fecha `javascript:`, `http:` (conteúdo misto), `data:text/html` e
# esquemas estranhos num campo servido ao público. Medido a 20 Nov 2026 (base e
# variantes da frota v2): só vazio, https e data:image/png|svg+xml — ninguém recusado.
PUBLIC_IMAGE_REF_PATTERN = (
    r"^(?:https://[^\s\"'<>]+"
    r"|data:image/(?:png|jpeg|webp|gif|avif|x-icon|vnd\.microsoft\.icon|svg\+xml);base64,[A-Za-z0-9+/]*={0,2}"
    r"|assets/[A-Za-z0-9._/-]+)?$"
)


class ProfileFrontendBranding(BaseModel):
    model_config = ConfigDict(extra="allow")

    productName: str = ""
    subtitle: str = ""
    primaryColor: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    primaryTextColor: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    # logos/favicon: URL https ou data URI (o Studio redimensiona e comprime a
    # imagem anexada). Teto em PUBLIC_IMAGE_MAX_CHARS (v0.1.175): na medição
    # de 20 Nov 2026 só um perfil passava (logoLight 427 298) — recomprimida
    # pelo Studio antes de o pin subir; o seguinte da frota tinha 74 050.
    logoLight: str = Field("", max_length=PUBLIC_IMAGE_MAX_CHARS, pattern=PUBLIC_IMAGE_REF_PATTERN)
    logoDark: str = Field("", max_length=PUBLIC_IMAGE_MAX_CHARS, pattern=PUBLIC_IMAGE_REF_PATTERN)
    logoRail: str = Field("", max_length=PUBLIC_IMAGE_MAX_CHARS, pattern=PUBLIC_IMAGE_REF_PATTERN)
    favicon: str = Field("", max_length=PUBLIC_IMAGE_MAX_CHARS, pattern=PUBLIC_IMAGE_REF_PATTERN)
    # Avatar do bot nas mensagens e altura do logo do header. O fecore só
    # injeta as CSS vars quando definidos ("" / 0 = defaults do SCSS —
    # comportamento da frota intacto). shape: round=50%, soft=25%, square=0.
    # Formalizados v0.1.43 (eram fantasmas).
    botAvatarShape: Literal["", "round", "soft", "square"] = ""
    botAvatarSize: int = Field(default=0, ge=0)        # px; 0 = default do tema
    headerLogoHeight: int = Field(default=0, ge=0)     # px; 0 = default do tema
    # Nos cabeçalhos ESCUROS fora do chat (percurso do Intake, v0.1.81): mostra
    # o `logoDark`; False = só o nome do cliente (identity.company_name), para
    # quando o logo não fica bem no fundo escuro — decide-se ao personalizar.
    darkHeaderLogo: bool = True
    # «Powered by Genesis Digital Solutions» no fundo da barra lateral do
    # histórico (v0.1.98). Visível por omissão; só a Genesis o desliga (_I).
    showPoweredBy: bool = True
    # Texto ao lado do logo no header (ex.: "Antonius"). Multilingue (data-driven);
    # cor/tamanho opcionais (vazios = default do tema).
    headerText: I18nMap = Field(default_factory=dict)
    headerTextColor: Optional[str] = Field(default=None, pattern=_HEX_COLOR_REGEX)
    headerTextSize: str = ""   # ex.: "20px" / "1.25rem"
    disclaimer: str = ""   # rodapé geral (≠ ai_disclosure, que é o aviso legal)
    disclaimerI18n: I18nMap = Field(default_factory=dict)   # mapa {lang:texto}; prevalece sobre `disclaimer`
    theme: ProfileFrontendTheme = Field(default_factory=ProfileFrontendTheme)


class ProfileFrontendQuickInsightQuestion(BaseModel):
    """Pergunta dentro de um quick insight expansível (accordion).
    `prompt` omitido → a label é enviada como pergunta."""
    model_config = ConfigDict(extra="allow")

    label: Union[str, I18nMap] = ""
    prompt: Optional[Union[str, I18nMap]] = None


class ProfileFrontendQuickInsight(BaseModel):
    """Atalho fixo do painel de insights. Dois modos:
    `prompt` = atalho direto (1 clique); `questions` = card expansível
    com perguntas dentro (mockup Live Insights). i18n em label/prompt."""
    model_config = ConfigDict(extra="allow")

    id: str = ""
    label: Union[str, I18nMap] = ""
    prompt: Optional[Union[str, I18nMap]] = None
    questions: List[ProfileFrontendQuickInsightQuestion] = Field(default_factory=list)
    icon: str = ""


class ProfileFrontendProviderBadge(BaseModel):
    """Pill de provider no header do painel (ex.: "Xero · Ligado").
    Estado é CONFIGURADO (a integração existe no perfil), não health-check —
    evolução para estado real-time anotada no fecore. `label` i18n; `icon`
    opcional (emoji). Fecha a dívida declarada da sessão Xero (v0.1.25)."""
    model_config = ConfigDict(extra="allow")

    label: Union[str, I18nMap] = ""
    icon: Optional[str] = None


class ProfileFrontendInsightsPanel(BaseModel):
    """Painel de insights (épico "Painel como dashboard", Jul 2026).

    `panelTypes` é lido pelo BACKEND (política de placement: visuais destes
    tipos são projetados no painel em vez de inline); o resto é consumido
    pelo fecore via /client-config. Secção pensada para crescer com os
    agentes de ERP (Xero/PHC/SAP)."""
    model_config = ConfigDict(extra="allow")

    title: Union[str, I18nMap] = ""
    openOnLoad: bool = False
    # Botão «Limpar painel» no cabeçalho (v0.1.97): esconde os visuais atuais
    # da conversa (só em memória, com «Repor»). Ligado por omissão; false tira-o.
    clearable: bool = True
    panelTypes: List[str] = Field(default_factory=list)
    quickInsights: List[ProfileFrontendQuickInsight] = Field(default_factory=list)
    providerBadge: Optional[ProfileFrontendProviderBadge] = None


class ProfileFrontendLanguage(BaseModel):
    model_config = ConfigDict(extra="allow")

    default: str = "pt"
    enabled: List[str] = Field(default_factory=lambda: ["pt", "en"])


class ProfileFrontendFeatures(BaseModel):
    """
    Flags do frontend. `extra='allow'` — features futuras adicionadas ao schema
    aparecem no editor automaticamente (schema-driven), sem mexer no editor.

    Dependências declaradas em json_schema_extra → o editor avisa e impede
    combinações incoerentes (ex.: upload on sem a tool de leitura).
    """
    model_config = ConfigDict(extra="allow")

    enableLlmSelector: bool = Field(
        default=False,
        json_schema_extra={"requires_field": "frontend.llmModels"},
    )
    enableShare: bool = False
    # Quem abre um link de conversa partilhada (v0.1.82): "auto" segue o modo
    # de login (required → só com login; optional/none → público); "public" =
    # qualquer pessoa com o link; "login" = só quem tem login (num cliente sem
    # login o link fica inutilizável — o Studio avisa). Criar uma partilha
    # exige sempre login. Core: `share_gated_auth`; fecore: share.service.
    shareAccess: Literal["auto", "public", "login"] = "auto"
    enableDocumentUpload: bool = Field(
        default=False,
        json_schema_extra={"requires_tool": "read_attached_document"},
    )
    enableTTS: bool = False
    turnOnVoiceRecorder: bool = Field(
        default=False,
        json_schema_extra={"requires_tool": "transcribe_audio"},
    )
    enableVoiceLoop: bool = Field(
        default=False,
        json_schema_extra={"requires_tool": "transcribe_audio"},
    )
    enablePdfExport: bool = True
    # v0.1.117 (I36, 15 Out 2026): «Descarregar os meus dados» — quem tem login
    # descarrega um ficheiro com as suas conversas, memória e pedidos (RGPD,
    # acesso/portabilidade). Desligado por omissão. Core: `GET /user/data-export`.
    enableDataExport: bool = False
    # v0.1.117 (I35, 15 Out 2026): numa resposta que a pessoa assinalou com 👎 e
    # que a equipa entretanto corrigiu, o fecore diz «Corrigimos esta resposta
    # depois do seu aviso». Desligado por omissão. Core:
    # `GET /conversations/<id>/feedback-resolutions` (só o dono).
    showFeedbackResolution: bool = False
    enableSourcePreview: bool = True
    # Ação ao clicar numa fonte (substitui o all-or-nothing do enableSourcePreview):
    #   inline → painel de preview embebido (default; equivale a enableSourcePreview=true)
    #   newtab → abre a fonte em nova tab (browser decide preview/download pelo Content-Type)
    #   none   → fontes visíveis mas NÃO clicáveis (equivale a enableSourcePreview=false)
    # enableSourcePreview é mantido em sincronia pelo validator abaixo, para builds
    # antigos do fecore que ainda leem o booleano.
    sourceClickAction: Literal["inline", "newtab", "none"] = "inline"
    enableInlineCitations: bool = True
    enablePipelineTrace: bool = True   # on: transparência + resumo de explainability
    showHistory: bool = True
    enableStarterPrompts: bool = True
    enableDarkMode: bool = False
    # Fila de revisão human-in-the-loop (Jul 2026) — rota /fila do fecore.
    # Ativa-se por esta flag no perfil (+ container Cosmos `review_queue`). A env
    # REVIEW_QUEUE_ENABLED no genai-core é só kill-switch opcional (força on/off).
    # Default false: só liga onde for contratado.
    reviewQueue: bool = False
    # Modo "só fila" (Jul 2026): esconde a navegação de volta ao chat na rota
    # /fila E redireciona o chat para /fila — para perfis de operadores que
    # devem usar APENAS a fila de revisão (ex.: um backoffice). Só faz
    # sentido com reviewQueue=true; o fecore ignora-a se a fila estiver off.
    # Flui para o frontend via /client-config como qualquer campo deste bloco.
    reviewQueueOnly: bool = False
    # Área da equipa do Intake (v0.1.82, épico Intake B6) — rota /equipa do
    # fecore: processos, folha interna, revisão e 2.ª validação. Só a mostra;
    # QUEM pode o quê são as app roles contra `intake.definitions.*.review`
    # (o core recusa sem papel, com a flag ligada ou não). Default false.
    intakeTeam: bool = False
    # Entrada pela área da equipa (v0.1.82), espelho do reviewQueueHome/Only:
    # Home = a app ARRANCA em /equipa (chat acessível); Only = só a área da
    # equipa (o chat fica inacessível neste frontend — imposição de UI, não
    # de segurança). Ambas exigem intakeTeam=true; o fecore ignora-as sem ela.
    intakeTeamHome: bool = False
    intakeTeamOnly: bool = False
    # Task API assíncrona (/tasks) no genai-core: pedidos longos com task_id +
    # polling/webhook. OFF por defeito; liga onde um produto precise. (env
    # TASK_API_ENABLED continua a funcionar como fallback.)
    taskApi: bool = False
    # Arquivar os ficheiros ORIGINais dos uploads (ex.: PDF da fatura) para
    # auditoria. Auto-liga já se o cliente tiver extract_invoice/generate_boq;
    # esta flag força explicitamente on/off. (env PERSIST_ORIGINALS = fallback.)
    persistOriginals: bool = False
    # Preservar a secção "Fontes:" escrita pelo modelo no markdown (o default
    # da frota é strippá-la). Espelho de retrieval.context_include_source_fields
    # — o editor do Studio mantém os dois em sincronia. Formalizado v0.1.43.
    renderSourcesSection: bool = False
    # Modo de voz conversacional no browser (realtime web). O gate do backend
    # é voice.web.enabled — esta flag só mostra/esconde a UI no fecore.
    # Formalizado v0.1.43.
    voiceMode: bool = False
    # Rota /fila como página inicial (sem esconder o chat — ver reviewQueueOnly
    # para o modo exclusivo). Só faz sentido com reviewQueue=true; o fecore
    # ignora-a com a fila desligada. Formalizado v0.1.43.
    reviewQueueHome: bool = False
    # Indicadores de atendimento (v0.1.213, 14 Dez 2026; A-6a): botão «Indicadores»
    # junto da /fila no fecore e a rota com login `GET /review-queue/stats` no
    # core — os números da fila que a pessoa já vê na /fila (mesma autorização,
    # capacidade `queue.view`). Só tem efeito com reviewQueue=true (o core dá
    # 404 sem as duas). StrictBool: o core só liga com `true` literal; um
    # "true" em texto é recusado aqui em vez de ficar desligado em silêncio.
    queueDashboard: StrictBool = False
    # Workspace de visuais dedicados por tool (o fecore abre um visual completo
    # pedido pela tool — fatura, BoQ). OPT-IN desde 22 Set 2026 (decisão do
    # Bruno): o core só resolve `workspace` no /client-config com `true`
    # explícito (`is not True`). O default TEM de ser False: o core funde o blob
    # por cima de `ClientProfileSchema().to_blob_dict()` (DEFAULT_PROFILE), e a
    # migração de clientes do Studio parte do mesmo dict — com True aqui, todo o
    # perfil SEM a chave recebia o layout dedicado ao ligar a tool (foi o que
    # aconteceu até à v0.1.69). Formalizado v0.1.43; default corrigido v0.1.69.
    toolWorkspace: bool = False
    # Início do cliente (v0.1.186, 27 Nov 2026; EPICO_Plataforma_de_Modulos §4.1):
    # o site mostra a quem entrou as frentes (principal e variantes Partilhadas)
    # que pode abrir, num ecrã «Início» e na barra lateral. Só o perfil BASE
    # conta — o genai-core lê-o do base em `GET /me/fronts` e ignora o valor de
    # uma variante. Desligado por omissão: nada muda na frota. QUEM vê cada frente
    # decide o core (o `access` da frente e o papel «Entrar na frente»); o Início
    # é conveniência, nunca autorização.
    enableHome: bool = False
    # REMOVIDOS (campos mortos, nenhum componente os lia):
    #   showQuestionsMenu, enableFollowupSuggestions
    # REMOVIDO enableFeedback: feedback é sempre-on no frontend, sem flag.
    # REMOVIDO enableHybridSearch: hybrid search (vetorial+keyword) é sempre-on
    #   no retrieval do backend, sem flag — desligá-lo só piora a qualidade.

    @model_validator(mode="before")
    @classmethod
    def _source_click_coherence(cls, data):
        """Mantém sourceClickAction ↔ enableSourcePreview coerentes.
        Novo campo manda; se ausente, deriva do legacy (true→inline, false→none).
        Assim perfis antigos (só booleano) e builds antigos (só booleano) funcionam."""
        if not isinstance(data, dict):
            return data
        action = data.get("sourceClickAction")
        if action in ("inline", "newtab", "none"):
            data["enableSourcePreview"] = (action == "inline")
        elif "enableSourcePreview" in data:
            data["sourceClickAction"] = "inline" if data.get("enableSourcePreview") else "none"
        return data


class StarterPrompt(BaseModel):
    """
    Sugestão de prompt no ecrã inicial. i18n DATA-DRIVEN: `title` e `prompt` são
    mapas {lang:texto} ({ "pt": "...", "en": "...", ... }) que suportam N línguas.
    Retrocompat: se vierem os campos legacy (titlePT/titleEN/titleES/promptPT/…),
    são convertidos para os mapas (sem os remover, para não partir leitores antigos).
    """
    model_config = ConfigDict(extra="allow")

    iconName: str = ""   # editor: picker visual (manifesto de ícones do frontend — todos, para haver variedade)
    title: I18nMap = Field(default_factory=dict)    # {lang:texto}
    prompt: I18nMap = Field(default_factory=dict)   # {lang:texto}
    # v0.1.191 (29 Nov 2026, starters com cor): uma linha por baixo do título (vazio = só o título, como antes) e a
    # cor do cartão — a MESMA regra do Início (`home_page.home_color_readable`: ≥ 3:1 sobre as superfícies clara e
    # escura do fecore); vazio = a cor da marca do site. Sem `max_length` (regra do schema): o Studio conta.
    description: I18nMap = Field(default_factory=dict)   # {lang:texto}
    color: Optional[str] = Field(default=None, pattern=r"^#[0-9A-Fa-f]{6}$")

    @field_validator("color", mode="before")
    @classmethod
    def _cor_vazia_e_nenhuma(cls, v):
        return None if v is None or (isinstance(v, str) and not v.strip()) else v

    @field_validator("color")
    @classmethod
    def _cor_legivel(cls, v: Optional[str]) -> Optional[str]:
        if v is not None and not home_color_readable(v):
            raise ValueError("cor sem contraste suficiente nos temas claro e escuro (mínimo 3:1)")
        return v

    @model_validator(mode="before")
    @classmethod
    def _i18n_from_legacy(cls, data):
        """Constrói title/prompt (mapas) a partir dos campos legacy se ausentes."""
        if not isinstance(data, dict):
            return data
        if not data.get("title"):
            t = {}
            if data.get("titlePT"): t["pt"] = data["titlePT"]
            if data.get("titleEN"): t["en"] = data["titleEN"]
            if data.get("titleES"): t["es"] = data["titleES"]
            if t:
                data["title"] = t
        if not data.get("prompt"):
            pr = {}
            if data.get("promptPT"): pr["pt"] = data["promptPT"]
            if data.get("promptEN"): pr["en"] = data["promptEN"]
            if data.get("promptES"): pr["es"] = data["promptES"]
            if pr:
                data["prompt"] = pr
        return data


class ProfileFrontendWidget(BaseModel):
    """
    Widget embebível (épico widget core-único, Jun 2026) — configura o
    `assets/widget.js` genérico servido pela SWA do próprio cliente.
    O site do cliente cola UMA linha de script; tudo o resto vem daqui
    (via /client-config ou do snapshot assets/client-config.json).
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    mode: Literal["bubble", "inline"] = "bubble"
    position: Literal["bottom-right", "bottom-left"] = "bottom-right"
    offset_x_px: int = Field(20, ge=0)                   # afinar ao pixel (cookie banners etc.)
    offset_y_px: int = Field(20, ge=0)
    # None → cai em branding.primaryColor (nunca '' — padrão das cores do schema)
    bubble_color: Optional[str] = Field(None, pattern=r"^#[0-9A-Fa-f]{6}$")
    # Teto (20 Nov 2026): o data URI vai no /client-config público, que cada
    # visitante descarrega em cada página — PUBLIC_IMAGE_MAX_CHARS, o mesmo dos
    # logótipos; o maior da frota medido nesse dia tinha 32 634 (nenhum perfil
    # fica recusado). O Studio avisa e comprime antes de chegar aqui.
    bubble_icon_url: str = Field("", max_length=PUBLIC_IMAGE_MAX_CHARS, pattern=PUBLIC_IMAGE_REF_PATTERN)  # "" → favicon do branding, senão a bolha de fábrica (widget.js `effIcon`);
                                                        # aceita URL https ou data URI (o Console
                                                        # redimensiona a imagem anexada antes de gravar)
    # Diâmetro da bolha. 56 é o valor histórico (era hardcoded no CSS do
    # widget.js); o ícone interno e a posição do balão de saudação derivam
    # deste número. Limites largos de propósito — há sites que querem uma
    # bolha discreta e outros que a querem bem visível.
    bubble_size_px: int = Field(56, ge=32, le=128)
    # Tamanho do ÍCONE dentro da bolha, em % do diâmetro. 54 = proporção
    # histórica (30/56). Logos com muito padding precisam de 70-90 para não
    # ficarem "afogados" na cor da bolha.
    bubble_icon_scale_pct: int = Field(54, ge=30, le=100)
    # Encaixe do ícone: contain=mostra inteiro (default), cover=enche cortando
    # bordas (fotos), full=a imagem É a bolha (logos que devem dominar) — a
    # bubble_color fica por baixo para imagens com transparência.
    bubble_icon_fit: Literal["contain", "cover", "full"] = "contain"
    # Forma da bolha (v0.1.175, 20 Nov 2026): circle = o círculo de sempre;
    # image = «Imagem livre», a imagem do ícone É o botão, na proporção dela
    # (altura = bubble_size_px), sem círculo nem cor de fundo — para mascotes
    # com balão de texto (ex.: avatar + «Em que posso ajudar?»). Sem imagem
    # (ou se falhar a carregar) volta ao círculo.
    bubble_shape: Literal["circle", "image"] = "circle"
    # Opacidade da bolha em repouso (v0.1.175): 100 = opaca (o de sempre);
    # mínimo 40 para nunca ficar invisível. Ao passar o rato, com o foco do
    # teclado ou a arrastar volta a 100 (legibilidade e acessibilidade).
    bubble_opacity_pct: StrictInt = Field(100, ge=40, le=100)
    bubble_label: I18nMap = Field(default_factory=dict)  # pill de texto na bolha (opcional)
    greeting: I18nMap = Field(default_factory=dict)      # balão de saudação proativa (default OFF: vazio)
    greeting_delay_s: int = Field(3, ge=0)
    panel_width_px: int = Field(420, ge=320)
    panel_height_px: int = Field(640, ge=480)
    # Comportamento ≤640px de largura da JANELA do site (breakpoint histórico
    # do widget.js). fullscreen (default, comportamento de sempre): o painel
    # toma o viewport inteiro. sheet: bottom sheet a 95% da altura (fresta
    # deliberadamente pequena: só para se perceber que o site está lá), cantos
    # redondos em cima e backdrop translúcido clicável — o site fica visível
    # por trás (responde à queixa "em mobile parece que o site desapareceu").
    mobile_mode: Literal["fullscreen", "sheet"] = "fullscreen"
    # Redimensionar o painel à mão (v0.1.97): bordas de cima/lateral e canto,
    # até 60% da largura e 90% da altura do ecrã, proporção largura/altura
    # entre 0,55 e 1,3; o tamanho fica no browser do visitante. panel_width_px
    # / panel_height_px passam a ser o tamanho INICIAL. Ligado por omissão;
    # false desliga (o site também pode desligar com data-resizable="0").
    resizable: bool = True
    # Mover a bolha à mão (v0.1.175, 20 Nov 2026): o visitante arrasta a bolha
    # (rato ou dedo) e a posição fica no localStorage do site, sempre dentro do
    # ecrã; largar perto do canto de `position` repõe. DESLIGADO por omissão
    # (nenhum cliente muda sem decisão); o site liga/desliga com
    # data-draggable="1"/"0". Sem efeito no modo inline. StrictBool: um "true"
    # em texto não liga nada às escondidas.
    draggable: StrictBool = False
    # [] = qualquer site https pode embeber (frame-ancestors https:);
    # não-vazio → o creator escreve frame-ancestors 'self' + estas origens.
    allowed_origins: List[str] = Field(default_factory=list)


_EMAIL_DOMAIN_RE = re.compile(r"^(?=.{3,253}$)([a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}$")
_CLIENT_ID_RE = re.compile(r"^[A-Za-z0-9._:/-]{1,200}$")


class ProfileAuthProvider(BaseModel):
    """
    Emissor OIDC confiável para o genai-core VALIDAR tokens (L1, multi-IdP).
    O `issuer` é a chave de pinning. Lido do perfil pelo backend; NÃO vai ao
    runtime-config do FE. `extra='allow'` para evolução sem migração.
    """
    model_config = ConfigDict(extra="allow")

    id: str = ""                                            # identificador interno do provider
    type: Literal["oidc", "msal"] = "oidc"
    issuer: str = ""                                        # iss esperado (pinning)
    audience: str = ""                                      # aud esperado — OBRIGATÓRIO: vazio → o genai-core IGNORA este emissor (S2, 13 Out 2026)
    jwks_uri: str = ""                                      # vazio → discovery via .well-known do issuer
    required_scope: str = ""                                # scope obrigatório (vazio → não exige)
    tenant_id: str = ""                                     # tid esperado (MS; vazio → não valida)
    label: str = ""                                         # rótulo amigável para a UI do Console
    primary: bool = False                                   # emissor primário → user_id puro (oid/sub); adicionais ficam namespaced (issuer|sub). Sem nenhum marcado, o 1.º da lista é o primário.
    # Equipa F4 (v0.1.123, 16 Out 2026): domínios de email cujas pessoas, com o
    # email VERIFICADO por este emissor (`email_verified`), se ligam às fichas da
    # equipa pelo login (`iss`+`sub`). Vazio = este emissor não vale para a
    # equipa (o de sempre; o Entra de empresa vale sem isto, por `tid`+`oid`).
    # Só a Genesis marca (campo interno). Exige `id`.
    team_email_domains: List[str] = Field(default_factory=list)
    # Apps aceites (claim `azp`, ou `appid` nos tokens v1 do Entra). Vazio =
    # qualquer app do emissor com a audience certa (o de sempre).
    allowed_client_ids: List[str] = Field(default_factory=list)
    # v0.1.165 (Finding 38 do genai-core, 12 Nov 2026): os papéis/grupos do Entra que este emissor põe no
    # token só contam (filas, aprovações, Intake, acesso às frentes, Verificação Documental) se ele for um
    # DIRETÓRIO DO CLIENTE: o marcado `primary` (ou o ÚNICO emissor) é-o sempre; outro só com `true` literal
    # (com vários emissores e nenhum `primary`, nenhum conta). Sem isto, o
    # admin de outro tenant de confiança (a Genesis num login com várias organizações) dava a si próprio o
    # app role. As fichas da equipa não dependem disto. Só a Genesis marca (interno).
    client_directory: bool = False

    @field_validator("team_email_domains", mode="before")
    @classmethod
    def _team_domains(cls, v):
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("team_email_domains: esperada uma lista de domínios")
        out: List[str] = []
        for raw in v:
            d = str(raw or "").strip().lower().lstrip("@")
            if not d:
                continue
            if not _EMAIL_DOMAIN_RE.fullmatch(d):
                raise ValueError(f"team_email_domains: domínio inválido {str(raw)[:80]!r}")
            if d not in out:
                out.append(d)
        if len(out) > 20:
            raise ValueError("team_email_domains: no máximo 20 domínios")
        return out

    @field_validator("allowed_client_ids", mode="before")
    @classmethod
    def _client_ids(cls, v):
        if v is None:
            return []
        if not isinstance(v, list):
            raise ValueError("allowed_client_ids: esperada uma lista")
        out: List[str] = []
        for raw in v:
            c = str(raw or "").strip()
            if not c:
                continue
            if not _CLIENT_ID_RE.fullmatch(c):
                raise ValueError(f"allowed_client_ids: valor inválido {c[:80]!r}")
            if c not in out:
                out.append(c)
        if len(out) > 20:
            raise ValueError("allowed_client_ids: no máximo 20")
        return out

    @model_validator(mode="after")
    def _team_needs_id(self):
        if self.team_email_domains and not (self.id or "").strip():
            raise ValueError("um emissor que vale para a equipa (team_email_domains) precisa de um id")
        return self


class ProfileWidgetIdentity(BaseModel):
    """
    Identidade de widget por token assinado (L2). O segredo HMAC vive no Key
    Vault do cliente (`secret_ref`); o genai-core valida assinatura + idade.
    Backend-only — não vai ao runtime-config do FE.
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    secret_ref: str = ""                                    # nome do secret no Key Vault do cliente
    algo: Literal["HS256", "HS384", "HS512"] = "HS256"
    max_age_s: int = Field(default=300, ge=1)               # idade máxima do token (anti-replay)


#: Teto de emissores confiáveis por perfil (v0.1.125, regra 6 das variantes): os
#: 50 tenants do D5 mais os outros emissores (F4), e cabe nos 128 hashes que o
#: fecore guarda (2 por emissor Entra).
MAX_AUTH_PROVIDERS = 64

#: Login com o IdP do cliente (v0.1.176). A MESMA regra no core (`client_config_auth`), no Studio
#: (`runtime_config_auth`) e no fecore (`auth.providers.ts`): cada um volta a validar o que lê.
OIDC_PATH_MAX_CHARS = 200
OIDC_RESOURCE_MAX_CHARS = 512
OIDC_PATH_RE = re.compile(r"/(?:[A-Za-z0-9._~-]+(?:/[A-Za-z0-9._~-]+)*/?)?")
OIDC_RESOURCE_RE = re.compile(r"[\x21-\x7e]{1,512}")


def is_oidc_return_path(value: Any) -> bool:
    """Um caminho de regresso do login OIDC: `/` ou `/seg/seg[/]`, sem `.`/`..` como segmento, nunca `//`."""
    if not isinstance(value, str) or not value or len(value) > OIDC_PATH_MAX_CHARS:
        return False
    if not OIDC_PATH_RE.fullmatch(value):
        return False
    return all(seg not in (".", "..") for seg in value.split("/"))


class ProfileFrontendAuth(BaseModel):
    """
    Autenticação do frontend + identidade (épico multi-IdP, Jun 2026).

    Campos FE (escritos no runtime-config.json da SWA, por cliente):
      - msal: clientId / tenantId / tenantMode / apiScopes / loginType
      - oidc: authority / clientId / scope
    Campos backend (lidos pelo genai-core do PERFIL; NÃO vão ao runtime-config):
      - providers[]      → validação multi-issuer com pinning (L1)
      - widget_identity  → identidade de widget por token assinado (L2)
    """
    model_config = ConfigDict(extra="allow")

    mode: Literal["none", "optional", "required"] = "optional"
    provider: Literal["msal", "oidc"] = "msal"

    # MSAL (Microsoft). "ciam" (v0.1.72) = Microsoft Entra External ID — login
    # para quem não tem conta Microsoft, com o MESMO MSAL e a `authority` do
    # tenant CIAM (https://<tenant>.ciamlogin.com/...); o fecore só o honra com
    # authority *.ciamlogin.com em https.
    tenantMode: Literal["single", "multi", "ciam"] = "single"
    clientId: str = ""
    tenantId: str = ""
    apiScopes: List[str] = Field(default_factory=list)
    loginType: Literal["redirect", "popup"] = "redirect"

    # OIDC genérico (login do FE)
    authority: str = ""                                     # URL do IdP (authority/issuer)
    scope: str = ""                                         # vazio → default seguro no FE

    # Login com o IdP do cliente (L2, v0.1.176, 21 Nov 2026) — só no OIDC, todos públicos (runtime-config e
    # /client-config). `resource`: o identificador da API que o ADFS põe no `aud` do access token (vai no
    # pedido de autorização, de código e de refresh). `redirectPath`/`postLogoutPath`: o caminho, NESTA
    # origem, para onde o IdP devolve depois do login / do logout (vazio = a raiz, o de sempre). Só caminhos
    # (`/x/y`), nunca outro host: o fecore junta-os a `window.location.origin` e repete esta validação.
    resource: str = Field(default="", max_length=OIDC_RESOURCE_MAX_CHARS)
    redirectPath: str = Field(default="", max_length=OIDC_PATH_MAX_CHARS)
    postLogoutPath: str = Field(default="", max_length=OIDC_PATH_MAX_CHARS)

    @field_validator("resource")
    @classmethod
    def _resource_ok(cls, v: str) -> str:
        if v and not OIDC_RESOURCE_RE.fullmatch(v):
            raise ValueError("frontend.auth.resource: só caracteres visíveis, sem espaços")
        return v

    @field_validator("redirectPath", "postLogoutPath")
    @classmethod
    def _path_ok(cls, v: str) -> str:
        if v and not is_oidc_return_path(v):
            raise ValueError("frontend.auth: o caminho de regresso começa por / e é só um caminho nesta origem "
                             "(letras, números, . _ ~ -, sem //, . ou ..)")
        return v

    # Pedir o login a meio da conversa (fase H, 17 Out 2026; declarado na
    # v0.1.125): lido SÓ pelo genai-core (`core/agent/step_up/policy.py`) — com
    # o modo efetivo `optional` e um login que o core valida, o assistente pede
    # para entrar quando a pergunta precisa da conta da pessoa. False = o de sempre.
    stepUp: bool = False

    # Backend — validação de tokens (L1) e identidade de widget (L2).
    # Teto de 64 emissores (v0.1.125, MAX_AUTH_PROVIDERS): o D5 do Studio aceita até
    # 50 tenants, mais os outros emissores; o fecore guarda 128 hashes (2 por emissor Entra).
    providers: List[ProfileAuthProvider] = Field(default_factory=list)
    widget_identity: ProfileWidgetIdentity = Field(default_factory=ProfileWidgetIdentity)

    @model_validator(mode="after")
    def _provider_ids_unique(self):
        """Equipa F4 (v0.1.123): os `id` preenchidos não se repetem — a equipa
        e o `user_id` dos emissores adicionais dependem deles. Vazios continuam
        aceites (perfis antigos), salvo num emissor da equipa."""
        if len(self.providers) > MAX_AUTH_PROVIDERS:
            raise ValueError(f"frontend.auth.providers: no máximo {MAX_AUTH_PROVIDERS} emissores")
        seen = set()
        for p in self.providers:
            pid = (p.id or "").strip()
            if not pid:
                continue
            if pid in seen:
                raise ValueError(f"frontend.auth.providers: id repetido {pid[:80]!r}")
            seen.add(pid)
        return self


class ProfileAccess(BaseModel):
    """
    Quem pode entrar nesta frente (v0.1.72; contrato 42). Aplicado pelo
    genai-core (`core/authz/variant.py`) sobre a identidade VERIFICADA:
      - bloco ausente (None) = sem restrição (comportamento de sempre);
      - presente = só identidade forte (anónimos e convidados nunca entram) que
        cumpra TODAS as listas preenchidas; dentro de cada lista basta um valor;
      - vale no perfil base e em cada variante, cada um com o seu — a variante
        nunca herda o do base.
    """
    model_config = ConfigDict(extra="allow")

    allowedRoles: List[str] = Field(default_factory=list)          # claim `roles` (app roles)
    allowedGroups: List[str] = Field(default_factory=list)         # claim `groups` (overage → recusa)
    allowedEmailDomains: List[str] = Field(default_factory=list)   # só email VERIFICADO / UPN no Entra
    allowedProviders: List[str] = Field(default_factory=list)      # ids dos emissores confiáveis ("tester" = Agent Tester)


class ProfileFrontendCsp(BaseModel):
    """
    Fontes EXTRA da Content-Security-Policy da SWA do cliente. O creator do
    Studio funde estas listas no staticwebapp.config.json no deploy/rollout do
    frontend — sem novo rollout não há efeito em runtime. Formalizado v0.1.43
    (era fantasma em toda a frota).
    """
    model_config = ConfigDict(extra="allow")

    extraScriptSrc: List[str] = Field(default_factory=list)
    extraConnectSrc: List[str] = Field(default_factory=list)
    extraFrameSrc: List[str] = Field(default_factory=list)
    extraImgSrc: List[str] = Field(default_factory=list)
    extraStyleSrc: List[str] = Field(default_factory=list)


class ProfileFrontend(BaseModel):
    """
    Sub-bloco PÚBLICO do profile — consumido pelo endpoint /client-config.
    O backend ignora este nó; só o Angular do utilizador final o lê.
    """
    model_config = ConfigDict(extra="allow")

    branding: ProfileFrontendBranding = Field(default_factory=ProfileFrontendBranding)
    language: ProfileFrontendLanguage = Field(default_factory=ProfileFrontendLanguage)
    # Painel de insights: None quando ausente (não materializa em perfis que
    # não o usam — mesmo padrão do `auth`). Tipado desde Jul 2026; perfis
    # anteriores com a secção via extra="allow" continuam válidos.
    insightsPanel: Optional[ProfileFrontendInsightsPanel] = None
    features: ProfileFrontendFeatures = Field(default_factory=ProfileFrontendFeatures)
    # Personalização do Início do cliente (v0.1.189): textos da página e, por área, nome, descrição, ícone, cor e
    # ordem. Só conta no perfil principal; muda COMO aparece, nunca quem vê (`home_page.py`).
    home: ProfileFrontendHome = Field(default_factory=ProfileFrontendHome)
    widget: ProfileFrontendWidget = Field(default_factory=ProfileFrontendWidget)
    # CSP extra por cliente — aplicada pelo Studio no rollout do FE.
    csp: ProfileFrontendCsp = Field(default_factory=ProfileFrontendCsp)
    # Auth/identidade. Opcional (= None quando ausente) para NÃO materializar um
    # bloco em perfis que caíam no default do environment — retrocompat total.
    auth: Optional[ProfileFrontendAuth] = None
    sttPhraseList: List[str] = Field(default_factory=list)
    sttSilenceTimeoutMs: int = Field(default=3500, ge=0)
    starterPrompts: List[StarterPrompt] = Field(default_factory=list)
    ttsPhoneticMap: Dict[str, str] = Field(default_factory=dict)
    ttsVoiceMap: Dict[str, str] = Field(default_factory=lambda: {
        "pt": "pt-PT-RaquelNeural",
        "en": "en-US-Ava:DragonHDLatestNeural",
        "es": "es-ES-ElviraNeural",
    })

    @field_validator("ttsVoiceMap")
    @classmethod
    def _tts_voice_map_sao_vozes(cls, v):
        # Os valores entram no SSML do core e do fecore (voice_names.py, v0.1.159).
        from genesis_profile_schema.voice_names import check_voice_map
        return check_voice_map(v)
    # Lista de modelos do LLM picker — só relevante quando enableLlmSelector=true.
    # Alimentada no editor pelos modelos realmente deployed no OpenAI do cliente.
    llmModels: List[str] = Field(default_factory=list)
    # O modelo com que o chat ABRE no picker (um dos ids `provider:model:mode` de
    # `llmModels`; vem antes do modelo do /config desde 7 Dez 2026 — vazio = esse,
    # se estiver na lista, senão o primeiro). Lido pelo fecore desde sempre e só
    # declarado na v0.1.169 — até lá saía pelo `BROWSER_READS_OUTSIDE_SCHEMA`
    # do core (`client_config_public.py`).
    llmDefaultId: str = ""
    aiDisclosure: ProfileAiDisclosure = Field(default_factory=ProfileAiDisclosure)
    # Título de boas-vindas do empty-state — mapa i18n {lang:texto}.
    welcomeMessage: I18nMap = Field(default_factory=dict)
    welcomeMessageSize: str = ""   # tamanho da fonte do título de boas-vindas (ex.: "1.5rem")
    # Tamanho do título em viewports ≤640px do fecore (no widget, o viewport é
    # o IFRAME — 420px em desktop, pelo que este valor também manda aí).
    # Vazio → herda welcomeMessageSize; sem nenhum, o CSS degrada 28px→22px.
    welcomeMessageSizeMobile: str = ""
    welcomeSubtitle: I18nMap = Field(default_factory=dict)   # subtítulo de apresentação abaixo do título (markdown, multilingue)
    legalNotice: I18nMap = Field(default_factory=dict)   # aviso legal recolhível no ecrã inicial (markdown, multilingue)
    # Política de privacidade DO CLIENTE (GDPR) — substitui o placeholder
    # genérico do modal de login. Precedência no FE: privacyPolicyUrl (abre
    # nova aba) → privacyPolicyI18n (markdown no modal) → texto default.
    privacyPolicyUrl: str = ""                            # URL da política do cliente (recomendado)
    privacyPolicyI18n: I18nMap = Field(default_factory=dict)  # alternativa: texto markdown multilingue no modal
    # Partilha de conversas: expiries (dias) oferecidos no modal e o default
    # pré-selecionado. O fecore lê do /client-config com fallback ao
    # environment. Formalizados v0.1.43 (eram fantasmas em toda a frota, com
    # exatamente estes valores).
    # Tecto 30 (v0.1.54): NÃO é uma redução — é o limite que o core sempre
    # aplicou (`MAX_EXPIRY_DAYS` em core/handlers/shared.py, com um segundo
    # clamp em shares_store). Sem ele o schema aceitava 999999, o modal
    # oferecia esse prazo ao utilizador e o servidor entregava 30 dias em
    # silêncio: o contrato mentia. Para prazos maiores sobe-se primeiro o
    # MAX_EXPIRY_DAYS do core e só depois este `le`.
    shareExpiryOptionsDays: List[Annotated[int, Field(ge=1, le=30)]] = Field(
        default_factory=lambda: [7, 30],
        max_length=30,
    )
    shareDefaultExpiryDays: int = Field(default=7, ge=1, le=30)
    # Prazo (dias) dos dados de ANÓNIMOS guardados no browser (security-audit
    # fecore T2, 13 Nov 2026): conversas locais e chaves de acesso sem login
    # (segredo do browser, chaves dos espaços de CVs/Reuniões). O fecore apaga
    # o que está parado há mais do que isto; o id de convidado e os ponteiros só
    # saem no botão «Limpar este dispositivo». None = 30 dias (o valor por omissão vive no fecore:
    # um campo opcional novo chega como null aos blobs já gravados). Só o
    # browser: o que o servidor guarda segue `compliance.retention`. Quem tem
    # login ou identidade do portal (widget) não é afetado. Tecto 365: acima
    # disso deixa de ser um prazo.
    # StrictInt (revisão da junção, 13 Nov 2026, X13): `true` ou "30" não passam por 1 ou 30 em silêncio.
    anonymousDataRetentionDays: Optional[StrictInt] = Field(default=None, ge=1, le=365)
    # Género gramatical do assistente: labels fixas do FE e, desde v0.1.95, a
    # forma como o core fala de si (prompt do chat e da voz).
    assistantGender: Literal["feminine", "masculine", "neutral"] = "masculine"


# ─────────────────────────────────────────────────────────────────────────────
# Compliance — EU AI Act (metadata de conformidade por deployment)
# ─────────────────────────────────────────────────────────────────────────────

class ProfileComplianceClassification(BaseModel):
    """
    Classificação de risco EU AI Act por deployment (Anexo III).

    Preenchida pela checklist do Console (tab Conformidade). O default
    `unclassified` torna visível no Dashboard o trabalho por fazer.
    `annex_iii_answers` guarda as respostas (área → bool) para auditoria
    e comparação em re-avaliações.
    """
    model_config = ConfigDict(extra="allow")

    risk_level: Literal["minimal", "limited", "high", "unclassified"] = "unclassified"
    justification: str = ""          # justificação humana (auto-gerada + editável)
    annex_iii_answers: Dict[str, bool] = Field(default_factory=dict)
    classified_by: str = ""          # quem classificou (nome/email)
    # `format` no JSON Schema (gaibo deriva o controlo); validação intacta.
    classified_at: str = Field(default="", json_schema_extra={"format": "date-time"})
    reviewed_by_legal: bool = False  # jurista validou (opcional; não bloqueia `limited`)
    legal_review_date: str = Field(default="", json_schema_extra={"format": "date"})
    legal_reviewer: str = ""
    # re-avaliar anualmente / em mudança de uso
    next_review_due: str = Field(default="", json_schema_extra={"format": "date"})


class ProfileComplianceHighRisk(BaseModel):
    """
    Obrigações extra SÓ para deployments high-risk (Arts. 11/12/14/73). A lei pede-as
    preenchidas antes de produção; o Studio NÃO trava a promoção sem elas (decisão do Bruno,
    8 Dez 2026: só os textos). Têm efeito no genai-core: `enabled` conta como alto risco mesmo
    sem o `risk_level` (`action_ledger.is_high_risk`, `core/agent/compliance_context.py`) e, em
    alto risco, o core força o registo das ações (audit_log e `actionLedger`, que fica sempre
    ligado e sem o qual a ação não corre), carimba o `audit_log` com o nível e, se preenchidos,
    `log_retention_days` e `human_oversight_contact`, e usa `log_retention_days` como prazo do
    Registo de ações (180–3650).
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    log_retention_days: int = Field(default=365, ge=180)  # Art. 12 — mínimo legal 6 meses
    human_oversight_contact: str = ""    # Art. 14 — responsável humano designado
    oversight_procedure_url: str = ""    # link p/ procedimento interno
    serious_incident_contact: str = ""   # Art. 73 — reporting de incidentes graves


from genesis_profile_schema.conversation_retention import (  # noqa: E402
    DEFAULT_ANONYMOUS_DAYS as _RET_DEFAULT_ANON, DEFAULT_AUTHENTICATED_DAYS as _RET_DEFAULT_AUTH,
)


class ProfileComplianceRetention(BaseModel):
    """
    Retenção das conversas (RGPD Art. 5(1)(e)) — em dias.

    v0.1.194 (R9 do parecer jurídico de 2 Dez 2026, opção A do Bruno): um 0
    deixa de querer dizer «sem expiração» por si só. Só há «nunca» quando o
    responsável o escolhe de forma consciente, com `conversations_<classe>_never`
    = true (o prazo em dias é então ignorado). Um 0 SEM essa escolha é o default
    antigo gravado pelo save e lê-se como `LEGACY_ZERO_AUTHENTICATED_DAYS` (365)
    nos autenticados e como o default (180) nos anónimos
    (`conversation_retention.effective_conversation_retention`; contrato em
    CONTRATOS_ENTRE_REPOS.md).
    Clientes novos: 180 nas duas classes.

    É o ÚNICO sub-bloco de `compliance` com efeito funcional: o genai-core
    escreve o `ttl` de cada documento de conversa e de mensagem a partir daqui
    (v0.1.55, Set 2026). Antes a retenção era o default do container Cosmos
    fixado no provisioning (10 ou 180 dias), igual para todos e invisível.
    O prazo da conversa conta a partir do último turno; o de cada mensagem
    a partir de quando foi escrita.
    """
    model_config = ConfigDict(extra="allow")

    # v0.1.105 (decisão de 12 Out 2026): 90 → 180 dias em toda a frota, para
    # monitorização e melhoria do serviço. Os perfis já gravados têm o valor
    # explícito (o save grava os defaults) — mudam perfil a perfil.
    conversations_anonymous_days: int = Field(default=_RET_DEFAULT_ANON, ge=0)
    # v0.1.194: 0 → 180 (R9). O 0 gravado nos perfis antigos lê-se como 365.
    conversations_authenticated_days: int = Field(default=_RET_DEFAULT_AUTH, ge=0)
    # v0.1.194: «guardar para sempre» só por escolha consciente (o Studio avisa
    # que é difícil de justificar perante o RGPD). StrictBool: um "true" em
    # texto nunca liga isto por engano.
    conversations_anonymous_never: StrictBool = False
    conversations_authenticated_never: StrictBool = False
    # v0.1.68 (22 Set 2026): no fim do prazo, apagar só as PALAVRAS e guardar
    # os NÚMEROS (custo, tokens, flags de qualidade), em vez de o Cosmos apagar
    # o documento inteiro e levar o custo com ele. Ligado: o `ttl` ganha uma
    # margem de rede (30 dias) e a rotina de retenção que o Studio corre à
    # noite redige o conteúdo no fim do prazo. Desligado (default): tudo
    # exatamente como antes. Opt-in por cliente de propósito — liga-se num
    # cliente, verifica-se, e só depois na frota.
    redact_on_expiry: bool = False
    # v0.1.194 (2 Dez 2026, parecer R6): prazo do RASTO INTERNO — o registo de trabalho dos colaboradores (quem
    # fez, o quê, porquê, quem aprovou), contado de cada evento. None = o de omissão do tipo de responsável
    # (`compliance.subject_regime.controller_type`: 1095 privado, 1825 público). Ver `subject_regime.py`.
    internal_audit_days: Optional[int] = Field(default=None, ge=MIN_INTERNAL_AUDIT_DAYS, le=MAX_INTERNAL_AUDIT_DAYS)


#: Resultado da avaliação de materialidade de uma variação (nota jurídica de
#: 22 Set 2026, §12.3). "" = ainda não avaliada.
VariationMateriality = Literal[
    "", "no_material_change", "material_reassessment_required", "classification_changed",
]

#: Controlos regulatórios que uma variação pode afetar (§12.5) — checklist de
#: impacto, não obrigação de os ter todos.
VariationControl = Literal[
    "ai_act_classification", "intended_purpose", "art50_transparency",
    "prohibited_practices", "high_risk_assessment", "gdpr_purposes",
    "personal_data_categories", "retention", "subprocessors_transfers",
    "dpia", "contractual_docs", "technical_docs",
]

#: O que obriga a voltar a avaliar a variação (§12.8) — preferível a só uma data.
VariationTrigger = Literal[
    "intended_purpose_change", "model_change", "sdk_api_change",
    "new_personal_data_category", "new_subprocessor", "region_change",
    "new_feature", "regulatory_change",
]


class ProfileComplianceVariationAction(BaseModel):
    """Uma medida ou condição resultante da avaliação (§12.7), com dono e
    estado — "atualizar o aviso do Art. 50 antes de produção", "acrescentar o
    fornecedor ao registo de subprocessadores"."""
    model_config = ConfigDict(extra="allow")

    action: str = ""
    owner: str = ""
    done: bool = False


class ProfileComplianceDataSubjectRights(BaseModel):
    """Quem é o responsável pelo tratamento e por onde se lhe pedem os direitos
    (v0.1.68, 22 Set 2026 — nota jurídica sobre "apagar os meus dados", §10).

    Quando um titular diz ao assistente "apaga os meus dados", a resposta
    identifica este responsável e dá este canal — em vez de "contacte o
    operador", que a nota desaconselha expressamente. São factos do CLIENTE
    (é ele o responsável; a Genesis é subcontratante), por isso editáveis por
    ele.

    Consumidor: `core/compliance/data_subject_rights.py`. Sem nome, o core usa
    `identity.company_name` — EXCETO o default do schema ("Genesis Digital
    Solutions"), que apresentaria a Genesis como responsável. Sem canal, usa
    `frontend.privacyPolicyUrl`. O core só aceita um canal com forma de email
    ou de URL https; outra coisa conta como ausente (o valor aparece dentro
    de uma resposta renderizada como markdown).
    """
    model_config = ConfigDict(extra="allow")

    controller_name: str = ""     # ex.: "Câmara Municipal de Exemplo"
    request_channel: str = ""     # email ou URL https para pedidos de titulares
    dpo_contact: str = ""         # email ou URL https do encarregado de proteção de dados (opcional)


#: Resultado da triagem de UMA área do art. 5.º (práticas proibidas).
Art5AreaResult = Literal["not_identified", "identified"]


#: Países de utilização do Statement: UE/EEE (ISO 3166-1 alfa-2) + "other".
StatementTerritory = Literal[
    "AT", "BE", "BG", "HR", "CY", "CZ", "DK", "EE", "FI", "FR", "DE", "GR", "HU", "IE",
    "IT", "LV", "LT", "LU", "MT", "NL", "PL", "PT", "RO", "SK", "SI", "ES", "SE",
    "IS", "LI", "NO", "other",
]


class ProfileComplianceArt5Screening(BaseModel):
    """Triagem das práticas proibidas do art. 5.º do AI Act (19 Out 2026 —
    modelo do «AI Act Alignment and Transparency Statement» do jurídico, §6).

    Sem `screened_at` e as seis áreas respondidas, o Statement trata a triagem
    como por fazer. `screened_at`/`reviewer` são de quem aceita a triagem (o
    Studio carimba com o MSAL) — nunca preenchidos pela IA."""
    model_config = ConfigDict(extra="allow")

    screened_at: str = Field(default="", json_schema_extra={"format": "date"})
    reviewer: str = ""
    # manipulation, vulnerabilities, social_scoring, biometric,
    # emotion_recognition, other → not_identified | identified
    areas: Dict[str, Art5AreaResult] = Field(default_factory=dict)
    notes: str = ""


class ProfileComplianceStatement(BaseModel):
    """Factos do deployment para o «AI Act Alignment and Transparency
    Statement» (19 Out 2026). Metadata pura — nada no data plane o lê; o
    Studio gera o documento (`compliance_statement/` do Studio). INTERNO: não
    aparece no backoffice do cliente. Todos com default vazio (nunca
    Optional: um `null` gravado no blob não pode recusar o perfil).

    Os textos são `I18nMap` ({"pt": …, "en": …}): o documento sai em PT e em
    EN e cada um usa a sua língua (decisão do Bruno, 19 Out 2026)."""
    model_config = ConfigDict(extra="allow")

    intended_purpose: I18nMap = Field(default_factory=dict)        # §3.1
    intended_users: I18nMap = Field(default_factory=dict)          # §3.2
    affected_persons: I18nMap = Field(default_factory=dict)        # §3.3
    # §2.1 — países de utilização (ISO 3166-1 alfa-2 da UE/EEE, ou "other").
    territory: List[StatementTerritory] = Field(default_factory=list)
    out_of_scope_uses: List[I18nMap] = Field(default_factory=list)  # §3.4 — além dos três de fábrica
    # §8.5 — relevância do art. 50.º, n.º 4 (deepfakes / texto de interesse
    # público). "" = derivado pelo Studio (geração de imagem → depende do uso).
    art50_4_relevance: Literal["", "no", "yes", "depends_on_use"] = ""
    oversight_notes: I18nMap = Field(default_factory=dict)         # §9
    deployment_limitations: I18nMap = Field(default_factory=dict)  # §10
    deployer_instructions_ref: str = ""  # §10 — referência de documento (não se traduz)
    dpa_ref: str = ""                    # §11 — referência do DPA deste cliente
    art5_screening: ProfileComplianceArt5Screening = Field(
        default_factory=ProfileComplianceArt5Screening)


class ProfileComplianceConfigVariation(BaseModel):
    """
    Registo de UMA variação material de configuração do deployment
    (v0.1.65, 17 Set 2026 — nota jurídica complementar de 14 Set 2026).

    PORQUÊ EXISTE: ativar num cliente uma capacidade que os outros não têm
    (hoje: a consulta analítica sobre dados tabulares) **não** faz dele um AI
    system distinto nem uma nova colocação no mercado — a arquitetura, o
    núcleo e a finalidade informativa mantêm-se, e a capacidade pertence ao
    catálogo comum. Mas é materialmente mais do que uma mudança de conteúdo:
    muda o tipo de tarefas que o deployment executa. O parecer exige, por
    isso, registo próprio por variação, com os elementos abaixo — é o que
    permite defender a continuidade do sistema em auditoria, em vez de a
    afirmar.

    Cada entrada é um facto datado e NÃO se reescreve: uma capacidade que
    mude de finalidade ganha entrada nova. O bloco é metadata pura — nada no
    data plane o lê — e entra na documentação Anexo IV gerada.
    """
    model_config = ConfigDict(extra="allow")

    capability: str = ""             # qual a capacidade adicional ativada
    # `format` no JSON Schema (o gaibo/Studio derivam o date picker).
    activated_at: str = Field(default="", json_schema_extra={"format": "date"})
    purpose: str = ""                # finalidade CONCRETA da capacidade neste cliente
    changes_intended_purpose: bool = False      # altera a intended purpose documentada?
    changes_risk_classification: bool = False   # altera a classificação/enquadramento?
    new_models_or_data: str = ""     # modelos, componentes ou categorias de dados novos
    reviewed_by: str = ""            # quem fez a revisão (nome/email)
    reviewed_at: str = Field(default="", json_schema_extra={"format": "date"})
    notes: str = ""                  # contexto livre para o dossier

    # v0.1.68 (22 Set 2026) — campos jurídicos da nota de 22 Set (§12-13).
    # O objetivo é preservar a LÓGICA da decisão sem transformar cada
    # alteração técnica num processo pesado: quase todos são opcionais.
    config_version_assessed: str = ""   # versão do perfil sobre a qual recaiu a avaliação (o Studio preenche)
    change_ref: str = ""                # ticket / referência da alteração técnica (o Studio gera se vazio)
    materiality: VariationMateriality = ""
    legal_rationale: str = ""           # fundamentação curta ("capacidade do catálogo comum; sem mudança de finalidade")
    controls_impacted: List[VariationControl] = Field(default_factory=list)
    evidence_refs: List[str] = Field(default_factory=list)   # links / referências (docs, testes, nota jurídica)
    required_actions: List[ProfileComplianceVariationAction] = Field(default_factory=list)
    reassessment_triggers: List[VariationTrigger] = Field(default_factory=list)
    reassessment_notes: str = ""


class ProfileCompliance(BaseModel):
    """
    Bloco de conformidade EU AI Act — metadata sem efeito funcional no data
    plane (v1), com UMA exceção: `retention` (RGPD), que o genai-core aplica
    aos documentos das conversas. Fonte de verdade para o badge ⚖️ do
    Dashboard, a tab Conformidade do editor e o gerador de documentação
    Anexo IV.
    """
    model_config = ConfigDict(extra="allow")

    classification: ProfileComplianceClassification = Field(default_factory=ProfileComplianceClassification)
    high_risk: ProfileComplianceHighRisk = Field(default_factory=ProfileComplianceHighRisk)
    retention: ProfileComplianceRetention = Field(default_factory=ProfileComplianceRetention)
    # Transparência Art. 50 — responsabilidade do conteúdo indexado é do
    # deployer (cliente), formalizada por cláusula contratual.
    deployer_content_responsibility: bool = True
    annex_iv_doc_url: str = ""        # link p/ documentação técnica gerada (blob)
    # ISO datetime da última geração; `format` para a UI, validação intacta.
    annex_iv_generated_at: str = Field(default="", json_schema_extra={"format": "date-time"})
    # v0.1.45 (28 Ago 2026, pack AI Act): identificação estruturada do
    # deployment para a análise por deployment que o baseline jurídico exige
    # (setor do cliente + caso de uso concreto). Texto livre curto, opcionais
    # — perfis existentes validam sem alteração; entram no Anexo IV gerado.
    sector: str = ""                  # setor do cliente (ex.: "imobiliária", "utilities")
    use_case: str = ""                # caso de uso concreto (ex.: "FAQ + captação de leads no site público")
    # v0.1.65 (17 Set 2026): variações materiais de configuração deste
    # deployment face à configuração comum da frota — ver a docstring de
    # ProfileComplianceConfigVariation. Lista vazia = deployment alinhado com
    # o comum, que é o caso da esmagadora maioria da frota.
    config_variations: List[ProfileComplianceConfigVariation] = Field(default_factory=list)
    # v0.1.68: responsável pelo tratamento e canal para pedidos de titulares.
    data_subject_rights: ProfileComplianceDataSubjectRights = Field(
        default_factory=ProfileComplianceDataSubjectRights)
    # 19 Out 2026 (v0.1.128): factos do AI Act Statement por deployment.
    statement: ProfileComplianceStatement = Field(default_factory=ProfileComplianceStatement)
    # v0.1.194 (2 Dez 2026): regime dos titulares por fonte de identidade (externo/interno/misto) e tipo de
    # responsável (privado/público). None = tudo externo, como sempre. Ver `subject_regime.py`.
    subject_regime: Optional[ProfileSubjectRegime] = None
    # 3 Dez 2026: registo de que um COLABORADOR apagou conversas (só o ato, nunca o texto). None = LIGADO por
    # omissão, sem a informação aos trabalhadores (o Studio avisa). Ver `deletion_trail.py`.
    deletion_trail: Optional[ProfileDeletionTrail] = None
    # v0.1.217 (17 Dez 2026, passo 13B — catálogo de agentes): quem responde pelos agentes DESTA frente, do lado do
    # cliente (nome, função, contacto opcional). Só sai no dump com valor. Ver `agent_owner.py`.
    agent_owner: Optional[ProfileAgentOwner] = None

    @model_serializer(mode="wrap")
    def _responsavel_so_com_valor(self, handler):
        dados = handler(self)
        if isinstance(dados, dict) and dados.get("agent_owner") is None:
            dados.pop("agent_owner", None)
        return dados


# ═════════════════════════════════════════════════════════════════════════════
# Atendimento / Casos (v0.1.32, Jul 2026) — voz, contactos, ingest e filas de
# revisão genéricas. TODOS extra="allow" e opcionais: um perfil existente
# valida sem alteração — o typing é um SUPERSET permissivo. As listas
# da fila default a None (não []) DE PROPÓSITO: é assim que o caminho LEGADO
# continua exato (spec_for_queue só ativa a máquina custom com states E actions
# presentes; ausentes/None ⇒ máquina embutida intocada).
# ─────────────────────────────────────────────────────────────────────────────

class ProfileVoiceTranscription(BaseModel):
    """Transcrição das conversas por voz NO WIDGET com o motor GPT-Live
    (`voice.web.engine = "live"`) e, desde a v0.1.78, das CHAMADAS (só o
    assistente, `phone` — ver o campo). **OFF por defeito** — é gravação de dados
    pessoais (RGPD): exige base legal e menção no DPA e na política de
    privacidade do cliente; o visitante vê o aviso «esta conversa é
    transcrita» no modo voz.

    Consumidor (v0.1.68, 22 Set 2026): `core/handlers/live_web.py` do
    genai-core — o browser envia as linhas (papel, texto, instante) só quando
    `enabled` é verdadeiro (o `/client-config` autoriza-o), e o core grava-as
    na conversa `voice:live:<sessão>`, ao lado dos turnos delegados ao
    agente, com o TTL das conversas do perfil (`compliance.retention.*`) ou
    `retention_days` quando definido. Com o toggle desligado nada sai do
    browser além do usage. Desenho: `codigo/CONTEXT_PACK_voz_gpt_live_B.md` §5.7.

    HISTÓRICO: nasceu RESERVADO na v0.1.32 (Jul 2026) e ficou sem consumidor
    até esta versão; entre v0.1.61 e v0.1.67 os três caminhos eram `internal`
    exactamente para nenhum cliente ver um campo de retenção de transcrições
    que não existiam (crença que podia entrar num DPA). `model` nunca teve
    consumidor (no GPT-Live as transcrições vêm da própria sessão) e está
    DEPRECADO desde a v0.1.149.
    """
    model_config = ConfigDict(extra="allow", protected_namespaces=())
    enabled: bool = False
    # None = a retenção das conversas do perfil (compliance.retention.*).
    # SEM `ge=1`: o campo foi editável no GAIBO até à v0.1.61 (que ainda tem pin
    # antigo) e pode haver perfis com 0 gravado. Um validador que recusasse o 0
    # faria o core responder 422 a QUALQUER gravação desse perfil, de qualquer
    # tab, até alguém o corrigir à mão — sem proteger ninguém (regra do
    # CAPACIDADES). Em vez disso normaliza-se: 0, negativo, vazio ou lixo → None.
    retention_days: Optional[int] = None
    # ⚠️ DEPRECADO (v0.1.149, 4 Nov 2026) — sem consumidor desde que nasceu
    # (v0.1.32). No GPT-Live a transcrição vem da própria sessão; a fase 2 do
    # telefone (o que o CHAMADOR diz), se vier, desenha o seu campo com o
    # consumidor ao lado. Mantido por retrocompat; `internal` em exposure.py.
    model: Optional[str] = Field(default=None, json_schema_extra={"deprecated": True})
    # v0.1.78 (1 Out 2026, fase 1 da transcrição das chamadas): guarda o que o
    # ASSISTENTE disse em cada chamada telefónica, na conversa
    # `voice:<call_id>` (a mesma das consultas ao agente), com a mesma `retention_days`. Interruptor
    # PRÓPRIO, separado do `enabled` (que é do site): ligar um nunca liga o
    # outro — cada canal tem o seu aviso e a sua menção no DPA. OFF por
    # defeito. Consumidor: genai-core `voice/phone_transcript.py`. O que o
    # CHAMADOR diz fica para a fase 2 (consentimento + deployment de
    # transcrição) e não é ligado por este campo.
    phone: bool = False
    # v0.1.169 (14 Nov 2026, pack da gravação, fase 1): transcrever também o
    # MUNÍCIPE ao telefone — liga a transcrição COMPLETA (com o assistente),
    # exige a prova e o aviso (`voice.capture_consent`/`capture_notice`,
    # validador em `ProfileVoice`) e um deployment de transcrição
    # (`caller_model`, ex.: `gpt-4o-transcribe`). Consumidor: genai-core
    # `voice/capture_gate.py`. OFF por defeito.
    caller: bool = False
    caller_model: Optional[str] = None
    # v0.1.177 (24 Nov 2026, decisão do Bruno): chamadas SEM a autorização do
    # cliente (sem prova, ou com a captura bloqueada) guardam a transcrição
    # FILTRADA — as duas partes, com nomes, moradas e números tapados antes de
    # gravar (modelo interno do cliente + regras em código; se o filtro falhar
    # não se guarda texto). Com a autorização vale a transcrição completa e
    # este campo não conta. O munícipe só entra com `caller_model`. Sem prova
    # nem aviso próprios (como o chat). OFF por defeito: liga-se cliente a
    # cliente (nos com GAIBO só depois do G-2/G-3). Consumidor: genai-core
    # `voice/capture_gate.py` + `voice/filtered_transcript/`.
    filtered: bool = False

    @field_validator("caller_model", mode="before")
    @classmethod
    def _caller_model_shape(cls, v):
        # Nome de deployment ou nada — nunca recusa (o core trata vazio como «falta o modelo»).
        from genesis_profile_schema.voice_capture import DEPLOYMENT_RE
        if isinstance(v, str) and DEPLOYMENT_RE.fullmatch(v.strip()):
            return v.strip()
        return None

    @field_validator("retention_days", mode="before")
    @classmethod
    def _retention_days_or_none(cls, v):
        if v is None or v == "" or isinstance(v, bool):
            return None
        try:
            n = int(v)
        except (TypeError, ValueError):
            return None
        return n if n >= 1 else None


class ProfileVoiceWeb(BaseModel):
    """Canal de voz realtime NO BROWSER (par do frontend.features.voiceMode,
    que só controla a UI). Partilha deployment/voz do bloco voice — o backend
    exige enabled=true E voice.deployment definido. Formalizado v0.1.43
    (era fantasma).

    v0.1.68 (22 Set 2026, caminho B do parecer Astra): `engine` escolhe o
    MOTOR do widget — `realtime` (o de sempre: token efémero, WebRTC directo,
    `voice.deployment`) ou `live` (GPT-Live full-duplex: o core cria a sessão
    com `live_deployment`, delegação `client` para a ponte do agente; só
    widget — o telefone continua no Realtime). Default `realtime`: zero
    regressão na frota. `live` sem `live_deployment` = o core recusa e cai no
    Realtime (fallback automático, decisão do Bruno). Consumidor:
    `core/handlers/live_web.py` do genai-core; o Studio cria o deployment
    `gpt-live-1` quando o motor é `live`."""
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    engine: Literal["realtime", "live"] = "realtime"
    live_deployment: str = ""       # ex.: gpt-live-1 (GlobalStandard; só Sweden/France Central, East US 2)


class ProfileVoiceTransferTarget(BaseModel):
    """Um destino de transferência por assunto ou serviço (v0.1.107, 13 Out
    2026). Com 2+ destinos válidos a tool `transferir_atendimento` ganha o
    parâmetro `destino` (um `id` desta lista, nunca o número) e o modelo escolhe
    pelo assunto. As regras (forma do `id`, número, limites) vivem em
    `transfer_target.voice_transfer_targets` — nunca validadas aqui (um valor
    mau não pode impedir o perfil de carregar; só tira esse destino)."""
    model_config = ConfigDict(extra="allow")

    id: str = ""            # slug: a-z, 0-9, _ e -; até 32 — o que o modelo escolhe
    label: str = ""         # nome curto (ex.: «Faturação»)
    description: str = ""   # o assunto: quando transferir para aqui (vai ao modelo)
    number: str = ""        # telefone, as mesmas regras de `transfer_number`
    default: bool = False   # o destino quando não há escolha (abertura falhada)


class ProfileVoiceAgent(BaseModel):
    """Ponte voz → agente completo (v0.1.64, Set 2026 — Bloco D do parecer
    Astra). Quando ligada, a sessão realtime (telefone e widget) ganha a tool
    `consultar_agente`: entrega a pergunta a um turno completo do core (MCP,
    tabular, memória, guards de grounding, gate de confirmação) e lê a
    resposta em voz. OFF por default — sem isto a voz continua a correr só as
    tools directas (pesquisa na KB, tickets).

    `mode` = o mesmo vocabulário de `runtime.agent_mode` (o core traduz em
    `reasoning_effort`); `fast` por default porque na voz a latência é
    silêncio ao telefone. `timeout_s` e `max_speech_chars` são tectos
    internos: o primeiro é quanto a voz espera pelo core antes de devolver
    uma resposta FALÁVEL de espera (nunca silêncio), o segundo é o tamanho da
    resposta convertida para fala. Nunca reduzir abaixo dos pisos declarados
    aqui — um turno do core em `balanced` demora até 20 s medidos."""
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    mode: Literal["fast", "balanced", "thinking", "max", "auto"] = "fast"
    timeout_s: int = Field(default=30, ge=10)
    max_speech_chars: int = Field(default=900, ge=300)
    # v0.1.118 (15 Out 2026): em clientes com login obrigatório
    # (`frontend.auth.mode = required`) o telefone não tem login e o
    # `/completions` recusava-o (401 → «não consigo consultar»). Ligado, a
    # ponte do TELEFONE entra com a chave interna de serviço e quem liga é
    # SEMPRE anónimo (nunca a identidade de um utilizador): vê o que um
    # anónimo veria. Desligado por omissão — é abrir a KB de um bot
    # fechado a quem liga, decisão consciente por cliente.
    phone_when_login_required: bool = False


from genesis_profile_schema.voice_capture import (  # noqa: E402
    ProfileVoiceCaptureConsent, ProfileVoiceRecording, consent_problem, notice_problem,
)


class ProfileVoiceCapture(BaseModel):
    """Captura de dados COM CONSENTIMENTO na voz (v0.1.112, 14 Out 2026).
    **OFF por defeito.** Os campos, a base legal e a finalidade são os do chat
    (`tools.config.record_contact_details`) — não há duas verdades.

    Sem isto, um turno de voz NUNCA dá consentimento: a mensagem que chega ao
    agente pela ponte é a frase do modelo da voz, não a do visitante (o
    genai-core recusa-a desde 14 Out 2026). Com isto ligado, só no widget com
    o motor GPT-Live (o core recebe as palavras do visitante): a pergunta de
    autorização é dita palavra por palavra, o «sim» só vale se a fala do
    assistente imediatamente antes a contiver, e a prova fica no registo.
    Telefone e widget Realtime: por fazer. Bases legais sem consentimento já
    gravavam pela voz e continuam iguais. Antes de dados reais: validação
    jurídica da pergunta falada."""
    model_config = ConfigDict(extra="allow")

    enabled: bool = False


class ProfileVoice(BaseModel):
    """Canal de voz telefónico (Realtime). Comportamento por cliente; os
    segredos (VOICE-OPENAI-ENDPOINT/API-KEY/WEBHOOK-SECRET) vivem no Key Vault,
    NUNCA aqui. OFF por default."""
    model_config = ConfigDict(extra="allow",
                              json_schema_extra={"requires_field": "reviewQueues"})
    enabled: bool = False
    deployment: str = ""          # ex.: gpt-realtime-2.1-mini
    voice: str = "marin"
    # Voz do TELEFONE (v0.1.224, 23 Dez 2026): uma voz da Azure Speech (`pt-PT-RaquelNeural`). A `voice`
    # acima é a do site: as duas não se trocam (nenhuma serve no canal da outra). Vazio = a predefinida
    # do core. Um nome fora da forma é ignorado pelo core, nunca impede a chamada nem o perfil.
    phone_voice: str = ""
    language: str = "pt-PT"
    # Saudação da primeira fala. Desde a v0.1.66 (22 Set 2026) aceita o mapa
    # i18n `{lang: texto}` como `welcomeMessage` — a sessão de voz do widget
    # passou a falar a língua seleccionada no frontend, e uma saudação numa
    # língua só saía colada à divulgação de IA noutra. A `str` continua válida
    # e é lida como estando na língua de `voice.language` (é o que toda a
    # frota tem hoje). O core NUNCA cai para outra língua: sem saudação na
    # língua da sessão diz só a divulgação de IA, nessa língua.
    greeting: Union[str, I18nMap] = ""
    instructions: str = ""
    # Fila onde a voz regista pedidos (reviewQueues.<queue>). v0.1.105: vazio
    # por omissão = voz SEM fila (só atende e responde); antes era "tickets", e
    # o save gravava-o em todos os perfis, com ou sem voz (15 de 15 na frota a
    # 13 Out 2026). Os perfis gravados têm o valor explícito e não mudam.
    queue: str = ""
    # Categorias sugeridas ao modelo ao registar um pedido. Mesmo conceito e
    # mesmo nome da tool de fila do chat
    # (`tools.config.create_ticket.category_hints`). Só entram no prompt de voz
    # quando a fila existe; o operador declara-as aqui em vez de as escrever no
    # texto livre de `instructions` — e o modelo deixa de as inventar.
    # Formalizado v0.1.49 (Ago 2026).
    category_hints: List[str] = Field(default_factory=list)
    # Transferência para humano (SIP REFER). v0.1.106 (13 Out 2026): o número
    # do cliente aceita só telefone (E.164 ou extensão); destinos SIP vivem em
    # `transfer_sip_uri`, interno (só o Studio o escreve) e, quando válido,
    # ganha ao número. As regras são as de `transfer_target.py` — nunca
    # validadas aqui (um valor mau não pode impedir o perfil de carregar).
    transfer_number: str = ""
    transfer_sip_uri: str = ""
    # Vários destinos (v0.1.107). Com pelo menos um válido, substituem
    # `transfer_number`/`transfer_sip_uri`. O SIP de cada destino vive à parte,
    # em `transfer_sip_uris` (`{id: "sip:…"}`, interno — só o Studio o
    # escreve), pela mesma razão do `transfer_sip_uri`.
    transfer_targets: List[ProfileVoiceTransferTarget] = Field(default_factory=list)
    transfer_sip_uris: Dict[str, str] = Field(default_factory=dict)
    # Resumo da chamada transferida (v0.1.110, 14 Out 2026): quando a voz passa
    # a chamada a uma pessoa, o resumo que o assistente escreveu (quem liga, o
    # que quer, o que já foi tentado) vai por email para estes endereços — além
    # do pedido na fila da voz (`queue`), quando a há. Vazio = sem email. Lista
    # vazia por omissão (nunca Optional: um null no blob era «sem resposta»).
    transfer_summary_emails: List[str] = Field(default_factory=list)
    # Registar cada chamada transferida como pedido na fila da voz (`queue`),
    # com o resumo. DESLIGADO por omissão (decisão do Bruno, 14 Out 2026): nem
    # todas as filas querem estes pedidos (uma fila de encomendas do ERP não),
    # e ligá-lo sozinho mudava o que os clientes com voz e fila já têm.
    transfer_summary_to_queue: bool = False
    kb_top_n: int = 4
    # Aviso de IA no início da chamada (EU AI Act Art. 50). Formalizado
    # v0.1.43 (era fantasma; default do core é ligado).
    aiDisclosure: bool = True
    # Respostas com a FONTE dita em voz alta (Dez 2026). Ligado, a voz diz de que documento vem a informação e, sem
    # fonte, não responde: diz que não tem a informação e oferece registar o
    # pedido ou transferir; com o agente completo, diz os nomes das fontes que
    # ele devolve (precisa de `response.show_sources`; o travão contra conteúdo
    # sem fonte nesse caminho é o grounding do agente). Interruptor PRÓPRIO, desligado por
    # omissão: o `guardrails.allow_general_knowledge` é False por omissão e
    # ligar isto por ele mudava a voz de todos os clientes.
    cite_sources: StrictBool = False
    web: ProfileVoiceWeb = Field(default_factory=ProfileVoiceWeb)
    # Ponte voz → agente completo (v0.1.64). Vale para os DOIS canais.
    agent: ProfileVoiceAgent = Field(default_factory=ProfileVoiceAgent)
    transcription: ProfileVoiceTranscription = Field(default_factory=ProfileVoiceTranscription)
    # Captura com consentimento na voz (v0.1.112) — ver ProfileVoiceCapture.
    capture: ProfileVoiceCapture = Field(default_factory=ProfileVoiceCapture)
    # v0.1.169 (14 Nov 2026, pack «Voz: gravação e transcrição completa») —
    # `genesis_profile_schema/voice_capture.py`. Tudo `internal` (só o Studio).
    recording: ProfileVoiceRecording = Field(default_factory=ProfileVoiceRecording)
    # v0.1.212 (A-1, Dez 2026): registo de TODAS as chamadas atendidas na inbox dos canais (só metadados).
    # Desligado por omissão — `voice_call_register.py`. Interno (só o Studio).
    call_register: ProfileVoiceCallRegister = Field(default_factory=ProfileVoiceCallRegister)
    # O aviso falado na 1.ª fala da chamada, a seguir à divulgação de IA (str na
    # língua do perfil ou {lang: texto}); sem ele nada se capta.
    capture_notice: Union[str, I18nMap] = ""
    # A prova da autorização escrita do cliente (documento ou email).
    capture_consent: Optional[ProfileVoiceCaptureConsent] = None

    @model_validator(mode="after")
    def _captura_exige_prova_e_aviso(self):
        """A transcrição do munícipe e a gravação NÃO se ligam sem a prova
        completa e o aviso (D2). O `phone` sozinho não é recusado aqui (já
        existia gravado — ver a docstring de `voice_capture.py`); o core
        bloqueia-o na chamada."""
        tr = self.transcription
        if not (tr.caller or self.recording.enabled):
            return self
        problem = consent_problem(self.capture_consent) or notice_problem(self.capture_notice)
        if not problem and tr.caller and not tr.caller_model:
            problem = "caller_model_missing"
        if problem:
            raise ValueError(
                f"voice: a transcrição do munícipe ou a gravação exigem a prova da autorização "
                f"do cliente e o aviso falado ({problem})")
        return self


class ProfileContacts(BaseModel):
    """Contacto/entidade unificado — identidade DETERMINÍSTICA entre canais
    (telefone/email/whatsapp/user_id). Isolado por-tenant (o container Cosmos
    é a fronteira). OFF por default. Ver core/managers/contact_store.py."""
    model_config = ConfigDict(extra="allow")
    enabled: bool = False
    identity_fields: Optional[List[Dict[str, Any]]] = None   # [{kind, path}]
    display_name_path: Optional[str] = None
    attribute_paths: Optional[Dict[str, str]] = None
    # v0.1.116 (C6 da análise de coerência, 14 Out 2026): os processos do
    # Intake guardam a REFERÊNCIA ao contacto da pessoa (pelo email/telemóvel
    # do convite, como identidade DECLARADA — nunca funde contactos) e entram
    # na linha temporal. Desligado por omissão; os dados e a retenção do Intake
    # não mudam. Aqui e não em `intake` (fechado): um core antigo ignora-o.
    link_intake: bool = False
    # v0.1.148 (3 Nov 2026, R21 do épico «Reuniões e atas»): os membros do órgão ligam-se ao contacto da
    # pessoa (só pelo EMAIL da lista oficial, identidade DECLARADA — nunca funde contactos; nunca o partido)
    # e a reunião entra na linha temporal dela quando a minuta ou a ata é aprovada (os presentes).
    # Desligado por omissão.
    link_meetings: bool = False


class ProfileIngestAlerts(BaseModel):
    """Sweep de aging/exceções no fim do job de ingestão. OFF por default."""
    model_config = ConfigDict(extra="allow")
    enabled: bool = False
    aging_hours: float = 24        # nunca reduzir por poupança
    email: str = ""
    email_interval_hours: float = 6


class ProfileIngest(BaseModel):
    """Ingestão por email (job Container Apps, cron). Cada fonte em `sources`
    é livre (mailbox/classifier/extraction/reply/…) — extra="allow"."""
    model_config = ConfigDict(extra="allow")
    sources: Optional[List[Dict[str, Any]]] = None
    alerts: ProfileIngestAlerts = Field(default_factory=ProfileIngestAlerts)
    # Domínios do PRÓPRIO cliente (v0.1.157; core `ingest/customer_mapping.py`,
    # `internal_domains()`, lido do perfil BASE): um endereço destes (ou de um
    # subdomínio) nunca identifica o cliente de uma encomenda — é a casa a
    # reencaminhar (4 Nov 2026: `encomendas@cliente.pt` foi ao ERP como email
    # do cliente). Normalizado como o core o lê: minúsculas, sem «@» à frente
    # nem «.» no fim. Ausente/null = nenhum (o comportamento de antes).
    internal_domains: Optional[List[str]] = Field(default=None, max_length=50)

    # v0.1.193 (Dez 2026): as fontes continuam livres, menos o limiar das imagens repetidas
    # (`extraction.attachments.skip_repeated_images`, inteiro 2..10 ou ausente) — ingest_repeated_images.py.
    @field_validator("sources")
    @classmethod
    def _sources_skip_repeated_images(cls, v):
        # v0.1.198: e `enabled` nunca null (o core lia-o como desligada, o Studio como ligada) — ingest_source_enabled.py
        problems = _ingest_repeated_images.sources_problems(v) + _ingest_source_enabled.sources_problems(v)
        if problems:
            raise ValueError("; ".join(problems))
        return v

    @field_validator("internal_domains", mode="before")
    @classmethod
    def _internal_domains(cls, v):
        if v is None:
            return None
        if not isinstance(v, list):
            raise ValueError("internal_domains tem de ser uma lista de domínios")
        out: List[str] = []
        for raw in v:
            d = str(raw or "").strip().lower().lstrip("@").rstrip(".")
            if not d:
                continue
            # A regra do core (`"." in d and " " not in d`), um pouco mais firme: sem barras,
            # «@» nem «:» (um URL ou um email não são domínios). Acentos e «_» passam, como lá.
            if len(d) > 253 or "." not in d or d.startswith(".") or re.search(r"[\s/@:]", d):
                raise ValueError(f"internal_domains: {str(raw)[:60]!r} não é um domínio (ex.: empresa.pt)")
            if d not in out:
                out.append(d)
        return out


class ProfileReviewQueueState(BaseModel):
    model_config = ConfigDict(extra="allow")
    id: str = ""
    kind: Literal["open", "parked", "final"] = "open"
    label: str = ""
    # Colunas de uma tabela que o passo pede (v0.1.246; ver queue_desk.py). Null/ausente = nenhuma.
    attentionColumns: Optional[TableColumns] = None


class ProfileReviewQueueAction(BaseModel):
    """Ação da máquina de estados. NOTA: a origem `from` é palavra reservada em
    Python — não é campo tipado; fica em extra="allow" (preservada byte a byte
    no round-trip). Ex.: {"id":"resolver","from":["triaged"],"to":"resolved"}.
    `to` = id de um estado ou `"@same"` (v0.1.157, `queue_summaries.SAME_STATE`):
    fica no estado de onde partiu (a não ser que um gate desvie) — o core só o
    entende desde o commit 145e88a0; um core anterior recusa a lista inteira."""
    model_config = ConfigDict(extra="allow")
    id: str = ""
    to: str = ""
    note_required: bool = False
    label: str = ""
    # O que a ação decide para fora (v0.1.235; ver queue_action_decision.py). Null/ausente = por classificar, como antes.
    decision: Optional[QueueActionDecision] = None
    # Dados que têm de estar preenchidos para a ação se fazer (v0.1.246; ver queue_desk.py). Null/ausente = nenhum.
    requires: Optional[RequiredFields] = None
    requiresColumns: Optional[TableColumns] = None


#: Para onde vai um email da fila: `requester` (quem fez o pedido, pelo login ou por um email de remetente provado), um dado
#: do pedido, ou os dois por ordem (`requester,payload.email`: o dado só quando não se sabe quem pediu).
QUEUE_EMAIL_TO_RE = re.compile(r"(?:requester(?:,payload(?:\.[A-Za-z0-9_-]{1,80}){1,6})?|payload(?:\.[A-Za-z0-9_-]{1,80}){1,6})")
QUEUE_EMAIL_SUBJECT_MAX = 150
QUEUE_EMAIL_TEXT_MAX = 4000


class ProfileReviewQueueNotification(BaseModel):
    """Uma mensagem a quem fez o pedido. `email` desde a v0.1.225 (`subject` e `to` próprios): um core anterior recusa o
    canal, por isso o Studio só o grava num core que anuncie `queue_notify_email`."""
    model_config = ConfigDict(extra="allow")
    when: str = ""                 # "create" ou id de uma ação
    channel: Literal["sms", "whatsapp", "email"] = "sms"
    to: str = ""                   # dot-path (ex.: payload.citizen.telefone); num email, ver QUEUE_EMAIL_TO_RE
    subject: str = ""              # só no email; vazio = o assunto do core
    text: str = ""
    # Id de um modelo aprovado (v0.1.239; ver queue_team_tools.py): o texto e o assunto vêm dele. Vazio = `text`.
    template: str = ""

    @model_validator(mode="after")
    def _template(self):
        check_template(self.template, self.channel)
        return self

    @model_validator(mode="after")
    def _email(self):
        if self.channel != "email":
            return self
        if not QUEUE_EMAIL_TO_RE.fullmatch(self.to):
            raise ValueError("num email, `to` é `requester`, um dado do pedido (`payload.…`) ou os dois por essa ordem")
        if len(self.subject) > QUEUE_EMAIL_SUBJECT_MAX or any(ord(c) < 32 for c in self.subject):
            raise ValueError(f"o assunto vai até {QUEUE_EMAIL_SUBJECT_MAX} carateres, numa só linha")
        if len(self.text) > QUEUE_EMAIL_TEXT_MAX:
            raise ValueError(f"o texto do email vai até {QUEUE_EMAIL_TEXT_MAX} carateres")
        return self


class ProfileReviewQueueGate(BaseModel):
    """Gate numa transição: chama uma tool MCP e traduz a decisão em
    consequência (proceed | block | <estado alternativo>)."""
    model_config = ConfigDict(extra="allow")
    # `when` aceita UM id de ação ou uma LISTA de ids — o core faz o match nas
    # duas formas (review_queue_spec.gates_for: `whens = raw_when if
    # isinstance(raw_when, list) else [raw_when]`) e o picker "ações…" do Studio
    # emite lista quando o gate corre em várias ações.
    # ⚠️ Era `str` até 0.1.46, e não era um detalhe de tipagem: um gate
    # multi-ação fazia a validação REBENTAR, logo o cliente que o tivesse no
    # perfil não conseguia promover NENHUM campo dev→prod
    # (profile_field_promote → 422 schema_validation_failed) nem gravar
    # variantes — com um erro em `gates.0.when` que ninguém associava à causa.
    when: Union[str, List[str]] = ""
    # O nome da verificação em linguagem corrente (v0.1.223, 21 Dez 2026), como o `label` dos estados e das ações:
    # «Confirmar o cliente no ERP». Só apresentação (o desenho do fluxo e a recusa sem mensagem da tool); o motor
    # nunca decide por ele. Vazio = tudo como antes.
    label: str = ""
    call: Optional[Dict[str, Any]] = None    # {server, tool, mapping, writes, options}
    decide: Optional[Dict[str, str]] = None  # resultado → consequência

    @model_validator(mode="after")
    def _options(self):
        check_call_options(self.call)
        return self


class ProfileReviewQueueTrigger(BaseModel):
    """Automação da fila. NOTA: `if` é palavra reservada — fica em extra="allow"
    (condições dot-path→valor). `when` = {"event": "create|action:x|state:y"}
    (ou lista) OU {"schedule": {"status","older_than_hours"}}. `do` = lista de
    passos {type: notify|call|transition, …}. Ver review_queue_triggers.py."""
    model_config = ConfigDict(extra="allow")
    id: str = ""
    when: Optional[Dict[str, Any]] = None
    do: Optional[List[Dict[str, Any]]] = None


class ProfileReviewQueueSla(BaseModel):
    """Prazo (SLA) da fila (v0.1.77, F1.4). Precedência no core
    (`core/managers/queue_sla.py`): `by_urgency[<urgência do pedido>]` →
    `value` → `ingest.alerts.aging_hours` do cliente. `unit`: `hours` (horas
    de calendário, 24/7) ou `business_days` (dias úteis: o dia da entrada não
    conta; fins de semana e feriados de `calendar` não contam; o prazo acaba
    no fim do N-ésimo dia útil). Ausente = o limiar do cliente, como antes."""
    model_config = ConfigDict(extra="allow")
    value: Optional[float] = Field(default=None, gt=0, le=8784)
    unit: Literal["hours", "business_days"] = "hours"
    # Chave = um valor da lista `classifier.triage.urgency` das fontes que
    # alimentam a fila (comparação sem acentos nem maiúsculas).
    by_urgency: Optional[Dict[str, float]] = None

    @field_validator("value", mode="before")
    @classmethod
    def _no_bool_value(cls, v):
        # `true` virava 1 h em silêncio (o pydantic converte bool em float).
        if isinstance(v, bool):
            raise ValueError("value tem de ser um número, não verdadeiro/falso")
        return v

    @field_validator("by_urgency", mode="before")
    @classmethod
    def _positive_by_urgency(cls, v):
        if v is None:
            return v
        if not isinstance(v, dict):
            raise ValueError("by_urgency tem de ser {urgência: prazo}")
        import unicodedata

        def _norm(s: str) -> str:
            t = unicodedata.normalize("NFKD", s)
            t = "".join(ch for ch in t if unicodedata.category(ch) != "Mn")
            return " ".join(t.casefold().split())
        out, seen = {}, set()
        for k, n in v.items():
            key = str(k).strip()
            if not key:
                raise ValueError("by_urgency: urgência vazia")
            if _norm(key) in seen:
                raise ValueError(f"by_urgency: urgência repetida {key[:30]!r} "
                                 "(sem acentos nem maiúsculas é a mesma)")
            seen.add(_norm(key))
            if isinstance(n, bool) or n is None or isinstance(n, (list, dict)):
                raise ValueError("prazo por urgência tem de ser um número")
            try:
                f = float(n)
            except (TypeError, ValueError):
                raise ValueError("prazo por urgência tem de ser um número") from None
            if not (0 < f <= 8784):
                raise ValueError("prazo por urgência fora de ]0, 8784]")
            out[key] = f
        return out

    @model_validator(mode="after")
    def _business_days_cap(self):
        # Em dias úteis o core não passa de 366 (um ano) — recusar aqui em vez
        # de cortar em silêncio lá.
        if self.unit == "business_days":
            vals = [self.value] if self.value is not None else []
            vals += list((self.by_urgency or {}).values())
            if any(x > 366 for x in vals):
                raise ValueError("em dias úteis o prazo vai até 366")
        return self


class ProfileReviewQueue(BaseModel):
    """Uma fila de revisão human-in-the-loop, genérica e configurável. TUDO
    opcional; as LISTAS default a None (não []) para o caminho legado
    continuar exato. `onValidate`/`onIngest` e afins ficam em extra="allow"."""
    model_config = ConfigDict(extra="allow")
    label: str = ""
    states: Optional[List[ProfileReviewQueueState]] = None
    actions: Optional[List[ProfileReviewQueueAction]] = None
    businessKey: Optional[Dict[str, Any]] = None
    notifications: Optional[List[ProfileReviewQueueNotification]] = None
    gates: Optional[List[ProfileReviewQueueGate]] = None
    triggers: Optional[List[ProfileReviewQueueTrigger]] = None
    # Campos do detalhe do pedido (v0.1.98; ver queue_fields.py). Sem eles, o
    # detalhe mostra as chaves do payload como até aqui.
    fields: Optional[QueueFields] = None
    onValidate: Optional[Dict[str, Any]] = None
    # Auditoria Jul 2026: campo de observações do operador na /fila (lido pelo
    # _queue_options do backend; vale também para filas legado sem spec).
    operatorNotes: bool = False
    # O que a equipa pode fazer num pedido já criado (v0.1.239; ver queue_team_tools.py): comentários internos, juntar
    # ficheiros e escrever a quem fez o pedido com modelos aprovados. Falso/ausente = como antes.
    comments: StrictBool = False
    attachments: Optional[QueueAttachments] = None
    citizenMessages: StrictBool = False
    onIngest: Optional[Dict[str, Any]] = None
    # Prazo da fila (v0.1.77) — ver ProfileReviewQueueSla.
    sla: Optional[ProfileReviewQueueSla] = None
    # Tabelas-resumo e totais calculados ao vivo pelo fecore (v0.1.157; ver
    # queue_summaries.py). Null/ausente = nenhum.
    summaryTables: Optional[QueueSummaryTables] = None
    summaryTotals: Optional[QueueSummaryTotals] = None
    # Valor por linha (preço × quantidade) calculado ao vivo pelo fecore
    # (v0.1.179; ver queue_line_amounts.py). Null/ausente = nenhum.
    lineAmounts: Optional[QueueLineAmounts] = None
    # Apresentação das colunas das tabelas na /fila (v0.1.184; ver
    # queue_column_display.py): exemplo nas células vazias e colunas que abrem a
    # tabela. Só ecrã. Null/ausente = como hoje.
    columnPlaceholders: Optional[QueueColumnPlaceholders] = None
    leadColumns: Optional[QueueLeadColumns] = None
    # Fases da fila, e nomes e destaques do ecrã (v0.1.246; ver queue_desk.py). Null/ausente = como hoje.
    stepGroups: Optional[QueueStepGroups] = None
    display: Optional[QueueDisplay] = None
    # Documentos que uma ação faz (v0.1.233; ver queue_documents.py). Null/ausente = nenhum.
    documents: Optional[QueueDocuments] = None
    # Um caso decidido na Verificação Documental cria um pedido (v0.1.234; ver queue_case_decided.py). Null/ausente = não.
    onCaseDecided: Optional[QueueCaseDecided] = None
    # Um questionário respondido (v0.1.242; ver queue_questionnaire.py) ou um «Avança» na triagem de CVs (queue_candidate.py) cria um pedido.
    # Null/ausente = não.
    onQuestionnaire: Annotated[Optional[List[QueueQuestionnaire]], Field(max_length=MAX_QUESTIONNAIRES), AfterValidator(one_each)] = None
    onCandidate: Optional[QueueCandidate] = None
    # Prazo e destino final dos pedidos, com o regime arquivístico (v0.1.239; ver queue_conservation.py). Null/ausente = por definir.
    conservation: Optional[QueueConservation] = None
    # Prazo dos pedidos concluídos, numa entidade privada (v0.1.240; ver queue_expiry.py). Null/ausente = nada se apaga.
    expiry: Optional[QueueExpiry] = None

    @model_validator(mode="after")
    def _summary_refs(self):
        check_summary_references(self.summaryTables, self.summaryTotals)
        return self

    @model_validator(mode="after")
    def _expiry_confirmed(self):
        if self.expiry and expiry_problem({"onValidate": self.onValidate, "expiry": self.expiry.model_dump()}):
            raise ValueError(CONFIRMATION_TEXT)
        return self


class ProfileCalendar(BaseModel):
    """Calendário de negócio do cliente (v0.1.77, F1.4): o que conta como dia
    útil nos prazos em `business_days` das filas. Ausente = feriados
    nacionais de Portugal, sábado e domingo, sem feriados extra. O fuso é o
    de `identity.timezone`.

    - `national`: `PT` = os feriados obrigatórios (Código do Trabalho, art.
      234.º, com Sexta-feira Santa e Corpo de Deus calculados pela Páscoa);
      `none` = nenhum (cliente fora de Portugal: tudo pela lista).
    - `weekend`: dias de descanso, 0 = segunda … 6 = domingo (no Golfo, [4, 5]).
    - `holidays`: feriados municipais e tolerâncias — `AAAA-MM-DD` (só esse
      dia), `MM-DD` (todos os anos) ou `easter±N` (móvel pela Páscoa, |N| ≤ 120:
      `easter+39` = Ascensão, `easter-47` = Carnaval).

    Um perfil sem `calendar` fica com `calendar: null` no blob validado (o
    `to_blob_dict` não omite nulos) — o core e o Studio tratam null como
    ausente; quem escreve `calendar.holidays` tem de criar o nó."""
    model_config = ConfigDict(extra="allow")
    national: Literal["PT", "none"] = "PT"
    weekend: List[int] = Field(default_factory=lambda: [5, 6])
    holidays: List[str] = Field(default_factory=list)

    @field_validator("weekend", mode="before")
    @classmethod
    def _weekend_no_bool(cls, v):
        # `[true]` virava `[1]` (terça-feira) em silêncio.
        if isinstance(v, list) and any(isinstance(d, bool) for d in v):
            raise ValueError("weekend: números de 0 a 6, não verdadeiro/falso")
        return v

    @field_validator("weekend")
    @classmethod
    def _weekend_days(cls, v):
        days = sorted({int(d) for d in v})
        if any(d < 0 or d > 6 for d in days) or len(days) >= 7:
            raise ValueError("weekend: dias de 0 (segunda) a 6 (domingo), nunca os 7")
        return days

    @field_validator("holidays")
    @classmethod
    def _holiday_dates(cls, v):
        import re
        from datetime import date
        from genesis_profile_schema.digits import ascii_digits
        if len(v) > 1000:                 # teto antes do ciclo (o limite real, 100, é depois de tirar repetidos)
            raise ValueError("holidays: lista demasiado longa (no máximo 100 datas distintas)")
        out = []
        for raw in v:
            # Dígitos de outras escritas → ASCII (v0.1.168): `٢٠٢٦-٠١-٠١` passava
            # no `\d`, ficava gravado assim e não batia com `2026-01-01` (editor do
            # Studio, deduplicação). Normaliza-se em vez de recusar — nunca parte a
            # leitura de um perfil já gravado. `[0-9]` + `fullmatch`, nunca `\d`.
            s = str(raw or "").strip()
            s = ascii_digits(s) if len(s) <= 20 else s     # nenhum feriado válido passa de 10 caracteres
            m = re.fullmatch(r"([0-9]{4})-([0-9]{2})-([0-9]{2})", s)
            n = re.fullmatch(r"([0-9]{2})-([0-9]{2})", s)
            e = re.fullmatch(r"easter(?:[+-]([0-9]{1,3}))?", s.lower())
            try:
                if e:
                    if e[1] and int(e[1]) > 120:
                        raise ValueError
                    s = s.lower()
                elif m:
                    date(int(m[1]), int(m[2]), int(m[3]))
                elif n:
                    date(2024, int(n[1]), int(n[2]))
                else:
                    raise ValueError
            except ValueError:
                raise ValueError(f"feriado inválido {s[:20]!r}: use AAAA-MM-DD, MM-DD ou easter±N") from None
            if s not in out:
                out.append(s)
        if len(out) > 100:
            raise ValueError("holidays: no máximo 100 datas")
        return out


# ─────────────────────────────────────────────────────────────────────────────
# Schema root
# ─────────────────────────────────────────────────────────────────────────────

class ProfileMultiProfile(BaseModel):
    """
    Multi-perfil por link (Épico Multi-Perfil — Julho 2026, v0.1.34).

    Presente APENAS no perfil BASE do cliente. Liga o modo em que um backend
    serve N experiências (variantes) escolhidas pelo slug do link (?uc=<slug>
    → header X-Genesis-Profile-Slug). Cada variante é um blob completo
    `<client>-<env>__<slug>.json` no mesmo storage central.

    Regras (decisões de 17 Jul 2026):
      • enabled=false (default) → modo adormecido, header ignorado por
        completo. Clientes sem o bloco são byte a byte o comportamento atual.
      • slugs = whitelist ativa; disabledSlugs = desativadas sem apagar o blob.
      • Slug inválido/desativado → 403 unknown_profile_slug no backend, página
        explícita brandada no frontend. NUNCA fallback silencioso para o base.
      • O multi-perfil nunca atravessa fronteiras entre clientes — só escolhe
        a variante DENTRO do mesmo tenant/cliente.
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    slugs: List[str] = Field(default_factory=list)
    disabledSlugs: List[str] = Field(default_factory=list)
    # Fixo na fase 1; a fase 2 pode ganhar opções (ex.: redirect).
    invalidSlugBehavior: Literal["error_page"] = "error_page"


class ProfilePricingModel(BaseModel):
    """Preços por 1M tokens em USD (alinhado com a tabela builtin do backend;
    a conversão EUR é feita no cálculo)."""
    model_config = ConfigDict(extra="allow")

    input_per_1m: float = 0.0
    output_per_1m: float = 0.0
    cached_input_per_1m: float = 0.0


class ProfilePricing(BaseModel):
    """
    Overrides de preços por modelo (Auditoria Jul 2026 — o backend lê
    `client_profile.pricing` desde o M5.1 mas o bloco nunca foi tipado).

    Vazio (default) = tabela builtin do backend (pricing_defaults.py).
    `models`: nome do modelo → preços token; `image_models`: nome → preços
    por tier de qualidade (low/medium/high, por imagem, USD).
    """
    model_config = ConfigDict(extra="allow")

    currency: str = ""
    # Taxa USD→EUR do cálculo de custos. None = env → default builtin do
    # backend (preserva a precedência). Formalizado v0.1.43 (era fantasma).
    usd_to_eur: Optional[float] = Field(default=None, gt=0.0)
    models: Dict[str, ProfilePricingModel] = Field(default_factory=dict)
    image_models: Dict[str, Dict[str, float]] = Field(default_factory=dict)


class ProfileGuestAccessUploads(BaseModel):
    """Uploads de CONVIDADOS numa demo (Épico Demos, v0.1.35).

    OFF por defeito mesmo com o Modo Convidado ligado — uploads públicos
    anónimos são o maior risco. A variante que os precisa (ex.: faturas)
    liga explicitamente, sempre com aperto.
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    pdfOnly: bool = True
    maxMb: int = 10
    maxFiles: int = 3     # por CONVERSA, não por pedido


class ProfileGuestAccessRateLimits(BaseModel):
    """Limites de rate para convidados (mais apertados que os default do
    backend). None = usa env GUEST_RATE_LIMIT_PER_* › defaults (10/100/300).
    Chave de limite por visitante: guest:<id> (resolve NAT partilhado)."""
    model_config = ConfigDict(extra="allow")

    perMinute: Optional[int] = None
    perHour: Optional[int] = None
    perDay: Optional[int] = None


class ProfileGuestAccess(BaseModel):
    """
    Modo Convidado (Épico Demos Marketplace — Julho 2026, v0.1.35).

    Permite que uma VARIANTE de demo seja usada num marketplace público sem
    login: o visitante recebe identidade automática `guest:<aleatório>` na
    primeira interação — tickets/uploads/conversas continuam com dono.

    FECHO DUPLO (regra inviolável): este bloco SÓ atua em backends com a env
    `DEMO_ENVIRONMENT=1` no Container App — posta à mão no provisionamento,
    NUNCA automatizada. Num backend de cliente real, o bloco é inerte byte a
    byte, mesmo copiado por engano. enabled=false (default) = tudo inerte,
    como mcp/audio/voice.

    dailyBudgetEur: orçamento diário da variante. Ao estoirar, o slug entra
    automaticamente nos multiProfile.disabledSlugs (403 brandado) e religa à
    meia-noite UTC. 0 = sem orçamento.
    """
    model_config = ConfigDict(extra="allow")

    enabled: bool = False
    uploads: ProfileGuestAccessUploads = Field(default_factory=ProfileGuestAccessUploads)
    rateLimits: ProfileGuestAccessRateLimits = Field(default_factory=ProfileGuestAccessRateLimits)
    dailyBudgetEur: float = 0.0
    # Estimativa de custo (EUR) de UMA sessão de voz realtime — trava o
    # arranque quando o orçamento restante do dia não a cobre. None = env
    # DEMO_REALTIME_SESSION_EST_EUR → 0.50 (preserva a precedência env dos
    # ambientes de demo, postos à mão). Formalizado v0.1.43 (era fantasma).
    realtimeSessionEstEur: Optional[float] = Field(default=None, ge=0.0)


class ClientProfileSchema(BaseModel):
    """
    Schema completo do profile (backend + frontend num só JSON) — o contrato.

    Usado por:
      - POST /admin/profile/validate (dry-run, sem escrever)
      - PUT  /admin/profile/save     (valida antes de escrever no Blob)
      - GET  /admin/profile/schema   (devolve model_json_schema p/ o editor)
      - creator/migração: base = ClientProfileSchema().to_blob_dict()
    """
    model_config = ConfigDict(extra="allow")

    identity: ProfileIdentity = Field(default_factory=ProfileIdentity)
    personality: ProfilePersonality = Field(default_factory=ProfilePersonality)
    domain: ProfileDomain = Field(default_factory=ProfileDomain)
    custom_instructions: str = ""
    response: ProfileResponse = Field(default_factory=ProfileResponse)
    guardrails: ProfileGuardrails = Field(default_factory=ProfileGuardrails)
    product_identification: ProfileProductIdentification = Field(default_factory=ProfileProductIdentification)
    brand_safety: ProfileBrandSafety = Field(default_factory=ProfileBrandSafety)
    system_prompt_disclaimers: List[str] = Field(default_factory=list)
    tools: ProfileTools = Field(default_factory=ProfileTools)
    tool_limits: ProfileToolLimits = Field(default_factory=ProfileToolLimits)
    retrieval: ProfileRetrieval = Field(default_factory=ProfileRetrieval)
    orchestration: ProfileOrchestration = Field(default_factory=ProfileOrchestration)
    runtime: ProfileRuntime = Field(default_factory=ProfileRuntime)
    memory: ProfileMemory = Field(default_factory=ProfileMemory)
    mcp: ProfileMCP = Field(default_factory=ProfileMCP)
    audio: ProfileAudio = Field(default_factory=ProfileAudio)
    voices: ProfileVoices = Field(default_factory=ProfileVoices)
    query_cache: ProfileQueryCache = Field(default_factory=ProfileQueryCache)
    language: ProfileLanguage = Field(default_factory=ProfileLanguage)

    # ── Atendimento / Casos (v0.1.32) — todos OFF/vazios por default; um perfil
    # que não os use materializa-os inertes, como já acontece com mcp/audio/etc.
    voice: ProfileVoice = Field(default_factory=ProfileVoice)
    contacts: ProfileContacts = Field(default_factory=ProfileContacts)
    ingest: ProfileIngest = Field(default_factory=ProfileIngest)
    # Entradas e encaminhamento (v0.1.163, carril C1a do pack dos canais):
    # None/null = o de hoje (o core traduz o `ingest.sources` em memória).
    # Modelo e gramática em `channels.py`. Só o perfil BASE conta.
    channels: Optional[ProfileChannels] = None
    # Assuntos e freguesias FECHADOS de um pedido de atendimento (A-3b, Dez 2026): `{id, label}`, sem filas. O
    # extrator do core escolhe dentro delas; as regras e as rotas (`request.subject`) citam o id. None/null =
    # sem listas = o de hoje. Por frente (a variante Separada não herda). Ver `request_catalog.py`.
    request_catalog: Optional[ProfileRequestCatalog] = None
    # Regras de prioridade de um pedido (A-3b, v0.1.212): `{rules: [{id, when, urgency}], default_urgency}`, só sobre
    # a allowlist do core; os assuntos/freguesias citados existem no `request_catalog` desta frente. None/null = sem
    # regras = a urgência de hoje. Por frente. Ver `request_priority.py`.
    request_priority: Optional[ProfileRequestPriority] = None
    # Inquéritos de satisfação no fim da conversa (v0.1.232): perguntas fixas sobre o assistente, sem modelo. None/null =
    # nenhum. Por frente. As travas ao gravar são de `surveys.survey_problems` (core e Studio). Ver `surveys.py`.
    surveys: Optional[ProfileSurveys] = None
    reviewQueues: Dict[str, ProfileReviewQueue] = Field(default_factory=dict)

    @field_validator("reviewQueues")
    @classmethod
    def _queue_key_not_reserved(cls, v: Dict[str, ProfileReviewQueue]) -> Dict[str, ProfileReviewQueue]:
        # `routine` é o prefixo dos principais das rotinas no core (`routine:<id>`); um gatilho `x` numa
        # fila `routine` tinha o mesmo principal (`routine:x`) que a rotina `x` — desativar um (paragem de
        # emergência) desativava o outro. Verificado na frota a 2 Dez 2026 (perfis base): nenhuma.
        for key in (v or {}):
            if key in RESERVED_QUEUE_KEYS:
                raise ValueError(f"nome de fila reservado: «{key}» é o prefixo das rotinas do agente — escolha outro")
        return v
    # Regras por ação do agente (v0.1.109): permitir / confirmar / aprovar por
    # outra pessoa / bloquear, com limites de valor. Desligado = como antes.
    # Modelo e regras em `action_rules.py`.
    # Optional: um `null` gravado no blob (GAIBO, cópias antigas) vale «desligado»
    # e não pode recusar o perfil (lição do campo opcional novo → null).
    actionRules: Optional[ProfileActionRules] = None
    # Equipa e papéis do produto (v0.1.114) — só o BASE conta; None = desligado
    # (nunca um default preenchido: o DEFAULT_PROFILE do core é este dump).
    team: Optional[ProfileTeam] = None
    # Registo durável das ações (v0.1.115, F3 do pack das Ações) — só o BASE
    # conta; None = desligado (num cliente de alto risco o core regista sempre).
    # Regra única em `action_ledger.ledger_policy`.
    actionLedger: Optional[ProfileActionLedger] = None
    # Core agêntico (A1, 20 Out 2026): tarefas duráveis — a automação da fila
    # continua depois da aprovação. None/null = desligado. Lido por frente.
    agentic: Optional[ProfileAgentic] = None
    # O assistente SERVIDO por MCP (v0.1.218, passo 13 do épico «Agente colega»): Claude, ChatGPT, Copilot Studio…
    # chamam-no com o login de cada pessoa. Bloco de topo e não `mcp.server`: o core lê o `mcp` com um modelo
    # `extra="forbid"`. None/null = desligado. `enabled`/`tools` por frente; `app_id`/`clients` só no principal.
    # Ver `mcp_server.py`.
    mcpServer: Optional[ProfileMcpServer] = None
    # Calendário de negócio (v0.1.77) — dias úteis dos prazos das filas.
    calendar: Optional[ProfileCalendar] = None
    # Questionários regulados com metodologia determinística (v0.1.79, épico
    # Intake). Vazio = inerte; o modelo vive em `intake_schema.py`.
    intake: ProfileIntake = Field(default_factory=ProfileIntake)

    # Multi-perfil por link (v0.1.34) — só tem efeito no perfil BASE; inerte
    # por default (enabled=false), como mcp/audio/voice/etc.
    multiProfile: ProfileMultiProfile = Field(default_factory=ProfileMultiProfile)

    # Modo da VARIANTE (v0.1.124, fase B das autenticações por variante — pack
    # das variantes §13.4/§13.11). Só tem efeito no blob de uma variante; no
    # perfil base é ignorado. None ou "shared" = Partilhada: o genai-core funde
    # DEFAULT + base + variante, como sempre (uma variante sem o campo fica
    # exatamente como hoje). "separate" = Separada: o genai-core funde só
    # DEFAULT + variante — nada vem do principal (índice, MCP, login, guiões,
    # instruções), para uma frente pública de um cliente privado. Optional e
    # None por omissão: um `null` gravado (GAIBO, cópias) vale Partilhada.
    # `internal`: só o Studio (Genesis) o escreve.
    variantMode: Optional[Literal["shared", "separate"]] = None

    # Modo Convidado para demos (v0.1.35) — só tem efeito em VARIANTES servidas
    # por backends com env DEMO_ENVIRONMENT (fecho duplo); inerte por default.
    guestAccess: ProfileGuestAccess = Field(default_factory=ProfileGuestAccess)

    # Quem pode entrar (v0.1.72). None = sem restrição — NUNCA um default
    # preenchido: o DEFAULT_PROFILE do core é este dump e um `{}` por omissão
    # exigiria identidade forte a toda a frota.
    access: Optional[ProfileAccess] = None

    # Overrides de preços por modelo (Auditoria v0.1.35) — vazio = tabela
    # builtin do backend. Consumido pelo cálculo de custos (M5.1).
    pricing: ProfilePricing = Field(default_factory=ProfilePricing)

    # Bloco de conformidade EU AI Act — metadata (Console/auditoria), sem
    # efeito funcional no genai-core (v1).
    compliance: ProfileCompliance = Field(default_factory=ProfileCompliance)

    # Bloco frontend — consumido pelo /client-config.
    frontend: ProfileFrontend = Field(default_factory=ProfileFrontend)

    @model_validator(mode="after")
    def _packages_need_action_rules(self) -> "ClientProfileSchema":
        """v0.1.183 (A6-c): um pacote de regras aprovado a APLICAR só vale com as Regras das ações ligadas (o core
        junta-o a elas). Sem elas não aplicava nada e ninguém dava por isso — recusa-se aqui."""
        pkgs = (self.agentic.packages if self.agentic is not None else None) or []
        enforcing = [p.ref for p in pkgs if p.status == "approved" and p.mode == "enforce"]
        if enforcing and not (self.actionRules is not None and self.actionRules.enabled is True):
            raise ValueError("pacotes de regras a aplicar exigem as Regras das ações ligadas (actionRules.enabled): "
                             + ", ".join(enforcing[:3]))
        return self

    @model_validator(mode="after")
    def _public_sources_stay_external(self) -> "ClientProfileSchema":
        """v0.1.194 (parecer R1): um emissor de contas criadas pelo próprio (Entra External ID / CIAM) é uma fonte
        PÚBLICA — nunca `internal` nem `mixed` (um cliente que classificasse cidadãos como colaboradores
        recusava-lhes o apagamento)."""
        sr = self.compliance.subject_regime if self.compliance is not None else None
        if sr is None or not sr.sources:
            return self
        auth = self.frontend.auth if self.frontend is not None else None
        providers = [p.model_dump() for p in (auth.providers if auth is not None else [])]
        bad = public_source_errors(sr.sources, providers, str(getattr(auth, "tenantMode", "") or ""))
        if bad:
            raise ValueError("compliance.subject_regime.sources: um emissor de contas criadas pelo próprio (External "
                             "ID / CIAM) é sempre externo: " + ", ".join(b[:64] for b in bad[:3]))
        return self

    @model_validator(mode="after")
    def _priority_rules_cite_the_catalog(self) -> "ClientProfileSchema":
        """v0.1.212 (A-3b): uma regra de prioridade só cita assuntos e freguesias do `request_catalog` da MESMA
        frente (id exato), como o `parse_rules` do core — senão o core ignorava as regras dessa caixa em silêncio."""
        bad = _priority_catalog_errors(self.request_priority, self.request_catalog)
        if bad:
            raise ValueError("; ".join(bad[:3]))
        return self

    def to_blob_dict(self) -> dict:
        """Serialização para escrita no Blob. mode='json' garante JSON-safe."""
        return self.model_dump(mode="json")
