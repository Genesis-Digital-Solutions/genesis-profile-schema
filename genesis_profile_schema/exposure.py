"""
exposure.py — QUEM pode ver e editar cada campo do perfil.

Terceira camada do contrato, ao lado da forma (`client_profile_schema.py`) e
das dependências (`json_schema_extra`: requires_tool / requires_field). Aqui
declara-se, por caminho, se o campo é interno à Genesis, se o cliente o vê, ou
se o cliente o edita.

PORQUÊ AQUI E NÃO NO CONSUMIDOR
────────────────────────────────
Esta classificação estava a ser escrita à mão no backoffice do cliente, como
uma allowlist de ÁREAS de topo. Uma allowlist de áreas tem um modo de falha
assimétrico: uma área nova nasce negada (seguro), mas um CAMPO novo dentro de
uma área já permitida nasce EXPOSTO — sem que ninguém decida nada. Não é
hipotético: entre a v0.1.41 (o pin do backoffice) e a v0.1.49 entraram 29
campos, dos quais 24 cairiam em áreas já permitidas na próxima subida de pin,
incluindo os cinco de `frontend.csp`.

O default deste módulo é o inverso: caminho sem entrada = `internal`. Expor
passa a ser um acto deliberado, e o teste de cobertura recusa um campo novo
por classificar.

O QUE ISTO NÃO É
────────────────
Não é autorização. É a declaração de intenção do contrato, para os consumidores
a lerem em vez de a adivinharem. Cada consumidor mantém o seu próprio portão —
o backoffice do cliente continua a precisar do seu default-deny local, porque
uma montra não deve depender só do upstream para não expor um campo.

Também não valida valores: isso é do Pydantic, no ficheiro do lado.

`client_write` NÃO QUER DIZER «ABERTO NO GAIBO»
───────────────────────────────────────────────
`client_write` diz que o campo é do cliente pela natureza dele, não que o
backoffice do cliente o abre hoje. O GAIBO decide o que abre, com o seu
`AREA_FLOOR` + exceções, e mantém FECHADOS por decisão (handoff consolidado de
16 Nov 2026, §C.3): `team.*` (fora os quatro `team.notify.*` do §7 e o que o
§18 abrir de `team.entry`/`team.modules.*`), `actionRules.*`,
`actionLedger.*`, `audio.*` (incluindo `audio.municipal_minutes.*`), `voice.*`
(incluindo os `transfer_targets`), `voices.*`, `calendar.*`,
`ingest.alerts.*`, `frontend.insightsPanel.*` e `memory.onboarding.*`. Nesses,
os comentários da tabela dizem a quem o campo pertence; quem o grava hoje é a
Genesis, no Studio. O inverso também existe: há áreas `internal` que o cliente
escreve por uma rota própria do core, nunca pelo save do perfil
(`tools.config.verify_documents.*` e os servidores `mcp.*` — ver as notas
desses blocos). O save do core não aplica a exposição.

NÍVEIS
──────
  internal      — só Genesis (Studio/engenharia). Nunca sai para o cliente.
  client_read   — o cliente vê, não altera. Factos que lhe dizem respeito mas
                  cuja decisão é nossa: escopo contratado, limites, guardrails,
                  classificação de risco.
  client_write  — o cliente vê e altera. O que é genuinamente dele: marca,
                  copy, vocabulário do seu domínio, contactos, e os dados que
                  no AI Act pertencem ao deployer.

DIALECTO DOS CAMINHOS
─────────────────────
Pontuado e SEM índices: uma lista de objectos é percorrida ao MESMO caminho da
lista (`retrieval.indexes.name`, nunca `retrieval.indexes.0.name`). É o
dialecto que o backoffice e o editor já usam ao renderizar. `normalise_path()`
tira segmentos numéricos e marcadores `[]` antes de procurar.

Um mapa aberto (`personality.tone_instructions`, `tools.config`, …) tem UMA
entrada, e tudo o que vive lá dentro herda-a — com excepções por caminho
exacto, que ganham sempre (ver `tools.config.*` no fim da tabela).
"""

from functools import lru_cache
from typing import Any, Dict, FrozenSet, List, Tuple

INTERNAL = "internal"
CLIENT_READ = "client_read"
CLIENT_WRITE = "client_write"

LEVELS: Tuple[str, ...] = (INTERNAL, CLIENT_READ, CLIENT_WRITE)

# Abreviaturas só para a tabela — mantêm-na legível como tabela.
_I, _R, _W = INTERNAL, CLIENT_READ, CLIENT_WRITE


EXPOSURE: Dict[str, str] = {

    # ──────────────────────────────────────────────────────────────────────
    # Identidade — tudo do cliente
    # ──────────────────────────────────────────────────────────────────────
    "identity.assistant_name": _W,
    "identity.assistant_role": _W,
    "identity.company_name": _W,
    "identity.default_language": _I,  # DEPRECADO: nenhum consumidor o le; a lingua vem de language.* e frontend.language.default
    "identity.logo_url": _I,  # sem consumidor (7 Out 2026): o logotipo vive em frontend.branding.logoLight/logoDark
    "identity.register": _W,
    # Ligado a 1 Set 2026: o core resolve perfil > env TZ > Europe/Lisbon em
    # core/agent/clock.py, e o bloco temporal do prompt e o fast-path do
    # "que horas sao?" leem de la. Passou a client_write no mesmo commit.
    "identity.timezone": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Personalidade — o cliente escolhe o tom, nao reescreve as instrucoes
    # ──────────────────────────────────────────────────────────────────────
    "personality.response_length": _W,
    "personality.tone": _W,
    "personality.tone_instructions": _I,  # prompt nosso por tom; o cliente escolhe `tone`, nao reescreve o texto

    # ──────────────────────────────────────────────────────────────────────
    # Dominio
    # ──────────────────────────────────────────────────────────────────────
    "domain.description": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Instrucoes personalizadas
    # ──────────────────────────────────────────────────────────────────────
    "custom_instructions": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Disclaimers do system prompt
    # ──────────────────────────────────────────────────────────────────────
    "system_prompt_disclaimers": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Resposta — preferencias de apresentacao
    # ──────────────────────────────────────────────────────────────────────
    "guardrails.force_web_on_temporal": _I,  # decide chamadas a web que pagamos nos
    "response.explainability_summary": _W,
    "response.extractive_mode": _W,
    "response.followup_count": _W,
    "response.image_min_score": _I,  # lever de calibracao nosso (nota minima do reranker da imagem)
    "response.max_images": _W,
    "response.show_images": _W,
    "response.show_sources": _W,
    "response.suggest_followups": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Guardrails — o cliente ve, a Genesis decide
    # ──────────────────────────────────────────────────────────────────────
    "guardrails.allow_general_knowledge": _R,  # desliga o grounded-only; e a origem de metade do trabalho anti-invencao
    "guardrails.blocked_words": _W,
    "guardrails.citation_support_warning": _R,  # decide se o aviso de alucinacao chega ao utilizador final
    "guardrails.guard_warnings_visible": _R,  # decide se os avisos do guard chegam ao utilizador final
    "guardrails.competitor_brands": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Identificacao de produto — vocabulario do cliente
    # ──────────────────────────────────────────────────────────────────────
    "product_identification.enabled": _W,
    "product_identification.internal_prefixes": _W,
    "product_identification.patterns": _W,
    "product_identification.stopwords": _W,
    "product_identification.strict_mode": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Brand safety
    # ──────────────────────────────────────────────────────────────────────
    "brand_safety.blocked_brands": _W,
    "brand_safety.level": _W,
    "brand_safety.redirect_to": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Linguas
    # ──────────────────────────────────────────────────────────────────────
    "language.aliases": _I,  # tabela de normalizacao interna
    "language.allowed": _W,
    "language.curated_translations": _R,  # politica de governo (AI Act) decidida com a Genesis; o cliente ve-a
    "language.fallback": _R,  # NOME CANONICO que vai como instrucao ao modelo, nao um codigo ISO: quem o escreve somos nos
    "language.strategy": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Frontend — a montra propriamente dita
    # A maior area (169 folhas) e o coracao da montra: marca, cores, copy,
    #    widget. Tres blocos ficam fechados — csp, auth e llmModels.
    # ──────────────────────────────────────────────────────────────────────
    "frontend.aiDisclosure.enabled": _R,  # obrigacao AI Act Art. 50 — nao pode ser desligavel pelo cliente
    "frontend.aiDisclosure.text": _W,
    "frontend.aiDisclosure.textI18n": _W,
    # prazo dos dados de anónimos no browser (T2, 13 Nov 2026): o cliente vê,
    # não altera — mesma regra de `compliance.retention.*` (prazos de retenção
    # pedem-se à Genesis).
    "frontend.anonymousDataRetentionDays": _R,
    "frontend.assistantGender": _W,
    "frontend.auth.apiScopes": _I,
    "frontend.auth.authority": _I,
    "frontend.auth.clientId": _I,
    "frontend.auth.loginType": _I,
    "frontend.auth.mode": _I,
    "frontend.auth.provider": _I,
    "frontend.auth.providers.audience": _I,
    "frontend.auth.providers.id": _I,
    "frontend.auth.providers.issuer": _I,
    "frontend.auth.providers.jwks_uri": _I,
    "frontend.auth.providers.label": _I,
    "frontend.auth.providers.primary": _I,
    "frontend.auth.providers.required_scope": _I,
    "frontend.auth.providers.tenant_id": _I,
    "frontend.auth.providers.type": _I,
    "frontend.auth.providers.team_email_domains": _I,
    "frontend.auth.providers.allowed_client_ids": _I,
    # v0.1.165 (Finding 38): os papéis do Entra deste emissor contam — fronteira de segurança, só a Genesis.
    "frontend.auth.providers.client_directory": _I,
    "frontend.auth.scope": _I,
    "frontend.auth.resource": _I,                # v0.1.176 (login L2): ADFS, público no runtime-config
    "frontend.auth.redirectPath": _I,
    "frontend.auth.postLogoutPath": _I,
    "frontend.auth.stepUp": _I,                  # v0.1.125 (fase H): só a Genesis
    "frontend.auth.tenantId": _I,
    "frontend.auth.tenantMode": _I,
    "frontend.auth.widget_identity.algo": _I,
    "frontend.auth.widget_identity.enabled": _I,
    "frontend.auth.widget_identity.max_age_s": _I,
    "frontend.auth.widget_identity.secret_ref": _I,
    "frontend.branding.botAvatarShape": _W,
    "frontend.branding.botAvatarSize": _W,
    "frontend.branding.disclaimer": _W,
    "frontend.branding.disclaimerI18n": _W,
    "frontend.branding.favicon": _W,
    "frontend.branding.darkHeaderLogo": _W,
    "frontend.branding.showPoweredBy": _I,  # marca da Genesis: decisao comercial, nunca o cliente
    "frontend.branding.headerLogoHeight": _W,
    "frontend.branding.headerText": _W,
    "frontend.branding.headerTextColor": _W,
    "frontend.branding.headerTextSize": _W,
    "frontend.branding.logoDark": _W,
    "frontend.branding.logoLight": _W,
    "frontend.branding.logoRail": _W,
    "frontend.branding.primaryColor": _W,
    "frontend.branding.primaryTextColor": _W,
    "frontend.branding.productName": _W,
    "frontend.branding.subtitle": _W,
    # Cores de pormenor do tema (v0.1.98): o cliente VÊ, não edita (decisão do
    # Bruno, 7 Out 2026). Um cliente a acertar 50 cores soltas estraga o
    # contraste; edita a marca (primaryColor, logos, texto do cabeçalho) e o
    # acabamento, e a Genesis afina o resto no Studio (Essencial/presets).
    "frontend.branding.theme.bgPage": _R,
    "frontend.branding.theme.bgSidebar": _R,
    "frontend.branding.theme.bgSidebarSubtle": _R,
    "frontend.branding.theme.finish": _W,
    "frontend.branding.theme.dark.accent": _R,
    "frontend.branding.theme.dark.bgPage": _R,
    "frontend.branding.theme.dark.bgSidebar": _R,
    "frontend.branding.theme.dark.bgSidebarCollapsed": _R,
    "frontend.branding.theme.dark.bgSidebarSubtle": _R,
    "frontend.branding.theme.dark.bgSubtle": _R,
    "frontend.branding.theme.dark.bgSurface": _R,
    "frontend.branding.theme.dark.codeBg": _R,
    "frontend.branding.theme.dark.codeText": _R,
    "frontend.branding.theme.dark.headerBg": _R,
    "frontend.branding.theme.dark.iconHeaderColor": _R,
    "frontend.branding.theme.dark.iconInputColor": _R,
    "frontend.branding.theme.dark.iconSidebarColor": _R,
    "frontend.branding.theme.dark.inputBg": _R,
    "frontend.branding.theme.dark.sourceCardBg": _R,
    "frontend.branding.theme.dark.sourcesBubbleBg": _R,
    "frontend.branding.theme.dark.textPrimary": _R,
    "frontend.branding.theme.dark.textSecondary": _R,
    "frontend.branding.theme.dark.textSidebarPrimary": _R,
    "frontend.branding.theme.dark.textSidebarSecondary": _R,
    "frontend.branding.theme.dark.textSidebarTertiary": _R,
    "frontend.branding.theme.dark.textOnAccent": _R,
    "frontend.branding.theme.dark.textTertiary": _R,
    "frontend.branding.theme.dark.traceBubbleBg": _R,
    "frontend.branding.theme.dark.userBubble": _R,
    "frontend.branding.theme.dark.welcomeCardBg": _R,
    "frontend.branding.theme.headerBg": _R,
    "frontend.branding.theme.light.accent": _R,
    "frontend.branding.theme.light.bgPage": _R,
    "frontend.branding.theme.light.bgSidebar": _R,
    "frontend.branding.theme.light.bgSidebarCollapsed": _R,
    "frontend.branding.theme.light.bgSidebarSubtle": _R,
    "frontend.branding.theme.light.bgSubtle": _R,
    "frontend.branding.theme.light.bgSurface": _R,
    "frontend.branding.theme.light.codeBg": _R,
    "frontend.branding.theme.light.codeText": _R,
    "frontend.branding.theme.light.headerBg": _R,
    "frontend.branding.theme.light.iconHeaderColor": _R,
    "frontend.branding.theme.light.iconInputColor": _R,
    "frontend.branding.theme.light.iconSidebarColor": _R,
    "frontend.branding.theme.light.inputBg": _R,
    "frontend.branding.theme.light.sourceCardBg": _R,
    "frontend.branding.theme.light.sourcesBubbleBg": _R,
    "frontend.branding.theme.light.textPrimary": _R,
    "frontend.branding.theme.light.textSecondary": _R,
    "frontend.branding.theme.light.textSidebarPrimary": _R,
    "frontend.branding.theme.light.textSidebarSecondary": _R,
    "frontend.branding.theme.light.textSidebarTertiary": _R,
    "frontend.branding.theme.light.textOnAccent": _R,
    "frontend.branding.theme.light.textTertiary": _R,
    "frontend.branding.theme.light.traceBubbleBg": _R,
    "frontend.branding.theme.light.userBubble": _R,
    "frontend.branding.theme.light.welcomeCardBg": _R,
    "frontend.branding.theme.textSidebarPrimary": _R,
    "frontend.branding.theme.textSidebarSecondary": _R,
    "frontend.branding.theme.textSidebarTertiary": _R,
    # ⚠ frontend.csp.* — controlo de seguranca. Acrescentar uma origem a
    #    script-src da pagina de chat do proprio cliente e um vector de XSS
    #    persistente. Entrou na v0.1.43; o gaibo esta pinado na v0.1.41, por isso
    #    ainda nao o ve — no dia em que subir o pin, cai dentro de `frontend`
    #    (area ja permitida) e fica editavel sem decisao nenhuma.
    "frontend.csp.extraConnectSrc": _I,
    "frontend.csp.extraFrameSrc": _I,
    "frontend.csp.extraImgSrc": _I,
    "frontend.csp.extraScriptSrc": _I,
    "frontend.csp.extraStyleSrc": _I,
    "frontend.features.enableDarkMode": _W,
    "frontend.features.enableDocumentUpload": _R,
    "frontend.features.enableInlineCitations": _W,
    "frontend.features.enableLlmSelector": _I,  # expoe a escolha de modelo ao utilizador final
    "frontend.features.enablePdfExport": _W,
    "frontend.features.enableDataExport": _W,
    "frontend.features.showFeedbackResolution": _W,
    "frontend.features.enableHome": _R,   # só a Genesis liga (Bruno, 27 Nov 2026); o cliente vê
    # Personalização do Início (v0.1.189): só aparência — quem vê cada área decide o core. O admin do cliente edita
    # no GAIBO (Bruno, 27 Nov 2026); ícones em lista fechada e cor com contraste validado no próprio schema.
    "frontend.home.title": _W,
    "frontend.home.lead": _W,
    "frontend.home.footer": _W,
    "frontend.home.areas": _W,
    # O endereço do GAIBO (v0.1.190): escreve-o o Studio a partir da instalação; o cliente não o muda — seria um link
    # do Início para qualquer site.
    "frontend.home.gaiboUrl": _I,
    "frontend.features.enablePipelineTrace": _R,
    "frontend.features.enableShare": _W,
    "frontend.features.shareAccess": _R,   # só a Genesis muda (decisão 3 Out) — como o auth.mode
    "frontend.features.enableSourcePreview": _W,
    "frontend.features.enableStarterPrompts": _W,
    "frontend.features.enableTTS": _R,
    "frontend.features.enableVoiceLoop": _R,
    "frontend.features.persistOriginals": _R,
    "frontend.features.renderSourcesSection": _W,
    "frontend.features.intakeTeam": _R,
    "frontend.features.intakeTeamHome": _R,
    "frontend.features.intakeTeamOnly": _R,
    "frontend.features.reviewQueue": _R,
    "frontend.features.reviewQueueHome": _R,
    "frontend.features.reviewQueueOnly": _R,
    "frontend.features.queueDashboard": _R,
    "frontend.features.showHistory": _W,
    "frontend.features.sourceClickAction": _W,
    "frontend.features.taskApi": _R,
    "frontend.features.toolWorkspace": _R,
    "frontend.features.turnOnVoiceRecorder": _R,
    "frontend.features.voiceMode": _R,
    "frontend.insightsPanel.clearable": _W,
    "frontend.insightsPanel.openOnLoad": _W,
    "frontend.insightsPanel.panelTypes": _W,
    "frontend.insightsPanel.providerBadge.icon": _W,
    "frontend.insightsPanel.providerBadge.label": _W,
    "frontend.insightsPanel.quickInsights.icon": _W,
    "frontend.insightsPanel.quickInsights.id": _W,
    "frontend.insightsPanel.quickInsights.label": _W,
    "frontend.insightsPanel.quickInsights.prompt": _W,
    "frontend.insightsPanel.quickInsights.questions.label": _W,
    "frontend.insightsPanel.quickInsights.questions.prompt": _W,
    "frontend.insightsPanel.title": _W,
    "frontend.language.default": _W,
    "frontend.language.enabled": _W,
    "frontend.legalNotice": _W,
    "frontend.llmModels": _I,  # ids provider:model:mode — escolha de modelo e custo nosso
    "frontend.llmDefaultId": _I,  # v0.1.169: o pré-selecionado de llmModels — mesma razão
    "frontend.privacyPolicyI18n": _W,
    "frontend.privacyPolicyUrl": _W,
    "frontend.shareDefaultExpiryDays": _W,
    "frontend.shareExpiryOptionsDays": _W,
    "frontend.starterPrompts.color": _W,
    "frontend.starterPrompts.description": _W,
    "frontend.starterPrompts.iconName": _W,
    "frontend.starterPrompts.prompt": _W,
    "frontend.starterPrompts.title": _W,
    "frontend.sttPhraseList": _W,
    "frontend.sttSilenceTimeoutMs": _I,  # afinacao do reconhecimento de fala
    "frontend.ttsPhoneticMap": _W,
    "frontend.ttsVoiceMap": _W,
    "frontend.welcomeMessage": _W,
    "frontend.welcomeMessageSize": _W,
    "frontend.welcomeMessageSizeMobile": _W,
    "frontend.welcomeSubtitle": _W,
    "frontend.widget.allowed_origins": _W,
    "frontend.widget.bubble_color": _W,
    "frontend.widget.bubble_icon_fit": _W,
    "frontend.widget.bubble_shape": _W,
    "frontend.widget.bubble_opacity_pct": _W,
    "frontend.widget.bubble_icon_scale_pct": _W,
    "frontend.widget.bubble_icon_url": _W,
    "frontend.widget.bubble_label": _W,
    "frontend.widget.bubble_size_px": _W,
    "frontend.widget.enabled": _W,
    "frontend.widget.greeting": _W,
    "frontend.widget.greeting_delay_s": _W,
    "frontend.widget.mobile_mode": _W,
    "frontend.widget.resizable": _W,
    "frontend.widget.draggable": _W,
    "frontend.widget.mode": _W,
    "frontend.widget.offset_x_px": _W,
    "frontend.widget.offset_y_px": _W,
    "frontend.widget.panel_height_px": _W,
    "frontend.widget.panel_width_px": _W,
    "frontend.widget.position": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Conformidade (AI Act) — dividido por QUEM e dono do facto
    # ──────────────────────────────────────────────────────────────────────
    "compliance.annex_iv_doc_url": _R,
    "compliance.annex_iv_generated_at": _R,
    "compliance.classification.annex_iii_answers": _R,
    "compliance.classification.classified_at": _R,
    "compliance.classification.classified_by": _R,
    "compliance.classification.justification": _R,
    "compliance.classification.legal_review_date": _W,
    "compliance.classification.legal_reviewer": _W,
    "compliance.classification.next_review_due": _W,
    "compliance.classification.reviewed_by_legal": _W,
    "compliance.classification.risk_level": _R,
    "compliance.deployer_content_responsibility": _R,
    "compliance.high_risk.enabled": _R,
    "compliance.high_risk.human_oversight_contact": _W,
    "compliance.high_risk.log_retention_days": _R,
    # retenção: o cliente vê, não altera — combinado com o GAIBO a 4 Nov 2026
    # (decisão do Bruno na triagem do backlog do GAIBO); alterar o prazo pede-se à
    # Genesis (mínimos de 180 d decididos pelo Bruno). Igual a
    # voice.transcription.retention_days, que já era só leitura.
    "compliance.retention.conversations_anonymous_days": _R,
    "compliance.retention.conversations_authenticated_days": _R,
    # v0.1.194 (R9): «guardar para sempre» é decisão do responsável com a Genesis — só leitura.
    "compliance.retention.conversations_anonymous_never": _R,
    "compliance.retention.conversations_authenticated_never": _R,
    # O PRAZO é decisão do deployer; guardar métricas sem conteúdo depois dele
    # é operação nossa (subcontratante) — o cliente vê, não altera.
    "compliance.retention.redact_on_expiry": _R,
    # v0.1.194 (2 Dez 2026, parecer dos regimes interno/externo, R1 e R6): o regime por fonte, o tipo de
    # responsável e o prazo do rasto interno. O cliente vê, não altera AINDA: o parecer pede que a alteração
    # tenha motivo escrito, registo imutável e aviso ao EPD — até o GAIBO ter isso, pede-se à Genesis, que o
    # grava no Studio com o motivo.
    "compliance.retention.internal_audit_days": _R,
    "compliance.subject_regime.sources": _R,
    "compliance.subject_regime.controller_type": _R,
    # v0.1.229: o caso especial e as regras decididas para a entidade. O cliente vê; muda-os a Genesis, com o motivo.
    "compliance.subject_regime.special_case": _R,
    "compliance.subject_regime.rule_decisions": _R,
    # 3 Dez 2026 (parecer do registo dos apagamentos de conversas dos colaboradores, D1): ligado por omissão; o
    # cliente vê, não altera AINDA — desligar exige motivo e a instrução do responsável, que a Genesis grava no
    # Studio (o core recusa a mudança sem o token do Studio, como o regime).
    "compliance.deletion_trail.enabled": _R,
    "compliance.deletion_trail.reason": _R,
    "compliance.deletion_trail.workers_informed_at": _R,
    "compliance.deletion_trail.dpo_informed_at": _R,
    "compliance.deletion_trail.lia_done_at": _R,
    "compliance.deletion_trail.policy_url": _R,
    "compliance.deletion_trail.controller_instruction_ref": _R,
    "compliance.high_risk.oversight_procedure_url": _W,
    "compliance.high_risk.serious_incident_contact": _W,
    "compliance.sector": _W,
    "compliance.use_case": _W,
    # v0.1.65 — registo de variações materiais de configuração. INTERNO por
    # decisão: é a nossa avaliação de continuidade do AI system (quem reviu,
    # se muda a classificação, notas para o dossier), não um painel do
    # cliente. O que o deployer precisa de saber chega-lhe pela documentação
    # Anexo IV gerada, que inclui estas entradas.
    "compliance.config_variations.capability": _I,
    "compliance.config_variations.activated_at": _I,
    "compliance.config_variations.purpose": _I,
    "compliance.config_variations.changes_intended_purpose": _I,
    "compliance.config_variations.changes_risk_classification": _I,
    "compliance.config_variations.new_models_or_data": _I,
    "compliance.config_variations.reviewed_by": _I,
    "compliance.config_variations.reviewed_at": _I,
    "compliance.config_variations.notes": _I,
    # v0.1.68 — campos jurídicos do registo (nota de 22 Set 2026). Internos
    # pelo mesmo motivo do resto do registo.
    "compliance.config_variations.config_version_assessed": _I,
    "compliance.config_variations.change_ref": _I,
    "compliance.config_variations.materiality": _I,
    "compliance.config_variations.legal_rationale": _I,
    "compliance.config_variations.controls_impacted": _I,
    "compliance.config_variations.evidence_refs": _I,
    "compliance.config_variations.required_actions.action": _I,
    "compliance.config_variations.required_actions.owner": _I,
    "compliance.config_variations.required_actions.done": _I,
    "compliance.config_variations.reassessment_triggers": _I,
    "compliance.config_variations.reassessment_notes": _I,
    # v0.1.68 — responsável pelo tratamento e canal para pedidos de titulares.
    # São factos do DEPLOYER (o cliente é o responsável; a Genesis é
    # subcontratante) — a ele cabe mantê-los certos.
    "compliance.data_subject_rights.controller_name": _W,
    "compliance.data_subject_rights.request_channel": _W,
    "compliance.data_subject_rights.dpo_contact": _W,
    # v0.1.217 (17 Dez 2026, passo 13B) — o responsável pelos agentes da frente, do lado do cliente: facto DELE (quem
    # responde pelo agente e o pode desligar), por isso editável por ele no GAIBO. Não decide nada no runtime.
    "compliance.agent_owner.name": _W,
    "compliance.agent_owner.role": _W,
    "compliance.agent_owner.contact": _W,
    # 19 Out 2026 — factos do AI Act Statement por deployment. INTERNO, como
    # as variações: é a avaliação da Genesis enquanto fornecedor (finalidade,
    # triagem do art. 5.º, DPA); ao cliente chega o documento gerado e aprovado.
    "compliance.statement.intended_purpose": _I,
    "compliance.statement.intended_users": _I,
    "compliance.statement.affected_persons": _I,
    "compliance.statement.territory": _I,
    "compliance.statement.out_of_scope_uses": _I,
    "compliance.statement.art50_4_relevance": _I,
    "compliance.statement.oversight_notes": _I,
    "compliance.statement.deployment_limitations": _I,
    "compliance.statement.deployer_instructions_ref": _I,
    "compliance.statement.dpa_ref": _I,
    "compliance.statement.art5_screening.screened_at": _I,
    "compliance.statement.art5_screening.reviewer": _I,
    "compliance.statement.art5_screening.areas": _I,
    "compliance.statement.art5_screening.notes": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Canal de voz
    # ──────────────────────────────────────────────────────────────────────
    "voice.aiDisclosure": _R,  # obrigacao AI Act Art. 50 no canal de voz
    "voice.category_hints": _W,
    "voice.cite_sources": _R,  # politica de grounding da voz decidida com a Genesis; o cliente ve-a
    "voice.deployment": _I,  # deployment Azure
    "voice.enabled": _R,
    "voice.greeting": _W,
    "voice.instructions": _I,  # prompt do canal de voz, derivado das capacidades
    "voice.kb_top_n": _I,
    "voice.language": _W,
    "voice.queue": _W,
    # voice.transcription.* — transcricao das conversas por voz no widget
    # GPT-Live (v0.1.68, 22 Set 2026). Entre v0.1.61 e v0.1.67 eram os tres
    # `internal` porque NAO havia consumidor e um campo de retencao visivel
    # faria acreditar numa transcricao que nao existia. O consumidor nasceu
    # (core `live_web.py`), e a exposicao reabre no mesmo commit, como estava
    # prometido: o cliente VE se a transcricao esta ligada e com que retencao
    # (e materia de DPA), mas quem a liga somos nos (client_read, nao write).
    # `model` continua sem consumidor — interno.
    "voice.transcription.enabled": _R,
    # v0.1.78: transcricao das CHAMADAS (so o assistente, fase 1). Mesma
    # regra do `enabled`: o cliente ve (materia de DPA), quem liga somos nos.
    "voice.transcription.phone": _R,
    "voice.transcription.model": _I,  # DEPRECADO (v0.1.149): sem consumidor desde a v0.1.32
    # v0.1.112: captura com consentimento na voz. Mesma regra da transcricao:
    # o cliente ve (materia de DPA), quem liga somos nos.
    "voice.capture.enabled": _R,
    # v0.1.212 (A-1): registo de todas as chamadas na inbox (só metadados). Mesma regra da captura: o cliente vê se
    # está ligado (matéria de DPA), quem liga somos nós; a fila e o estado do item informativo são configuração.
    "voice.call_register.enabled": _R,
    "voice.call_register.info_queue": _I,
    "voice.call_register.info_status": _I,
    "voice.transcription.retention_days": _R,
    # v0.1.169 (14 Nov 2026, pack da gravação): mesma regra do `phone` — o
    # cliente ve o que se capta e por quanto tempo (DPA), quem liga somos nos.
    "voice.transcription.caller": _R,
    "voice.transcription.caller_model": _I,  # deployment Azure
    # v0.1.177 (24 Nov 2026): transcricao FILTRADA das chamadas sem autorizacao.
    # Mesma regra do `phone`: o cliente ve (DPA), quem liga somos nos.
    "voice.transcription.filtered": _R,
    "voice.recording.enabled": _R,
    "voice.recording.retention_days": _R,
    "voice.recording.channels": _I,
    # O aviso falado vai para as instrucoes do modelo: o cliente le-o, nunca o
    # escreve por aqui (o Studio valida-o — sem aspas, quebras nem controlo).
    "voice.capture_notice": _R,
    # A prova da autorizacao: so o Studio a grava (upload + hash no servidor).
    # Tem dados pessoais (email de quem autorizou, quem registou) — interna.
    "voice.capture_consent.kind": _I,
    "voice.capture_consent.document_sha256": _I,
    "voice.capture_consent.document_blob": _I,
    "voice.capture_consent.document_receipt": _I,
    "voice.capture_consent.email_sender": _I,
    "voice.capture_consent.email_date": _I,
    "voice.capture_consent.email_subject": _I,
    "voice.capture_consent.legal_basis": _I,
    "voice.capture_consent.purpose": _I,
    "voice.capture_consent.dpa_updated": _I,
    "voice.capture_consent.notice_ack": _I,
    "voice.capture_consent.retention_ack": _I,
    "voice.capture_consent.recorded_by": _I,
    "voice.capture_consent.recorded_at": _I,
    "voice.transfer_number": _W,  # só telefone (transfer_target.phone_target)
    # destino SIP: encaminhamento nosso; um host SIP escrito pelo cliente desviava chamadas
    "voice.transfer_sip_uri": _I,
    # destinos por assunto (v0.1.107): o cliente gere-os como gere o número;
    # o SIP de cada um é nosso (mapa à parte, pela mesma razão)
    "voice.transfer_targets.id": _W,
    "voice.transfer_targets.label": _W,
    "voice.transfer_targets.description": _W,
    "voice.transfer_targets.number": _W,
    "voice.transfer_targets.default": _W,
    "voice.transfer_sip_uris": _I,
    # v0.1.110: para onde vai o resumo da chamada transferida — a equipa do
    # cliente, que o cliente gere como gere os destinos.
    "voice.transfer_summary_emails": _W,
    "voice.transfer_summary_to_queue": _W,
    "voice.voice": _W,
    "voice.phone_voice": _R,  # ha vozes da Azure mais caras: escolhe-se com a Genesis
    "voice.web.enabled": _R,
    # voice.web.engine / live_deployment — motor do widget (v0.1.68): infra
    # nossa (deployment, regiao, quota, fallback), nao e escolha do cliente.
    "voice.web.engine": _I,
    "voice.web.live_deployment": _I,
    # voice.agent.* — ponte voz → agente completo (v0.1.64, Set 2026). O
    # cliente vê se está ligada e em que modo; os tectos de espera e de fala
    # são afinação interna (a latência do core é nossa, não dele).
    "voice.agent.enabled": _R,
    "voice.agent.mode": _R,
    "voice.agent.timeout_s": _I,
    "voice.agent.max_speech_chars": _I,
    "voice.agent.phone_when_login_required": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Vozes TTS
    # ──────────────────────────────────────────────────────────────────────
    "voices.by_locale": _W,
    "voices.max_tts_chars": _I,
    "voices.phonetic_map": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Audio / STT
    # ──────────────────────────────────────────────────────────────────────
    "audio.disfluency_removal": _I,
    "audio.glossary": _W,
    # audio.live_* — transcricao de REUNIOES em tempo real pelo microfone
    # (v0.1.69, 23 Set 2026). O cliente VE se esta ligada (e materia de DPA
    # e de custo por hora), mas quem a liga somos nos — igual a
    # voice.transcription.enabled. O tecto da reuniao e infra nossa.
    "audio.live_transcription_enabled": _R,
    "audio.live_max_duration_min": _I,
    # Retenção das actas/áudios (v0.1.74): o cliente VÊ (é matéria de DPA);
    # quem define somos nós, como a própria transcrição.
    "audio.files_retention_days": _R,
    # Áudio das reuniões (v0.1.144): o cliente VÊ (DPA); quem define somos nós, como a das atas.
    "audio.meeting_audio_retention_days": _R,
    # Modo «Rápido» das reuniões (v0.1.147): como o cliente usa o espaço no dia a dia — escolha dele.
    "audio.meetings_quick_mode": _W,
    # Transcrições do Teams (v0.1.150): o cliente VÊ (DPA, consentimento do administrador dele); ligamos nós.
    "audio.teams_import_enabled": _R,
    # Ata de órgão autárquico (v0.1.76): ligar é decisão nossa (contratado, como
    # a transcrição); o órgão e a lista de membros do mandato são DO CLIENTE.
    "audio.municipal_minutes.enabled": _R,
    "audio.municipal_minutes.organ_type": _W,
    "audio.municipal_minutes.organ_name": _W,
    "audio.municipal_minutes.mandate": _W,
    "audio.municipal_minutes.recorder": _W,
    "audio.municipal_minutes.members.name": _W,
    "audio.municipal_minutes.members.role": _W,
    "audio.municipal_minutes.members.party": _W,
    "audio.municipal_minutes.members.substitute": _W,
    # 2 Nov 2026 (F2.4): previsto para o cliente no GAIBO (PII; nunca vai ao prompt); lá negado
    # (D-f) até à decisão 7 do ANALISE_cliente_no_gaibo.md
    "audio.municipal_minutes.members.email": _W,
    # v0.1.146 (F4): a permilagem/o capital de cada membro é do cliente (título constitutivo, registo)
    "audio.municipal_minutes.members.weight": _W,
    # Atas -> pedidos (v0.1.117, I30): o NOME de uma fila de reviewQueues.
    # Interno como a fila da captura (tools.config.record_contact_details.queue,
    # I24) e como o proprio reviewQueues: o cliente nao ve as chaves das filas,
    # logo nao pode escolher uma com sentido; quem liga somos nos (Studio).
    "audio.minutes_action_items_queue": _I,
    "audio.max_duration_min": _I,  # DEPRECADO (v0.1.149): o teto de um ficheiro e fixo (4 h) no core
    "audio.max_speakers": _I,
    "audio.phrase_bias": _I,
    "audio.phrase_list": _W,
    "audio.speech_locale": _W,

    # ──────────────────────────────────────────────────────────────────────
    # Ingestao
    # ──────────────────────────────────────────────────────────────────────
    "ingest.alerts.aging_hours": _W,
    "ingest.alerts.email": _W,
    "ingest.alerts.email_interval_hours": _W,
    "ingest.alerts.enabled": _W,
    # Domínios do próprio cliente (v0.1.157): mexe na identificação do cliente das
    # encomendas (core customer_mapping) — decisão de configuração da Genesis.
    "ingest.internal_domains": _I,
    "ingest.sources": _I,  # wiring de blob/containers

    # ──────────────────────────────────────────────────────────────────────
    # Tools — escopo comercial, nao preferencia
    # ──────────────────────────────────────────────────────────────────────
    # `tools.config.verify_documents.{labels,document_templates,rules,bid_documents.company_templates}` são escritos
    # pelo cliente (o `bid_documents.enabled` é só da Genesis, no Studio),
    # mas por rotas próprias do core (não pelo save genérico) — ver a docstring de
    # `tool_doc_verification.py`; NÃO abrir aqui.
    "tools.config": _I,  # mapa aberto: leva wiring do Foundry e a politica de captura (PII, base legal)
    "tools.enabled": _R,  # escopo contratado, nao preferencia de UI

    # ──────────────────────────────────────────────────────────────────────
    # Limites de tools
    # ──────────────────────────────────────────────────────────────────────
    "tool_limits.max_attached_doc_chars": _R,
    "tool_limits.max_image_total_mb": _R,
    "tool_limits.max_images_per_turn": _R,
    # Lever de CUSTO nosso (tokens por página em cada turno), como o attached_inline.
    "tool_limits.pdf_native_max_pages": _I,
    # Lever de CUSTO/qualidade nosso, como o anterior.
    "tool_limits.visual_attachments_position": _I,
    "tool_limits.image_detail": _I,
    "tool_limits.max_user_prompt_chars": _R,
    # C5 (v0.1.72): documento anexado INTEIRO no contexto. Interno (D6): e
    # uma alavanca de custo nossa — um turno frio no GPT-6 Astra com o tecto
    # cheio custa ~1,90 USD de input — e depende do modelo do cliente.
    "tool_limits.attached_inline.enabled": _I,
    "tool_limits.attached_inline.max_tokens": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Memoria de utilizador
    # ──────────────────────────────────────────────────────────────────────
    "memory.enabled": _R,
    "memory.max_facts": _I,
    "memory.min_confidence": _I,
    "memory.extraction_mode": _R,
    "memory.seed_from_identity": _R,
    "memory.exclude_special_categories": _R,
    # T2 (v0.1.58): memoria declarada — o questionario e conteudo do cliente.
    "memory.about_me_enabled": _R,
    "memory.about_me_max_chars": _I,
    "memory.onboarding_title": _W,
    "memory.onboarding_intro": _W,
    "memory.onboarding.key": _W,
    "memory.onboarding.question": _W,
    "memory.onboarding.options": _W,
    "memory.onboarding.usage_hint": _W,
    "memory.relevance_top_k": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Multi-perfil
    # ──────────────────────────────────────────────────────────────────────
    "multiProfile.disabledSlugs": _R,
    "multiProfile.enabled": _R,
    "multiProfile.invalidSlugBehavior": _I,  # comportamento de fallback do router
    "multiProfile.slugs": _R,
    # v0.1.124: Partilhada/Separada de uma variante — só a Genesis (Studio).
    "variantMode": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Acesso convidado — limites que a Genesis define
    # ──────────────────────────────────────────────────────────────────────
    "guestAccess.dailyBudgetEur": _I,  # teto de gasto nosso
    "guestAccess.enabled": _R,
    # Quem pode entrar (v0.1.72, contrato 42): controlo de acesso — Genesis
    # decide com o cliente e configura no Studio; expor ao cliente no GAIBO é
    # decisão futura (é uma fronteira de segurança).
    "access.allowedRoles": _I,
    # team.* (v0.1.114): equipa e papéis do produto — previsto para o cliente;
    # fechado no GAIBO por decisão (§C.3 do handoff de 16 Nov 2026; o §18 é que
    # decide a ordem de abrir `team.entry`/`team.modules.*`) — hoje configura a
    # Genesis no Studio. As PESSOAS não vivem no perfil (core).
    "team.enabled": _W,
    "team.entry": _W,
    "team.modules.approvals": _W,
    "team.modules.queues": _W,
    "team.modules.intake": _W,
    "team.modules.docver": _W,
    "team.modules.variant_access": _W,
    "team.modules.cv": _W,
    "team.modules.minutes": _W,
    "team.modules.documents": _W,
    "team.roles.id": _W,
    "team.roles.label": _W,
    "team.roles.capabilities": _W,
    "team.roles.entra.roles": _W,
    "team.roles.entra.groups": _W,
    # v0.1.165: avisos à equipa por área — do cliente; os únicos de `team.*` que o
    # GAIBO abre (exceção no AREA_FLOOR, só no principal; §7 do handoff de 16 Nov
    # 2026, decisão do GAIBO). A Genesis liga-os também no Studio.
    "team.notify.queues.new": _W,
    "team.notify.queues.stale": _W,
    "team.notify.docver.new": _W,
    "team.notify.docver.stale": _W,
    # v0.1.123: fase 2 da «Saúde da equipa» — só a Genesis, depois do DPO.
    "team.insights_phase2": _I,
    # v0.1.182 (nível 2 da P15): números por pessoa no painel do agente. O cliente LÊ o estado e os registos
    # (são dele); só a Genesis grava — ligar é uma decisão jurídica do cliente que a Genesis regista no Studio
    # (como `team.insights_phase2`). A capacidade `team.people_numbers` dos papéis segue `team.roles.capabilities`.
    "team.people_numbers.enabled": _R,
    "team.people_numbers.legal_basis.text": _R,
    "team.people_numbers.legal_basis.date": _R,
    "team.people_numbers.legal_basis.channel": _R,
    "team.people_numbers.legal_basis.by": _R,
    "team.people_numbers.workers_informed.text": _R,
    "team.people_numbers.workers_informed.date": _R,
    "team.people_numbers.workers_informed.channel": _R,
    "team.people_numbers.workers_informed.by": _R,
    # actionLedger.* (v0.1.115): registo das ações — previsto para o cliente;
    # fechado no GAIBO por decisão (§C.3 do handoff de 16 Nov 2026), liga a
    # Genesis no Studio (num cliente de alto risco regista sempre, ligado ou não).
    "actionLedger.enabled": _W,
    "actionLedger.retention_days": _W,
    # v0.1.156: «Testemunha selada» (Locked) — só a Genesis: o storage do cliente
    # deixa de se poder apagar até ao fim do prazo.
    "actionLedger.witness_sealed": _I,
    # v0.1.158: carimbo temporal RFC 3161 (pública / qualificada / desligado) — só a
    # Genesis: o prestador qualificado tem contrato e custo.
    "actionLedger.timestamping": _I,
    # v0.1.215 (T-2a): registar quem consulta e encerra — só a Genesis (monitorização dos operadores do cliente).
    "actionLedger.record_reads": _I,
    # v0.1.226: ensaiar as regras no histórico — só a Genesis (uso novo dos dados, com instrução do cliente).
    "actionLedger.rule_rehearsal": _I,
    "actionLedger.rule_rehearsal_instruction.reference": _I,
    "actionLedger.rule_rehearsal_instruction.date": _I,
    # agentic.* (A1 do core agêntico, 20 Out 2026): tarefas do agente — a
    # Genesis configura tudo no Studio. Desde 4 Nov 2026 (passo 1 do épico
    # «Agente colega», P8) o cliente LIGA e DESLIGA no GAIBO (é o seu travão);
    # orçamentos, verificação e fontes de eventos continuam só da Genesis.
    "agentic.enabled": _W,
    "agentic.budget.steps": _I,
    "agentic.budget.writes": _I,
    "agentic.budget.wall_clock_hours": _I,
    # v0.1.132 (A3): teto de custo, lista de passos visível no chat e (A2) a
    # releitura depois das escritas — também só a Genesis.
    "agentic.budget.cost_eur": _I,
    "agentic.plan_visible": _I,
    # Passo 5D (26 Nov 2026): plano com critérios — custa tokens; só a Genesis o liga, por frente.
    "agentic.plan_criteria": _I,
    "agentic.verify": _I,
    # v0.1.182 (passo 15, A6-b): procedimentos em SKILL.md — só a Genesis, pelo ecrã «Procedimentos»
    # (importar, rever, aprovar, retirar). O cliente importar e aprovar os dele no GAIBO entra no handoff
    # único do fim do épico (a área `agentic` está no AREA_FLOOR).
    "agentic.skills.name": _I,
    "agentic.skills.version": _I,
    "agentic.skills.description": _I,
    "agentic.skills.body": _I,
    "agentic.skills.status": _I,
    "agentic.skills.source": _I,
    "agentic.skills.fronts": _I,
    "agentic.skills.where": _I,
    "agentic.skills.origin": _I,
    "agentic.skills.license": _I,
    "agentic.skills.license_accepted": _I,
    "agentic.skills.compatibility": _I,
    "agentic.skills.allowed_tools": _I,
    "agentic.skills.warnings": _I,
    "agentic.skills.digest": _I,
    "agentic.skills.proposed_by": _I,
    "agentic.skills.proposed_at": _I,
    "agentic.skills.approved_by": _I,
    "agentic.skills.approved_at": _I,
    "agentic.skills.retired_at": _I,
    # v0.1.183 (A6-c): pacotes de regras — só a Genesis, pelo ecrã «Pacotes de regras» (importar, rever os
    # testes e as lacunas, aprovar, retirar). Os emissores de confiança vivem no ambiente do core, nunca aqui.
    "agentic.packages.ref": _I,
    "agentic.packages.status": _I,
    "agentic.packages.mode": _I,
    "agentic.packages.fronts": _I,
    "agentic.packages.files": _I,
    "agentic.packages.imported_by": _I,
    "agentic.packages.imported_at": _I,
    "agentic.packages.approved_by": _I,
    "agentic.packages.approved_at": _I,
    "agentic.packages.retired_at": _I,
    # A4 (28 Out 2026): fontes do webhook de entrada — só Genesis (segredos e redes).
    "agentic.events.sources.id": _I,
    "agentic.events.sources.enabled": _I,
    "agentic.events.sources.events": _I,
    "agentic.events.sources.ips": _I,
    # v0.1.182 (passo 8 do épico «Agente colega»): autorizações permanentes das pessoas — só a Genesis abre as
    # categorias (o que cada uma cobre e o prazo máximo). A pessoa dá e revoga no chat; ver/revogar no GAIBO entra
    # no handoff único do fim do épico (exposição a rever então).
    "agentic.user_mandates.enabled": _I,
    "agentic.user_mandates.categories.id": _I,
    "agentic.user_mandates.categories.label": _I,
    "agentic.user_mandates.categories.actions": _I,
    "agentic.user_mandates.categories.max_days": _I,
    "agentic.user_mandates.categories.action_labels.action": _I,
    "agentic.user_mandates.categories.action_labels.label": _I,
    # v0.1.207 (passo 10 F3, D6): a agenda do agente — a Genesis liga (como as conversas de qualificação).
    "agentic.calendar.provider": _I,
    "agentic.calendar.server": _I,
    "agentic.calendar.control_mailbox": _I,
    "agentic.calendar.hours.start": _I,
    "agentic.calendar.hours.end": _I,
    "agentic.calendar.hours.business_days_only": _I,
    "agentic.calendar.duration_minutes": _I,
    "agentic.calendar.slots": _I,
    "agentic.calendar.lookahead_days": _I,
    "agentic.calendar.min_notice_hours": _I,
    # v0.1.218 (passo 13 do épico «Agente colega»): o assistente servido por MCP. O cliente LIGA e DESLIGA no GAIBO
    # (é ele que decide abrir o assistente ao Claude/Copilot da sua organização) e VÊ que aplicações estão
    # autorizadas; a app do Entra, a lista de aplicações e as ferramentas são da Genesis (Studio), porque mexem no
    # login e no que o assistente expõe.
    "mcpServer.enabled": _W,
    "mcpServer.app_id": _I,
    "mcpServer.clients.id": _I,
    "mcpServer.clients.label": _R,
    "mcpServer.clients.kind": _R,
    "mcpServer.clients.app_id": _I,
    "mcpServer.clients.enabled": _R,
    # v0.1.220 (passo 13B): o mesmo assistente por A2A. Ligar/desligar na frente é do cliente (como o MCP); por que
    # protocolo cada aplicação pode chamar é da Genesis (mexe no que fica aberto a agentes de fora) — o cliente vê.
    "mcpServer.clients.a2a": _R,
    "mcpServer.a2a.enabled": _W,
    "mcpServer.tools.ask_assistant": _I,
    "mcpServer.tools.request_status": _I,
    "mcpServer.tools.queue_read": _I,
    # channels.* (v0.1.163, carril C1a do pack dos canais): as ENTRADAS são da
    # Genesis (caixas, fontes). As ROTAS passaram a client_write na v0.1.164
    # (C1b, decisão do Bruno de 11 Nov 2026): condições, destino, frente,
    # junção e recibo. ⚠️ A área deixa de ser inteiramente interna: o teste das
    # áreas do GAIBO já não falha fechado no re-pin — o GAIBO põe `channels` no
    # AREA_FLOOR e abre as rotas por exceção NO MESMO commit do re-pin
    # (handoff codigo/HANDOFF_gaibo_channels_area_floor.md).
    "channels.inputs.id": _I,
    "channels.inputs.channel": _I,
    "channels.inputs.enabled": _I,
    "channels.inputs.ingest_source": _I,
    "channels.inputs.label": _I,
    "channels.routes.id": _W,
    "channels.routes.enabled": _W,
    "channels.routes.inputs": _W,
    "channels.routes.label": _W,
    "channels.routes.when.all.field": _W,
    "channels.routes.when.all.op": _W,
    "channels.routes.when.all.value": _W,
    "channels.routes.when.any.field": _W,
    "channels.routes.when.any.op": _W,
    "channels.routes.when.any.value": _W,
    "channels.routes.to.module": _W,
    "channels.routes.to.queue": _W,
    "channels.routes.to.front": _W,
    "channels.routes.to.join.by": _W,
    "channels.routes.to.join.window_days": _W,
    "channels.routes.to.receipt.enabled": _W,
    "channels.routes.to.receipt.list_refused": _W,
    # channels.outbound (v0.1.172, C2-mín): que tipos de saída a Genesis liga.
    # Interno: o agente a contactar pessoas tem níveis de consentimento por kind
    # (core); o GAIBO só com handoff e decisão.
    "channels.outbound.kinds.kind": _I,
    "channels.outbound.kinds.enabled": _I,
    "channels.outbound.kinds.language": _I,
    # v0.1.174 (passo 6 do épico): a política de contacto do agente é do cliente (fora das listas).
    "channels.outbound.contact.hours.start": _W,
    "channels.outbound.contact.hours.end": _W,
    "channels.outbound.contact.hours.business_days_only": _W,
    "channels.outbound.contact.answer_max_hours": _W,
    # v0.1.177 (peça 3): ligar o agente do chat a contactar colegas é decisão da Genesis (como os tipos).
    "channels.outbound.contact.from_chat": _I,
    # v0.1.177 (peça 4): a caixa das respostas por email é infraestrutura da Genesis (como as fontes de ingestão).
    "channels.outbound.contact.reply_source": _I,
    # v0.1.182 (passo 9): canais do contacto (SMS custa dinheiro) e teto mensal de SMS — a Genesis liga.
    "channels.outbound.contact.channels": _I,
    "channels.outbound.contact.sms_per_month": _I,
    # v0.1.226 (passo 11): perguntar a colegas no Teams — a Genesis liga com a instrução escrita do cliente.
    "channels.outbound.contact.teams.enabled": _I,
    "channels.outbound.contact.teams.free_text": _I,
    "channels.outbound.contact.teams.instruction.given_by": _I,
    "channels.outbound.contact.teams.instruction.role": _I,
    "channels.outbound.contact.teams.instruction.date": _I,
    "channels.outbound.contact.teams.instruction.text_version": _I,
    "channels.outbound.contact.teams.instruction.reference": _I,
    # v0.1.205 (passo 10): formulários das conversas de qualificação — a Genesis configura (GAIBO no handoff do fim).
    "channels.outbound.contact.qualification.forms.id": _I,
    "channels.outbound.contact.qualification.forms.label": _I,
    "channels.outbound.contact.qualification.forms.goal": _I,
    "channels.outbound.contact.qualification.forms.fields.name": _I,
    "channels.outbound.contact.qualification.forms.fields.label": _I,
    "channels.outbound.contact.qualification.forms.fields.help": _I,
    "channels.outbound.contact.qualification.forms.fields.type": _I,
    "channels.outbound.contact.qualification.forms.fields.required": _I,
    "channels.outbound.contact.qualification.forms.fields.choices": _I,
    "channels.outbound.contact.qualification.max_messages": _I,
    # v0.1.233: responder a dúvidas com documentos confirmados para o público — a Genesis configura com o cliente.
    "channels.outbound.contact.qualification.answers_enabled": _I,
    "channels.outbound.contact.qualification.answers_front": _I,
    "channels.outbound.contact.qualification.answers_text": _I,
    "channels.outbound.contact.qualification.answers_documents.source": _I,
    "channels.outbound.contact.qualification.answers_documents.title": _I,
    "channels.outbound.contact.qualification.answers_documents.version": _I,
    "channels.outbound.contact.qualification.answers_documents.updated": _I,
    "channels.outbound.contact.qualification.answers_documents.valid_until": _I,
    "channels.outbound.contact.qualification.answers_documents.confirmed_by": _I,
    "channels.outbound.contact.qualification.answers_documents.confirmed_at": _I,
    "channels.outbound.contact.qualification.handoff_topics": _I,
    "channels.outbound.contact.qualification.handoff_reply.who": _I,
    "channels.outbound.contact.qualification.handoff_reply.business_days": _I,
    "channels.outbound.contact.qualification.answers_improve": _I,
    # v0.1.206 (passo 10 F2b, D8): os textos-modelo — o cliente escreve e aprova (GAIBO); a Genesis no Studio.
    "channels.outbound.contact.templates.id": _W,
    "channels.outbound.contact.templates.label": _W,
    "channels.outbound.contact.templates.kind": _W,
    "channels.outbound.contact.templates.lang": _W,
    "channels.outbound.contact.templates.text": _W,
    "channels.outbound.contact.templates.variables.name": _W,
    "channels.outbound.contact.templates.variables.source": _W,
    "channels.outbound.contact.templates.variables.path": _W,
    "channels.outbound.contact.templates.variables.choices": _W,
    "channels.outbound.contact.templates.status": _W,
    "channels.outbound.contact.templates.digest": _W,
    "channels.outbound.contact.templates.approved_by": _W,
    "channels.outbound.contact.templates.approved_at": _W,
    "channels.outbound.contact.templates.client_ref": _W,
    # channels.outbound.deliveries (v0.1.172, C2-mín fase 5): entregas a um GED (o mapeamento do Filedoc).
    "channels.outbound.deliveries.id": _I,
    "channels.outbound.deliveries.enabled": _I,
    "channels.outbound.deliveries.label": _I,
    "channels.outbound.deliveries.when.module": _I,
    "channels.outbound.deliveries.when.event": _I,
    "channels.outbound.deliveries.to.transport": _I,
    "channels.outbound.deliveries.to.server": _I,
    "channels.outbound.deliveries.to.connector": _I,
    "channels.outbound.deliveries.record.record_type": _I,
    "channels.outbound.deliveries.record.subtype": _I,
    "channels.outbound.deliveries.record.company_id": _I,
    "channels.outbound.deliveries.record.support_type_id": _I,
    "channels.outbound.deliveries.record.classification": _I,
    "channels.outbound.deliveries.record.confidential": _I,
    "channels.outbound.deliveries.record.subject.source": _I,
    "channels.outbound.deliveries.record.subject.literal": _I,
    "channels.outbound.deliveries.record.subject.template": _I,
    "channels.outbound.deliveries.record.from_user": _I,
    "channels.outbound.deliveries.record.to.user_id": _I,
    "channels.outbound.deliveries.record.to.email": _I,
    "channels.outbound.deliveries.record.dynamic_fields": _I,
    "channels.outbound.deliveries.process.by": _I,
    "channels.outbound.deliveries.process.from": _I,
    "channels.outbound.deliveries.files.main": _I,
    "channels.outbound.deliveries.files.extra": _I,
    "channels.outbound.deliveries.route.routing_type": _I,
    "channels.outbound.deliveries.route.to.user_id": _I,
    "channels.outbound.deliveries.route.to.group_id": _I,
    "channels.outbound.deliveries.route.to.email": _I,
    "channels.outbound.deliveries.route.message.source": _I,
    "channels.outbound.deliveries.route.message.literal": _I,
    "channels.outbound.deliveries.route.message.template": _I,
    "channels.outbound.deliveries.route.deadline_days": _I,
    "channels.outbound.deliveries.route.confidential": _I,
    # Inquéritos de satisfação (v0.1.232, 25 Dez 2026): na fase 1 só a Genesis os configura, no Studio; o GAIBO na fase 3.
    "surveys.items.id": _I,
    "surveys.items.name": _I,
    "surveys.items.enabled": _I,
    "surveys.items.moment": _I,
    "surveys.items.mode": _I,
    "surveys.items.questions.id": _I,
    "surveys.items.questions.type": _I,
    "surveys.items.questions.text": _I,
    "surveys.items.questions.low": _I,
    "surveys.items.questions.high": _I,
    "surveys.items.questions.options.id": _I,
    "surveys.items.questions.options.text": _I,
    "surveys.items.comment.label": _I,
    "surveys.workers_informed.by": _I,
    "surveys.workers_informed.date": _I,
    "surveys.complaint_url": _I,
    # A-3b (Dez 2026): assuntos e freguesias de um pedido, por frente. É o vocabulário do domínio do cliente
    # (`_W`); as regras e as rotas citam o `id`. Os serviços e as caixas não vivem aqui (ficam nas rotas).
    "request_catalog.subjects.id": _W,
    "request_catalog.subjects.label": _W,
    "request_catalog.parishes.id": _W,
    "request_catalog.parishes.label": _W,
    # A-3b (v0.1.212): as regras de prioridade aprovadas pelo Município, por frente — como o catálogo que citam.
    "request_priority.rules.id": _W,
    "request_priority.rules.when": _W,
    "request_priority.rules.urgency": _W,
    "request_priority.default_urgency": _W,
    "access.allowedGroups": _I,
    "access.allowedEmailDomains": _I,
    "access.allowedProviders": _I,
    "guestAccess.rateLimits.perDay": _R,
    "guestAccess.rateLimits.perHour": _R,
    "guestAccess.rateLimits.perMinute": _R,
    "guestAccess.realtimeSessionEstEur": _I,  # estimativa de custo nossa
    "guestAccess.uploads.enabled": _R,
    "guestAccess.uploads.maxFiles": _R,
    "guestAccess.uploads.maxMb": _R,
    "guestAccess.uploads.pdfOnly": _R,

    # ──────────────────────────────────────────────────────────────────────
    # Orquestracao
    # ──────────────────────────────────────────────────────────────────────
    "orchestration.agent_planner": _I,
    "orchestration.allow_web": _R,  # o cliente tem de saber se o bot pesquisa na web; ligar/desligar e nosso
    "orchestration.parallel_tools": _I,
    "orchestration.retrieval_strategy": _I,

    # ──────────────────────────────────────────────────────────────────────
    # RAG — motor interno, INTEIRO fechado
    # ⚠ AREA INTEIRA INTERNA. Sao 39 knobs do motor de RAG. Quatro deles
    #    (min_score, refuse_pregen_min_score, weak_grounding_ceiling,
    #    faithfulness_overlap_skip) sao os pisos anti-invencao: baixa-los desliga,
    #    em silencio, a protecao que impede o bot de inventar. Nenhum cliente tem
    #    como raciocinar sobre isto, e o efeito de errar nao e visivel na UI.
    # ──────────────────────────────────────────────────────────────────────
    "retrieval.category_filter": _I,
    "retrieval.chars_per_chunk": _I,
    "retrieval.context_include_source_fields": _I,
    "retrieval.context_top_k": _I,
    "retrieval.enable_rerank": _I,
    "retrieval.faithfulness_overlap_skip": _I,
    "retrieval.force_diversity": _I,
    "retrieval.fuzzy_correction": _I,
    "retrieval.gpt_rerank_broad": _I,
    "retrieval.indexes.name": _I,
    "retrieval.indexes.rerank_mode": _I,
    "retrieval.indexes.weight": _I,
    "retrieval.latest_version.date_field": _I,
    "retrieval.latest_version.enabled": _I,
    "retrieval.latest_version.family_field": _I,
    "retrieval.latest_version.intent_patterns": _I,
    "retrieval.latest_version.strategy": _I,
    "retrieval.latest_version.version_field": _I,
    "retrieval.latest_version.year_segment_regex": _I,
    "retrieval.min_score": _I,
    "retrieval.neighbor_expansion.enabled": _I,
    "retrieval.neighbor_expansion.max_added": _I,
    "retrieval.neighbor_expansion.top_anchors": _I,
    "retrieval.neighbor_expansion.window": _I,
    "retrieval.refuse_pregen_min_score": _I,
    "retrieval.rerank_chars_per_source": _I,
    "retrieval.rerank_top_k": _I,
    "retrieval.search_index_names": _I,
    "retrieval.source_priority.enabled": _I,
    "retrieval.source_priority.internal_markers": _I,
    "retrieval.source_priority.label_overrides": _I,
    "retrieval.source_priority.legal_allowlist": _I,
    "retrieval.source_priority.reranker_floor": _I,
    "retrieval.source_priority.strategy": _I,
    "retrieval.source_priority.tier_field": _I,
    "retrieval.source_url_sas_ttl_days": _I,
    "retrieval.top_k": _I,
    "retrieval.topicality_gate": _I,
    "retrieval.weak_grounding_ceiling": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Runtime — modelos e timeouts
    # Modelos e timeouts. Mudar aqui muda custo e latencia da frota.
    # ──────────────────────────────────────────────────────────────────────
    "runtime.agent_mode": _I,
    "runtime.agent_model": _I,
    "runtime.internal_model": _I,
    "runtime.max_history_items": _I,
    "runtime.max_turns": _I,
    "runtime.summary_every_n_turns": _I,

    # ──────────────────────────────────────────────────────────────────────
    # MCP — integracoes e credenciais
    # ⚠ AREA INTEIRA INTERNA. Contem slots de credencial (auth.token,
    #    auth.client_secret) e o flag `trusted`, que decide se uma tool externa
    #    corre sem confirmacao.
    #    Nota (§C.4 do handoff de 16 Nov 2026): apesar de `internal`, os
    #    servidores são escritos pelo cliente pela consola MCP do core (rota
    #    própria, ecrã Integrações do GAIBO, BACKLOG 3.1151) — nunca pelo save
    #    do perfil —, como a Verificação Documental. O nível continua `internal`:
    #    a montra do perfil não os mostra nem grava.
    # ──────────────────────────────────────────────────────────────────────
    "mcp.confirm_actions": _I,
    "mcp.disabledServers": _I,
    "mcp.discovery_cache_ttl_seconds": _I,
    "mcp.enabled": _I,
    "mcp.servers.auth.audience": _I,
    "mcp.servers.auth.authorize_url": _I,
    "mcp.servers.auth.client_id": _I,
    "mcp.servers.auth.client_id_env": _I,
    "mcp.servers.auth.client_secret": _I,
    "mcp.servers.auth.client_secret_env": _I,
    "mcp.servers.auth.issuer": _I,
    "mcp.servers.auth.per_user": _I,
    "mcp.servers.auth.variant_scope": _I,
    "mcp.servers.auth.revocation_url": _I,
    "mcp.servers.auth.scopes": _I,
    "mcp.servers.auth.token": _I,
    "mcp.servers.auth.token_env": _I,
    "mcp.servers.auth.header_name": _I,
    "mcp.servers.auth.token_url": _I,
    "mcp.servers.auth.type": _I,
    "mcp.servers.enabled": _I,
    "mcp.servers.chat": _I,
    "mcp.servers.chat_tools_off": _I,
    "mcp.servers.erp": _I,
    "mcp.servers.name": _I,
    "mcp.servers.protocol_era": _I,
    "mcp.servers.read_tools": _I,
    "mcp.servers.roles.record.tool": _I,  # v0.1.206: papéis do servidor (record:, acting_for)
    "mcp.servers.roles.record.id_param": _I,
    "mcp.servers.roles.record.email_field": _I,
    "mcp.servers.roles.record.phone_field": _I,
    "mcp.servers.roles.record.name_field": _I,
    "mcp.servers.roles.acting_for_param": _I,
    "mcp.servers.roles.calendar.free_busy.tool": _I,  # v0.1.207: a agenda (passo 10 F3)
    "mcp.servers.roles.calendar.free_busy.start_param": _I,
    "mcp.servers.roles.calendar.free_busy.end_param": _I,
    "mcp.servers.roles.calendar.free_busy.busy_field": _I,
    "mcp.servers.roles.calendar.free_busy.busy_start": _I,
    "mcp.servers.roles.calendar.free_busy.busy_end": _I,
    "mcp.servers.roles.calendar.create_event.tool": _I,
    "mcp.servers.roles.calendar.create_event.start_param": _I,
    "mcp.servers.roles.calendar.create_event.end_param": _I,
    "mcp.servers.roles.calendar.create_event.title_param": _I,
    "mcp.servers.roles.calendar.create_event.note_param": _I,
    "mcp.servers.roles.calendar.create_event.id_field": _I,
    "mcp.servers.signing.enabled": _I,
    "mcp.servers.timeout_seconds": _I,
    "mcp.servers.tool_prefix": _I,
    "mcp.servers.trusted": _I,
    "mcp.servers.trusted_data": _I,  # v0.1.158: fonte de verdade dos valores (provenance)
    "mcp.servers.url": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Contactos / CRM
    # Wiring de identidade/CRM.
    # ──────────────────────────────────────────────────────────────────────
    "contacts.attribute_paths": _I,
    "contacts.display_name_path": _I,
    "contacts.enabled": _I,
    "contacts.identity_fields": _I,
    "contacts.link_intake": _I,
    "contacts.link_meetings": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Cache de queries
    # Cache interna.
    # ──────────────────────────────────────────────────────────────────────
    "query_cache.enabled": _I,
    "query_cache.index_version": _I,
    "query_cache.ttl_seconds": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Precos — estrutura de custo da Genesis
    # Estrutura de custo da Genesis. Nunca sai para o cliente.
    # ──────────────────────────────────────────────────────────────────────
    "pricing.currency": _I,
    "pricing.image_models": _I,
    "pricing.models": _I,
    "pricing.usd_to_eur": _I,

    # ──────────────────────────────────────────────────────────────────────
    # Filas de revisao
    # ──────────────────────────────────────────────────────────────────────
    "reviewQueues": _I,  # nome de fila invalido cria filas fantasma em Cosmos

    # ──────────────────────────────────────────────────────────────────────
    # Regras por ação (v0.1.109, D1 do pack das Ações): o cliente decide o
    # que o SEU bot pode fazer. Fora de `mcp.*` (interno: credenciais,
    # `trusted`); os mínimos de segurança vivem no código do core. Fechado no
    # GAIBO por decisão (§C.3 do handoff de 16 Nov 2026): grava a Genesis no Studio.
    # ──────────────────────────────────────────────────────────────────────
    "actionRules.enabled": _W,
    "actionRules.rules.id": _W,
    "actionRules.rules.action": _W,
    "actionRules.rules.mode": _W,
    "actionRules.rules.limits.param": _W,
    "actionRules.rules.limits.op": _W,
    "actionRules.rules.limits.value": _W,
    "actionRules.rules.limits.currency": _W,
    "actionRules.rules.limits.over": _W,
    # F4 (v0.1.116): limites por período.
    "actionRules.rules.period_limits.period": _W,
    "actionRules.rules.period_limits.per": _W,
    "actionRules.rules.period_limits.max": _W,
    "actionRules.rules.period_limits.sum_param": _W,
    "actionRules.rules.period_limits.currency": _W,
    "actionRules.rules.period_limits.over": _W,
    "actionRules.rules.approval.queue": _W,
    # F2 (v0.1.113): quem aprova, prazo e emails — do cliente, como a fila.
    "actionRules.rules.approval.roles": _W,
    "actionRules.rules.approval.groups": _W,
    "actionRules.rules.approval.expires_hours": _W,
    "actionRules.rules.approval.notify_emails": _W,
    "actionRules.rules.variants": _W,
    "actionRules.rules.log_only": _W,
    "actionRules.rules.note": _W,
    # v0.1.158 (valores de origem não confiável): os campos sensíveis são da regra
    # (do cliente, como os limites); o modo é visto pelo cliente e mudado pela
    # Genesis — passa de «só registar» a «pedir aprovação» depois de medir.
    "actionRules.rules.sensitive_params": _W,
    "actionRules.untrusted_values.mode": _R,
    # v0.1.229 (aprovação confirmada com chave de acesso): o cliente vê o modo; muda-o a Genesis com ele, porque obriga
    # trabalhadores dele e pede a instrução escrita antes. A justificação e a instrução são registo da Genesis.
    "actionRules.signed_approval.mode": _R,
    "actionRules.signed_approval.refuse_synced": _R,
    "actionRules.signed_approval.required_reason": _I,
    "actionRules.signed_approval.instruction.given_by": _I,
    "actionRules.signed_approval.instruction.role": _I,
    "actionRules.signed_approval.instruction.date": _I,
    "actionRules.signed_approval.instruction.text_version": _I,
    "actionRules.signed_approval.instruction.reference": _I,
    "actionRules.signed_approval.instruction.mode": _I,
    "actionRules.rules.approval.signature": _R,
    "actionRules.rules.approval.signature_reason": _I,
    # Calendário de negócio (v0.1.77): os feriados municipais e as tolerâncias
    # são DO CLIENTE (quem os conhece é ele); o país e o fim de semana vê-os,
    # decidimo-los nós no arranque.
    "calendar.national": _R,
    "calendar.weekend": _R,
    "calendar.holidays": _W,
    # Questionários regulados (v0.1.79, épico Intake). INTERNO por inteiro até
    # o core os ler: a regra «campo sem consumidor fica escondido». Quando o
    # percurso existir, abrem-se por caminho exacto o que o cliente vê
    # (perguntas, textos) e o que edita (glossário); a metodologia — pesos,
    # limiares, regras — fica SEMPRE interna (nunca visível a quem responde).
    "intake.definitions": _I,
    # v0.1.198 (parecer jurídico de 4 Dez 2026, Q5/K7): o regime dos processos no fim do prazo — decisão da
    # entidade com o serviço de arquivo, escrita pela Genesis no Studio.
    "intake.archival_regime": _I,
    # ──────────────────────────────────────────────────────────────────────
    # Excepções por caminho exacto dentro de mapas abertos
    #
    # `tools.config` é interno em bloco, mas o TEXTO de prompt de algumas tools
    # é do cliente. Caminhos exactos, nunca prefixos: os modelos de tool-config
    # são `extra="allow"`, e um prefixo admitiria chaves inventadas.
    # Deliberadamente ausentes: `tools.config.record_contact_details.*` —
    # `notify_emails` é um canal de saída de PII e `legal_basis` é uma
    # atestação RGPD com proveniência carimbada pelo Studio.
    # ──────────────────────────────────────────────────────────────────────
    "tools.config.extract_legal_terms.prompt_preset": _W,
    "tools.config.extract_legal_terms.prompt_custom": _W,
    "tools.config.generate_boq.prompt_preset": _W,
    "tools.config.generate_boq.prompt_custom": _W,
    "tools.config.generate_boq.rates": _W,
    "tools.config.generate_boq.rates.match": _W,
    "tools.config.generate_boq.rates.unit": _W,
    "tools.config.generate_boq.rates.price": _W,
    "tools.config.generate_boq.rates.label": _W,
    # Triagem de CVs (v0.1.71): o domínio, a retenção do registo (obrigação do
    # cliente enquanto responsável pela implantação — D3, decisão de 23 Set
    # 2026: editável entre 183 e 365) e as vagas-tipo. Lote, paralelismo e
    # deployment ficam internos: são custo e quota, não domínio.
    "tools.config.analyse_cv.prompt_preset": _W,
    "tools.config.analyse_cv.prompt_custom": _W,
    "tools.config.analyse_cv.retention_days": _W,
    # O prazo de conservação dos casos da VD por frente (18 Nov 2026, decisão do Bruno): é do cliente (RGPD — quem
    # trata os dados decide quanto tempo os guarda); o GAIBO grava-o no principal e na camada da variante.
    "tools.config.verify_documents.retention_months": _W,
    # v0.1.208: o regime arquivístico da frente — decisão jurídica da entidade, gravada pela Genesis; o GAIBO lê-o para
    # dizer na confirmação do prazo que o caso fica à espera do destino final em vez de se apagar.
    "tools.config.verify_documents.archival_regime": _R,
    # v0.1.209 (decisão do Bruno, 10 Dez 2026): prazo dos documentos anexados ao chat — conservação de dados pessoais,
    # que o cliente precisa de conhecer para a informação RGPD dele; só a Genesis o grava (o teto depende da regra de
    # lifecycle do Studio, contrato 267/413).
    "tools.config.read_attached_document.retention_hours": _R,
    # v0.1.208 (V5 do parecer de 9 Dez 2026): «a caixa do canal é o registo de entrada e guarda o original» — declaração
    # do cliente (o serviço de arquivo dele valida), por isso o cliente escreve-a.
    "tools.config.verify_documents.inbound_mailbox_register": _W,
    "tools.config.verify_documents.inbound_mailbox_register.enabled": _W,
    "tools.config.verify_documents.inbound_mailbox_register.validated_by": _W,
    "tools.config.verify_documents.inbound_mailbox_register.validated_on": _W,
    "tools.config.analyse_cv.job_templates": _W,
    "tools.config.analyse_cv.job_templates.id": _W,
    "tools.config.analyse_cv.job_templates.title": _W,
    "tools.config.analyse_cv.job_templates.requirements": _W,
    "tools.config.analyse_cv.job_templates.criteria": _W,
    "tools.config.analyse_cv.job_templates.criteria.type": _W,
    "tools.config.analyse_cv.job_templates.criteria.description": _W,
    "tools.config.analyse_cv.job_templates.criteria.must_have": _W,
    "tools.config.analyse_cv.job_templates.criteria.weight": _W,
    "tools.config.analyse_cv.job_templates.criteria.scale": _W,
    "tools.config.analyse_cv.job_templates.criteria.scale.dimension": _W,
    "tools.config.analyse_cv.job_templates.criteria.scale.min_level": _W,
    "tools.config.analyse_cv.job_templates.criteria.scale.subject": _W,
    "tools.config.analyse_cv.job_templates.criteria.needs_protected_attr": _W,
    # v0.1.126 (19 Out 2026): «a confirmar» nas vagas-tipo, o aviso ao candidato
    # (dados e modelos do cliente; a nota da IA não é campo) e o aviso antes da triagem.
    "tools.config.analyse_cv.job_templates.interview_checks": _W,
    "tools.config.analyse_cv.candidate_notice": _W,
    "tools.config.analyse_cv.candidate_notice.company": _W,
    "tools.config.analyse_cv.candidate_notice.signature": _W,
    "tools.config.analyse_cv.candidate_notice.contact": _W,
    "tools.config.analyse_cv.candidate_notice.templates": _W,
    "tools.config.analyse_cv.candidate_notice.templates.decision": _W,
    "tools.config.analyse_cv.candidate_notice.templates.lang": _W,
    "tools.config.analyse_cv.candidate_notice.templates.subject": _W,
    "tools.config.analyse_cv.candidate_notice.templates.body": _W,
    "tools.config.analyse_cv.pre_screening_notice": _W,
    "tools.config.analyse_cv.pre_screening_notice.pt": _W,
    "tools.config.analyse_cv.pre_screening_notice.en": _W,
}


# ─────────────────────────────────────────────────────────────────────────────
# API
# ─────────────────────────────────────────────────────────────────────────────

def normalise_path(path: str) -> str:
    """Caminho no dialecto da tabela: sem índices numéricos e sem `[]`."""
    parts = [p for p in path.replace("[]", "").split(".") if p and not p.isdigit()]
    return ".".join(parts)


def exposure_of(path: str) -> str:
    """Nível de um caminho. Ausente = `internal` (fail-safe).

    Procura o caminho exacto e, não o encontrando, sobe pelos antepassados —
    é assim que o conteúdo de um mapa aberto herda o nível do mapa.
    """
    norm = normalise_path(path)
    if not norm:
        return INTERNAL
    if norm in EXPOSURE:
        return EXPOSURE[norm]
    parts = norm.split(".")
    for i in range(len(parts) - 1, 0, -1):
        ancestor = ".".join(parts[:i])
        if ancestor in EXPOSURE:
            return EXPOSURE[ancestor]
    return INTERNAL


def is_client_visible(path: str) -> bool:
    return exposure_of(path) in (CLIENT_READ, CLIENT_WRITE)


def is_client_writable(path: str) -> bool:
    return exposure_of(path) == CLIENT_WRITE


@lru_cache(maxsize=4)
def paths_at(level: str) -> FrozenSet[str]:
    """Caminhos declarados com este nível (não expande mapas abertos)."""
    if level not in LEVELS:
        raise ValueError(f"nível desconhecido: {level!r}")
    return frozenset(p for p, lvl in EXPOSURE.items() if lvl == level)


# ─────────────────────────────────────────────────────────────────────────────
# Enumeração de folhas — fonte única do dialecto
#
# Havia três travessias deste JSON Schema escritas à mão (guard e inventário do
# Studio, gerador de metadata do backoffice), cada uma com o seu dialecto. Esta
# é a do contrato; quem precisar de outro dialecto deriva-o daqui.
# ─────────────────────────────────────────────────────────────────────────────

def _resolve(node: Any, defs: Dict[str, Any]) -> Dict[str, Any]:
    seen = 0
    while isinstance(node, dict) and "$ref" in node and seen < 32:
        base = dict(defs.get(node["$ref"].split("/")[-1], {}))
        base.update({k: v for k, v in node.items() if k != "$ref"})
        node = base
        seen += 1
    return node if isinstance(node, dict) else {}


_Walk = Tuple[Tuple[str, ...], Tuple[str, ...], Dict[str, Tuple[str, ...]],
              Dict[str, Dict[str, Any]]]


def _walk_json_schema(js: Dict[str, Any], root: Tuple[str, ...]) -> _Walk:
    """Uma travessia de UM JSON Schema, com os caminhos prefixados por `root`.

    É a mesma travessia para o perfil inteiro (`root=()`) e para cada bloco
    tipado de `tools.config` (`root=("tools", "config", "<tool>")`) — uma só
    definição do que é folha, mapa aberto, lista fechada e forma.
    """
    defs = js.get("$defs", {})
    leaves: List[str] = []
    open_maps: List[str] = []
    enums: Dict[str, Tuple[str, ...]] = {}
    shapes: Dict[str, Dict[str, Any]] = {}

    def walk(node: Any, path: List[str]) -> None:
        node = _resolve(node, defs)
        props = node.get("properties")
        if props:
            for key, sub in props.items():
                walk(sub, path + [key])
            return
        alts = [a for a in node.get("anyOf", []) + node.get("oneOf", [])
                if _resolve(a, defs).get("type") != "null"]
        nested = [a for a in alts if "properties" in _resolve(a, defs)]
        if nested:
            for alt in nested:
                walk(alt, path)
            return
        shape = _resolve(alts[0], defs) if alts else node
        kind = shape.get("type", "object")
        if kind == "array":
            item = _resolve(shape.get("items", {}), defs)
            if "properties" in item:
                for key, sub in item["properties"].items():
                    walk(sub, path + [key])
                return
        dotted = ".".join(path)
        if not dotted:
            return
        leaves.append(dotted)
        if kind == "object":
            open_maps.append(dotted)
        item_shape = _resolve(shape.get("items", {}), defs) if kind == "array" else {}
        # Numa LISTA de valores fechados (List[Literal[...]]) o enum vive nos
        # itens, não no campo — sem isto a derivação dava `text` a uma escolha
        # múltipla (v0.1.68, primeira lista deste tipo no schema).
        members = shape.get("enum") or (item_shape.get("enum") if item_shape else None)
        if isinstance(members, list) and members and dotted not in enums:
            enums[dotted] = tuple(str(m) for m in members)
        shapes.setdefault(dotted, {
            "type": kind,
            # Tipo de CADA entrada, quando o campo é uma lista: sem isto um
            # consumidor não distingue lista de textos de lista de números.
            "items_type": item_shape.get("type") if item_shape else None,
            "pattern": shape.get("pattern") or item_shape.get("pattern"),
            "enum": enums.get(dotted),
        })

    walk(js, list(root))
    return tuple(dict.fromkeys(leaves)), tuple(dict.fromkeys(open_maps)), enums, shapes


@lru_cache(maxsize=1)
def _walk_schema() -> _Walk:
    from genesis_profile_schema.client_profile_schema import ClientProfileSchema

    return _walk_json_schema(ClientProfileSchema.model_json_schema(), ())


@lru_cache(maxsize=1)
def _walk_tool_configs() -> Dict[str, Dict[str, Any]]:
    from genesis_profile_schema.client_profile_schema import _KNOWN_TOOL_CONFIG_MODELS

    shapes: Dict[str, Dict[str, Any]] = {}
    for tool, model in _KNOWN_TOOL_CONFIG_MODELS.items():
        shapes.update(
            _walk_json_schema(model.model_json_schema(), ("tools", "config", tool))[3]
        )
    return shapes


def tool_config_shapes() -> Dict[str, Dict[str, Any]]:
    """`{caminho: {type, items_type, pattern, enum}}` das folhas DENTRO de
    `tools.config`, para os blocos que têm modelo tipado.

    `tools.config` é um mapa aberto: a travessia do perfil pára nele, e por isso
    `leaf_shapes()` não sabe que `tools.config.search_web.mode` é uma lista
    fechada nem que `…generate_boq.scale.min_drawing_span_mm` é um número. Os
    blocos com modelo (`_KNOWN_TOOL_CONFIG_MODELS`) sabem — e é daqui que
    `presentation.py` deriva o controlo desses campos em vez de os escrever à mão.

    Deliberadamente SEPARADO de `leaf_paths()`/`leaf_shapes()`: estas folhas não
    entram na regra "toda a folha tem entrada em EXPOSURE" — o bloco é interno em
    conjunto, com excepções por caminho exacto, e isso não muda aqui.
    """
    return {k: dict(v) for k, v in _walk_tool_configs().items()}


def leaf_paths() -> Tuple[str, ...]:
    """Todas as folhas do schema instalado, no dialecto sem índices."""
    return _walk_schema()[0]


def open_map_paths() -> Tuple[str, ...]:
    """As folhas que são mapas abertos (conteúdo livre por contrato)."""
    return _walk_schema()[1]


def leaf_shapes() -> Dict[str, Dict[str, Any]]:
    """`{caminho: {type, pattern, enum}}` da mesma travessia única.

    É o que permite a um consumidor derivar o controlo certo (interruptor,
    número, selector, selector de cor) sem manter listas de nomes de campos à
    mão — ver `presentation.py`.
    """
    return {k: dict(v) for k, v in _walk_schema()[3].items()}


def enum_members() -> Dict[str, Tuple[str, ...]]:
    """Membros de cada lista fechada, por ordem de declaração.

    A ordem é a do `Literal` no schema, não alfabética: quem desenhou o campo
    pôs as opções por uma ordem, e a UI mostra-as assim.
    """
    return dict(_walk_schema()[2])


def unclassified_paths() -> Tuple[str, ...]:
    """Folhas do schema sem entrada na tabela — devem ser zero.

    O que este módulo promete não é que a tabela esteja certa (isso decide-se
    campo a campo), é que nenhum campo escapa à decisão.
    """
    return tuple(p for p in leaf_paths() if p not in EXPOSURE)


def orphan_entries() -> Tuple[str, ...]:
    """Entradas da tabela que já não correspondem a nada no schema.

    Uma entrada é legítima se for uma folha, ou se viver dentro de um mapa
    aberto (as excepções por caminho exacto de `tools.config`).
    """
    leaves = set(leaf_paths())
    maps = open_map_paths()
    return tuple(
        p for p in EXPOSURE
        if p not in leaves and not any(p.startswith(m + ".") for m in maps)
    )
