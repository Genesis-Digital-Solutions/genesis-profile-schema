# genesis-profile-schema

O contrato partilhado do perfil de cliente (`ClientProfileSchema`, Pydantic 2) e das camadas à volta dele: exposição
(`exposure.py`), textos (`ui_text/<locale>.json`), controlos (`presentation.py`), dependências, percursos dos módulos
(`module_guides/`) e regras do prompt base (`house_rules/`). Consumidores, cada um pelo pacote publicado (tag do GitHub),
nunca por cópia: genai-core (valida e serve os perfis), Genesis Studio (editor, manual e agente) e GAIBO (metadados dos
campos que o cliente vê e edita). Cada consumidor tem o seu pin e pode estar atrás.

**Antes de mexer, ler o [CAPACIDADES.md](CAPACIDADES.md)**: as camadas, as decisões já tomadas, as checklists de
acrescentar e de remover um campo, os invariantes que os testes protegem e as armadilhas medidas. Não substitui
verificar no código; evita construir o que já existe. Uma sessão que crie, mude ou remova uma capacidade atualiza a
entrada (uma frase).

## Quem altera este repositório
- **Só a Genesis.** O GAIBO e os developers de clientes pedem por handoff em `genesis-handoffs`
  (`schema/<projeto>/AAAA-MM-DD-tema.md`, `para: genesis`), nunca por PR a este repo (`genesis-handoffs/CLAUDE.md`).
  Um PR de fora fecha-se com essa indicação; o que trouxer de bom, a Genesis aplica.

## Regras do contrato
- **Compatível para os dois lados.** Core antigo com perfil novo e core novo com perfil antigo não podem partir. Default
  de um campo novo = o comportamento ATUAL; um perfil vazio validado continua funcional. Nunca remover, renomear ou
  apertar um campo para simplificar: dados de produção gravados com a regra antiga deixavam de gravar (o save valida o
  perfil inteiro). Apertar a validação exige medir a frota antes.
- **Exposição decide-se por caminho, em `exposure.py`**, nunca pela secção. Duas perguntas, sempre as duas: o cliente
  precisa de ver? pode alterar sem partir nada nem contornar um controlo nosso? Na dúvida, `internal`. Segredos nunca
  no perfil (só o nome do segredo; o valor vive no Key Vault/env).
- **Campo novo ou mudado = todas as camadas** (checklist do `CAPACIDADES.md`): modelo, `EXPOSURE`, textos nas duas
  línguas, controlo se o schema não o disser sozinho, percurso do módulo quando é configuração. Uma forma que viva num
  módulo ao lado, fora do modelo do perfil, entra em `side_shapes.SIDE_SHAPES` (o canário `tests/test_side_shapes.py`
  parte a suite se não entrar).
- **Uma chave nova só existe com o Studio** (editor, manual e agente): o commit diz o que o Studio precisa
  (`Studio: …`, abaixo).

## Testes
- Venv do core (Python da imagem, `pydantic` pinado): `~/.venvs/genai-core-py312/Scripts/python`. Nunca o Python global.
- Gate da sessão (por commit), a partir da raiz do repo, em 1.º plano:
  `~/.venvs/genai-core-py312/Scripts/python ~/.claude/scripts/par_pytest.py . tests --afetados --ficheiros=<os ficheiros>`
  (os testes afetados + as guardas). Ficheiro solto durante o trabalho: `… -m pytest -q tests/test_x.py`.
- A suite completa é o gate do lote: arranca sozinha, em fundo, no `pre-push` (`~/.claude/scripts/gate_lote.py`;
  resultado em `%TEMP%/gate_lote/ultimo-schema.txt`). Nunca `pytest tests` em série; só texto ou docs = zero testes.
- `python -m py_compile` a todo o `.py` alterado. O Bandit corre no CI (`.github/workflows/sast.yml`, só ficheiros
  `.py` e a configuração do SAST); um achado novo conta contra a linha de base em `.github/sast/`.

## Versões, tag e pins
- A versão vive em `pyproject.toml`. **O primeiro commit depois de uma tag publicada já leva a versão seguinte**;
  numa sessão longa acumula-se tudo nessa versão e publica-se **uma tag no fim** (`git ls-remote --tags origin vX`
  diz se a versão aberta já foi publicada).
- **A tag `vX.Y.Z` só sobre um commit cujo `pyproject.toml` diz X.Y.Z** — o workflow `tag-version.yml` fica vermelho
  se não bater. Nunca mover nem recriar uma tag publicada (os bloqueios dos consumidores conferem o tarball por hash).
- **Uma versão nova sobe os pins dos consumidores na mesma sessão:** core `requirements.txt`; Studio
  `backend/requirements.txt` e `onprem-indexer/requirements.txt`; em cada repo, `python scripts/deps_lock.py`
  (Docker) regenera os bloqueios com hashes. O GAIBO sobe o seu pin quando quiser: avisar no handoff.
- **Ordem:** tag do schema no GitHub → push do core e do Studio com os pins → rollout. Ao contrário, o build e o
  `deps-audit` falham a instalar uma tag que ainda não existe.
- Commit, tag e push só com o ok do Bruno.

## Commits
- No `main`, só os ficheiros da sessão (`git commit -- <ficheiros>`), depois da revisão independente e dos gates.
- O hook `commit-msg` (`~/.claude/scripts/hooks/docs_gate.py schema`) recusa um commit de código sem a linha
  `Studio: <o que o Studio/manual/agente precisam e onde fica feito>` ou `Studio: sem impacto — <razão>`.
  Nunca `--no-verify`.
