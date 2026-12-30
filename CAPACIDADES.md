# CAPACIDADES — genesis-profile-schema

Inventário do que este pacote JÁ faz. Ler ANTES de mexer: existe para evitar
construir o que já está construído, e para que uma alteração ao contrato não
saia daqui sem as decisões que ela obriga a tomar.

Não substitui ler o código. Evita desenhar de raiz o que já lá está.

---

## O que este pacote é

A fonte de verdade única do perfil de cliente, partilhada por três consumidores
que não falam entre si:

| Consumidor | Como consome | Para quê |
|---|---|---|
| **genai-core** (data plane) | `model_validate` no save; `GET /admin/profile/schema` | validar o perfil que serve o bot |
| **Genesis Studio** (control plane) | `model_json_schema()` em `/api/profile-schema`, `profile_schema_guard.py`, `profile_schema_inventory.py` | editor de perfis, guard anti-campos-fantasma, inventário injectado nos prompts dos agentes |
| **gaibo** (backoffice do cliente) | gerador `profile/field_metadata.py` → `field-schema.ts` | a montra que o cliente vê |

O gaibo **não fala com o Studio** (decisão fechada). O pacote é o único canal
entre os três — o que não estiver aqui é adivinhado lá, ou escrito à mão duas
vezes.

---

## As sete camadas

Um campo do perfil obriga a sete decisões, e cada uma vive num sítio próprio.
Nenhuma delas está no modelo Pydantic por acidente: o modelo é o que o core usa
para CARREGAR o perfil, e tudo o que lá se acrescenta pode impedir um bot de
arrancar.

### 1. Forma — `client_profile_schema.py`

O modelo Pydantic. Tipos, defaults, `Literal`, limites (`ge`, `min_length`),
`extra="allow"` em todos os submodelos por retrocompatibilidade deliberada.

### 2. Dependências — `json_schema_extra` no próprio campo

`requires_tool` / `requires_field`. O editor lê-os para avisar e impedir
combinações incoerentes (ex.: uma flag que só faz sentido com uma tool ligada).
Há **dois sítios de autoria** e ambos contam: ao nível do campo
(`Field(json_schema_extra=...)`, que aterra no nó da propriedade) e ao nível do
modelo (`ConfigDict(json_schema_extra=...)`, que aterra no `$defs`). O
field-level ganha quando os dois existem.

### 3. Quem vê e quem edita — `exposure.py`

Tabela por caminho: `internal`, `client_read`, `client_write`. **Default é
`internal`** — um caminho sem entrada resolve para escondido.

Esta classificação já esteve escrita no repo do gaibo, como allowlist de ÁREAS.
Não voltar a fazê-lo: uma allowlist de áreas nega bem uma área nova, mas expõe
em silêncio um CAMPO novo dentro de uma área já permitida. Medido a 1 Set 2026:
entre a v0.1.41 e a v0.1.49 entraram 29 campos, 24 dos quais ficariam
client-editáveis na subida de pin sem decisão de ninguém — incluindo os cinco
de `frontend.csp`.

`client_write` diz a quem o campo pertence, não que o GAIBO o abre: o GAIBO mantém
fechados por decisão `team.*` (fora os `team.notify.*`), `actionRules.*`,
`actionLedger.*`, `audio.*`, `voice.*`, `voices.*`, `calendar.*`, `ingest.alerts.*`,
`frontend.insightsPanel.*` e `memory.onboarding.*` (§C.3 do handoff de 16 Nov 2026;
nota no topo do `exposure.py`). E `mcp.*`/`tools.config.verify_documents.*` são
`internal` mas escritos pelo cliente por rotas próprias do core.

### 4. Como se chama — `ui_text/<locale>.json` + `ui_text.py`

`label`, `help`, `note`, `options`, indexados **pelo caminho do campo**. O
caminho já é a chave; não há chave de tradução a inventar. Duas línguas hoje
(`pt-PT`, `en-GB`), acrescentar uma terceira é acrescentar um ficheiro.

Duas vozes, de propósito:
- **`help`** — o que acontece se mexeres. Para quem usa o produto.
- **`note`** — envs, precedências, acoplamentos. Para nós.

**Tecto da `help` visível ao cliente (v0.1.86, 4 Out 2026):** `CLIENT_HELP_MAX_CHARS = 240`
nos campos com exposure ≠ `internal` (o popover do GAIBO), com teste a chumbar. Passou? Condensar —
o que o cliente precisa de ler (RGPD, DPA, custo, o que não se guarda) fica na ajuda; o detalhe de
operador vai para a `note`. Não mover para a `note` o que o cliente tem de saber: ela não lhe é mostrada.

A distinção não é cosmética: as hints do Studio dizem coisas como "passa para
`tool.__init__`", que é o que um cliente não deve ler e o que nós precisamos de
ler.

**Projecção** — `annotated_json_schema(locale)` devolve o `model_json_schema()`
com `title` ← label, `description` ← help e `x-genesis-option-labels` ←
options. Serve quem só sabe ler JSON Schema, sem obrigar a escrever o texto
duas vezes. A `note` fica de fora de propósito. O esquema original nunca é
tocado (há teste). Um `$def` usado em dois caminhos com textos diferentes fica
por anotar e aparece em `annotation_conflicts()` — hoje zero, porque
`theme.light` e `theme.dark` partilham modelo E texto.

### 5. Que controlo desenhar — `presentation.py`

`control_for(path)` devolve `toggle`, `number`, `select`, `combobox`, `colour`,
`url`, `email`, `date`, `datetime`, `code`, `multiline` ou `text`;
`collection_of()` devolve `list`, `map` ou nada. São duas perguntas separadas
de propósito: uma lista de textos longos é `multiline` + `list`.

**`select` e `combobox` são duas escolhas diferentes.** `select` é lista
fechada — o schema (ou `languages.py`) enumera os valores e um valor fora deles
é erro. `combobox` é texto livre COM sugestões: o campo guarda o nome de algo
de um catálogo que vive fora do contrato (os `prompt_preset` das tools, cujo
catálogo é o `PRESETS` do genai-core, sem endpoint), e um valor que a lista não
conhece é legítimo — o core ignora-o, avisando. As sugestões, com nome, estão
em `ui_text` (`options_of`); é o controlo que diz se a lista fecha, não a
presença de `options`. Há teste a exigir que todo o `combobox` tenha sugestões
nas duas línguas e não seja `enum`, e outro — o que teria apanhado o issue #6
do gaibo sozinho — a exigir que qualquer campo com valores nomeados no
catálogo tenha um controlo de escolha (`select` ou `combobox`), nunca prosa.

**Quase tudo se deriva** do próprio schema — booleanos, números, listas
fechadas e os 57 campos com o `pattern` de cor. A derivação vê também **dentro
de `tools.config`**: o perfil declara-o mapa aberto, mas os blocos com modelo
tipado (`_KNOWN_TOOL_CONFIG_MODELS`) dizem sozinhos que `search_web.mode` é
lista fechada e `record_contact_details.retention_days` é número —
`exposure.tool_config_shapes()` traz essas formas, SEM as tornar folhas do
perfil (não exigem entrada em `EXPOSURE`). A tabela só carrega o que o contrato
não consegue dizer: qual das strings é prosa, qual é código, qual é um
endereço, qual é o nome de um preset, e as duas listas fechadas que o schema
tipa como `str` (`frontend.language.*`, espaço `UI_LANGS`). Há teste a chumbar
se a tabela crescer para mais de um quarto das folhas, e outro a chumbar se um
override estiver a repetir o que a derivação já dava. O padrão das cores é lido
do `client_profile_schema`, não copiado.

### 6. Valores perigosos — `field_checks.py`

Verificações de CONTEÚDO, deliberadamente fora do Pydantic. O modelo valida
forma; isto identifica valores que fazem mal, e devolve-os a quem chama em vez
de rejeitar.

A razão de estarem fora do modelo é a mesma sempre: o `client_profile_schema` é
usado pelo core para carregar o perfil que serve o bot. Um validador novo a
recusar um valor que hoje passa não protege ninguém — impede o perfil de
carregar. Quem escreve é que descarta; quem lê continua a ler tudo.

- `sanitise_csp_sources()` — allowlist de origens. `frontend.widget.allowed_origins`
  e `frontend.csp.extra*` são interpoladas **literalmente** numa directiva do CSP
  quando o Studio escreve o `staticwebapp.config.json`; um `;` fechava a
  directiva e abria outra, e o `allowed_origins` é editável pelo cliente.
  O `creator.py` do Studio passou a filtrar por aqui.
  Porta só com dígitos ASCII e `capacitor://localhost`/`ionic://localhost` recusados (v0.1.168, 13 Nov 2026: o `\d` casava
  dígitos Unicode; o localhost é a origem de TODAS as apps desse tipo). Porta só 1..65535 sem zeros à esquerda
  (`PORT_SUFFIX`, também no URL do core do `GaiboSettings`; v0.1.168).
  Aceita também origens de app móvel híbrida (`capacitor://host`, `ionic://host`,
  sem caminho nem wildcard; v0.1.151) e `is_app_origin()` separa-as das web.
  Recusa qualquer token com `?` ou `#`, também codificados (`%3F`/`%23`/`%25`), e o
  caminho passou a allowlist de ASCII de segmento sem `=` nem `&` (v0.1.185, F-S186:
  uma SAS colada ia para o cabeçalho público). Quem recusa no SAVE é o gate do GAIBO (só
  `widget.allowed_origins`, o único editável pelo cliente), que usa esta função; o
  editor do Studio não a chama ao gravar — só o deploy filtra.
- `regex_risk()` — AVISO de editor para as regex de `product_identification.patterns`
  (heurístico, mais largo). Não é a regra do save: essa é o `pattern_guard.py`.
- `pattern_guard.py` (v0.1.171, 17 Nov 2026; nasceu no core a 14 Nov) — a REGRA DO SAVE
  de `product_identification.patterns`: cada padrão com custo de execução limitado
  (produto das larguras dos quantificadores, aberto conta 128; teto por padrão e somado),
  até 200 caracteres e 10 padrões, sem quantificador variável dentro de um que repete,
  sem alternativa dentro de quantificador, sem `\1`, sem espaço. `pattern_refusal`,
  `pattern_cost`, `find_unsafe_patterns` (caminho + motivo, nunca o valor); motivos
  estáveis em `REASONS`/`LIST_REASONS`. O core (pin ≥ v0.1.171) delega aqui e recusa o save com 400
  `unsafe_pattern`; a execução palavra a palavra continua no core. Não é validador do
  modelo de propósito (um perfil antigo com um padrão hoje recusado tem de carregar).
  `PATTERN_HINT` (v0.1.178, veio do core) é o texto que acompanha a recusa (`details` do
  400), com os números tirados das constantes; o core passa a importá-lo daqui quando o pin subir.
- `looks_like_language_tag()` / `SUGGESTED_LOCALES` — forma BCP-47 e os locales
  com voz de fábrica. Valida a FORMA, nunca a pertença: `language.allowed` aceita
  `["*"]` e línguas de fora do mapa de propósito. E não serve para
  `language.fallback`, cujo valor é uma FRASE para o modelo
  (`"Portuguese (European Portuguese - pt-PT)"`), não um código. **Que valores
  existem** é a camada 7 (`languages.py`), não esta — e há um espaço que É
  fechado: o `UI_LANGS` do `frontend.language.*`.

- `transfer_target.py` (v0.1.106, 13 Out 2026) — o destino da transferência de
  chamada (SIP REFER). `voice.transfer_number` é do cliente e aceita só telefone
  (`phone_target`: E.164 ou extensão, separadores tirados, `sip:` recusado);
  destinos SIP vivem em `voice.transfer_sip_uri` (interno, `sip_target`:
  gramática de allowlist, sem headers) e ganham ao número quando válidos
  (`voice_transfer_target`). O core aplica isto ao servir a chamada; o Studio e
  o backoffice avisam antes de gravar. Um número válido pode ainda ser caro
  (premium/internacional): isso fecha-se no SBC, não aqui.
  Desde a v0.1.107, **vários destinos** (`voice.transfer_targets`, `client_write` — o backoffice ainda nega a área `voice` inteira:
  `id`, `label`, `description`, `number`, `default`) com o SIP de cada um num
  mapa interno à parte (`voice.transfer_sip_uris`, `{id: "sip:…"}`) —
  `voice_transfer_targets()` devolve os destinos efetivos e os problemas
  (`[(onde, código)]`, nunca corta em silêncio: até 10 destinos, nome 60 e
  descrição 200). Uma lista com pelo menos um destino válido ganha ao número
  único; sem nenhum, o número único é o destino implícito `geral`.

### 7. Que valores existem — `languages.py`

O espaço de valores de um campo, quando é enumerável mas não é um `Literal`.
Hoje só as línguas, e são o caso que justificou a camada: são **três** espaços
distintos e não se sobrepõem.

| campo | espaço | fechado? |
|---|---|---|
| `language.fallback` | `CANONICAL_NAMES` (57 nomes em prosa) | sim |
| `language.allowed` | `LANGUAGE_CODES` + `"*"` | **não, por desenho** |
| `language.aliases` (chave e valor) | `LANGUAGE_CODES` | **não, por desenho** |
| `frontend.language.default` / `enabled` | `UI_LANGS` (8 códigos secos) | sim |

Desde a **v0.1.65** (17 Set 2026), `compliance.config_variations` guarda as
**variações materiais de configuração** de um deployment — capacidades ativadas
num cliente que a frota não tem (hoje: a consulta analítica tabular), com
finalidade, datas, se alteram a finalidade prevista ou a classificação de risco,
o que trouxeram de novo e quem reviu. Vem da nota jurídica de 14 Set 2026: a
variação não faz do deployment um AI system distinto, mas sem registo não há
como o defender. Lista vazia = alinhado com o comum. É **inteiramente interno**
(chega ao deployer pela documentação Anexo IV, não por painel do cliente) e não
tem efeito nenhum no data plane.

Desde a **v0.1.68** (22 Set 2026):
- o registo de variações ganhou os **campos jurídicos** da nota de 22 Set
  (versão avaliada, referência da alteração, materialidade, fundamentação,
  controlos afetados, evidência, medidas com dono e estado, gatilhos de
  reavaliação). Continua **interno**. `materiality`, `controls_impacted` e
  `reassessment_triggers` são vocabulários fechados (`Literal`) — seguros por
  serem campos novos, sem valores históricos a partir;
- `compliance.data_subject_rights` (`controller_name`, `request_channel`,
  `dpo_contact`) diz ao core quem é o **responsável pelo tratamento** e por
  onde se lhe pedem direitos, para a resposta a "apaga os meus dados".
  `client_write` — são factos do deployer. **Não** é validado no modelo: o core
  (`core/compliance/data_subject_rights.py`) só usa um canal com forma de email
  ou URL https, e trata o default "Genesis Digital Solutions" do `company_name`
  como ausência (senão apresentava a Genesis, subcontratante, como responsável);
- a derivação de controlos (`presentation.py`) passou a ver o `enum` dos ITENS
  de uma lista: `List[Literal[...]]` é `select` + `list` (escolha múltipla).
  Antes dava `text`, e nunca se tinha notado porque não havia nenhuma.

Desde a v0.1.53, os quatro campos de data do `compliance` declaram
`format: "date"`/`"date-time"` no JSON Schema (via `json_schema_extra`, só
anotação — a validação continua a aceitar texto livre, porque o modelo também
CARREGA perfis com valores históricos imperfeitos). ⚠️ O
`retrieval.latest_version.date_field` parece data e NÃO é (é o nome de um campo
do índice) — há teste a proibir-lhe um `format`.

O `ISO_TO_CANONICAL` **veio do core** na v0.1.51 (`core/agent/language_detector.py`),
onde era privado — e era por isso que nem o Studio nem o backoffice do cliente
conseguiam validar nem renderizar nenhum destes campos. O core passou a importar
daqui e os nomes privados dele mantêm-se, para os usos internos não mexerem.
**Não recriar uma cópia local no core**: era a divergência silenciosa que isto
fechou.

O `UI_LANGS` é uma cópia deliberada do `UI_LANGS` do fecore
(`src/app/i18n/strings.ts`) — é TypeScript, não há como importá-lo. Quem
acrescentar uma língua de interface lá tem de acrescentar aqui **e** dar-lhe
etiqueta no `ui_text`; há um teste a chumbar nesse dia.

Nenhuma função deste módulo recusa nada: `is_known_language_code()` responde se
a língua está no mapa, e um `False` é motivo para AVISAR, nunca para bloquear —
`allowed` aceita línguas de fora de propósito.

### 7b. Que campos são multilíngues — `i18n_fields.py` (19 Out 2026, v0.1.128)

`i18n_field_paths()` dá os campos `{língua: texto}` (dialecto do `exposure`, `*` na chave de um mapa de
modelos, `tools.config.<tool>` à frente dos blocos das tools). A marca é o NOME do alias no fonte
(`I18nMap`/`I18nText`/`I18nHelp`/`I18nNotice`, procurado na MRO), a mesma regra do `i18n_maps.py` do
gaibo. Não muda nenhum tipo nem o JSON Schema (hash igual antes e depois). Regra do produto: todo o
campo multilíngue tem a opção de o agente traduzir. Um `Dict[str, str]` novo sem alias chumba o teste
até entrar em `NOT_I18N_STR_MAPS` (com a razão) ou usar o alias. ⚠️ Os três multilíngues de facto em
`Union[str, Dict[str, str]]` (rótulos da extração legal e da captura, finalidade da captura) ficam em
`UNMARKED_I18N_FIELDS`. Pôr-lhes o alias muda o gaibo (editor por língua + portão de gravação), por
isso combina-se primeiro com a equipa do gaibo. `tool_config_models()` (`tool_configs.py`) é a cópia
pública do `_KNOWN_TOOL_CONFIG_MODELS`. O nome privado fica: o gaibo importa-o.

### 7c. Tarefas do agente — `agentic.py` (20 Out 2026, v0.1.129)

`ProfileAgentic` (`agentic: {enabled, budget{steps 1–200, writes 1–50, wall_clock_hours ≤ 720}}`),
opcional na raiz e por frente; ausente ou `null` = desligado. Exposição INTERNAL (só a Genesis liga, no
Studio). O core lê-o como dicionário em `core/agent/durable/config.py`; os tetos espelham os do core.
**v0.1.132 (A3, 27 Out 2026):** `budget.cost_eur` (0–50 €], `plan_visible` (lista de passos no chat;
ausente = sim) e `verify` (A2: reler depois de cada escrita; ausente = sim) — todos INTERNAL, com label
e ajuda em pt-PT/en-GB. Omissões do core: 20 passos, 3 escritas, 720 h, 0,50 €. **v0.1.152 (4 Nov 2026, épico «Agente colega», passo 1):** `agentic.enabled` passa a CLIENT_WRITE (o cliente liga e desliga no GAIBO; desligar pausa os agentes das filas no core); o resto de `agentic.*` continua INTERNAL; a ajuda ao cliente cabe no popover e o detalhe de operador está na `note`.

**v0.1.182 (26 Nov 2026, passo 8 do épico «Agente colega»):** `user_mandates` (`AgenticUserMandates`) — as categorias em que uma pessoa pode autorizar o agente a agir por ela: `{enabled=false, categories[≤ 20, ids únicos]: {id (minúsculas, dígitos, hífen ≤ 40), label: I18nText, actions: ["servidor.ferramenta"] 1–30 sem repetir, max_days 1–90 (30)}}`. Todo INTERNAL (só a Genesis abre categorias; ver/revogar no GAIBO vai no handoff do fim do épico). O core lê-o como dicionário (`core/agent/mandate/user_mandate.py`). Testes: `tests/test_agentic_user_mandates.py`.
**v0.1.206 (8 Dez 2026, Finding 213):** `categories[].action_labels` (`AgenticUserMandateActionLabel`, `extra="forbid"`) — `[{action, label: I18nText ≤ 120 por língua}]`, só ações da categoria e uma por ação; ausente/`null` = sem. É o que a pessoa lê antes do «sim» («o que inclui: …»); INTERNAL; `label` multilíngue. Percurso `orchestration` (passo `mandates`, avançado).

**v0.1.226 (24 Dez 2026):** `skills[].where` (`chat` e/ou `tasks`; ausente = só nas conversas) — onde um procedimento vale; fora do `digest`, o core anuncia `agent_procedures_tasks`.

**v0.1.182 (26 Nov 2026, passo 15 do épico «Agente colega», A6-b):** `skills` (`agentic_skills.py`, `AgenticSkill`) — os procedimentos do agente em SKILL.md, uma entrada por versão: `{name (especificação SKILL.md: minúsculas/dígitos, hífen entre eles, ≤ 64), version 1–100000, description 1–1024, body 1–24000, status proposed|approved|retired, source import|learned, fronts [_base ou slugs, nunca «todas», ≤ 30], origin, license, license_accepted, compatibility ≤ 500, allowed_tools (só registado), warnings (códigos), digest, proposed_by/at, approved_by/at, retired_at}`; lista ≤ 40 entradas, soma dos corpos ≤ 200 000, uma aprovada por nome. Uma `approved` exige `digest == skill_digest(name, description, body)` (sha-256 do JSON `[name, description, body]`, o mesmo no core e no Studio, vetor de paridade nos três), quem e quando e, se importada, licença aceite. Todo INTERNAL; só o Studio escreve (ecrã «Procedimentos»). Testes: `tests/test_agentic_skills.py`.

**v0.1.183 (26 Nov 2026, A6-c do épico «Agente colega»):** `packages` (`agentic_packages.py`, `AgenticPackage`) — os pacotes de regras subscritos, uma entrada por versão: `{ref (`emissor/id@versão`, ASCII), status proposed|approved|retired, mode log_only|enforce (por omissão só registar), fronts [_base, slugs ou `*`, ≤ 30; por omissão o principal], files {nome: texto} (1–8 ficheiros, cada ≤ 256 KiB, com `manifest.json` + `manifest.jws`), imported_by/at, approved_by/at, retired_at}`; lista ≤ 8 versões e ≤ 512 000 carateres no total, sem `ref` repetida, uma aprovada por `emissor/id`. Uma `approved` exige quem e quando. O schema guarda o CONTEÚDO, não a confiança: o core volta a verificar a assinatura contra os emissores do seu ambiente (`RULE_PACKAGE_ISSUERS`) e as regras só apertam as Regras das ações. Todo INTERNAL; só o Studio escreve (ecrã «Pacotes de regras»). Testes: `tests/test_agentic_packages.py`.

---

### 7d. Entradas e encaminhamento — `channels.py` (11 Nov 2026, v0.1.163)

`ProfileChannels` (`channels: {inputs[], routes[]}`, carril C1a do `codigo/CONTEXT_PACK_canais_entrada_saida.md`): entradas (`id`, `channel` numa allowlist de 10 canais — só `email` é lido pelo core, `LIVE_CHANNELS`; uma entrada de email aponta sempre para uma fonte do `ingest.sources` por `ingest_source`) e rotas por ordem (`inputs` vazio = só as entradas do principal — o core; corrigido a 18 Nov 2026, antes dizia «todas», `when: {all, any}` com condições `{field, op, value}` FECHADAS — `ROUTE_FIELDS` com tipo — `text`, `address`, `number`, `bool` — e `OPS_BY_KIND`; campo ou operador desconhecido = erro de schema — e `to: {module: queue, queue}`; `MODULES` cresce um carril de cada vez). É a única gramática das rotas: o core e o Studio importam as constantes daqui (nunca uma segunda allowlist). `None` = hoje (o core traduz o `ingest.sources` em memória). Tudo `internal`; modelos `extra="forbid"`; `all`/`any` sem alias (o `to_blob_dict` grava pelos nomes dos campos). O GAIBO não conhece a área — o handoff (`codigo/HANDOFF_gaibo_channels_area_floor.md`) pede para a pôr no `AREA_FLOOR` ANTES de o GAIBO subir o pin para a v0.1.163 (senão o `test_every_wholly_internal_area_is_floored` dele fica vermelho — falha fechada) e muito antes de qualquer campo passar a `client_write`. **Ordem de rollout** (a regra do `mcp.servers[].signing`): modelos `forbid` + gramática fechada ⇒ um core com este pin recusa um `channels` escrito por uma versão futura e, com ele, o save do perfil inteiro (400) — nunca valores novos no perfil antes de core e GAIBO terem o pin; promoção e clone conferem o pin do destino. SEM `regex` (revisão de 11 Nov 2026: avaliado sobre texto de quem envia, o `re` do Python não tem tempo limite e nenhuma lista de padrões proibidos fecha o ReDoS — volta com um motor com tempo limite); endereços (`from.*`, `to`) só `equals`/`in_list`/`exists`, nunca substring. `allow_inf_nan=False` nas condições. Ids (`ID_RE`, `fullmatch`) aceitam os ids das fontes do Studio (maiúsculas, até 64). **v0.1.164 (C1b, 11 Nov 2026):** `MODULES` = `queue` + `doc_verification`; `RouteTarget` com `queue` (só e obrigatório na fila), `front` (slug `FRONT_RE`, o do core; vazio = a frente dona da caixa), `join: CaseJoin {by ⊂ JOIN_BY = reference|thread|sender, window_days 1–90 (7)}` e `receipt: CaseReceipt {enabled=false, list_refused=true}` — frente, junção e recibo só na VD (validador por módulo). Exposição: as ENTRADAS continuam `internal`; as ROTAS passaram a `client_write` (decisão do Bruno), com as listas fechadas nomeadas em PT/EN (campos, operadores, módulos, critérios de junção). ⚠️ A área deixa de ser inteiramente interna: o teste das áreas do GAIBO já NÃO falha fechado ao subir o pin, por isso o re-pin do GAIBO para ≥ 0.1.164 leva no mesmo commit a área no `AREA_FLOOR` e as rotas abertas por exceção (handoff atualizado). O `RouteTarget` só grava os campos com valor (`model_serializer`, o padrão do `signing` do MCP): um perfil com rotas de fila escrito por esta versão relê-se num core com a v0.1.163. Numa rota de fila, `front`/`join`/`receipt` são recusados (mesmo desligados); `join.by` exige ≥ 1 critério; `window_days` inteiro estrito; `FRONT_RE` = o slug das frentes que o core cria.

**Saída (`channels.outbound`, 17 Nov 2026, v0.1.172, carril C2-mín):** `outbound.kinds[]` = `{kind, enabled=false, language=person|front}` para os kinds NOVOS (`contact.ask`, `contact.tell`, `document.deliver`, `routine.report` — `OUTBOUND_KINDS`, fechado; nenhum emissor de hoje passa por aqui, D19). Desligado ou ausente = não envia. O aviso de IA (art. 50) NÃO é campo: o core põe-no sempre que escreve o agente. `internal`. `outbound: null` nunca se grava (serializador do `ProfileChannels`), para um core com a v0.1.171 (e o GAIBO, na v0.1.170) reler o `channels`; `{kinds: []}` também não se grava; `enabled` é `StrictBool`. **Entregas a um GED (`channels.outbound.deliveries[]`, mesma v0.1.172, C2-mín fase 5, `channels_deliveries.py`):** `{id, enabled=false, label?, when{module: doc_verification, event: opinion_issued}, to{transport: mcp, server, connector: dms}, record{record_type, subtype internal|incoming|outgoing, company_id?, support_type_id?, classification[], confidential, subject, from_user issuer_by_email|technical, to{user_id|email}?, dynamic_fields{chave: {value, type?}}}, process{by id|number|reference, from}?, files{main: pdf, extra[docx|xlsx|rules]}, route{routing_type, to{user_id|group_id|email}, message?, deadline_days 1..365, confidential}?}` — a forma que o adaptador Filedoc aceita. Um valor é exatamente um de `{source}` (lista FECHADA `CASE_FIELDS`: a projeção do caso que o core monta, nunca um caminho livre), `{literal}` (≤ 512, sem controlo) ou `{template}` (só no assunto e na mensagem; marcadores `{case.<campo>}` da mesma lista, sem expressões). Tentativas, chave de sucesso, referência e idempotência são do core (não configuráveis); credenciais nunca aqui. `deliveries: []` não se grava; o `process` grava-se sempre com a chave `from`. Até 10 entregas, ids únicos. `internal`. Testes: `tests/test_channels_deliveries.py`.

**Perguntar a colegas no Teams (`channels.outbound.contact.teams`, 24 Dez 2026, v0.1.226, passo 11 do épico; `channels_teams.py`):** `{enabled=false, free_text=false, instruction: {given_by, role, date, text_version, reference}}`, interno. O interruptor só vale (`teams_on`) com a instrução do cliente completa, numa versão do texto em `ACCEPTED_VERSIONS`, e com `contact.hours`; `teams_problems` é a mesma função no save do core e no do Studio. O texto da instrução (`INSTRUCTION_TEXT`) tem o hash preso no teste: mudar uma palavra pede versão nova.

**Política de contacto do agente (`channels.outbound.contact`, 19 Nov 2026, v0.1.174, passo 6 do épico — decisão do Bruno: aqui, não num `agentic.contact`):** `{hours?: {start "09:00", end "19:00" (HH:MM, `pattern` no JSON Schema, `start` < `end`), business_days_only=true}, answer_max_hours?: 1–168}`. Ausente = sem restrição de horário e prazo de 72 h. Fora das listas de propósito (uma lista com folhas `internal` e `client_write` misturadas tornava o `client_write` inalcançável no merge-patch). As quatro folhas são `client_write` (o resto do `outbound` continua `internal`). Só se grava o que tem valor; o `outbound` com só `contact` grava-se (`contact` por `is None`, nunca por veracidade: um horário igual ao de omissão é uma restrição). O nome de servidor MCP `contact` passou a reservado (`RESERVED_MCP_SERVER_NAMES` em `ProfileMCPServer`): é o das ferramentas nativas `contact.ask`/`contact.tell` (verificado na frota a 19 Nov 2026: nenhum). Nas regras de ação, `contact.ask`/`contact.tell` nunca dão `unknown_server`, e «confirmar» num contacto conta como «aprovar» (nas tarefas da fila pede a uma pessoa; no chat é o «sim» de quem pede — sem fila e aprovadores é erro na mesma), e uma regra deles que não bloqueia nem só regista, em «permitir» com uma fila escolhida tem de a ter no perfil e de aprovação (`unknown_queue`/`approval_queue_shape`, erros: o core recusava-a e os 1.ºs contactos ficavam por enviar), e em «permitir» sem fila e aprovadores dá o aviso `contact_first_without_approvers` (D1: o 1.º contacto com cada pessoa de fora vai sempre a aprovação e, sem aprovadores, não sai; `CONTACT_ACTIONS` em `action_rules.py`). `from_chat` (v0.1.177, peça 3; `internal`, só se grava com valor): o agente do chat contacta colegas a pedido de um membro da equipa com login. `reply_source` (v0.1.177, peça 4; `internal`, `^[A-Za-z0-9_-]{1,64}$`): o id da fonte de ingestão (Graph) cuja caixa recebe as respostas por email às perguntas do agente. `channels` (v0.1.182, passo 9; `internal`, só se grava com valor): a ordem dos canais com que o agente PERGUNTA a uma pessoa de fora, `email`/`sms` sem repetir (ausente = só email); `sms_per_month` (v0.1.182, P21; `internal`, 0–10000): o teto mensal de SMS do agente no deployment (ausente = o valor de fábrica do core). O texto do SMS, os tetos diários, os países e o remetente vivem no core. Testes: `tests/test_channels_outbound.py`, `tests/test_contact_rules.py`. `qualification` (v0.1.205, passo 10; `internal`, só com valor; `channels_qualification.py`): os FORMULÁRIOS das conversas de qualificação — `{forms: [{id, label, goal?, fields: [{name, label, help?, type text|yes_no|choice|number|date, required, choices?}]}], max_messages?: 4–30}`, 1–10 formulários de 1–10 campos, ids e nomes únicos, `choices` (2–8) só em `choice`, textos numa linha sem controlo nem marcas invisíveis; campos e objetivo com termos sensíveis (origem, situação migratória, saúde, religião, política, família, rendimentos, dívidas, crédito, documentos, credenciais, registo criminal…) recusados por `qualification_sensitive.py`, espelhado no core e no Studio e provado nos três pelo `PARITY_VECTOR`; o agente escolhe só o `id` (nunca inventa campos). Testes: `tests/test_channels_qualification.py`. `templates` (v0.1.206, passo 10 F2b, decisão D8; `client_write` — o cliente escreve e aprova no GAIBO, a Genesis no Studio; `channels_templates.py`): os TEXTOS-MODELO aprovados com que o agente contacta — `[{id, label, kind ask|tell, lang (uma das 8 do aviso de IA; um modelo por língua), text com `{{variável}}`, variables: [{name, source first_name|record|choice, path? (só `record`, caminho no resultado da tool do papel `record`), choices? (só `choice`, 2–8)}], status proposed|approved, digest?, approved_by?, approved_at?, client_ref?}]`, 1–20, ids únicos; nenhuma variável é texto livre do modelo; o texto é simples (sem controlo, invisíveis, `[[`/`]]`, filas de espaços), toda a variável declarada é usada e vice-versa, e o pior caso (80 por lugar) cabe em 1000 (pergunta) / 2000 (informação). `approved` exige `digest` = `template_digest` (id, tipo, língua, texto, variáveis — o `label` não entra), quem e quando: mudar o texto de um aprovado sem reaprovar é recusado. `is_usable`, `fill_text` (uma passagem) e `template_digest` são o contrato que o core e o Studio importam. Testes: `tests/test_channels_templates.py`.

## Camada 8 — o que o prompt base impõe: `house_rules.py` + `house_rules/<locale>.json`

A primeira camada que NÃO descreve a forma do perfil: descreve o comportamento
que o prompt base do bot impõe a toda a frota, para que quem escreve
`custom_instructions` (Studio hoje, backoffice do cliente ao re-pinar) seja
avisado quando o texto desfaz uma regra da casa. Existe porque as
`custom_instructions` GANHAM ao prompt base por desenho e o Studio e o gaibo não
falam um com o outro — este pacote é o único canal.

- **Registo** (`HOUSE_RULES`, dict por `rule_id`): classe `invariant` (há portão
  em código; uma instrução contrária não tem efeito) · `strong_default` (só
  prompt; a instrução do cliente ganha de facto) · `lever` (já é campo do
  perfil) · `guidance` (apresentação). Por regra: onde vive o portão, a frase
  literal do `prompt_builder` (`anchor`) e os `lever_paths`. Severidade por
  classe em `SEVERITY_BY_CLASS` (`no_effect | warning | note | info`) — contrato
  com quem desenha o aviso.
- **Texto por língua** em `house_rules/pt-PT.json` e `en-GB.json`: `title`,
  `summary` (o que o produto impõe), `boundary` (o que o cliente PODE fazer),
  `example_conflict`, `example_ok`. Mesma tolerância do `ui_text`; viaja no
  `package-data`. `describe(locale)` funde registo e texto.
- **Separação playbook/cliente** (`custom_instructions_text.split_playbook_blocks`):
  corta os playbooks MCP copiados para o campo pelo cabeçalho
  `## … [genesis-mcp-<x>-playbook-vN]` até ao próximo `## ` ou à primeira linha em
  branco (os 4 playbooks reais não têm nem um nem outro por dentro). Sem isto um
  lint reporta como colisão do cliente a nossa própria cópia congelada.
- **A régua:** um invariante só é invariante com portão em código; a lista de
  invariantes é fechada no teste, com motivo. **A direcção** é julgada sobre o
  texto do cliente (restringir é sempre seguro); este registo só diz o que cada
  regra impõe.
- **O que impede o registo de mentir:** o core (que pina este pacote) tem
  `tests/test_house_rules_anchors.py` a confirmar que cada `anchor` continua no
  `prompt_builder`. Regra sem âncora só quando o portão é só código/config.
- **`no_candidate_ranking` (v0.1.70, 23 Set 2026, épico Análise de CVs — regra
  D7):** com CVs na conversa o bot resume mas não ordena, pontua nem recomenda
  candidatos (AI Act Anexo III, 4.a — faz-se na triagem `analyse_cv`, com
  supervisão humana). `strong_default`, só prompt, âncora "Do NOT rank, score or
  shortlist candidates". O bloco no core é CONDICIONAL ao turno
  (`core/agent/cv_turn.py`) — a âncora vive numa função do `prompt_builder`, que
  o teste de âncoras do core lê pelo código-fonte.
- **O lint em si NÃO vive aqui** — é do consumidor (Studio:
  `custom_instructions_lint.py`). O pacote dá a lista e o corte, para que os
  dois lados avisem contra o mesmo.

---

## Ata legal — `audio.municipal_minutes` (2 Nov 2026, v0.1.141)

`organ_type` aceita também `orgao_colegial` («Órgão da Administração Pública — conselho, júri, comissão
— regras do CPA, art.º 34.º»), com os textos da UI em pt/en. O core e o fecore já o aceitam; um perfil
gravado com ele por um core com o pin antigo dá 400 — a v0.1.141 traz-o; escolher só com os pins nela.
**v0.1.142 (2 Nov 2026, F2.4):** cada membro ganha `email` opcional (validado com a regex do Intake, minúsculas,
`client_write`) — para onde o espaço «Reuniões» envia a convocatória, a minuta e a ata aprovadas; nunca chega ao
prompt nem à ata (o `municipal_config` do core descarta-o).
**Regras da convocatória e tipos de documento do dossier (v0.1.188, 28 Nov 2026, F1a do dossier; contrato 347):**
`minutes_convocation.py` (`check_convocation`, `check_dossier_kinds`, listas fechadas `MEANS`/`CONTENTS`/`EXTRACTORS`)
validado ao carregar a biblioteca; `convocation` no modelo ou no órgão (o órgão sobrepõe): norma, antecedência
(`min_days` + `days_unit` ou `min_hours`), meios admitidos com antecedência/nota próprias, conteúdo obrigatório (e o da
extraordinária), quem convoca, nulidade (IPSS 21.º-D), palavras de unanimidade, 2.ª convocatória — valores confirmados
no DRE a 28 Nov 2026 para condomínio, SQ, SA, AG de associação, AG de IPSS, autarquias e órgão colegial da AP; direção,
CA, gerência e administração de IPSS SEM regra (estatutos). `dossier_kinds` em todos os modelos (`convocatoria` lida,
`outro` só guardado). `organ_info` devolve `convocation` (None) e `dossier_kinds` ([]) — chaves novas que um core antigo
ignora. Só o core lê (verificador SÓ de avisos); o GAIBO não lê a biblioteca.

**Biblioteca de modelos de ata (v0.1.144, 3 Nov 2026, F3.6/R10; D11/D23):** `minutes_library.py` + `minutes_library/*.json`
(`list_models()`, `get_model(id)`, `model_for_organ_type(organ_type)` — os quatro órgãos autárquicos → `autarquia`,
`orgao_colegial` → `orgao_colegial`; cópias; cada modelo validado ao carregar). Nesta versão cada modelo traz só os
PRAZOS LEGAIS depois da reunião (`deadlines`: `id`, `label` pt/en, `law`, `from: meeting_date`, `days`, `unit`
`calendar|business`, `window` opcional, `scope` opcional): a autarquia tem o edital (5 dos 10 dias seguintes,
Lei 75/2013, Anexo I, art.º 56.º n.º 1) e a publicação (30 dias, n.º 2), em dias corridos (a lei não diz; a
confirmar com o jurídico); o órgão da AP não tem. Prompts, validador e fórmulas migram depois (D11). Não é campo do
perfil: não entra no `EXPOSURE` nem no registo de sugestões do Studio.
**Tipos de reunião por dados (v0.1.146, 3 Nov 2026, F4 — decisão do Bruno):** cada modelo da biblioteca traz `family` (municipal/public/private), `regime`, `rules`, `member_term`, `outsiders`, `weight` (permilagem no condomínio, capital nas sociedades) e `organs[]` (o `id` é o `organ_type` do perfil; `preside`, `roles` = a lista fechada em PT, `signatures`, `subject` da fórmula, `closing`). Modelos novos: `condominio`, `sociedade_comercial` (AG SQ/SA, CA, gerência), `associacao`, `ipss` (deliberação reproduzida na íntegra, art.º 21.º-D). `organ_model_map()`/`organ_types()`/`organ_info()` substituem o mapa fixo; um teste prova que o `Literal` do `organ_type` e a biblioteca são os mesmos. Membros ganham `weight` (dado do cliente, nunca inventado). Prazos por órgão (`deadlines[].organs`, validados contra os órgãos do modelo; `organ_info()["deadlines"]` só traz os do órgão); o validador recusa um modelo a meio (regime sem `family`/`organs`, órgão repetido). Percurso `audio` com o caso `private_body` e `members.weight`/`members.email`. v0.1.147: `audio.meetings_quick_mode` (modo «Rápido», `client_write`) e o caso `quick` no percurso. v0.1.148: `contacts.link_meetings` (membros das reuniões ligados aos contactos, só pelo email). Pesquisa jurídica em `codigo/CONTEXT_PACK_reunioes_F4_tipos_privados.md`; o que for interpretação fica marcado como tal e o produto diz «confirmar» (sem validação jurídica externa desde 28 Nov 2026).

## Percursos de configuração — `module_guides.py` + `module_guides/*.json` (31 Out 2026, v0.1.140)

O PERCURSO de cada módulo: casos de uso («Para que é?», com predefinição), passos por ordem marcados
`essential`/`optional`/`advanced` (para que serve, quando usar, campos essenciais e avançados, condição, «feito»,
exemplos), ligações a outros módulos (declaradas uma vez, do lado de quem recebe; `links_for` mostra-as dos dois
lados) e «Rever». Fonte única do ecrã guiado do Studio, do Mapa dos módulos, da tool `get_module_guide` do agente e do
manual. O genai-core não o lê. Módulos (desde a v0.1.202, 6 Dez 2026, todas as tabs configuráveis do editor do Studio,
pela ordem de configuração de um cliente novo): `identity`, `response`, `tools`, `mcp`, `orchestration`, `action_rules`,
`retrieval`, `frontend`, `auth`, `variants`, `team`, `channels`, `ingest`, `review_queues`, `intake`, `contacts`,
`capture`, `voice`, `cv_screening`, `doc_verification`, `audio`, `compliance`, `limits` (os 15 novos são de perfil e podem
citar nós intermédios em vez de cada folha; ligações só entre módulos com percurso — `chat`/`team_area` passaram a
`tools`/`frontend`). **v0.1.202 — pré-requisitos e decisões humanas:** `GuideLink.required` (só numa ligação `in`: quem
recebe não funciona sem ela — verificado no produto, ex.: a verificação documental sem a tool, o espaço e o login; a
triagem de CVs funciona sem login) e `GuideStep.decision` (`{key, question, rule, options[2–6]}`: o que só uma pessoa
decide — Partilhada/Separada, quem entra, base legal da captura, classificação de risco…; o agente pergunta, nunca
escolhe). O planeador do Studio (`plan_client_setup`) lê os dois. Validação ao carregar: caminhos que existem no schema, nenhum campo em dois passos; nos
módulos de mapa todos os campos do item num passo; nos de perfil, testes de cobertura por módulo (CVs, Pesquisa, Autenticação, Verificação documental). Um caso pode
estar «em preparação» (`available: false`, 3 Nov 2026 — sem predefinição; ex.: «Concursos — quem avalia», ainda sem
esquema no core). Predefinições em `module_guides/presets/<módulo>.<caso>.<língua>.json`, GERADAS do código do editor
do Studio (`frontend/scripts/queue-presets.mjs`, `docver-presets.mjs`) com teste de paridade lá — nunca à mão: num
módulo de mapa `item` (validado com o modelo do item), num de perfil `config` = o bloco `tools.config.<tool>`
(validado com o modelo da tool). `doc_verification` (3 Nov 2026): casos «Concursos — quem concorre» (esquema
`concursos`), «Candidaturas a apoios por formulário» (`fem`) e «quem avalia» em preparação; o que o ecrã do cliente
mostra (separadores, registo) é do ESQUEMA no core, não do perfil. **v0.1.197 (3 Dez 2026):** caso «Verificação liminar
urbanística» (`urban_preliminary`, esquema de dossiê `rjue_pt`) com três passos só dele (`show_if.case_in`, sem campos —
o overlay vive em `rules`, campo do «Para que é?», mas num caso de dossiê o Studio mostra-o nestes passos e o `when` do «Para que é?» di-lo): «Decisões do apoio jurídico» (essencial; matriz «a confirmar», só
pessoas), «Regras do município» e «Como entram os pedidos» (ligações `workspace` + `email`); ligação nova `email`
(`channels.routes.to.module` = `doc_verification`). O «feito» das decisões da matriz precisa do catálogo do pack no core (facto `docver_matrix_pending`).
**v0.1.207 (9 Dez 2026) — passos de ecrã e os percursos `erp` e `tabular`:** `GuideStep.kind = "screen"` com
`screen = {where{pt,en}, reads[≤8 nomes de tools]}` — um passo que se faz num ecrã do Studio e que o perfil não guarda
(a ligação PHC/Filedoc vive no servidor MCP; a curadoria e o glossário no storage do cliente): sem campos nem «feito»
(validado), `where` diz onde fica com os nomes do ecrã e `reads` as tools de leitura do agente do Studio que dizem o
estado (o Studio tem o teste de que existem). Percursos novos, ambos com raiz `mcp.servers.erp` (o único caminho real do
perfil nestas áreas; o bloco não secreto do SAP/Cosmos/tabular): `erp` (order 36 — adaptador, com a decisão humana
`erp_adapter` sap/phc/filedoc/cosmos/tabular/xero; SAP; PHC ou Filedoc; Cosmos DB; Xero; bloco no perfil; verificar) e
`tabular` (order 37 — indexar com «Datasets Tabulares», ligação do servidor, curadoria, glossário, republicar o
catálogo, manutenção do acervo, rever). Sem ligações (um caminho de ligação devolveria os valores do bloco `erp`).
**Fora do Azure (v0.1.244, 29 Dez 2026):** os passos de `erp`, `mcp` e `tabular` que citam botões só do Azure dizem o que se faz sem eles
(`tests/test_guides_outside_azure.py`). A chave de um servidor MCP vai no Secret `<cliente>-secrets`, o que o core lê: um agente on-prem anterior ao
0.38.0 só copia do `genesis.env` as chaves da instalação (e as S3 do tabular), nunca uma `MCP-…`; do 0.38.0 em diante copia-a. O servidor tabular do chart não tem bloco `erp`: o estado
reconhece-o pelo endereço (`_is_chart_tabular`) e a ligação fica por confirmar, porque os datasets estão nos valores do chart;
os passos de ecrã do percurso (indexação, curadoria, republicação) não aparecem (`visible: false`), porque lá não existem (`evaluate._NO_SCREENS`).

**O que conta como feito — `guide_done.py` + `module_progress/` (27 Dez 2026, v0.1.236):** a ÚNICA regra que diz se um
passo está feito e se uma ligação está ligada; o editor e o agente do Studio leem daqui (um teste no Studio recusa uma
regra nova fora daqui). No JSON do percurso, `steps[].done` tem um só tipo: `all`/`any` (condições: ter valor, `equals`,
`https`, `not_values`), `check` (função com nome em `module_progress/checks/`), `default_ok` (vale a omissão: nunca é
falta), `outside` (o perfil não o prova) ou `follows` (sai de outro passo); `used` diz quando o módulo está em uso. Todo o
passo essencial o declara (o carregamento recusa). Substituiu o `done_if`. `evaluate_module`/`evaluate_profile` devolvem
quatro estados (`done`, `todo`, `decide`, `unknown`) e as notas `default`, `main`, `follows`; só `todo` e `decide` contam
como falta, e só em passos essenciais à vista (`missing_steps`, `summary`). O perfil é sempre o EFETIVO da frente
(`Front`), como o CORE o serve (Conformidade e `access` incluídos), nunca uma fusão simples: quem chama monta-o; caixas, canais, Intake e variantes vivem no principal, a equipa também, salvo numa
Separada. O que o perfil não prova vem em `facts`; sem eles é `unknown`, nunca `done`. Só lê e nunca devolve valores.
Armadilhas: `login.py` é espelho do `config/login_check.py` do core (casos na secção `login` dos `shared_cases`); um
login validado só pelas variáveis do servidor é `unknown`; sem Client ID, a identidade passada pelo site do cliente
(`widget_identity` completa) dispensa a app, mas nunca conta como login de conta nos módulos que o exigem (exceção ao `unknown`: com `secret_ref` válido e o servidor por ler dá
`done`, e só com `widget_env_mode` se vê que as variáveis do servidor têm erros); uma ligação `on` diz que está feita, não que chegam pedidos (a fila
só fica feita com uma entrada viva, `mailboxes.entries_of`); o que não depende do item calcula-se uma vez (`Ctx.memo`); os nomes da Genesis que vêm de origem não contam como feitos.
Regras aprovadas pelo Bruno: `codigo/CONTEXT_PACK_F6_cliente_novo.md`, §4.5; uma que mude volta a ele.
**v0.1.243 (29 Dez 2026):** (1) o passo essencial `retention` das filas pede ao cliente quanto tempo se guardam os pedidos concluídos: com o
regime arquivístico, `conservation`; numa privada, um `expiry` que o core aplique (`months_of`); com o tipo de entidade por confirmar sai
desse passo (`follows`) e não conta como falta; sem o regime, uma fila onde só entram aprovações não o pede. (2) `sources` diz todas as entradas que se podem escolher e,
numa que está escolhida e não funciona, qual é o problema (`ORIGIN_CODES`), também com a fila feita por outra entrada. (3) `Front.owners` =
os perfis das variantes donas das caixas de email, para as avaliar no principal; a de outro cliente nunca vem; uma rota que leva todos os emails dispensa a fila da caixa (`mailboxes.queue_used`), e a caixa de uma
variante que o core não serve fica por fazer (`variant_not_served`). (4) `tests/test_retention_fields_are_asked.py`:
um campo novo de prazo ou conservação sem passo essencial que o peça, nem razão escrita, parte a suite. (5) `ask_for` num passo = o pedido
mais certo pelo que falta (código do estado ou campo em falta; `{item}` = o nome do item); sem entrada vale o `ask`. Sem o regime, a fila só de
aprovações responde `approvals_only`, sem estado.
**Como se mantém atualizado (v0.1.244):** (1) `tests/test_every_field_has_a_step.py`: cada campo do perfil está num passo de um percurso ou em
`WITHOUT_STEP`, com a razão; um campo novo esquecido parte a suite, também dentro de um bloco que um passo diz por inteiro (`fixtures/step_blocks.json`). Se o passo é essencial decide-o quem desenha. (2) `shared_cases/`: os casos das
regras que o `module_progress` repete do core (caixas, filas, rotas, prazos, login, isolamento, contactos), no pacote; o schema corre-os contra o
`module_progress` e o core contra as funções dele (`tests/test_schema_shared_cases.py` lá, contrato 526). `MIRRORS` diz que casos prendem cada
regra; uma função nova que fale do core sem entrada parte a suite. Uma regra só coberta por uma razão («sem casos: …») continua a depender de quem
a muda. **Este repositório é público:** os casos e os testes só levam identificadores inventados (trava em `tests/test_shared_cases.py`).

**Por que ordem e quem trata — `guide_order.py` (27 Dez 2026, v0.1.237):** cada percurso tem uma `area` (as cinco de
`GUIDE_AREAS`, com título e frase PT/EN) e a `order` segue-as, com as filas antes das caixas que entregam nelas; o
carregamento recusa uma `order` repetida ou fora das áreas. Cada passo essencial, e cada um com `decision`, diz `who` (`genesis`,
`client`, `client_it`); o que não é da Genesis e pode faltar leva `ask`, o pedido a enviar a quem trata, sem nomes nossos e sem
pedir segredos (ambos com teste; os textos são revistos pelo Bruno); `after` = os passos (`módulo.passo`) que vêm antes, sem
rodas. Serve o ecrã «O que falta» do Studio, o agente e um backoffice futuro. Factos novos do avaliador: `server_index` (o índice
do servidor vale quando o perfil não escreve nenhum, nunca numa Separada) e `voice.route` (rota do telefone confirmada por uma pessoa).

**Passos da rotina e dos números por pessoa (24 Dez 2026):** `review_queues.routine` (sem campos: a rotina é um tipo de
`triggers`, que fica no passo `automation`) e `team.people_numbers` (o interruptor e os dois registos).

## Tabelas-resumo, totais, `@same` e domínios da empresa — `queue_summaries.py` (5 Nov 2026, v0.1.157)

`reviewQueues.<fila>.summaryTables`/`summaryTotals` tipados com as regras do produtor (core
`review_queue_summaries.py`) — mas aqui uma entrada partida RECUSA o perfil, onde o core a largava em
silêncio; `check_summary_references` liga as partes `summary` às tabelas da mesma fila (validador da
`ProfileReviewQueue`). `columnLabels`/`valueLabels` usam o alias `SummaryText` (não `I18nMap`): são mapas
coluna → texto, e com `I18nMap` no nome o `i18n_field_paths` marcava o mapa inteiro como multilíngue.
`SAME_STATE = "@same"` documenta o destino reservado de `actions[].to` (só um core ≥ 145e88a0 o entende).
`ProfileIngest.internal_domains` normaliza como `customer_mapping.internal_domains()` e recusa o que não é
domínio (`_I`). Campos novos no passo `fields` (avançado) do percurso `review_queues`.

## Valor por linha calculado — `queue_line_amounts.py` (25 Nov 2026, v0.1.179)

`reviewQueues.<fila>.lineAmounts` (genérico): a /fila calcula preço × quantidade na coluna `target` de cada linha (core `public_line_amounts` → `queue_options[<fila>].line_amounts` → fecore). Tipado com as regras do core, mas aqui uma entrada partida RECUSA o perfil: até 5 entradas, nomes de coluna ASCII `[A-Za-z0-9][A-Za-z0-9._-]{0,63}`, chaves desconhecidas recusadas, e na MESMA tabela o `target` nunca é uma coluna lida por nenhuma entrada nem se repete. No passo `fields` (avançado) do percurso `review_queues`.

## Apresentação das colunas na /fila — `queue_column_display.py` (27 Nov 2026, v0.1.184)

`reviewQueues.<fila>.columnPlaceholders` (`{tabela: {coluna: texto | {língua: texto}}}`: exemplo de formato nas células vazias e editáveis, ex.: «1000 KG» na unidade do preço) e `reviewQueues.<fila>.leadColumns` (`{tabela: [colunas]}`: as colunas que abrem a tabela quando existem, a 1.ª fixa no scroll). Só ecrã, nunca valor nem gravação; ausentes = como hoje. Produtor: core `public_column_placeholders`/`public_lead_columns` → `queue_options[<fila>].column_placeholders`/`lead_columns` → fecore. Mesmas regras do core, mas aqui RECUSAM o perfil: até 5 tabelas; nomes ASCII `[A-Za-z0-9][A-Za-z0-9._-]{0,63}` (nunca `_…`); exemplos até 30 colunas × 10 línguas, texto 1–40 caracteres sem controlo nem invisíveis; `leadColumns` 1–10 colunas sem repetidas. No passo `fields` (avançado) do percurso `review_queues`.

## A fila como mesa de trabalho — `queue_desk.py` (30 Dez 2026, v0.1.246)

`reviewQueues.<fila>.stepGroups` = fases (`[{id, label, steps}]`, um ou mais passos cada; o desenho dos Fluxos do Studio já a gravava sem tipo) e `reviewQueues.<fila>.display` = nomes e destaques do ecrã (`itemName`, `systemName`, `title`/`reference`/`amount`, `highlights`, `moreColumns`, `unitColumns`). `states[].attentionColumns` = colunas de uma tabela que o passo pede; `actions[].requires`/`requiresColumns` = dados que têm de estar preenchidos (quem recusa é o core); `gates[].call.options` = escolhas que a verificação devolve para um dado. Ausentes = como hoje. Um passo que já não existe numa fase não impede de gravar: o core larga-o. ⚠️ O que é só ecrã NÃO entra em `fields[]`: `FieldDefinition` é fechado e um core anterior largava o campo inteiro. Produtor: core `core/managers/queue_desk/`.

## O que uma ação decide para fora — `queue_action_decision.py` (26 Dez 2026, v0.1.235)

`reviewQueues.<fila>.actions[].decision` = `favourable | partial | unfavourable | none`; ausente ou `null` = por classificar, como antes. Numa entidade que não seja privada, o core só comunica o resultado de uma ação que decide depois de registada a decisão assinada. O Studio só o grava num core que anuncie `queue_decision_signature`. Contrato 501.

## Um questionário ou um candidato cria um pedido na fila — `queue_questionnaire.py`, `queue_candidate.py` (28 Dez 2026, v0.1.242)

`reviewQueues.<fila>.onQuestionnaire` (lista: que questionário, com a entrega ou depois da validação, com que resultados, que respostas em que campos) e `onCandidate = {enabled}` («Avança» na triagem de CVs). Ausentes = desligado. As regras que cruzam blocos estão em `problems`, pura, para o core, o Studio e os percursos dizerem o mesmo: respostas só numa fila gerida pela equipa e nunca nos tipos `REFERENCE_ONLY`; com regras, só depois da validação; candidatos só numa entidade privada confirmada, com uma função em cada passo. `BLOCKING` recusa-se ao gravar. Um tipo novo em `INTAKE_USE_CASES` parte `tests/test_queue_origins.py` até se decidir se as respostas dele podem sair. O Studio só os grava num core que anuncie `queue_origins`. Contratos 520 e 521.

## Um caso decidido cria um pedido na fila — `queue_case_decided.py` (26 Dez 2026, v0.1.234)

`reviewQueues.<fila>.onCaseDecided = {enabled}`: a decisão de um caso da Verificação Documental da mesma frente cria um pedido de seguimento nesta fila, só com a referência, o resultado, o dia, o prazo legal e a ligação ao caso. Ausente ou `null` = desligado. Uma fila por frente (o core usa a primeira). Um caso de acesso restrito e um recrutamento público nunca criam pedidos. O Studio só o grava num core que anuncie `queue_case_decided`. Contrato 495.

## Prazo e destino final dos pedidos de uma fila — `queue_conservation.py` (28 Dez 2026, v0.1.239)

`reviewQueues.<fila>.conservation`, só para entidades com o regime arquivístico ligado: `{classes: single, classification, years (1–100), count_from: close|other, destination: E|C|CP}` ou `{classes: mixed}` (a classe é a de cada pedido). Os dados são os da tabela de seleção, indicados pelo serviço de arquivo; ausente ou `null` = por definir, nunca «sem prazo». Capacidade nova da equipa `queue.archive` («Arquivo dos pedidos», sem alvo; não vem com tratar nem com ver a fila) e papel pronto `arquivo-fila`. Contrato 513.

## Prazo dos pedidos concluídos numa entidade privada — `queue_expiry.py` (28 Dez 2026, v0.1.240)

`reviewQueues.<fila>.expiry`: `{months (6–240), commercial, originals_kept, reference}`. No fim do prazo o core apaga o pedido, com aviso de 45 dias. Ausente ou `null` = nada se apaga; nunca há valor sugerido. Uma fila comercial (grava no ERP, ou `commercial`) com menos de 132 meses só se grava com `originals_kept`. Chave à parte da `conservation`, de propósito. `months_of` é a leitura em bruto que o core usa. Capacidade `queue.retain` (por fila) e papel pronto `administrador-fila`.

## O que a equipa pode fazer num pedido já criado — `queue_team_tools.py` (28 Dez 2026, v0.1.239)

`reviewQueues.<fila>`: `comments` (comentários internos), `attachments {add}` (juntar ficheiros) e `citizenMessages` (escrever a quem fez o pedido com modelos aprovados), todos desligados por omissão; `notifications[].template` = o id de um modelo aprovado do catálogo do core, em vez de `text`, só por SMS e email (`TEMPLATE_CHANNELS`; o WhatsApp entra quando o core o enviar). Os limites são do core, nunca do perfil. Capacidade `queue.reply_free` (texto livre, por fila, em nenhum papel pronto; o core exige também `queue.operate`) e evento `replied` no fim de `EVENTS` (`CHAIN_V` igual). O Studio só pode gravar cada chave num core que anuncie `queue_comments`, `queue_attachments_add` ou `queue_citizen_messages`. Contrato 514.

## Documentos feitos por uma ação da fila — `queue_documents.py` (25 Dez 2026, v0.1.233)

`reviewQueues.<fila>.documents[]` = `{id, when, title, text}`: um modelo de texto da entidade, com os dados do pedido entre chavetas, que o core preenche quando a ação `when` se conclui (nunca `create`). Até 20 por fila, ids únicos, título até 150 numa linha, texto até 12 000, sem carateres de controlo nem marcas de dados internos (`{payload._x}`). Nada é escrito por IA. O Studio só o grava num core que anuncie `queue_documents`; edita-se na página Fluxos.

## Imagens repetidas fora da extração, por fonte — `ingest_repeated_images.py` (2 Dez 2026, v0.1.193)

`ingest.sources[i].extraction.attachments.skip_repeated_images`: uma imagem anexada que já apareceu, byte a byte, em N−1 OUTROS emails fica fora da extração (assinaturas e banners). Inteiro de 2 a 10 (os limites do core, `ingest/repeated_images.py`); ausente ou `null` = desligado, o comportamento de sempre. Booleano, texto e decimal recusados. Com o `enabled` (abaixo), são os únicos campos de `ingest.sources[]` validados no save (`ProfileIngest._sources_skip_repeated_images`): as fontes continuam `List[Dict]` e o resto da fonte não é tocado; o erro diz a fonte (`ingest.sources[<i>]`) sem ecoar o valor. Também descrito em `IngestAttachments` (`ingest_source.py`) e no texto do passo `extraction` do percurso `ingest`. Substitui a env `INGEST_SKIP_REPEATED_IMAGES` do job, que valia para todas as fontes e não passava na promoção.

## `enabled` de uma fonte de email nunca `null` — `ingest_source_enabled.py` (4 Dez 2026, v0.1.198)

`ingest.sources[i].enabled` é `true`, `false` ou ausente (= ligada); `null` é recusado ao gravar numa só mensagem curta com os índices (`ingest.sources[0, 2].enabled: …`, cabe no corte de 300 caracteres das respostas) e a razão, nunca a caixa. Porquê: o core faz `source.get("enabled", True)` (null = DESLIGADA, falha fechada) e o schema/ecrã da Ingestão diziam «só false desliga» (null = ligada) — uma fonte com null aparecia ativa e o job não a lia. Nenhum perfil legível da frota tinha null (4 Dez 2026). Outros valores continuam livres. Decisão do Bruno: recusar no schema, sem mudar a leitura do core.

## Regime arquivístico da Administração Pública no Intake — `intake_schema.py` (4 Dez 2026, v0.1.198)
`intake.archival_regime` (`none` por omissão = o comportamento de sempre; `public_administration` = Portaria 112/2023) e `IntakeRetention.archival` (`IntakeArchival`: `classification` com allowlist de caracteres, `destination` C/CP/E). Com a AP o `ProfileIntake` recusa um questionário sem série; a definição gravada em cada processo continua a abrir sem ela. Interno (`exposure`), ui_text PT/EN. Parecer jurídico de 4 Dez 2026 (Q5/K7). **v0.1.200:** `IntakeArchival.intervention` (`owner`|`participant`|vazio = por definir; `INTAKE_ARCHIVAL_INTERVENTIONS`) — só conta no destino CP (dona: sorteio da amostra; participante: tudo para o auto; parecer da amostragem de 4 Dez 2026). **v0.1.201 (aberta, 5 Dez 2026):** `archival_regime` = `none`, `retention.starts` = `conclusion` e `retention.archival` vazio NÃO vão para o blob (serializer) — gravados sempre, um core com schema < v0.1.198 recusava o save de qualquer perfil; trava em `tests/test_dump_por_omissao_congelado.py` (nenhuma chave nova sai por omissão sem decisão).

## Regime arquivístico da AP na Verificação Documental — `tool_doc_verification.py` (9 Dez 2026, v0.1.208)
`tools.config.verify_documents.archival_regime` (`none`|`public_administration`|vazio), por frente: com a AP o core não apaga sozinho no fim do prazo, no termo legal nem num pedido diferido — o caso fica à espera do destino final. Vazio = herda o `intake.archival_regime` (principal e Partilhada; a Separada não herda — a regra vive no core). Vazio não vai para o blob (serializer). Cliente lê, só a Genesis grava (`exposure` `_R`). Parecer jurídico de 9 Dez 2026. **`inbound_mailbox_register`** (`DocVerificationInboundMailboxRegister`, mesma versão; V5 do parecer sobre os casos por reclamar): `{enabled, validated_by (SafeTerm ≤120), validated_on (data)}`, `extra="forbid"`; `enabled: true` exige os outros dois; ausente não vai para o blob. Com o regime, ligada = o core apaga a cópia de um caso por reclamar aos 30 dias (com o registo mínimo de entrada); sem ela, o caso vai à triagem. Declaração do cliente: `client_write` (`_W`, também as folhas), ui_text PT/EN, passo `retention` do percurso `doc_verification` (advanced).

## Coerência entre documentos — `tool_doc_verification_coherence.py` (24 Dez 2026, v0.1.227)
`tools.config.verify_documents.coherence` (`DocVerificationCoherence`, `extra="forbid"`): `enabled` (StrictBool, desligado; só conta nos esquemas em que a comparação é opcional) e `deployment` (o modelo que confirma as contradições; vazio = o da verificação). Interno, ausente não vai para o blob. O esquema `coerencia_documental` está em `NOT_DOSSIER_SCHEMES`; caso de uso `document_consistency` no percurso, campo no passo `capacity`. Consumidor: core `tools/doc_verification/jobs/coherence.py`.

**Sites (v0.1.230, `tool_doc_verification_sources.py`):** `coherence.web {enabled, sites[]}`, desligado e ausente do blob por omissão. Cada site leva `host`, `relation` (`own`|`third`; sem ela vale `third`), quem pediu, a data e quem verificou; um de terceiros exige `basis` e quem leu os termos; `ai_input_allowed_by/on` é a autorização quando o robots.txt do cliente diz `ai-input=no`. `site_problem` recusa nomes largos (`pt`, `gov.pt`, `wordpress.com`), plataformas em que o site de cada um é um caminho (`facebook.com`, `sites.google.com`) e infraestrutura partilhada (`*.core.windows.net`); o core usa a mesma função. Um site por baixo de outro também se recusa: não se sabia de quem era a página. A regra «sem `retention_months` não há sites» vive no core, que é quem vê a camada e o principal juntos. Um core com o pin anterior recusa a chave `web`: só se liga depois do rollout.

**Base de conhecimento e verificação mensal (v0.1.231, no mesmo módulo):** `coherence.knowledge_base {enabled}` e `coherence.monthly {enabled}`, StrictBool, desligados e ausentes do blob por omissão (um `null` escrito é recusado: o perfil guarda o dicionário tal como chega), internos, só no esquema `coerencia_documental`. Um core com o pin anterior recusa as chaves. Consumidores: core `tools/doc_verification/jobs/kb_sources.py` e `sources/watch.py`.

**Candidaturas (v0.1.231, `tool_doc_verification_applicants.py`):** `coherence.applicants` (`CoherenceApplicants`, `extra="forbid"`, `enabled` próprio, desligado por omissão, e nove registos obrigatórios): instrução escrita, texto de informação publicado, avaliação de impacto revista, data de apresentação a partir da qual se compara e o critério. O `coherence.enabled` dos concursos não conta num esquema de candidaturas (`fem`), e sem o bloco completo nada se liga: a regra vive no core (`jobs/coherence_applicant_terms.py`). As três datas de registos não podem ser futuras. Ausente do blob por omissão; um core com o pin anterior recusa a chave.

## Modelos dos documentos da proposta — `tool_doc_verification_bid.py` (17 Dez 2026, v0.1.216)
`tools.config.verify_documents.bid_documents` (`DocVerificationBidDocuments`, `extra="forbid"`): `enabled` (StrictBool, desligado por omissão) e `company_templates` (`{kind: price_proposal|compliance_matrix, name, sha256}`, um por tipo, os padrões de nome e impressão do core). Consumidor: core `tools/doc_verification/jobs/bid_models.py` (lê só `enabled: true`). Ausente não vai para o blob (serializer). Sem entrada própria no `EXPOSURE` (interno, como os `document_templates`): os modelos carregam-se por rota própria do core (`PUT /admin/doc-verification/bid-template`), pelo Studio ou pelo GAIBO (este com o prefixo `docver-`), e o GAIBO escreve a lista `company_templates` pela rota de settings do core (If-Match); o `enabled` é só da Genesis. ui_text PT/EN.

## Prazo dos documentos anexados ao chat — `client_profile_schema.py` (10 Dez 2026, v0.1.209)
`tools.config.read_attached_document.retention_hours` (contrato 413): durante quantas horas, desde o upload, o assistente tem acesso a um documento anexado — inteiro ESTRITO 1..144 (o core só lê inteiros) ou vazio = a env do core (24 h). Teto = os 6 dias do item partilhado, porque o payload expira aos 7 pela regra `expire-attached-docs-7d` do Studio. NÃO é um prazo de apagamento: no fim o item sai, as cópias (payload e original) apagam-se pelas regras de 7 dias. Vale para os documentos anexados depois da mudança (o core fixa-o no upload). Só se valida (o bloco de `tools.config` fica byte a byte no blob). Exposição `_R` (decisão do Bruno, 10 Dez 2026: o cliente vê-o no GAIBO para a informação RGPD, só a Genesis grava; os outros parâmetros da tool continuam `internal`); ui_text PT/EN e passo `tools` (advanced) do percurso.

## Documentos para descarregar no chat — `tool_create_document.py` (11 Dez 2026, v0.1.210)
`tools.config.create_document` (contrato 414, F2): `formats` (lista FECHADA igual ao `FORMATS` do core — docx, pdf, xlsx, csv, md —, ≥ 1, sem repetidos), `default_format` (vazio = Word se permitido, senão o primeiro; se vier, tem de estar em `formats`), `max_per_turn` (inteiro estrito 1..3, o teto do core), `pdf_a` e `ai_footer` (booleanos estritos, desligados). Omissões = o core sem configuração. `extra="forbid"`; exposição `internal` (como os outros `tools.config.*`); ui_text PT/EN com `options` dos formatos; passo `create_document` no percurso `tools`.
**Papel do cliente (v0.1.211, F3):** `template` (`CreateDocumentTemplate`: `name` = `chatdoc-<24 hex da impressão>.docx` — o validador obriga o nome a bater com o `sha256` —, `sha256`, `label` só para o ecrã) OU `letterhead` (`CreateDocumentLetterhead`: `logo_sha256` da cópia limpa, `header`/`footer` `I18nMap` com uma linha ≤ 200 por língua, chaves de língua simples; sem `logo_url` nem cor), nunca os dois. Sem nenhum = o Word sóbrio de sempre. As referências vêm das rotas do core `PUT /admin/create-document/template|logo` (contrato 414).

## Responsável pelos agentes — `agent_owner.py` (17 Dez 2026, v0.1.217)
`compliance.agent_owner` (`ProfileAgentOwner`, `extra="allow"` para uma chave futura não partir o save de um core com este pin): `name`/`role` ≤120 e `contact` ≤200 (email simples, `https://` com site e sem credenciais/query/fragmento, ou telefone), sem controlo nem invisíveis; função ou contacto sem nome recusado; `None` sai do dump (dump por omissão inalterado); `client_write` nas três folhas; passo `agent_owner` no percurso `compliance`; `owner_of()` lê um bloco gravado tolerante. Por frente (o catálogo do core resolve Partilhada/Separada pelas camadas). Contrato 436.

## Registo dos apagamentos de conversas dos colaboradores — `deletion_trail.py` (3–4 Dez 2026, v0.1.199)
`compliance.deletion_trail` (`ProfileDeletionTrail`): ligado por omissão (só um `enabled: false` explícito desliga, com `reason` obrigatório), datas da informação aos trabalhadores e ao EPD, da avaliação de interesse legítimo, `policy_url` só https e a referência da instrução do responsável; `missing_info` dá os avisos que o Studio mostra. `DeletionTrailEntry` é a lista positiva do que uma entrada pode ter (`extra="forbid"`, textos com padrão ancorado) — só o ato, nunca o texto da conversa. O cliente vê e não altera (`_R` no `exposure.py`). Contrato 385; `tests/test_deletion_trail.py`.

## Tipo de entidade do cliente — `entity_type.py` (24 Dez 2026, v0.1.229)
`compliance.subject_regime.controller_type` é a única escolha entre entidade pública e privada; ausente = **por
confirmar**, nunca privada (sem valor novo no `Literal`: um core anterior recusava o save inteiro). Lê-se só por
`entity_type`, `entity_rule` (regras que seguem o tipo: `work_record`, `legitimate_interest`, `results`, `queue_email`,
`meetings`), `retention_hold` (a eliminação automática espera pelo tipo e, numa Pública ou concessionária, pela decisão)
e `review` (o estado de cada regra e as contradições com a licença e o `archival_regime`). `rule_decisions` guarda o
valor decidido por regra, com motivo; `special_case` (`public_company`, `concession`) só assinala o que confirmar. A
suspensão da licença e o regime arquivístico são de decisão própria: o tipo recomenda, nunca os muda. Uma Separada de
outro cliente tem o seu tipo e não herda (escolher o perfil é de quem chama). `tests/fixtures/entity_type_cases.json` é
partilhado com o editor do Studio (o modelo TypeScript corre a mesma lista).

## Fundamento jurídico da captura de contactos — `capture_basis.py` (27 Dez 2026, v0.1.238)
`TABLE` diz que fundamentos servem a cada tipo de entidade (`show`, `warn`, `refuse`): o interesse legítimo é recusado a uma
autoridade pública e com o tipo por confirmar. Valor novo `public_interest` com `legal_basis_norm`; `legal_basis_assessed_on` e
`legal_basis_reason` para o interesse legítimo. `capture_problems(perfil efetivo, entity=)` diz o que falta e `is_new_choice` se a
escrita mexe na captura: o MODELO não recusa uma configuração antiga (recusava o perfil inteiro), quem trava é o Studio, só em
escolhas novas. No modelo só se exige a norma e a finalidade ao valor novo, que nenhum perfil antigo tem. Tudo interno (o cliente não
o vê nem altera). `tests/fixtures/capture_basis_cases.json` é partilhado com o editor do Studio. Conservação vazia = 365 dias (do core).
O percurso pede o que o Studio exige para a ligar (v0.1.241, contrato 517): o tipo de entidade confirmado (passo `legal_basis`) e, com o
regime arquivístico ligado, uma fila que exista (passo `retention`, código `capture_queue_missing`; `capture_archive.py`, que lê o regime
como o core: a Verificação Documental ganha ao Intake). O passo `queue` continua opcional, porque só é obrigatório com o regime. Numa variante que segue o tipo do principal, o código é
`entity_type_in_main` (também nos inquéritos); sem se ler de quem é a frente, o passo fica `unknown`.
O passo «Condições para ligar» dos inquéritos pede também o tipo de entidade confirmado.

## Colaboradores e pessoas de fora — `subject_regime.py` (2 Dez 2026, v0.1.194)
`compliance.subject_regime.sources` (fonte de login → `internal`/`external`/`mixed`; chave = id do emissor,
`widget` ou `anonymous`; ausente = externo), `compliance.subject_regime.controller_type` (`private`/`public`) e
`compliance.retention.internal_audit_days` (180–3650; vazio = 1825 numa entidade pública, 1095 nas outras). Regras em código: os
anónimos só externos e o widget nunca misto (validador do modelo); um emissor de contas criadas pelo próprio (issuer
`*.ciamlogin.com`, ou `tenantMode: ciam` num `msal`) nunca interno nem misto (`ClientProfileSchema.
_public_sources_stay_external`). As três chaves são só leitura para o cliente (`exposure`): mudar o regime precisa de
motivo, registo e aviso ao EPD, que o GAIBO ainda não tem. Funções de leitura (`source_regime`, `internal_audit_days`,
`internal_days_warnings`, `is_public_provider`) nunca levantam — o core usa-as com import preguiçoso e funciona com um
pin anterior (sem fontes declaradas, 1095 dias).

## Assuntos e freguesias dos pedidos — `request_catalog.py` (Dez 2026, A-3b)
`request_catalog.subjects` e `request_catalog.parishes` (por frente; a variante Separada não herda): listas FECHADAS
`[{id, label}]` de que o extrator do core escolhe o assunto e a freguesia de um pedido de atendimento. O `id` é estável
(as regras de prioridade e as rotas citam-no, por isso mudar o rótulo não parte nada); o `label` é o que o modelo e o
operador leem. **Sem filas**: o encaminhamento fica nas rotas (`channels.routes`), que passam a poder usar o campo
`request.subject` (texto: `equals`, `in_list`, `contains`, `exists`) — uma só fonte de verdade. Regras em código, as do
core (`parse_choices`): até 200 opções por lista; `id` é uma chave da gramática das regras (`rules_grammar.
is_valid_key`), único sem distinguir maiúsculas; `label` numa linha, até 80, sem controlo, largura zero, controlos de
direção nem espaços a mais; chaves a mais recusadas (`extra="forbid"`). Ausente/`null` = sem listas = o de hoje (o core
não corre o extrator). `request_choices(profile, key)` lê as listas de um perfil em dict e nunca levanta. Exposição:
`client_write` (é o vocabulário do domínio do cliente). **Não cruza** os valores de `request.subject` de uma rota com os
ids da lista: `channels` só conta no perfil principal e as listas são por frente — o core confere ao ler.
**Ordem de rollout:** `request.subject` só casa quando o core o emitir como facto do pedido; antes disso
`equals`/`in_list`/`contains` nunca casam e `exists: false` casa com TUDO. Por isso: core primeiro (ou junto), depois o
pin do schema, e só então as rotas com este campo. Um core com pin anterior recusa a rota no save (campo desconhecido);
se um perfil com ela lhe chegar por restauro, cópia ou promoção, é o bloco `channels` INTEIRO que fica inválido e todas
as rotas (as da VD incluídas) caem no encaminhamento de hoje. `request.subject` é do tipo `key` (id de lista fechada):
`equals`/`in_list`/`exists`, sem `contains`. O rótulo recusa também caracteres invisíveis (formato, uso privado,
seletores de variação), mais estrito que o core — endurecer só o schema é seguro. Desde a v0.1.212 o core compara o
tipo `key` EXATO (id a id: sem acentos nem maiúsculas normalizados), decisão do Bruno no handoff #21.

## Regras de prioridade dos pedidos — `request_priority.py` (v0.1.212, A-3b)
`request_priority` por frente (ao lado do `request_catalog`; a Separada não herda): `{rules: [{id, when, urgency}],
default_urgency}`, as duas chaves obrigatórias (`{}` recusa-se — no core desligava o extrator inteiro em silêncio);
ausente/`null` = sem regras = a urgência de hoje. Validação = a do `priority_rules.parse_rules` do core: ≤ 100 regras,
`id` chave da gramática única sem maiúsculas (mais estrito que o core), `when` na `rules_grammar` sem pontuações nem
desfechos e SÓ sobre a allowlist `ALLOWED_INPUTS` (canal, assunto, freguesia, incompleto/ambíguo, não suportado, há
local/data/contacto — cópia da do core, um teste do core confere que batem), literais que servem à entrada; os
assuntos/freguesias citados existem no `request_catalog` da MESMA frente (validador do perfil, id exato) — só quando o
catálogo está no mesmo documento: a camada de uma Partilhada valida-se sozinha e herda-o (o Studio cruza com o
catálogo efetivo no save; só as listas presentes no documento se cruzam). As urgências
(1–60, uma linha) NÃO se cruzam com as filas aqui (dependem das fontes e das rotas): o Studio avisa no save; o core ignora
as regras dessa caixa se não baterem (fica a urgência de hoje). `client_write`, como o catálogo.

## Extrator do pedido no email e registo das chamadas (v0.1.212, A-3b e A-1)
- `ingest.sources[].classifier.extract` (`StrictBool=False`): o extrator do pedido corre nessa caixa (precisa do
  `request_catalog.subjects` da frente; +1 chamada interna ao modelo por email). Interno (o `ingest.sources` inteiro é).
- `voice.call_register` (`voice_call_register.py`, `extra="forbid"`): `enabled` (`StrictBool=False`, `client_read` —
  matéria de DPA), `info_queue`/`info_status` (≤ 80, sem espaços nas pontas; interno). Cada chamada atendida abre e
  fecha um evento na inbox dos canais, só metadados. Que a fila tem estados próprios e o estado é final valida o Studio
  no save. Entra no dump por omissão (pai `voice` aceita extras em toda a frota).
- A docstring do `voice_call_register.py` dizia «tudo `internal`» e contradizia o `exposure.py` (que é o certo); desde
  a v0.1.214 diz o mesmo que a tabela.
- A T-2a do handoff #20 (eventos `viewed`/`closed`, `actionLedger.record_reads`) entrou na v0.1.215 (secção própria).

## Registo de quem consulta e encerra — `actionLedger.record_reads` (15 Dez 2026, v0.1.215, T-2a)
`EVENTS` += `viewed` (uma consulta: pedido aberto na /fila, chamada, conversa, exportação) e `closed` (o pedido do
atendimento passou a um estado final), acrescentados no fim. `ProfileActionLedger.record_reads` (`StrictBool=False`,
`internal`: só a Genesis liga, é monitorização do trabalho dos operadores do cliente) — o core só regista com o registo
ligado E o `true` exato no BASE E os dois eventos no schema instalado (`core/action_ledger/reads.py`). Textos PT/EN com
nota, no Avançado do percurso `action_rules`. O bloco `actionLedger` continua `None` por omissão (o dump por omissão não muda); um bloco já gravado passa a levar `record_reads: false` no dump, sem efeito (o core só liga com o `true`).

## Ensaiar regras no histórico — `actionLedger.rule_rehearsal` (24 Dez 2026, v0.1.226)
`rule_rehearsal` (`StrictBool=False`) e `rule_rehearsal_instruction` (`{reference ≤200, date AAAA-MM-DD}`, tudo opcional),
`internal`, só o BASE conta. O core só ensaia com o `true` exato e o registo ligado; a instrução escrita do cliente é
sugerida pelo Studio e não trava (decisão do Bruno). Sai só totais (`core/agent/action_rules/history_rehearsal.py`).

## Aprovação confirmada com chave de acesso — `approval_signature.py` (24 Dez 2026, v0.1.229)
`actionRules.signed_approval` `{mode off|optional|required, required_reason, refuse_synced, instruction}` e, por regra,
`approval.signature`/`signature_reason` (ausente = o do bloco). Os campos do bloco são `null` por omissão: na camada de uma
Partilhada, `null` herda. `approval_signature_mode(block, rule_id)` é a regra ÚNICA do modo (core, save e Studio; valor
desconhecido = `required`; id repetido = o mais exigente) e `rule_signature_mode` serve o desempate do core entre regras com a
mesma força. `problems()` recusa o save sem Registo de ações, sem a instrução do cliente (texto com versão e hash preso no
teste; diz para que modo foi dada) ou sem justificação onde é obrigatória. Para a camada de uma variante, quem chama passa o
perfil do principal (`base`) e se é Separada; sem ele, `signature_layer_unverified`. O cliente vê o modo, muda-o a Genesis. É uma assinatura eletrónica **não qualificada**:
`forbidden_claims()` é a lista do que nenhum texto pode dizer (parecer de 24 Dez 2026, C17), usada nos testes dos outros
repos. **Cadeia v6** (`CHAIN_V_SIGNED`, `approval_digest`) só nas entradas com assinatura — `CHAIN_V` continua 5 e as
outras entradas não mudam; eventos `approval_key_added`/`approval_key_removed`. Testes `tests/test_approval_signature.py`.

## Assistente servido por MCP — `mcp_server.py` (19 Dez 2026, v0.1.218)
`mcpServer` (bloco de TOPO, não `mcp.server`: o `MCPGlobalConfig` do core é `extra="forbid"`): `enabled` (StrictBool, `_W` — o cliente liga/desliga no GAIBO), `app_id` (GUID da app MCP própria no Entra = `aud` do token; nunca a app do chat web), `clients[]` `{id, label, kind, app_id, enabled}` (≤20, `id` e `app_id` únicos, `id` no alfabeto do `via`; o `azp` do token tem de ser um destes), `tools` `{ask_assistant, request_status, queue_read}`; `extra="allow"` em todos; `SCOPE = "mcp.access"`; `server_of()` tolerante. Por frente `enabled`/`tools`, só o principal `app_id`/`clients`. **Cadeia v5** do registo (`CHAIN_V = 5`, `CHAIN_FIELDS_V5` = v4 + `via` em claro, `None` fora do MCP/A2A; `VIA_RE`, `via_value(canal, cliente)` → `mcp:<id>`/`a2a:<id>` ou None). Percurso `module_guides/mcp_server.json` (v0.1.219: app MCP, aplicações, ligar por frente; ordem a seguir às variantes). O core só serve frentes Partilhadas ligadas NA CAMADA delas, nunca Separadas. Testes `tests/test_mcp_server_block.py`. **A2A (v0.1.220, passo 13B)**: `a2a {enabled}` por frente (`_W`, como o `enabled`; Partilhada só na camada dela) e `clients[].a2a` (False por omissão, `_R`) — a mesma app, scope e lista servem os dois protocolos; `clients[].enabled` continua a ser «pode chamar por MCP» (aplicação só A2A = `enabled: false, a2a: true`; um campo `mcp: false` falhava aberto nos cores com o pin anterior) e a regra está em código em `admits(cliente, canal)` (falha fechada num canal desconhecido); `null` gravado vale a omissão. Sem tipos novos em `kind` (um `Literal` novo partia as escritas de um core com o pin anterior). Passo `a2a` no percurso. Testes `tests/test_mcp_server_a2a.py`. **Pré-requisito do login (v0.1.221)**: o percurso declara a ligação `login` (`in` de `auth`, caminho `frontend.auth.tenantId`, `required`, sem `expects`) — o core só abre o MCP e o A2A com o emissor principal do chat em Entra, tenant em GUID, sem External ID, e não lê o `frontend.auth.mode`; assim o `plan_client_setup` do Studio puxa o `auth`. A regra exata (GUID, CIAM, `providers[]`) vive no core e no ecrã do MCP, não na ligação. **Que ID autorizar (v0.1.221, 20 Dez 2026)**: o passo `clients` traz nos `examples` a receita por aplicação (Claude e Claude Code por CIMD — o Entra cria o ID no 1.º login, recusado — ou «Your own OAuth client»; Copilot Studio «Manual»; VS Code com a app da Microsoft) e diz que o ID desconhecido se descobre numa 1.ª tentativa: o core regista-o (`client_app` no audit da recusa) e o Studio mostra-o (`get_mcp_refused_apps`).

## Inquéritos de satisfação — `surveys.py` + `surveys_terms.py` (25 Dez 2026, v0.1.232)
`surveys` (bloco de topo, por frente, ausente ou `null` = nenhum): `items[]` (≤ 5) `{id, name, enabled=false, moment after_request|after_questions, mode confidential|anonymous, questions[] (1–4) {id, type scale|yes_no|choice, text, low?, high?, options? (2–6)}, comment? {label}}`, `workers_informed {by, date}` e `complaint_url`. Só a fase 1: perguntas fixas no fim da conversa, sobre o assistente; email, SMS e filas ficam para a fase 2. A forma valida-se no modelo; as travas ao gravar vivem em `survey_problems` (`{loc, code}`, nunca o valor), a MESMA função no core e no Studio: sempre — promoção, dados sensíveis ou de identificação, avaliar quem atendeu, «ficou resolvido?» depois de um pedido, endereços no texto, anónimo com comentário; ligado — política de privacidade em https, responsável identificado, trabalhadores informados (quem e quando), um só por momento. Listas próprias em `surveys_terms.py` (não a de `qualification_sensitive`, que recusava «centro de saúde»), que recusam o PEDIDO do dado e nunca o nome de um serviço, com `PARITY_VECTOR`; `COMMON_FIRST_NAMES` também serve o core. `active_surveys(perfil fundido)` falha fechada (um problema no bloco e nenhum se mostra) e só devolve as chaves que verificou. Os `Literal` não crescem: a fase 2 leva uma chave própria ao lado de `items`. `question_key` é o que se conta (texto de base, tipo e opções; traduções, legendas e ordem não a mudam); `allowed_values` é a lista fechada de respostas; `STARTER` o modelo «Assistente», desligado. Prazos e mínimos do parecer em constantes (`LINK_DAYS` 90, `COMMENT_DAYS` 180, `NOTES_DAYS` 365, `MIN_AVERAGE` 5, `MIN_DISTRIBUTION` 10). Tudo `internal` até à fase 3 (GAIBO). Percurso `surveys` (ordem 91). Um core com o pin anterior guarda o bloco sem o conhecer (raiz `extra="allow"`) e não pergunta nada. Testes: `tests/test_surveys.py`.

## Documentos de um fluxo — `flow_documents.py` (28 Dez 2026, v0.1.242, contrato 519)

Não há nada no perfil: o registo é do core. Aqui estão o nome reservado do índice (`INDEX`, `index_name`, `is_reserved_index`), os dois
contentores, os limites, os formatos aceites e o caminho de uma versão (`source`), que é o nome do ficheiro e o `source_file` dos pedaços.
`ProfileRetrieval.search_index_names` recusa um nome reservado (`reserved_index`): um documento de um fluxo é interno e nunca se pesquisa a
partir do chat. Quem precise destes nomes importa-os daqui, nunca os escreve.

## Dúvidas nas conversas de qualificação — `public_answers.py` (25 Dez 2026, v0.1.233)
Campos novos de `channels.outbound.contact.qualification`, **só no principal**, desligados por omissão e só com valor: `answers_enabled`,
`answers_front` (a variante que guarda os documentos para o público), `answers_text`, `answers_documents[]` (≤ 200) `{source, title, version
"v1:"+sha-256, updated?, valid_until?, confirmed_by, confirmed_at}`, `handoff_topics` (≤ 20, juntam-se a `fixed_topics`), `handoff_reply {who,
business_days}` e `answers_improve`. `answers_problems(perfil, camadas, índices do deployment)` é a regra ÚNICA, a do core (ao gravar e em cada
mensagem) e a do Studio: a variante existe, é Partilhada, está desligada (`disabledSlugs`), tem índice escrito na camada DELA e sem nenhum em
comum com o principal, o deployment ou outra variante; há um documento confirmado e válido; a política está publicada. O que não se leu conta
como problema. Desligado não tem problemas; na camada de uma variante os campos são sempre um problema. Só passa o que se confirmou NESTA
versão do texto; sem `valid_until` vale 365 dias. **⚠️ Rollout:** um pin anterior recusa o perfil inteiro: o Studio só grava num core que anuncie
`contact_answers`.

## Formas que vivem num módulo ao lado — `side_shapes.py` (14 Dez 2026, v0.1.214)
`SIDE_SHAPES` publica os caminhos abertos do perfil cuja forma vive num módulo que não entra na validação (hoje só
`ingest.sources` → `ingest_source.IngestSource`); `side_shape_leaves()` dá as folhas desses modelos pela mesma
travessia do `exposure.leaf_shapes()`, já prefixadas, para quem compara versões folha a folha (o GAIBO nos repins).
`NOT_PROFILE` lista os módulos com modelos que não são perfil. Canário `tests/test_side_shapes.py` (subpacotes incluídos, comparação por classe): um modelo do pacote
fora do perfil e sem registo parte a suite. Tipar `ingest.sources` na validação continua por decidir com a frota
medida (ver `ingest_source.py`).

## Checklist: acrescentar um campo

1. **Modelo** — o campo em `client_profile_schema.py`, com tipo, default seguro
   e limites. Um perfil vazio validado tem de continuar a ser um perfil
   funcional.
2. **Classificar** — entrada em `EXPOSURE`. Pergunta as duas perguntas, sempre
   as duas: *o cliente precisa de ver isto?* e, separadamente, *pode alterá-lo
   sem partir nada nem contornar um controlo nosso?* Na dúvida, `internal`:
   abrir depois é fácil, fechar depois de o cliente ter mexido não é.
3. **Nomear** — `label` nas duas línguas; `help` se for interruptor ou número
   visível ao cliente (até 240 caracteres nos visíveis); `options` se for lista
   fechada visível; `note` se houver detalhe operacional nosso.
4. **Controlo** — só se o schema não conseguir dizê-lo sozinho: prosa, código,
   endereço ou nome de um catálogo externo (`combobox`, com as sugestões em
   `options`) vão a `CONTROL_OVERRIDES`. Tipo, lista fechada e cor derivam-se —
   também dentro dos blocos tipados de `tools.config`. Um `str` com `options`
   no catálogo tem de ser `select` ou `combobox`; o teste chumba se for prosa.
5. **Gates** — os testes afetados pelo `par_pytest.py --afetados` (venv do core;
   ver `CLAUDE.md`) têm de passar, e a suite completa no gate do lote. Ela chumba
   se ficares a meio de qualquer um dos passos acima.
6. **Versão** — `pyproject.toml`. Alteração só de texto é patch; campo novo é
   patch também, mas obriga a re-pin nos consumidores para lá chegar.
7. **Esta página** — se a capacidade mudou, actualizar a entrada. Uma frase.

## Checklist: remover ou renomear um campo

Não há remoção silenciosa: os testes chumbam com entrada morta em `EXPOSURE` e
no catálogo. Remover é remover nos três sítios. Antes disso, confirmar no
**produtor** de cada consumidor se ainda é lido — `extra="allow"` significa que
um campo removido do modelo continua a viver no blob sem dar erro.

---

## Invariantes que os testes protegem

198 testes em `tests/` — `test_exposure.py`, `test_ui_text.py`,
`test_presentation.py`, `test_field_checks.py`, `test_languages.py` e
`test_value_bounds.py`:

- Toda a folha do schema está classificada; nenhuma entrada morta.
- Áreas inteiramente internas — `retrieval`, `mcp`, `runtime`, `pricing`,
  `query_cache`, `contacts` — verificadas **contra o schema**, não contra a
  tabela, para apanhar um campo novo que lá entre.
- 35 caminhos nomeados um a um que nunca podem ficar visíveis ou editáveis, cada
  um com o motivo escrito no teste: os cinco `frontend.csp.*`, os slots de
  credencial do MCP, `mcp.servers.trusted`, os pisos anti-invenção do
  `retrieval`, a divulgação de IA do AI Act, a escolha de modelo.
- Conteúdo de mapa aberto herda o nível do mapa; excepções por caminho exacto
  (`tools.config.generate_boq.*`) ganham.
- Toda a folha tem nome nas duas línguas; interruptores e números visíveis têm
  ajuda; listas fechadas visíveis têm os valores nomeados **nos dois sentidos**
  (um membro novo no schema chumba; um membro removido deixa texto órfão que
  também chumba).
- Valores nomeados no catálogo implicam um controlo de escolha: `select` se a
  lista fecha, `combobox` se aceita texto livre. Um `combobox` tem sempre
  sugestões nas duas línguas e nunca assenta num `enum`. Os `enum` dos blocos
  tipados de `tools.config` derivam sem linha na tabela.
- Catálogo em falta devolve vazio em vez de rebentar — texto de interface não
  derruba serviços.
- Os campos SEM CONSUMIDOR ficam escondidos, com o motivo por campo. Um campo
  editável que não faz nada é pior do que um campo ausente: o cliente muda-o,
  acredita que mudou algo, e o suporte descobre meses depois.
- `identity.default_language`, `audio.max_duration_min` e `voice.transcription.model` (v0.1.149) estão marcados `deprecated` no próprio JSON Schema
  (não só num comentário), e não pode voltar a ter `help` — a ajuda que lá
  estava descrevia um comportamento inexistente.
- `language.fallback` tem de mostrar a FORMA do valor na ajuda: o rótulo
  sozinho convida a escrever `pt-PT`, que é a coisa errada.
- **Os defaults do contrato vivem dentro dos espaços de valores que o contrato
  publica**: o `fallback` de fábrica é um `CANONICAL_NAMES`, os `aliases` são
  `LANGUAGE_CODES`, o `frontend.language.default`/`enabled` são `UI_LANGS`. Se
  divergirem, o backoffice desenha um select onde o valor actual do cliente não
  aparece — e ao guardar muda-o sem ninguém pedir.
- Os dois espaços de língua têm de continuar SEPARADOS (`pt` só na interface,
  `pt-PT` só no detector): juntar as listas parece arrumação e parte os campos.
- Cada `UI_LANGS` tem etiqueta nas duas línguas, nos dois campos — uma língua
  nova no fecore sem etiqueta dava uma opção sem nome no backoffice.
- Forma válida ≠ língua conhecida: `looks_like_language_tag("sw")` é `True` e
  `is_known_language_code("sw")` é `False`, e `language_tag_problems` **não**
  consulta o mapa. É o que mantém `allowed` aberto.
- **`frontend.anonymousDataRetentionDays`** (13 Nov 2026, security-audit fecore
  T2; v0.1.168): prazo, em dias sem uso, dos dados de anónimos no
  BROWSER (conversas locais e chaves de acesso sem login). Opcional, 1–365;
  `None` = 30, e o valor por omissão vive no fecore (o campo chega como `null`
  aos blobs já gravados). Só leitura para o cliente, como `compliance.retention.*`.
  Não é a retenção do servidor — essa continua em `compliance.retention`.
- **Um erro de validação nunca leva o valor recusado na mensagem** (v0.1.166,
  Finding 62 do core / F-S56 do Studio): quem embrulha um erro interno usa
  `error_summary.error_summary_without_values` (`loc: msg`, até 5, e quantos
  ficaram de fora; só o nome da classe para outra exceção) e `from None`. A
  guarda AST de `test_error_summary_no_values.py` parte a suite se um `raise X(…)`
  dentro de um `except` não tiver `from None` ou se o erro apanhado aparecer no
  corpo fora do resumo (allowlist por ficheiro e função, com a razão). O
  `str(ValidationError)` exterior continua a trazer o `input_value` do bloco
  (é o Pydantic) — os consumidores cortam a mensagem antes dele.

---

## Armadilhas medidas

- **O `\d` casa dígitos de qualquer escrita** (`٢٠٢٦`, `２０２６`), em `re` e no
  `Field(pattern=)`. `٢٠٢٦-٠١-٠١` passava como feriado, data do Intake ou mês do
  GAIBO e depois não batia com `2026-01-01`. Regra (v0.1.168): regex com `[0-9]`
  (ou `re.ASCII`) e `fullmatch`; campos de data/mês escritos por pessoas
  NORMALIZAM os dígitos com `digits.ascii_digits` antes de validar (o valor fica
  ASCII e um perfil gravado nunca deixa de carregar). O
  `test_ascii_digits.py` parte com um `\d`, `\w` ou `\p{N` novo no pacote.
- **`.match` com `$` aceita um `\n` no fim** (`pr-abcdefgh\n` montava
  `requests/pr-abcdefgh\n.json`; F-S71). Validação é sempre `fullmatch`; o
  mesmo teste parte com qualquer `.match(` no pacote.
- **As datas do Intake (`IsoDate`) recusam datas que não existem** desde a
  v0.1.168 (`2026-02-30`); antes só se via a forma. Frota limpa a 13 Nov 2026,
  mas repor uma versão antiga com uma data dessas dá erro ao gravar.
  `calendar.holidays` recusa listas com mais de 1000 itens antes de as ler.

- **Um default aqui é comportamento em produção, não só documentação.** O core
  funde o perfil do Blob por cima de `ClientProfileSchema().to_blob_dict()`
  (`DEFAULT_PROFILE`) e a migração de clientes do Studio parte do mesmo dict:
  a chave AUSENTE no Blob vale o default deste ficheiro. Caso real:
  `toolWorkspace` ficou a `True` (comentário "opt-OUT") depois de o core passar
  a opt-in — todo o perfil sem a chave recebia o layout dedicado ao ligar a
  fatura/BoQ. Corrigido v0.1.69 com teste (`test_tool_workspace_default.py`).
  Mudar o sentido de uma flag no core obriga a mudar o default AQUI.
- **`extra="allow"` em todo o lado.** Uma chave inventada é aceite sem erro. É
  por isso que o Studio tem o `profile_schema_guard.py`; a validação Pydantic
  sozinha não apanha typos. **O caso extremo já aconteceu**: o envelope do
  `GET /admin/profile/get` (`{profile, etag, last_modified}`) validava como se
  fosse um perfil — `client_id` a `None`, `identity` nos defaults, perfil real
  enterrado numa chave extra, resposta 200. O core recusa-o desde Set 2026
  (`profile_save_guards.py`); o schema continua a aceitá-lo, por desenho.
- **`ge=` não trava o infinito** (corrigido v0.1.54). `weight: float = Field(ge=0.0)`
  aceitava `1e400` → `inf`, e no merge dos scores `0.0 * inf = nan` tornava a
  ordenação do retrieval arbitrária. `nan` já era recusado pelo `ge`; `inf` não.
  Fechado com `allow_inf_nan=False` no `ProfileRetrievalIndex`. Qualquer campo
  `float` novo que multiplique alguma coisa precisa do mesmo.
- **A regra dos limites foi reescrita conscientemente (v0.1.54).** O docstring da
  `ProfileRetrieval` dizia "sem limites superiores — na dúvida, subir" e estava a
  ser lido como "nunca pôr tecto nenhum". A instrução original era **não baixar um
  limite se isso piorar o funcionamento** — não "é proibido pensar em tectos".
  Agora estão lá as quatro alíneas. O ponto que muda decisões: **acima de 50 o
  `top_k` não é honrado** (hard limit do semantic reranker do Azure, cortado no
  `azure_search_client`), por isso 200 configurados entregam 50 e o operador fica
  a acreditar noutra coisa. O tecto `le=200` é rede para o zero a mais, não
  política de custo — há um teste que falha se alguém o apertar abaixo de 4×50.
  Medido a 3 Set 2026 em dois índices vivos (1417 chunks): **~330 tokens/chunk em
  média, ~1130 no p90** — subir o `top_k` de 20 para 50 leva o contexto de ~22k
  para ~57k tokens por turno, a p90.
- **Um limite que o schema não declara é um contrato que mente** (v0.1.54).
  `shareDefaultExpiryDays` aceitava 999999; o core sempre cortou em 30
  (`MAX_EXPIRY_DAYS`). O modal oferecia o prazo grande, o servidor entregava 30
  dias, ninguém via. Agora `le=30` aqui e nos itens de `shareExpiryOptionsDays`.
  **Para prazos maiores sobe-se primeiro o core, depois este `le`** — nunca ao
  contrário.
- **O dialecto dos caminhos.** Índice-free: uma lista de objectos é percorrida
  ao MESMO caminho da lista (`retrieval.indexes.name`). `leaf_paths()` é a
  travessia canónica — havia três escritas à mão, cada uma com o seu dialecto.
  Se precisares de outro dialecto, deriva-o desta.
- **Sete campos de língua, TRÊS espaços de valores, um campo morto.**
  `language.strategy`/`allowed`/`aliases`/`fallback` mandam no bot;
  `frontend.language.default`/`enabled` mandam no selector da interface;
  `identity.default_language` **não é lido por ninguém** (deprecado v0.1.51).
  Dentro do bloco `language` já há dois espaços — `allowed`/`aliases` são
  códigos ISO, `fallback` é o NOME CANÓNICO que vai como instrução ao modelo —
  e o `frontend.language.*` é um terceiro: os 8 códigos SECOS do `UI_LANGS`
  (`pt`, não `pt-PT`). MEDIDO nos 29 perfis da frota: todos usam `pt`, e `pt`
  não existe no mapa do detector. Ver a camada 7.
- **`frontend.language.enabled` chega ao selector do chat SEM filtro.** Medido
  no fecore: o `chat.component` faz `this.enabledLanguages = enabled` tal e
  qual, e o `pickLang` do `client-config.service` procura a chave exacta. Um
  código com região (`pt-PT`) renderiza uma entrada cujas strings caem para
  inglês ou português — degrada em silêncio, não dá erro.
- **`voice.transcription.*` passou a ter consumidor na v0.1.68** (22 Set 2026, caminho B do parecer Astra): transcrição das conversas por voz no WIDGET com o motor GPT-Live, gravada pelo core (`live_web.py`) na conversa `voice:live:<sessão>` com o TTL das conversas ou `retention_days` (0, vazio ou lixo normalizam para None = a retenção das conversas — sem `ge`, para um 0 gravado por um GAIBO antigo não bloquear a gravação do perfil). OFF por defeito — é gravação de dados pessoais (RGPD), exige DPA e aviso ao visitante. Entre v0.1.61 e v0.1.67 os três caminhos foram `internal` porque nada os lia (a promessa era reabrir a exposição no mesmo commit em que o consumidor nascesse — cumprida): `enabled` e `retention_days` são agora `client_read` (o cliente VÊ, nós ligamos); `model` continua interno e sem consumidor (a transcrição vem da própria sessão GPT-Live) e está **deprecado desde a v0.1.149** (mesma marca do `identity.default_language`).
- **Defaults mudados na v0.1.105 (13 Out 2026): `voice.queue` passa de `"tickets"` a `""` (voz sem fila por omissão) e `compliance.retention.conversations_anonymous_days` de 90 a 180** (decisão de 12 Out). Armadilha: o save do core grava os defaults literais (`to_blob_dict`), por isso os perfis já gravados TÊM os valores antigos explícitos (15 de 15 com `voice.queue` a 13 Out) e não mudam com o bump — mudar perfil a perfil. Do lado do core, a fila da voz só é declarada com a voz ligada (`review_queue_names`), e o fallback `DEFAULT_ANONYMOUS_DAYS` subiu também. **v0.1.152 (4 Nov 2026):** os dois prazos de `compliance.retention.conversations_*_days` passam a CLIENT_READ (o GAIBO mostra-os só em leitura; alterar pede-se à Genesis — decisão do Bruno na triagem do backlog do GAIBO).
- **Conversas autenticadas com prazo por omissão (v0.1.194, 2 Dez 2026, R9 do parecer jurídico; opção A do Bruno):** `conversations_authenticated_days` passa de 0 a 180 e «nunca» só existe com `conversations_<classe>_never` = true (StrictBool, só leitura no GAIBO). Um 0 gravado SEM essa escolha lê-se como 365 nos autenticados e 180 nos anónimos (`conversation_retention.effective_conversation_retention`, a mesma conta no core e no Studio, que funcionam sem o pin). Armadilha: o save grava os defaults, por isso os 7 perfis que tinham 0 a 2 Dez continuam com 0 no blob e é a regra de leitura que lhes dá 365.
- **`voice.transcription.phone` (v0.1.78, 1 Out 2026)**: transcrição das CHAMADAS telefónicas — fase 1, só o que o ASSISTENTE diz — gravada pelo core (`voice/phone_transcript.py`) na conversa `voice:<call_id>` (a mesma onde a ponte ao agente grava as consultas da chamada) com a mesma `retention_days`. Interruptor PRÓPRIO, separado do `enabled` do site (cada canal tem o seu aviso e a sua menção no DPA). OFF por defeito; `client_read` como o `enabled`. O chamador fica para a fase 2 (consentimento + deployment de transcrição), não é ligado por este campo.
- **Captura das chamadas com prova e aviso (v0.1.169, 14 Nov 2026, `voice_capture.py`; pack «Voz: gravação e transcrição completa»)**: `voice.transcription.caller` + `caller_model` (o munícipe ao telefone — liga a transcrição completa), `voice.recording` (`enabled`/`retention_days` 1–180, 30 por omissão/`channels`; a gravação é a fase 2 e ainda não grava), `voice.capture_notice` (o aviso falado, str ou `{lang: texto}`, ≤ 400, sem aspas/quebras/controlo — vai para as instruções do modelo) e `voice.capture_consent` (a prova da autorização ESCRITA do cliente: documento `voice-consent/…` + sha256, ou email com remetente/data real/assunto; base legal, finalidade, três confirmações, quem e quando — dados pessoais, `internal`). O validador do `ProfileVoice` recusa `caller`/`recording` sem a prova e o aviso (códigos iguais aos do core `voice/capture_gate.py`); NÃO recusa o `phone` sozinho (já gravado em perfis — o core bloqueia-o na chamada). A prova é leniente na forma: sem captura pedida, um bloco incompleto não impede o perfil de carregar. `frontend.llmDefaultId` (o pré-selecionado de `llmModels`, `internal`) passou a declarado na mesma versão. **v0.1.170 (15 Nov 2026):** `voice.capture_consent.document_receipt` declarado (`Optional[str]`, `internal`) — o recibo HMAC do core (`voice/consent_receipt.py`) que o `capture_gate` exige na prova «documento»; até aí ia pelo `extra="allow"`. Sem validador aqui (a chave do HMAC só existe no core). **v0.1.177 (24 Nov 2026):** `voice.transcription.filtered` (bool, OFF, `client_read`): chamadas SEM a autorização guardam a transcrição FILTRADA (dados pessoais tapados antes de gravar, core `voice/filtered_transcript/`); sem prova nem aviso próprios, nunca liga a transcrição completa. Teste: `tests/test_voice_transcription_filtered.py`.
- **`audio.live_transcription_enabled` + `audio.live_max_duration_min` (v0.1.69, 23 Set 2026, bloco 7 do pack GPT-Live §9)**: transcrição de REUNIÕES em tempo real pelo microfone no widget (Azure Speech `ConversationTranscriber` no browser; pós-produção pela tool `transcribe_audio` com `source="live"`). OFF por defeito — gravação de pessoas (RGPD) e ~1,30–1,60 USD/h. O toggle é `client_read` (o cliente vê, nós ligamos — matéria de DPA e de custo); o tecto é `internal`, 240 min por defeito e com piso `ge=240` (nunca abaixo, decisão do pack). Ambos com `requires_tool: transcribe_audio`. Consumidores: core `meeting_transcript.py` e `/client-config` (`transcription.live`); o peso `transcription_per_minute` do bloco `billing` é do Studio, não do schema. **`audio.teams_import_enabled` (v0.1.150, R18):** importar a transcrição de uma reunião Teams pelo conector Graph do core; OFF, `client_read` (DPA e consentimento do administrador do cliente; ligamos nós), passo `live` do percurso. **`audio.max_duration_min` (v0.1.95):** por omissão 240 (era 120) — alinhado com o teto FIXO de 4 h por ficheiro que o core aplica. **Deprecado na v0.1.149** (marca `deprecated` no JSON Schema, rótulo «não usado», nota sem ajuda): o core deixou de o ler e o Studio de o editar; fica por retrocompat dos blobs.
- **Equipa F4 — emissores de confiança para a equipa (v0.1.123, 16 Out 2026):** `frontend.auth.providers[].team_email_domains` (domínios normalizados, até 20; vazio = o emissor não vale para a equipa, o de sempre) e `allowed_client_ids` (apps aceites, `azp`/`appid`; vazio = qualquer app com a audience certa). Ambos `internal`: só a Genesis os marca, nunca o cliente nem o GAIBO. Um emissor com domínios da equipa exige `id`, e os `id` preenchidos não se repetem em `providers` (os vazios continuam aceites: há perfis com quatro). Consumidor: core `core/auth.py` e `core/team/login_key.py` (a ficha liga-se por `iss`+`sub` com o email verificado de um desses domínios; o Entra de empresa continua por `tid`+`oid`).
- **`identity.timezone` é lido desde a v0.1.52** — o core resolve perfil > env
  `TZ` > `Europe/Lisbon` em `core/agent/clock.py`, e daí saem o bloco temporal
  do system prompt e o fast-path do "que horas são?". É a hora de NEGÓCIO do
  cliente, não a de cada utilizador (essa seria um header `X-Client-TZ`, que
  não existe). Um nome IANA inválido cai no de omissão com aviso no log.
  ⚠️ O core precisa do pacote `tzdata` no `requirements.txt`: a imagem é
  `python:3.12-slim` e sem ele um `Asia/Dubai` válido cai em Lisboa.
- **`retrieval.search_index_names` é override total da env.** Não é uma
  afinação de RAG como as vizinhas: escolhe QUE índice o bot consulta.
- **`frontend.csp.*` só actua no rollout do frontend.** O Studio funde as listas
  no `staticwebapp.config.json`; sem novo rollout não há efeito em runtime. Isso
  atrasa a exploração, não a impede — a classificação mantém-se interna.
- **`reviewQueues`**: uma fila referida por um nome ausente deste mapa passa a
  existir como fila fantasma no Cosmos. **`reviewQueues.{fila}.fields` (v0.1.98,
  `queue_fields.py`)**: deixou de ser `List[Dict]` livre; é uma lista da definição
  de campo ÚNICA (`FieldDefinition`), com até 200 campos e chaves sem repetição —
  rótulos por língua, tipo, ordem/grupo, `editable`/`hidden`/`required`. Sem
  `fields` a fila fica igual. Consumidores: core `review_queue_spec` (passa-os no
  `to_public`) + validação do payload editado; fecore detalhe da `/fila`; Studio
  editor de campos da tab Filas. `reviewQueues.{fila}.notifications[]` aceita `channel: "email"` (v0.1.225): `to` é `requester` e/ou um dado do
  pedido (`QUEUE_EMAIL_TO_RE`), `subject` numa linha até 150 e `text` até 4000; o SMS fica como estava. Um core com um
  schema anterior recusa o perfil inteiro. `reviewQueues.{fila}.gates[].label` (v0.1.223): o
  nome da verificação em linguagem corrente, texto simples como o dos estados e das
  ações; só apresentação. `reviewQueues.{fila}.sla` (v0.1.77) é
  interno como o resto da fila; o `calendar` (v0.1.77, raiz, `Optional` — um
  perfil sem ele fica com `calendar: null` no blob validado — o `to_blob_dict`
  não omite nulos, e o core e o Studio tratam null como ausente; quem escreve
  `calendar.holidays` tem de criar o nó) tem os feriados municipais editáveis
  pelo cliente (`calendar.holidays` = CLIENT_WRITE; `AAAA-MM-DD`, `MM-DD` ou
  `easter±N`) e o país/descanso só de leitura. Booleanos recusados (não viram
  1 h nem terça-feira); em dias úteis o prazo vai até 366.
- **Os catálogos são dados.** `[tool.setuptools.package-data]` no `pyproject` é
  o que os faz viajar no wheel. Sem essa linha o pacote instala sem os JSON e o
  catálogo fica vazio em produção, em silêncio.
- **`runtime.agent_mode` é um vocabulário, não um esforço** (v0.1.62, 16 Set
  2026): aceita `fast | balanced | thinking | max | auto` — os nomes que o
  Studio mostra (Rápido, Equilibrado, Pensamento, Máximo, Auto router) e que o
  genai-core traduz em `reasoning_effort` numa tabela fixa
  (`core/managers/effort_modes.py`). O esforço técnico (`xhigh`, `high`) e o
  modo Pro NÃO entram aqui. O core valida o perfil no save com este `Literal`,
  logo um valor novo só chega ao Studio depois do re-pin no core — o Studio
  que o ofereça antes recebe 422. Teste: `tests/test_runtime_agent_mode.py`.
- **Tectos das imagens que o modelo vê vivem em `tool_limits`** (v0.1.63, 16 Set
  2026): `max_images_per_turn` (10) e `max_image_total_mb` (40), `client_read`
  como os limites de caracteres. Eram só env no core
  (`MULTIMODAL_MAX_IMAGES_PER_TURN` / `MULTIMODAL_MAX_TOTAL_MB`); o core lê
  perfil > env > default. **Zero é "não enviar imagens ao modelo"** — decisão de
  produto (gancho para créditos por cliente), não um limite reduzido: o texto
  extraído no upload continua a servir o turno.
- **Ponte voz → agente completo vive em `voice.agent`** (v0.1.64, 16 Set 2026,
  Bloco D do parecer Astra): `enabled` (OFF), `mode` (o vocabulário de
  `runtime.agent_mode`, `fast` por default), `timeout_s` (30, piso 10) e
  `max_speech_chars` (900, piso 300). Vale para os dois canais de voz. O
  consumidor é o `voice/agent_bridge.py` do genai-core (tool
  `consultar_agente`); `enabled`/`mode` são `client_read`, os tectos internos.
- **`voice.greeting` é `str | {lang: texto}`** (v0.1.66, 22 Set 2026), o mesmo
  padrão de `welcomeMessage`: a sessão de voz do widget passou a falar a língua
  seleccionada no frontend, e a saudação tinha de a acompanhar. A `str` continua
  válida e o core lê-a como estando em `voice.language`. Regra do consumidor
  (`voice/greeting.py` do genai-core): sem saudação na língua da sessão diz-se só
  a divulgação de IA nessa língua — nunca se cola a saudação de outra.
- **`tools.config.run_code` é o bloco tipado da análise com código** (v0.1.67,
  22 Set 2026, F3 do parecer Astra): `deployment`, `timeout_s` (120, piso 60),
  `max_runs_per_turn` (2, piso 1), `memory` (1g/4g/16g/64g), `max_output_files`
  (5, piso 1), `allow_attachments`. A tool é OFF por omissão (só em
  `tools.enabled`) e a config é interna: os anexos saem para a sandbox do
  fornecedor e cada execução é uma sessão facturada. Consumidor:
  `tools/run_code/` do genai-core.
- **`tools.config.search_web` tem tecto por resposta e leitura de páginas**
  (v0.1.136, 29 Out 2026): `max_calls_per_turn` (2, piso 1),
  `read_pages` (False; liga a tool companheira `read_web_page`, só com
  `allowed_domains`) e `max_page_reads_per_turn` (3, piso 1); `null` vale o
  mesmo que ausente. Consumidores: `tools/web_search/turn_limit.py` e
  `tools/web_page_reader/` do genai-core.
- **`tools.config.analyse_cv` é o bloco tipado da Triagem de CVs** (v0.1.71,
  23 Set 2026, épico Análise de CVs, Fase 4), em módulo próprio
  (`tool_cv_analysis.py`): `prompt_preset`/`prompt_custom` (overlay de domínio),
  `retention_days` (183–365), `max_batch` (50–500), `parallelism` (1–16),
  `deployment` e `job_templates` (vagas-tipo com critérios na forma que o
  workspace confirma; tectos = os do motor: 40 critérios, 500 chars, 30 000 de
  anúncio). Pisos e tectos = os que o core aplica. O cliente edita domínio,
  retenção e vagas-tipo; lote, paralelismo e deployment são internos. **Não há**
  interruptor da máscara nem do texto escondido — são contrato (D2). Consumidor:
  `tools/cv_analysis/jobs/settings.py` do genai-core.
  **v0.1.126 (19 Out 2026, F1 do plano da triagem):** anúncio da vaga-tipo até 60 000 (= o core);
  `job_templates[].interview_checks` («a confirmar fora do CV», ≤ 40 × 300); `candidate_notice` (empresa,
  assinatura, contacto só email ou `https://`, e `templates` por decisão `advance|hold|reject|none` × língua
  `pt|en`, únicos, com campos de fusão por allowlist `CV_NOTICE_MERGE_FIELDS` — um `{campo}` desconhecido é
  recusado; a nota sobre a IA NÃO é campo, o fecore junta-a sempre); `pre_screening_notice` (`pt`/`en`, texto
  do aviso antes da triagem). Tudo fechado (`extra=forbid`) e `client_write`; os dois blocos são `Optional` —
  `null` no blob gravado = ausente.
- **`tools.config.verify_documents` é o bloco tipado da Verificação Documental** (v0.1.100, 8 Out 2026, contrato 101), em módulo próprio (`tool_doc_verification.py`): `scheme` (esquema dos casos novos, com a gramática de slug do core; texto com sugestões nas `options` do ui_text, **nunca** `Literal` — um esquema novo não pode partir o perfil num core com o pin antigo), `parallelism` (1–8, 4) e `deployment`. Tudo interno. **Não há** interruptor do login nem nomes de papéis/tenants: o core exige login sempre e o resto é env. Consumidor: `tools/doc_verification/jobs/settings.py` do genai-core (lido do perfil da frente do caso). **`document_templates` (3 Nov 2026, v0.1.145):** os moldes do cliente dos documentos finais (o parecer no FEM, o relatório nos concursos), `[{scheme, document, name, sha256}]` com `extra="forbid"` e um por documento de um esquema (a versão fixa `fem@…` conta como o esquema base); vazio = o molde base da Genesis. O Word vive no armazenamento do cliente (contentor `intake-templates`), carregado pelo Studio no `PUT /admin/doc-verification/opinion-template` do core, que devolve a impressão; o core lê a referência em `tools/doc_verification/opinion/client_template.py` e, com outro conteúdo ou o molde em falta, recusa (503) — nunca o base em silêncio. No percurso guiado, `advanced` do passo `final_documents`. **`rules` (v0.1.159, 6 Nov 2026, F2 das regras configuráveis):** as regras do esquema que o cliente mudou, `{esquema base: {overrides: {id da regra: {enabled?, severity? (critical|attention), params? {nome: número | texto ≤200 | lista de textos ≤1000}, source? ≤400}}}}` com `extra="forbid"` e valores estritos (bool não passa por número); `{}` por omissão, nunca `null`. O schema só valida a forma: que parâmetros cada tipo de verificação deixa mudar (e o tipo de cada um) é do core (`engine/forms/overrides.py`), que ignora e reporta o resto. Nunca cria regras nem muda onde ler no formulário. No percurso, `advanced` do passo `purpose`. **`rules.<esquema>.added` (v0.1.160, 7 Nov 2026, F4):** as regras que o cliente ACRESCENTA — lista (≤ 50, `[]` por omissão, ids únicos) de `{id ^c\.…, layer row|photo, check, table?, doc_types?, params, sentence{pt,en} ≤400, source ≤400, criterion, severity, enabled}` com `extra="forbid"`; cruzamentos (`doc`) ficam de fora. Só a forma: que tipos, tabelas e colunas valem é do core (`engine/forms/added.py`).
- **`tools.config.verify_documents.retention_months` (18 Nov 2026, v0.1.173):** prazo de conservação dos casos POR FRENTE, `Optional[StrictInt]` 6–120 (`RETENTION_MIN/MAX_MONTHS`, sugestão `RETENTION_SUGGESTED_MONTHS = 24`); `None` = nada se apaga (de propósito: um Optional novo aparece `null` na frota no save seguinte e tem de querer dizer «sem prazo»). `client_write` por exceção exata no `exposure.py` (o resto de `tools.config` continua interno), passo «Conservação dos casos» no `module_guides/doc_verification.json`. O core aplica-o em `tools/doc_verification/retention/`.
- **`tools.config.verify_documents.rules.<esquema>.dossier` (v0.1.175, 19 Nov 2026, contrato 308) — esquemas de DOSSIÊ** (primeiro: `rjue_pt`, verificação liminar urbanística; genérico para qualquer pedido com tipo, checklist, matriz de prazos e consultas externas), em módulo próprio `doc_verification_dossier.py`. O PACK (lei nacional) vive em código no core como um `Scheme` normal; aqui só o OVERLAY da frente: `items_added` (itens próprios, `c.…`, com `reference` obrigatória e `applies_when` na gramática fechada do `rules_grammar` só sobre factos `request.|piece.|pdf.|query.|case.`), `equivalences` (termo × declaração, com `source`), `file_rules` (DPI, formato, PDF/A, espaço reservado, tipos só por presença), `thresholds` (só antecipam o aviso: ≥ 5 dias úteis / ≥ 30 dias) e `matrix_decisions` (células «a confirmar», com `source`, pelo menos mecanismo ou consequência; a consequência só de espécie `negative`/`procedural`). Textos `SafeText` (sem controlos, quebras de linha nem bidi, nunca só espaços: vão para o relatório e as cartas), booleanos `StrictBool`, equivalências únicas em NFC sem maiúsculas, orçamento de 3000 nós somado nas condições; `dossier` recusado em `fem`/`concursos`. Vocabulários fechados exportados: `CHECK_STATES`, `QUERY_RESULTS`, `OUTCOMES` com a espécie (`OUTCOME_KINDS`: positive/correction/negative/procedural/review — só `escalar` é review), `ESCALATION_REASONS` (só cresce ao fim: o core recusa um motivo fora do tuplo; `correction_pending` = pedido de elementos registado e ainda sem resposta, v0.1.222), `CORRECTIONS`. Um `"dossier": null` escrito é RECUSADO (o perfil guarda o dict que chegou; um `null` no blob partia um core com o pin anterior); o serializador só tira a chave nos `model_dump` das rotas. As regras do FEM gravadas continuam byte a byte iguais. As regras configuráveis antigas (`overrides.enabled`, `added.enabled`, `source`, `sentence`) passaram às mesmas guardas — frota medida a 19 Nov: nenhuma regra gravada. Sites das consultas, moldes, feriados e retenção ficam fora (env do adaptador, `document_templates`, `calendar`, `retention_months`). Portão do pin no core: `tests/doc_verification/test_dossier_contract_guard.py` parte com o pin ≥ 0.1.175 enquanto o carril das regras (`rules_of`, `changed_schemes`, `_set_rules`, `versions.clean_block`) não tratar o `dossier` (mais `mirror`, `diff.between`, `proposals.create/approve`, `enforce.approved_block`, `form_references.check`, verificados pelo código-fonte) e, com um esquema de dossiê na biblioteca, exige `test_dossier_guards.py` com os testes das três garantias que o schema não trava; gémeo no Studio `backend/tests/test_dossier_contract_guard.py` (`rules_gate`, promoção, portão do editor).
- **Fundo e cabeçalho comuns aos dois modos (v0.1.245, 29 Dez 2026)**: `frontend.branding.theme.bgPage` e `headerBg`, na raiz do tema, valem quando `light`/`dark` não têm valor próprio. O fecore já os lia (`theme-accent.ts`); declarados e `client_read` para o GAIBO os poder mostrar. Mesmo formato `#RRGGBB` das outras cores: um valor noutra forma, que antes passava como extra, é agora recusado ao gravar.
- **Tema: o cliente só edita o essencial (v0.1.99, 7 Out 2026)**: as cores de pormenor do tema (`frontend.branding.theme.*`, `.light.*`, `.dark.*`, destaque por modo incluído) passaram a `client_read` — o cliente vê-as no gaibo mas edita só a marca (`primaryColor`, logos, texto do cabeçalho) e o `theme.finish`; a Genesis afina o resto no Studio. Os rótulos/ajudas do tema no `ui_text` foram reescritos pelo que o ecrã mostra (o menu do avatar deixou de se chamar «Fundo da barra lateral») e o Studio lê-os daqui (`theme_fields` em `/api/profile-value-spaces`) — uma fonte só. `identity.logo_url` passou a `internal`: não tem consumidor; o logótipo vive em `frontend.branding.logoLight/logoDark`.
- **Tema por modo, acabamento e «Powered by» (v0.1.98, 7 Out 2026)**: `frontend.branding.theme.light|dark.accent` e `textOnAccent` (destaque por modo; vazio = `primaryColor`/`primaryTextColor`), `frontend.branding.theme.finish` (`flat`/`gradient`/`metallic`/`glass`, opções fechadas — nunca CSS livre) e `frontend.branding.showPoweredBy` (`True` por omissão; **interno**, decisão comercial — o GAIBO não o mostra). Consumidores: `client-config.service.ts`/`theme-accent.ts`/`theme-finish.ts` do fecore e a tab Tema do Studio. Na mesma versão, `frontend.aiDisclosure.text` passou a `""` por omissão (= texto automático do fecore, na língua do utilizador); o antigo default em PT continua no módulo (`_DEFAULT_AI_DISCLOSURE`) só como referência.
- **`frontend.widget.draggable` (v0.1.175, 20 Nov 2026)**: mover a bolha do widget à mão. `StrictBool`, **desligado por omissão** (nenhum cliente muda sem decisão), editável pelo cliente (`_W`), ajuda curta no `ui_text` e o detalhe na `note`. Consumidor: `assets/widget.js` do fecore (posição em frações do ecrã no localStorage do site; `data-draggable` liga/desliga por site; sem efeito no modo inline); o Studio edita-o no separador Widget. Ao subir o pin do Studio: entrada em `profile_suggest/registry.py` (W, `schema_default`) e o ✨ no separador.
- **Teto nas imagens do branding (v0.1.175, 20 Nov 2026)**: `frontend.branding.logoLight`/`logoDark`/`logoRail`/`favicon` com `max_length` = `PUBLIC_IMAGE_MAX_CHARS` (220 000 caracteres ≈ 160 KB — cobre o máximo que o upload do GAIBO aceita, 160 KiB descodificados = 218 482; a mesma constante do `bubble_icon_url`) — saem no /client-config público, que cada visitante descarrega em cada página. A carga do perfil no core não valida, por isso um perfil acima do teto continua a servir, mas **qualquer save pelo core (Studio, GAIBO, console MCP) dá 422** até a imagem ser reduzida. Medição de 20 Nov: só um perfil passava (`logoLight` 427 298) — recomprimir pelo Studio ANTES de o pin do core subir para a v0.1.175; o seguinte da frota tinha 74 050. Ajuda do `ui_text` reescrita (PT/EN) com o limite. É a exceção deliberada à regra «sem max_length em textos livres». Na mesma versão, os cinco campos só aceitam vazio, `https://`, `data:image/<png|jpeg|webp|gif|avif|x-icon|svg+xml>;base64,` ou `assets/…` (`PUBLIC_IMAGE_REF_PATTERN`; fecha `javascript:`, `http:`, `data:text/html` num campo público; frota medida a 20 Nov: ninguém fora). O Studio trava o mesmo no `profile_write_guard/public_image_guard.py` (também na escrita direta ao blob, que não valida o schema) e só recusa o que a gravação cria ou muda. A frase «qualquer save dá 422» vale para o core, o GAIBO e o console MCP.
- **`frontend.widget.bubble_shape` e `frontend.widget.bubble_opacity_pct` (v0.1.175, 20 Nov 2026)**: forma da bolha (`circle` por omissão / `image` = «Imagem livre», a imagem do ícone é o botão na proporção dela) e opacidade em repouso (`StrictInt` 40–100, 100 por omissão). Os dois `_W`, com ui_text PT/EN (opções e `note`). Na mesma versão, `bubble_icon_url` ganhou teto de 220 000 caracteres (`PUBLIC_IMAGE_MAX_CHARS`, partilhado com os logótipos) (vai no /client-config público; maior da frota a 20 Nov: 32 634). Consumidor: `assets/widget.js` do fecore; o Studio edita-os no separador Widget. Ao subir o pin do Studio: entradas no `profile_suggest/registry.py` (W, `schema_default`).
- **`frontend.widget.resizable` e `frontend.insightsPanel.clearable` (v0.1.97, 7 Out 2026)**: os dois ligados por omissão e editáveis pelo cliente (`_W`). `resizable` deixa o visitante redimensionar o painel do widget (bordas e canto, tetos 60%/90% do ecrã, proporção 0,55–1,3; tamanho no browser); `panel_width_px`/`panel_height_px` passam a ser o tamanho inicial. `clearable` mostra o botão «Limpar painel» (com «Repor») no painel de insights do fecore. Consumidores: `assets/widget.js` e `insights-panel` do fecore (via `/client-config`, que devolve o `frontend` tal como está); o Studio edita-os no separador Widget e no painel de insights.
- **`voice.web.engine` escolhe o MOTOR da voz no widget** (v0.1.68, 22 Set 2026): `realtime` (default — o de sempre, zero regressão) ou `live` (GPT-Live full-duplex, com `voice.web.live_deployment`, ex. `gpt-live-1`). Ambos internos: são infra nossa (deployment, região, quota de sessões, fallback automático ao Realtime). Só o widget — o telefone fica no Realtime. Consumidor: `core/handlers/live_web.py`; o Studio cria o deployment quando o motor é `live`.
- **`tool_limits.attached_inline` põe o documento anexado INTEIRO no contexto**
  (v0.1.72, 25 Set 2026, C5 do parecer Astra), em módulo próprio
  (`attached_inline.py`): `enabled` (OFF = prompt de sempre no core) e
  `max_tokens` (default = máximo = 190 000, piso 1 000) — o tecto que o core
  honra abaixo do corte de preço dos 272k de input; o schema recusa mais do que
  isso. Os dois são internos (alavanca de custo nossa). Na mesma versão o
  default da frota de `max_attached_doc_chars` subiu de 250 000 para 800 000
  (≈190k tokens em PT) — um perfil com o valor explícito mantém o seu.
  Consumidor: `core/agent/attached_inline.py` do genai-core.
- **`access` — quem pode entrar numa frente** (v0.1.72, 25 Set 2026, contrato
  42): `ProfileAccess` na raiz (`allowedRoles`, `allowedGroups`,
  `allowedEmailDomains`, `allowedProviders`). **Default `None`, nunca um objeto**:
  o `to_blob_dict()` é o `DEFAULT_PROFILE` do genai-core e um `{}` por omissão
  exigiria identidade forte a toda a frota (teste `test_access_and_ciam.py`).
  Interno por agora (fronteira de segurança; expor no GAIBO é decisão futura).
  Consumidores: `core/authz/variant.py` (genai-core) e o `variant-access.component`
  do Studio. Na mesma versão, **`frontend.auth.tenantMode` aceita `"ciam"`**
  (Entra External ID, com `authority` `*.ciamlogin.com`; o fecore trata-o em
  `services/auth/variant-auth.ts` e no `msal-auth.service.ts`).

- **`intake.definitions` — questionários regulados com metodologia
  determinística** (v0.1.79, 2 Out 2026, épico Intake B1), em três módulos
  próprios: `rules_grammar.py` (a gramática das condições — JSON estruturado
  numa allowlist, sem `eval`, com tectos de profundidade/nós/listas/texto e
  números finitos; devolve as referências para quem valida as confirmar; o
  motor de regras do genai-core avalia esta MESMA gramática),
  `field_definition.py` (a definição de campo ÚNICA do produto: os 6 tipos do
  `form()` do core mais `multiselect`, `money`, `datetime`, `year`, `table`) e
  `intake_schema.py` (secções, perguntas com `show_if`/`assist`/`prefill_from`,
  glossário com allowlist de secções, e a metodologia: catálogo fechado de
  termos — `count_matches`, `points`, `category_max`, `bonus` —, completude,
  red flags, sequência de decisão, escalamentos e casos de referência). Toda a
  referência é confirmada ao gravar; uma pontuação não refere outra; a
  completude e as red flags não referem o resultado; `use_case` é allowlist sem
  `credit_scoring`/`hiring`; `extra="forbid"` em tudo (é novo). **Interno por
  inteiro** até o core o ler; nenhuma definição de cliente vive neste repo (os
  testes usam uma sintética). Consumidor: `core/rules/` do genai-core.
  Revisto no mesmo dia por uma revisão independente (13 achados, todos com
  teste): `field_values.py` valida RESPOSTAS pelo tipo da pergunta (o mesmo
  validador para os casos de referência e para o motor); os literais das
  condições são confirmados contra o tipo e as opções das perguntas; `show_if`
  sem ciclos (ordem topológica em `IntakeDefinition.visibility_order()`);
  orçamento de nós POR DEFINIÇÃO (`MAX_DEFINITION_NODES`); números estritos
  (`StrictNumber`: `true` e `"5"` não são números); taxas > 0; escalamentos
  sem encadeamento. **v0.1.133 (28 Out 2026):** `IntakeFund.active` (em subscrição; por omissão sim — só os ativos se escolhem ao criar um processo, um inativo fica na lista e nos processos que o têm); `IntakeFxPolicy.via_usd_sources` (fonte oficial de cada paridade fixa, só moedas de `via_usd`, até 200 caracteres; dentro do hash da metodologia, como `via_usd`; vazio = impressão igual à de antes); `IntakeDefinition.metric_targets` (`IntakeMetricTargets`: `completion_rate`, `fill_minutes_mean` (máximo, minutos), `prefill_unchanged_rate`, `agreement_rate` — opcionais; `null` = sem metas; operação, fora do hash); `IntakeRetention.unsubmitted_from` (`link_end` por omissão, como antes, ou `invite` — os dias de um processo nunca submetido e não cancelado contam do envio do convite, nunca antes de o link expirar). **v0.1.130 (21 Out 2026, fundo por processo):** `IntakeDefinition.funds` (`IntakeFund` {key, name em todas as línguas}, até 50, chaves únicas) — com lista, quem cria o processo escolhe o fundo e a designação sai nos documentos e nas advertências; vazia = o `fund` único, como antes; operação, fora do hash da metodologia. **v0.1.94 (7 Out 2026):** `IntakeTexts.documents_notice` (`IntakeNotice`) — o aviso da leitura automática dos documentos carregados, aprovado pelo cliente; em todas as línguas da definição; sem ele o percurso mostra o texto do produto; fora do hash da metodologia (como os outros textos). **v0.1.93 (7 Out 2026, retenção):** `IntakeDefinition.retention` (`IntakeRetention`: `years` 1–30 — prazo de conservação de cada processo a contar da conclusão da avaliação ou da subscrição registada, se posterior; no fim o core apaga processo, ficheiros e pessoa sem outros processos, e durante o prazo os documentos guardados ficam imutáveis; vazio = nada se apaga sozinho, como antes — e `unevaluated_days` 7–3650, por omissão 90, para os processos nunca avaliados); operação, fora do hash da metodologia. **v0.1.92 (6 Out 2026, B13 — folha de cálculo do cliente como molde):** `IntakeDocumentTemplate.kind` aceita `spreadsheet` (molde `.xlsx`; os outros continuam `.docx`) com `cells` (`IntakeSheetCell`, até 200: célula «Folha!A1», origem FECHADA `INTAKE_SHEET_SOURCES` = answer/amount_base/subject_name/fund/evaluation_date, `map` valor da opção → texto da folha (numa escolha múltipla o core escreve a opção que mais pontua na metodologia; empate → a ordem do mapa, desde 21 Out 2026), `not_applicable` e `not_applicable_when` para o «N/A» só numa condição) e `result` (`IntakeSheetResult`: célula + texto da folha → resultado da metodologia); validado na definição (pergunta existe, `amount_base` só em montantes, chaves do mapa são opções, condições e resultados existem, células sem repetição). **v0.1.91 (6 Out 2026, B9 — documento de identificação e CV):** `IntakeQuestion.prefill_document_field` (lista fechada `INTAKE_ID_DOCUMENT_FIELDS`: nome completo, nomes próprios, apelidos, número, nacionalidade, país emissor, nascimento, validade, local de nascimento, sexo, morada — só com `prefill_from: id_document`, em perguntas editáveis e visíveis; sem ele o documento não propõe nada nessa pergunta); com várias origens propõe-se a primeira que der valor, por ordem fixa (documento, CV, comprovativo, convite, anterior); `IntakeDefinition.uploads` (`IntakeUploads.retention`: `delete_after_submit` por omissão — o ficheiro apaga-se na submissão e ficam os dados, os excertos e a impressão — ou `keep_with_process`; os ficheiros pedem-se só quando alguma pergunta os usa e são sempre opcionais; fora do hash da metodologia); `IntakeReviewPolicy.list_columns` (até 3 perguntas a mostrar na lista da equipa, validadas). Na mesma versão, a **biblioteca de modelos** do Intake passa a viver aqui (`intake_library.py` + `intake_library/*.json`: `list_templates()`/`get_template(id)`, cópias; cada modelo validado como `IntakeDefinition` ao carregar; 6 modelos genéricos — adequação, KYC, conflito de interesses, elegibilidade, fornecedores, consentimento) — fonte única para o Studio e o GAIBO; os de investimento propõem a partir do documento de identificação e do CV. **v0.1.90 (5 Out 2026, reavaliação):** `IntakeQuestion.prefill_from` aceita `previous` — numa reavaliação pedida pela equipa, a resposta da avaliação anterior da mesma pessoa aparece PROPOSTA (confirma ou corrige); só em perguntas editáveis e visíveis; nunca nas de conhecimento (decisão de produto: o teste responde-se de novo). **v0.1.89 (4 Out 2026, B7):** `IntakeDefinition.documents` (`IntakeDocumentTemplate`: `key`, `kind` questionnaire/internal_sheet/warning — `outcome` só e sempre nas advertências —, `title`, `template` (nome do .docx no armazenamento do cliente), `sha256` do molde aprovado, `version`, `effective_from`, `revoked_from`); versão única por tipo; fora do hash da metodologia (versão própria). **v0.1.88 (4 Out 2026):** `IntakeGlossaryTerm.questions` — allowlist por PERGUNTA dentro das `sections` do termo (vazio = toda a secção, como antes); validada (pergunta existe e está numa secção do termo); fora do hash da metodologia (onde aparece não é conteúdo). **v0.1.87 (4 Out 2026, D8):** capacidade `quality` ATIVA (controlo de qualidade mensal da Compliance; por omissão `Intake.Compliance`; `reopen` continua reservada) e `IntakeReviewPolicy.quality` (`IntakeQualityPolicy`: `sample_rate` 0,10 e `sample_min` 5 — amostra dos validados no mês, todos se forem menos do que o mínimo; fora do hash da metodologia). **v0.1.85 (3 Out 2026, B8):** `IntakeDefinition.communications` (`IntakeCommunications`: `invite`, `reminders`, `reminder_days` [3, 7] crescentes, `team_alert_day` 15, `team_alert_emails` — tudo desligado por omissão), `texts.warnings` (`IntakeWarning` por resultado da metodologia: título, texto, Opção A, Opção B — em todas as línguas), `fund` (nome do OIC/fundo); papel por omissão `Intake.Compliance` em `view` e `export` (a capacidade `quality` do D8 continua reservada até haver código). **v0.1.84 (3 Out 2026):** `IntakeDefinition.texts` (`IntakeTexts`: `intro`, `privacy` — tomada de conhecimento obrigatória antes da 1.ª resposta —, `declaration` — aceite obrigatoriamente na submissão — e `incomplete_warning`; texto simples até 12 000 caracteres por língua, os que se aceitam têm de existir em TODAS as `languages`; fora do hash da metodologia); `IntakeQuestion.prefill_field` (`name`/`email`/`phone` — que dado do convite se propõe; só com `prefill_from: invitation`); `IntakeReviewPolicy.parallel_run` (execução em paralelo com a matriz antiga: a equipa regista o resultado dela). **v0.1.83 (3 Out 2026, B8):** `IntakeMethodology.fx` (`IntakeFxPolicy`) — câmbio da avaliação: `source` `ecb` (taxas de referência do dia útil anterior à submissão) e `via_usd` (moedas que o BCE não publica, ex. AED/SAR, em unidades por 1 USD — parâmetro aprovado pela Compliance, sem `USD`); dentro do hash da metodologia; sem o bloco não há câmbio. **v0.1.82 (3 Out 2026, B6):** `IntakeDefinition.review` (`IntakeReviewPolicy`) — área da equipa: `roles` (capacidade → app roles; capacidades FECHADAS `INTAKE_CAPABILITIES` = view/create/review/second_review/export, `reopen`/`quality` reservadas e recusadas até existirem), `double_validation` (montante mínimo + moeda, red flags, resultados; mudar o resultado do motor obriga sempre) e `amount_required`; separação de funções fixa no produto (quem cria não revê; 1.ª ≠ 2.ª validação); fora do hash da metodologia. Na mesma versão, `frontend.features.intakeTeam` (rota /equipa do fecore; só mostra — a autorização é dos papéis), `intakeTeamHome` (arranca em /equipa) e `intakeTeamOnly` (só a área da equipa, sem chat); `frontend.features.shareAccess` (`auto`/`public`/`login` — quem abre um link de conversa partilhada). **v0.1.81 (3 Out 2026, B5):** `IntakeDefinition.presentation` (`IntakePresentation`) — só aparência do percurso: `bilingual` (pergunta e opções também na outra das `languages`, por baixo) e `footer` (rodapé legal); fora do hash da metodologia, como `access`. Na mesma versão, `frontend.branding.darkHeaderLogo` (default `True`; `False` = só o nome do cliente nos cabeçalhos escuros do percurso). **v0.1.80 (2 Out 2026, B4):** `IntakeDefinition.access`
  (`IntakeAccessPolicy`) — link pessoal + código a cada entrada: validade do
  link, sessão por inatividade, validade e tentativas do código, códigos
  falhados até bloquear, intervalo e máximo diário de códigos, canais
  (`email`/`sms`). Defaults = decisões do Bruno; tetos impedem desligar a
  proteção. Na mesma versão, **`mcp.servers[].chat`** passa a tipado
  (`bool`, default `True`; `False` = só automações, como o core já lia). As
  forks ainda não o declaram (`extra="forbid"`) e serão
  sincronizadas com o base.

- **Prazo de conservação obrigatório e `retention.starts` (v0.1.197, 3 Dez 2026; contrato 388; parecer do apagamento de frente R7)** — `ProfileIntake` recusa uma definição sem `retention.years` (a regra vive no PERFIL, não em `IntakeDefinition`: os snapshots dos processos já gravados continuam a validar; os moldes da biblioteca não trazem prazo e o editor do Studio exige-o). `IntakeRetention.starts`: `conclusion` (por omissão, o comportamento anterior) ou `relationship_end` (o prazo conta do fim da relação registado pela equipa em cada processo — core `relationship.py`). Core com schema anterior recusa `starts` no save: pins do core e do Studio sobem juntos.
- **Nomes de voz validados (v0.1.159, 6 Nov 2026)** — os valores de `frontend.ttsVoiceMap` e `voices.by_locale` têm de ser nomes de voz da Azure (`voice_names.py`: locale + nome, sufixo HD opcional, até 100); vazio fica. Entram no SSML do core e do fecore, que já os saltavam no uso; aqui o save recusa-os. As vozes HD (incluindo as `:MAI-Voice-…`) são permitidas de propósito; o GAIBO também as aceita desde 6 Nov 2026 (BACKLOG 3.1975: valida o `ttsVoiceMap` com este mesmo padrão, até o pin o validar a montante — o handoff de 16 Nov manda retirar essa cópia com o pin ≥ 0.1.159). O mesmo padrão vive no core (`ssml.is_valid_voice_name`) e no fecore (`voice-name.ts`).
- **Captura com consentimento na voz (v0.1.112)** — `voice.capture.enabled` (bool, **desligado** por omissão, `_R`): sem ele um turno de voz nunca autoriza a captura; ligado, só no widget GPT-Live, com a pergunta dita palavra por palavra e verificada (core `core/agent/voice_capture_consent.py`). Campos, base legal e finalidade continuam os de `record_contact_details`.
- **Lead → pedido na fila (v0.1.111)** — `tools.config.record_contact_details.queue` (vazio por omissão = só o email): cada captura completa cria um pedido nessa fila (core `core/managers/capture_queue.py`). Interno como o resto do bloco da captura.
- **Resumo da chamada transferida (v0.1.110)** — `voice.transfer_summary_emails` (lista, vazia por omissão, `_W`): para onde o core manda o resumo que o assistente escreve ao passar a chamada a uma pessoa (I21); e `voice.transfer_summary_to_queue` (bool, **desligado** por omissão, `_W`): se a transferência também cria um pedido na fila da voz. Validação dos endereços no consumidor (core e a drenagem do Studio), como os `notify_emails`.
- **Modo da variante (v0.1.124, 17 Out 2026):** `variantMode` na raiz (`None`/`"shared"` = Partilhada, o merge DEFAULT + base + variante de sempre; `"separate"` = Separada, o genai-core funde só DEFAULT + variante, sem nada do principal). Só conta no blob de uma variante; `None` por omissão (um `null` gravado vale Partilhada) e `internal` (só o Studio o escreve). O consumo no core e no Studio é a fase B das autenticações por variante (pack das variantes §13.11).
- **Login OIDC com o IdP do cliente — `resource` e caminhos de regresso (v0.1.176, 21 Nov 2026, L2 do login):** `frontend.auth.resource` (o identificador da API que o ADFS põe no `aud`; até 512 caracteres visíveis, sem espaços), `redirectPath` e `postLogoutPath` (só caminhos NESTA origem: `/` ou `/seg/seg[/]` com letras, números e `. _ ~ -`, sem `//`, `.` ou `..`, até 200 — `is_oidc_return_path`; nunca outro host). Vazios por omissão = o de sempre (a raiz). Todos `internal` e públicos (runtime-config e `/client-config`). A mesma regra repete-se em quem lê: core `client_config_auth`, Studio `runtime_config_auth` e fecore `auth.providers.ts::buildOidcConfig` (um valor inválido cai fora, nunca vira outro host). Consumidor: o fecore (`customParamsAuthRequest`/`CodeRequest`/`RefreshTokenRequest` com `resource`; `redirectUrl`/`postLogoutRedirectUri` = origem + caminho).
- **Login: `stepUp` e teto de emissores (v0.1.125, 18 Out 2026, ponto 0 das variantes):** `frontend.auth.stepUp` (bool, `False` = o de sempre; lido só pelo genai-core; `internal`) declarado; `frontend.auth.providers` com no máximo `MAX_AUTH_PROVIDERS` = 64 (o D5 do Studio aceita 50 tenants, mais os outros emissores; o fecore guarda a impressão de até 128 hashes e acima disso desliga a guarda); o comentário da `audience` diz a verdade (vazia → o core ignora o emissor).
- **Equipa e papéis do produto (v0.1.114, `team.py`)** — bloco `team` (só o BASE conta; None = desligado): `enabled`, `modules` (interruptores approvals/queues/intake/docver/variant_access — desligado = como hoje), `roles[]` (`id`, `label`, `capabilities` do catálogo `CAPABILITIES`, com alvo opcional `queue.operate:<fila>`/`actions.approve:<regra>`, e `entra.{roles,groups}` em Avançado). `role_templates(módulo)` dá os papéis prontos; `team_problems`. **v0.1.120 (16 Out 2026):** `team_areas(base, variants)` — as áreas que o cliente TEM, calculadas do perfil, nunca escolhidas à mão: fila (`frontend.features.reviewQueue`), aprovações (`actionRules.enabled` com regra `approve`), Intake (definições no base), Casos (`verify_documents`), frentes (`multiProfile` com variante ativa); cada uma com `managed` (a equipa gere-a). Novo papel pronto «Intake — Auditor» (ver + documentos), o par do `Intake.Auditor` do Entra. **v0.1.121 (16 Out 2026):** `ProfileTeam.entry` (`anyone` por omissão / `team`): quem pode usar o assistente — com `team`, só a equipa (o genai-core recusa os outros logins). **v0.1.122 (16 Out 2026, F2):** três áreas novas — CVs (`cv`, `analyse_cv`), Atas (`minutes`, `transcribe_audio`) e Ferramentas de documentos (`documents`, `extract_invoice`/`generate_boq`) — com `cv.use`/`minutes.use`/`documents.use` e os papéis prontos Recrutador, Utilizador de atas e Utilizador de documentos (dão-se por frente); e «Ver a fila» (`queue.view`, alvo opcional por fila; quem trata também vê) com o papel «Consulta da fila». As ajudas das capacidades cabem no popover de 240 caracteres do GAIBO (teste); o detalhe de operador vai para a `note` dos `team.modules.*`. As PESSOAS e o âmbito por frente vivem no genai-core. Tudo `_W` (o cliente configura no GAIBO). **Catálogo por frente (15 Nov 2026, resíduo do Finding 101; sem campo novo — só a docstring do `ProfileTeam`, entra no próximo bump):** numa variante SEPARADA de outro cliente o genai-core resolve os papéis atribuídos com o âmbito dela SÓ no `team.roles` da camada dela (`core/team/front_catalog.py`); a camada só pode levar `team.roles` (sem `entra`, sem `team.*`/`intake.*`), numa Partilhada o core recusa `team`. **v0.1.123 (16 Out 2026):** `ProfileTeam.insights_phase2` (bool, `False`, `internal`): liga a fase 2 da «Saúde da equipa» no genai-core (ativação dos convites, aprovações «a carimbo», separação de funções, acessos negados em contagens); só a Genesis, depois de o DPO validar; desligado, o core nem regista os acessos negados.
- **Números por pessoa no painel do agente (v0.1.182, `team_people_numbers.py`; nível 2 da P15 do épico «Agente colega», 26 Nov 2026)** — `team.people_numbers {enabled: StrictBool=false, legal_basis?, workers_informed?}` (registos `{text ≤500, date AAAA-MM-DD, channel ≤80, by ≤120}`, padrão `consent_basis`), só no BASE, `client_read`. Regra pura `people_numbers_problems(team, today=None)` (códigos, nunca valores; data no futuro só com `today`, tolera amanhã) e `people_numbers_on(team)` (ligado E os dois registos completos) — o save do core e o do Studio chamam a mesma. Capacidade `team.people_numbers` (módulo `team`: «todas as frentes», nunca no Tester; nenhum papel pronto). **O que não existe:** pontuações, rankings ou apreciações sobre pessoas (nível 3) — nenhum campo para isso; teste `tests/test_team_people_numbers.py`.
- **Pedidos MCP assinados (v0.1.154, 4 Nov 2026, I3 do épico «Agente colega»)** — `mcp.servers[].signing` (`ProfileMCPSigning`, `extra="forbid"`: só `enabled`, por omissão `None` = desligado; `_I`): o genai-core assina cada POST a esse servidor (RFC 9421, ES256 com a chave do cliente) e, com um agente a agir, leva `Genesis-Agent`/`Genesis-Mission` assinados. Ordem de rollout do `read_tools`: só num core que anuncie `mcp_request_signing`; desligado = omitir a chave; as forks não o conhecem.
- **Filtro por categoria de documento é opt-in (v0.1.162, 11 Nov 2026)** — `retrieval.category_filter` (bool, `False`, interno, passo «De onde vem o conhecimento» do percurso `retrieval`). Desligado, o genai-core não oferece o filtro `document_category` ao LLM nem o herda da mensagem; ligar só em índices cujas categorias são pastas do cliente — na frota medida eram rótulos de tema do LLM e uma frase comum escondia quase todo o índice.
- **O dump de `mcp.servers[]` não escreve valores por omissão (v0.1.161, 8 Nov 2026)** — `chat` (True), `read_tools` (vazio), `trusted_data` (≠ True) e `signing` (desligado) só saem do `model_dump`/`to_blob_dict` quando não têm o valor por omissão, exatamente como o `MCPServerConfig` do genai-core. Antes, qualquer gravação pelo `/admin/profile/save` escrevia `"chat": true, "read_tools": [], "trusted_data": false` em todos os servidores (medido num cliente), e um core anterior a um destes campos (`extra="forbid"`) recusava a config MCP inteira numa promoção ou rollback. ⚠️ Os blobs já gravados com o pin antigo ficam com as chaves até serem regravados por um core já na v0.1.161.
- **Interruptor por tool do chat: `mcp.servers[].chat_tools_off` (v0.1.167, F-20 do genesis-mcp, 13 Nov 2026)** — nomes brutos (sem o prefixo, até 500, cada um ≤ 128) das tools do servidor que NÃO chegam ao agente do chat. Vazio, `null` ou ausente = todas chegam, como sempre, e por isso nunca sai no dump; não existe «lista vazia = nenhuma» (isso é o `chat: false`). Só decide o que o chat vê: as automações chamam a tool pelo `invoker` do core como antes e o gate de confirmação não depende disto. Interno (`exposure`), com nome e ajuda nas duas línguas. Ordem de rollout a do `read_tools`: o `MCPServerConfig` do core é `extra="forbid"` — só se escreve num core que anuncie `mcp_chat_tools_off`. Teste: `tests/test_mcp_chat_tools_off.py`.
- **Papéis de um servidor MCP: `mcp.servers[].roles` (v0.1.206, passo 10 F2a do épico «Agente colega», D7/D12, 8 Dez 2026)** — `mcp_roles.py`: `record` = a tool que lê UM registo (`tool`, nome bruto; `id_param`, o parâmetro do id) e onde estão o `email_field`/`phone_field` (pelo menos um) e o `name_field` no resultado (caminho de 1 a 6 chaves separadas por «.», sem expressões); `acting_for_param` = o parâmetro «por quem se age» das tools desse servidor (o core trata-o como o `x-genesis-acting-for` do servidor). Com `record`, o agente das tarefas contacta `record:<servidor>:<id>` e o core relê o registo a cada envio, só em servidores `trusted_data`. Nunca um adaptador REST genérico (sem URL, método nem cabeçalhos — chaves desconhecidas recusadas). `extra="forbid"`, vazio/null não sai no dump, folhas `internal` com nome e ajuda nas duas línguas; `roles_of()` devolve os papéis validados ou None. Ordem de rollout a do `read_tools`: só num core que anuncie `mcp_roles`. Teste: `tests/test_mcp_roles.py`.
- **A agenda (v0.1.207, passo 10 F3 do épico «Agente colega», D1/D3/D4/D6/D12, 9 Dez 2026)** — `mcp_roles_calendar.py`: `roles.calendar = {free_busy: {tool, start_param, end_param, busy_field?, busy_start?, busy_end?}, create_event: {tool, start_param, end_param, title_param, note_param?, id_field?}}` (as duas obrigatórias e diferentes, parâmetros sem repetir e nunca o `acting_for_param` — a agenda é sempre a da pessoa por quem a tarefa age, preenchida pelo core; sem parâmetro de membro nem de convidados; `extra="forbid"`). `agentic_calendar.py`: `agentic.calendar = {provider "mcp" | "graph" (Microsoft 365, v0.1.226: sem `server`, com `control_mailbox` obrigatória — uma caixa fora do limite do Exchange, que o core confirma ser recusada; ações `calendar.free_busy`/`calendar.create_event`, nome de servidor reservado; só num core que anuncie `calendar_graph`), server, hours {start, end, business_days_only}, duration_minutes 15–240, slots 2–5, lookahead_days 1–30, min_notice_hours 1–168}` (a reunião tem de caber no horário; só sai no dump com valor — serializer no `ProfileAgentic`); `calendar_of()`. Formulários de qualificação: tipo de campo `slot` (no máximo um por formulário; o core propõe os horários livres). Folhas `internal`. Ordem de rollout: só num core que anuncie `calendar_mcp`. Teste: `tests/test_agentic_calendar.py`.
- **`mcp.confirm_actions` só tem `all_writes` (v0.1.167, decisão do Bruno a 13 Nov 2026)** — o `destructive_only` foi RETIRADO (deixava correr sem confirmação as escritas não destrutivas; nenhum perfil o usava), como o `never` na v0.1.137: um perfil antigo com um dos dois lê-se `all_writes`, nunca falha, e o dump passa a escrever `all_writes`. Canário: `tests/test_confirm_actions_sem_never.py::test_canario_o_unico_valor_e_all_writes`.
- **Registo durável das ações (v0.1.115, `action_ledger.py`)** — bloco `actionLedger` (só o BASE; None = desligado): `enabled`, `retention_days` (365 por omissão, 180–3650). `ledger_policy(perfil)` é a regra ÚNICA `{on, required, retention_days}`: alto risco (`classification.risk_level == "high"` ou `high_risk.enabled`, a mesma regra do core) regista SEMPRE, falha fechada e usa `high_risk.log_retention_days`. A cadeia vive aqui para o core (escreve) e o Studio/GAIBO (verificam) fazerem a MESMA conta: `EVENTS`, `CHAIN_FIELDS` (lista fechada; NADA pessoal em claro — valores e identidades entram como `salted_digest` com sal por entrada, guardado na parte apagável `ERASABLE_FIELDS` = params/salt/who; apagar tira o sal e o digest deixa de se ligar à pessoa, EDPB 02/2025), `entry_hash`, `verify_chain` (diz em que `seq` parte: hash, elo ou entrada em falta). Apagar os valores por RGPD não parte a cadeia. **v0.1.131:** evento `checked` — a releitura do sistema depois de uma escrita (A2 do core agêntico), `result.code` = `verified`/`unverified`/`contradicted`, `ok` False só numa contradição.  **v0.1.132:** evento `withdrawn` — o pedido de aprovação pendente retirado por quem pediu (`approver` vazio) ou por um operador ao parar a tarefa (`approver` = «studio»). **v0.1.153 (4 Nov 2026, I2 do épico «Agente colega»):** cadeia v2 — `CHAIN_V = 2`, `CHAIN_FIELDS_V2` = v1 + `chain_v` + `mission_s256`; `entry_hash` escolhe os campos pela versão DA ENTRADA (`chain_fields`; sem `chain_v` = v1, outra = `UnknownChainVersion` → `verify_chain` diz `unknown_chain_version`), por isso as cadeias já escritas e as mistas verificam; `mission_s256(bytes)` (SHA-256 em base64url, AAuth) e `MISSION_S256`. A lista v1 NUNCA muda. **v0.1.155 (5 Nov 2026, passo 5A do «Agente colega»):** cadeia v3 — `CHAIN_V = 3`, `CHAIN_FIELDS_V3` = v2 + `effect_digest` (o efeito que o sistema devolveu a uma escrita: n.º da encomenda, da fatura) + `why_digest` (a justificação do agente), ambos `salted_digest` com sal próprio; valor e sal na parte apagável (`ERASABLE_FIELDS` ganha `effect`/`why`); `effect_norm` (texto curto, só dígitos sem zeros à esquerda) é o que entra no digest e o que a pesquisa por efeito compara; `CHAIN_FIELDS_ALL` = os campos de TODAS as versões, a usar em qualquer leitura com projeção (verificar, provar). **v0.1.156 (5 Nov 2026, passo 5A):** `witness_sealed` (`_I`, só a Genesis) — «Testemunha selada»: as cópias dos carimbos no contentor `ledger-witness` do storage do cliente (só em produção) ficam em modo «Locked» até ao fim do prazo (ninguém as apaga, nem a Genesis; o storage do cliente só se apaga depois e o desmantelar fica bloqueado até lá); desligado = «Unlocked» (quem tem a chave da conta pode retirar a proteção). `witness_sealed(perfil)` é a regra pura (só `True` exato no BASE). **v0.1.158 (5 Nov 2026):** `timestamping` (`_I`, só a Genesis) — o carimbo temporal RFC 3161 do carimbo diário: `public` (TSA pública, grátis, não qualificada) | `qualified` (qualificada eIDAS; a TSA escolhe-a o core, num catálogo fechado) | `off`; None/null/desconhecido = `public` (`timestamping_mode(perfil)`, só o BASE, `TIMESTAMPING_MODES`). Nenhum URL nem credencial no perfil. `_W`.
- **Cadeia v4 do registo (v0.1.158, 5 Nov 2026, contrato 222)** — `CHAIN_V = 4`, `CHAIN_FIELDS_V4` = v3 + `provenance_digest` (de onde vieram os valores sensíveis de uma escrita do agente, `salted_digest` com sal próprio; o registo e o sal na parte apagável, `ERASABLE_FIELDS` + `provenance`). `provenance_record` é a forma FECHADA do registo (`{v, outcome: logged|approval|blocked, findings: [{param, kind, origin: untrusted|unknown, masked, sources}]}`, ≤ 20 achados, sem controlos) — o core grava-a, o verificador independente e o Studio leem-na. As cadeias v1–v3 e as mistas continuam a verificar.
- **Intake ↔ contacto (v0.1.116, C6)** — `contacts.link_intake` (falso; `_I`; no bloco `contacts`, que aceita extras — o `intake` é fechado e um core antigo recusaria o perfil): os processos do Intake guardam a referência ao contacto da pessoa (identidade DECLARADA, nunca funde) e entram na linha temporal.
- **Limites por período (v0.1.116, F4)** — `actionRules.rules.period_limits[]` (até 5): `period` day/week/month (calendário no fuso `identity.timezone`, semana seg–dom), `per` user/client, `max` (≥0), `sum_param` (vazio = contar ações; senão soma o campo), `currency`, `over` (block por omissão). Conta o que foi FEITO; contagem ilegível = falha fechada (o `over`). Problemas `invalid_period_limit`, `too_many_period_limits`. `_W`.
- **Resposta corrigida depois do 👎 (v0.1.117, I35)** — `frontend.features.showFeedbackResolution` (falso; `_W`): o fecore marca as respostas da conversa cujo report foi resolvido (`GET /conversations/<id>/feedback-resolutions` do core, só o dono).
- **Indicadores de atendimento (v0.1.213, A-6a; era «Painel do atendimento»)** — `frontend.features.queueDashboard` (`StrictBool`, falso; `_R`, só a Genesis liga, como a `reviewQueue`): o botão «Indicadores» junto da /fila no fecore e a rota com login `GET /review-queue/stats` do genai-core, com os números da fila que a pessoa já vê (mesma autorização da /fila, `queue.view`). Só conta com `reviewQueue` ligada; o core dá 404 sem as duas e só liga com `true` literal. O pai aceita extras (`extra="allow"`), por isso a chave entra no dump por omissão sem partir cores antigos.
- **Início do cliente (v0.1.186, épico Plataforma de Módulos §4.1)** — `frontend.features.enableHome` (falso; `_R`, só a Genesis liga; só o BASE conta): o fecore mostra a quem tem sessão iniciada (num site sem login nunca aparece) o ecrã «Início» e as «suas áreas» na barra lateral, com as frentes que o genai-core lhe devolve em `GET /me/fronts` (principal e Partilhadas a que tem acesso).
- **Personalização do Início (v0.1.189, `home_page.py`)** — `frontend.home` (`_W`: o admin do cliente edita no GAIBO; só o BASE conta): `title`/`lead`/`footer` por língua (vazio = texto padrão do fecore; título vazio = saudação) e `areas` por id (`base`, o slug da variante e, mais tarde, `gaibo`/módulos) com `name`/`description` por língua, `icon` da lista fechada `HOME_ICONS` (nomes do `app-icon` do fecore), `color` e `order`. Muda só a aparência — quem vê cada área continua a ser o core. A cor é recusada no save sem contraste ≥ 3:1 sobre `#FFFFFF` E `#172334` (as superfícies por omissão do fecore; fixas de propósito, para um tema mudado depois nunca invalidar um perfil gravado); `HOME_COLOR_PALETTE` são 10 cores que passam. `""` na cor = nenhuma (a da marca). Sem `max_length` (regra do schema): os tetos vivem no core. **v0.1.190:** `frontend.home.gaiboUrl` (`_I`, só `https://<site>.azurestaticapps.net` — o que a instalação cria —, até 253 caracteres, normalizado em minúsculas e sem `/` final; `GAIBO_URL_PATTERN`) — o endereço do GAIBO para o cartão «Administração» do Início, escrito pelo Studio a partir da instalação; o mesmo no dev e no prod (um GAIBO por cliente). Vazio = sem cartão; quem o vê decide o core (`team.manage`). **v0.1.191 (29 Nov 2026):** `HOME_ICONS` passa a ser TODOS os ícones do `app-icon` do fecore menos `home` (182; os 40 de antes primeiro) — continua lista fechada. **Starters com cor:** `StarterPrompt` ganha `description` (por língua, opcional; vazio = só o título) e `color` (a MESMA regra de contraste do Início, `home_color_readable`; vazio = a cor da marca), ambos `_W`. O `iconName` dos starters continua livre (retrocompat); o Studio oferece a lista do Início.
- **Casos da VD no chat (v0.1.187, `tool_workspace.py`; §11 do desenho «Assistente nos workspaces», 28 Nov 2026)** — `tools.config.workspace.chat_doc_verification` (`StrictBool=False`; interno, só a Genesis liga no Studio): o chat da frente onde está ligado, sem caso aberto, chega aos casos da Verificação Documental que cada pessoa pode ver (situação, lista, pesquisa na ficha, detalhe) — a tool `workspace` regista-se mesmo sem `verify_documents` nessa frente. Numa Partilhada herda-se do principal, como o resto de `tools.config`. Desligado = como sempre. Teste: `tests/test_tool_workspace.py`.
- **Traduções das respostas curadas com aprovação (v0.1.192, 1 Dez 2026)** — `language.curated_translations` (`Literal["serve_draft","require_approval"]`, omissão `serve_draft` = o de sempre; `_R`: decide-se com a Genesis, o cliente vê). Com `require_approval` o core só serve a tradução de uma correção/entrada de Guião/Martelo que uma pessoa aprovou; sem ela serve a formulação base com uma nota fixa da plataforma, e a tradução nasce «por aprovar» ao gravar a entrada no ecrã e na 1.ª visita noutra língua. Vale por variante (bloco `language`). Teste: `tests/test_curated_translations.py`.
- **Descarregar os meus dados (v0.1.117, I36)** — `frontend.features.enableDataExport` (falso; `_W`): o fecore mostra a quem tem login o descarregar do ficheiro com as conversas, a memória e os pedidos (`GET /user/data-export` do core).
- **Fonte dita em voz alta e no email (v0.1.195, 3 Dez 2026)** — `voice.cite_sources` (`StrictBool=False`; `_R`: decide-se com a Genesis, o cliente vê): a voz diz de que documento vem cada informação e, sem fonte, abstém-se e oferece registar o pedido ou transferir; com o agente completo, diz os nomes das fontes que ele devolve (precisa de `response.show_sources`; o travão nesse caminho é o grounding do agente). Interruptor próprio — o `guardrails.allow_general_knowledge` é False por omissão e ligar isto por ele mudava a voz de todos. No email o par é `ingest.sources[].reply.agent.cite_sources` (`IngestAgentReply`; só `true` liga): o rascunho sem fonte não nasce e o email enviado acaba com «Fonte(s): …», só títulos, nunca URLs. Desligado = como sempre. Teste: `tests/test_voice_cite_sources.py`.
- **Voz do telefone (v0.1.224, 23 Dez 2026)** — `voice.phone_voice` (vazio = a predefinida do core; `_R`: há vozes da Azure mais caras): uma voz da Azure Speech, só para as chamadas; a `voice.voice` é a do site. O core ignora um nome fora da forma. Teste: `tests/test_voice_phone_voice.py`.
- **Telefone com login obrigatório (v0.1.118)** — `voice.agent.phone_when_login_required` (falso; `_I`): a ponte do telefone entra no `/completions` com a chave interna e quem liga é sempre anónimo; desligado, o 401 de sempre (o telefone diz que não consegue consultar).
- **Áudio das reuniões (v0.1.144, 3 Nov 2026, M2/R5 do épico «Reuniões e atas»)** — `audio.meeting_audio_retention_days` (30 por omissão; 0 = não se guarda; teto 180; `_R`, `requires_tool: transcribe_audio`): dias que o áudio de uma reunião gravada no espaço «Reuniões» fica em `upload/meeting-audio/` para a diarização no fim e os excertos do ecrã «quem fala». Vale o MENOR entre ele e a retenção das atas; quem apaga é a regra `expire-meeting-audio` do Studio e o core.
- **Atas → pedidos (v0.1.118, I30)** — `audio.minutes_action_items_queue` (vazio por omissão = desligado; `_I` como a fila da captura e o `reviewQueues`; `requires_tool: transcribe_audio` + `requires_field: reviewQueues`): a fila onde o dono da ata transforma as ações combinadas em pedidos, escolhendo quais (core `core/managers/minutes_queue.py`). Fila inexistente = desligado; o responsável fica como texto, nunca como atribuição.
- **O que vem junto com o create_ticket (v0.1.119, auditoria D3/D10)** — `tools.config.create_ticket.status_lookup` (`check_ticket_status`, I19) e `.no_info_offer` (chip do «não sei», I20), `Optional[bool]`: None/ausente = ligado com a tool (o que os clientes que já a tinham veem), `false`/`true` explícitos mandam; o Studio grava `false` nos clientes novos e ao criar o bloco. Dentro do `tools.config` (mapa aberto gravado byte-fiel): a chave nunca se materializa como `null` num perfil antigo.
- **Aprovação por outra pessoa (v0.1.113)** — `actionRules.rules.approval`: `roles` (app roles) e/ou `groups` (object ids) do Entra — pelo menos um —, `expires_hours` (24, 1..720) e `notify_emails` (até 10), todos `_W`. `approval_queue_template()` é a máquina de estados que o core reconhece (pending → approved/rejected/expired) e o Studio cria; `approval_queue_shape_ok`. **v0.1.132:** estado final `withdrawn` e ação `withdraw` (só de `pending`) no template; `approval_queue_with_withdraw` acrescenta-os, numa cópia, a uma fila criada antes (o core fá-lo ao ler — o perfil não se regrava) e `approval_queue_can_withdraw` diz se a fila os tem com a forma certa; o `shape_ok` continua a aceitar as filas antigas. Problemas novos `approve_without_approvers`, `invalid_approver`, `invalid_notify_email`, `approval_queue_shape`.
- **Regras por ação do agente (v0.1.109, `action_rules.py`)** — bloco `actionRules` (`enabled` + `rules[]`: `id`
  estável, `action` = `<servidor>.<tool>` ou tool nativa, `mode` allow/confirm/approve/block, `limits[]` com
  `param`/`op`/`value`/`currency`/`over`, `approval.queue`, `variants`, `log_only`, `note`). Editável pelo cliente
  (fora de `mcp.*`); desligado = comportamento de hoje. `action_rules_problems(profile)` cruza com o resto do perfil
  (fila que existe, servidor `per_user` recusado para aprovar, servidor desaparecido assinalado) e nunca levanta.
  Os mínimos de segurança vivem no core, não aqui. **Frentes das regras (v0.1.180, F-S173 do Studio):**
  `rules[].variants` dá ERRO `invalid_front` (não é lista, ou item que não é `*`, `_base` nem a forma do slug) e
  `unknown_front` (slug fora de `multiProfile.slugs` + `disabledSlugs`) — uma frente mal escrita deixava a regra sem
  efeito em lado nenhum (falha aberta). As frentes vêm do `multiProfile` do próprio perfil (`known_fronts_of`) ou do
  argumento `known_fronts`; sem nenhum, só a forma. `layer_slug` = o perfil é a CAMADA dessa variante: no core a
  lista `rules` da camada substitui a do principal e corre só com o slug dela, por isso lá só valem vazio, `*` e o
  próprio slug (`_base` e outras frentes = `unknown_front`). `front_problems(fronts, known, allow_base)` é a regra
  pública. Quem trava: o editor e a trava de escrita do Studio e, desde 26 Nov 2026, o save do core
  (`core/handlers/action_rule_fronts_save_guard.py`, os mesmos códigos do Studio, com `front_problems`/`known_fronts_of`
  quando o pin os tem); o GAIBO tem `actionRules` no `AREA_FLOOR` (o cliente não escreve o bloco).
- **Valores de origem não confiável (v0.1.158, 5 Nov 2026, contrato 222)** — `actionRules.untrusted_values.mode` (`off`|`log`|`approve`, `_R`; ausente/null = `log`, desconhecido = `approve`: `untrusted_values_mode`) e `actionRules.rules[].sensitive_params` (≤ 20 caminhos, `_W`; `sensitive_params_of`). Problemas: `invalid_sensitive_param`, `invalid_untrusted_mode` (erros) e `untrusted_blocks_without_approval` (aviso: com `approve`, uma regra de conector permitir/confirmar sem fila e aprovadores bloqueia a escrita do agente com um valor não confiável). O core usa a fila e os aprovadores da regra mesmo com modo «permitir».
- **Mensagens de suporte do GAIBO (v0.1.141, `gaibo_index/support_messages.py`)** — `SupportMessage` (GAIBO, em
  `support-messages/`, escrita uma vez: remetente com email = Reply-To e `kind` membro/Suporte Genesis, `locale`,
  assunto numa linha ≤ 120 sem controlo, separadores de linha Unicode nem Cf/Co, descrição ≤ 2000 só com LF/TAB e
  sem inversão bidirecional) e `SupportMessageResult` (Studio, em `support-message-results/`, If-Match:
  `pending|sent|failed|invalid` + `reason_code` + `reason` ≤ 300 + `sent_at`); `SUPPORT_MESSAGES_PER_HOUR` (20).
  O Studio envia o email para a caixa de suporte da Genesis; a condição ABAC da API passa a incluir
  `support-messages/`. Os prefixos não se cobrem (`StringStartsWith`). Contrato 201.
- **`GaiboSettings.auto_approve` ligada por omissão (v0.1.141)** — decisão de 31 Out 2026; as definições já
  gravadas trazem o valor explícito e não mudam.
- **Documentos do GAIBO apagados pela Genesis (v0.1.138, `gaibo_index/removals.py`)** — `GenesisRemovalNotice`
  (Studio, em `genesis-removals/` da caixa do dev, `If-None-Match: *`, nunca reescrito): `environment` dev/prod,
  `source_file` só do GAIBO, `origin_ref` da execução apagada, chunks, original removido; `is_valid_notice_id`,
  `removal_blob`. O GAIBO só lê: dev → removido pela Genesis (sai da capacidade, não do limite mensal); prod →
  «não publicado». Contrato §3.
- **Convites da Equipa do GAIBO (v0.1.108, `gaibo_index/invites.py`)** — `InviteRequest` (GAIBO, em
  `invites/`) e `InviteResult` (Studio, em `invite-results/`) na caixa de saída; `normalize_email`,
  `is_valid_invite_id`, `INVITES_PER_HOUR`. O Studio convida para o tenant do cliente (nunca o da Genesis); a
  condição ABAC da API do GAIBO passa a incluir `invites/`. Contrato §5.1. **v0.1.109:** `reason_code` ganha
  `sending`/`duplicate`/`expired`/`uncertain` (o executor do Studio usa-os — a v0.1.108 recusava-os) e o `display_name`
  recusa invisíveis Cf/Co (U+202E, largura zero).
- **Referências opacas de pessoas do GAIBO (F-S104, 15 Nov 2026, à espera do bump)** — `requested_by_ref`
  (`PublishRequest`, `InviteRequest`) e `uploaded_by_ref` (`RunDocument`) validados por `is_valid_opaque_ref`
  (`[A-Za-z0-9][A-Za-z0-9_:.-]{0,127}`, `fullmatch`, só ASCII): a regra «nunca o email nem o nome» deixou de viver
  num comentário. Aceita o que o GAIBO produz (`ref-<hex>`, oid, uuid da ficha, `genesis-support:<oid>`) e o
  `studio-republish`; canário com email e nome em `test_gaibo_opaque_refs.py`. Ficheiro com valor fora = inválido.
- **Contrato da indexação pelo GAIBO (v0.1.92, `gaibo_index/`; v0.1.101: limite mensal com desbloqueio, recursos do cliente para indexar e planos `demo`/`pilot`/`internal`; v0.1.102: `di_model` por plano — Read no Starter/Demo, Layout nos restantes, via `extraction_for()` — e Enterprise ligado sem limites; v0.1.103: ação `reindexed` fora do limite mensal, `settings_missing_keys`/`REQUIRED_SETTINGS_KEYS`, validadores `is_valid_origin_ref/request_id/run_id` e as regras de apagar com o cliente desligado e de substituir acima da capacidade; v0.1.143: `RunDocument.uploaded_by_ref` opcional — quem carregou o documento no GAIBO, referência opaca).** O formato de um
  chunk do GAIBO no índice dev (`origin`/`origin_ref`, `source_file` =
  `gaibo/<chave>/<nome>`, ids `gaibo_`, o JSON `metadata` que o core lê) com
  `chunk_problems()`, e a caixa de saída GAIBO↔Studio (`settings.json`, pedidos de
  publicação por manifesto, resultados, relatórios de custo). Não é um perfil: é a
  costura partilhada pelo GAIBO, pelo Studio e pelo core. Documento legível em
  `docs/contrato-indexacao-gaibo.md`. **v0.1.96:** `GaiboSettings.dev_core_url`/`prod_core_url` (origem
  `https://<host>` do core dev e prod do cliente; prod vazio até à promoção).

---

## O que NÃO existe aqui

- **Autorização.** `exposure.py` é declaração de intenção do contrato, não um
  portão. Cada consumidor mantém o seu — o backoffice do cliente continua a
  precisar do default-deny local, porque uma montra não deve depender só do
  upstream para não expor um campo.
- **Validação de valores para lá do Pydantic.** O formato de `frontend.widget.allowed_origins`
  valida-o quem escreve o cabeçalho (`field_checks.py`), não o modelo. (As
  regex de `product_identification.patterns` deixaram de estar aqui: a regra do
  save é o `pattern_guard.py`, mas fora do modelo — ver acima.)
- **Classificação por cliente.** A tabela é do PRODUTO, igual para toda a frota.
  Se um dia houver override por cliente, só pode ESTREITAR o que a tabela
  permite, nunca alargar.
- **Consumo do `exposure`/`ui_text` pelos backoffices.** O gaibo já consome
  ambos do pacote (`field_text.py`, `upstream_exposure.py`); o Studio usa o
  `exposure` na baseline e o `ui_text` nos espaços de valores, mas as hints do
  editor continuam locais.
- **O lint de `custom_instructions`.** O registo de regras e o corte de
  playbooks estão aqui (camada 8); a chamada ao juiz LLM e o ecrã são do
  consumidor. O gaibo só vê o registo depois de re-pinar.
