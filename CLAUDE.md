# Instruções para trabalhar neste repositório

## Âmbito e contrato

Este repositório publica `genesis-profile-schema`, a fonte partilhada do contrato Pydantic `ClientProfileSchema`. O pacote é consumido pelo `genai-core` para validar e servir perfis, pelo Genesis Studio para construir o esquema e os controlos de edição, e pelo gaibo para gerar metadados de campos. Os consumidores devem usar o pacote publicado; não mantenha cópias independentes do contrato nem presuma que estes sistemas comunicam diretamente.

Antes de alterar o contrato, leia `CAPACIDADES.md` e os módulos envolvidos. O inventário descreve as camadas do perfil, decisões já tomadas e consumidores; confirme sempre o comportamento no código e nos testes. Não deduza que um campo é editável pelo cliente apenas por pertencer a uma secção: consulte `genesis_profile_schema/exposure.py`. A forma Pydantic, exposição, dependências, textos localizados e controlos são responsabilidades distintas.

## Alterações compatíveis

O esquema é um contrato partilhado e as alterações podem afetar validação, dados existentes e interfaces de edição. Preserve os valores por omissão e a compatibilidade retroativa, salvo decisão explícita documentada e cobertura dos consumidores. Reveja o efeito em cada consumidor, incluindo dados existentes; não remova, renomeie ou restrinja campos apenas para simplificar a implementação. Se uma alteração exigir migração ou coordenação de versões, descreva-a na proposta antes de a publicar.

Ao adicionar ou alterar um campo, atualize as camadas pertinentes: modelo e validação, classificação em `exposure.py`, dependências, textos em `ui_text/<locale>.json`, apresentação e guias ou dados JSON relacionados. Não acrescente rótulos ou opções traduzidos sem verificar a projeção do esquema e os testes de catálogo. Mantenha os dados de catálogo incluídos no pacote conforme `pyproject.toml`.

## Desenvolvimento e testes

O pacote requer Python 3.10 ou superior e Pydantic 2 (`pydantic>=2,<3`). O código instalável está em `genesis_profile_schema/`; os testes estão em `tests/`. Os testes são executados com pytest. Instale as dependências declaradas em `pyproject.toml` no ambiente de desenvolvimento, se ainda não estiverem disponíveis, e execute a suite completa:

```sh
python3 -m pytest
```

O projeto não declara um extra `test`; não invente um nem altere dependências para contornar uma falha. Para uma alteração localizada, execute primeiro os testes diretamente relacionados e, antes de propor a alteração, a suite completa. Não trate uma execução parcial como validação completa.

## Verificação e revisão

Confirme que os caminhos e os nomes públicos correspondem ao código atual. Reveja o diff integral, os dados JSON e as traduções, e verifique que não há alterações não relacionadas. Para alterações de contrato, confirme que os consumidores afetados e os testes relevantes estão cobertos. O workflow `.github/workflows/sast.yml` executa Bandit com âmbito filtrado; consulte a configuração antes de interpretar o seu resultado como verificação de todo o repositório. O workflow `.github/workflows/tag-version.yml` valida a versão e a etiqueta de lançamento: não crie nem mova etiquetas para validar uma alteração normal. Não publique dados de clientes, credenciais ou ficheiros de ambiente.

## Versões e publicação

A versão do pacote é declarada em `pyproject.toml`. As versões publicadas seguem a política do projeto: confirme as etiquetas existentes e o workflow de etiquetas antes de preparar uma versão. Uma alteração de documentação não altera a versão, não cria uma etiqueta e não publica um pacote. Alterações de esquema devem ser coordenadas com os consumidores e refletidas numa versão publicada apenas pelo processo de lançamento aprovado.
