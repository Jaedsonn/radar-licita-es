# Como contribuir

Toda mudança segue o mesmo caminho: branch, PR, revisão e merge. Nada entra direto em `main` ou `develop`.

## Passo a passo

1. **Crie a branch** a partir de `develop`, com um nome da [tabela](#branches):

   ```bash
   git switch develop
   git pull
   git switch -c feature/rf02-retomada
   ```

2. **Faça os commits.** A mensagem deles é livre, porque o squash junta todos em um só, com o título do PR.

3. **Abra o PR** e preencha o modelo. Ele pede o que a revisão precisa saber:

   ```bash
   git push -u origin feature/rf02-retomada
   gh pr create --base develop
   ```

4. **Espere o CI passar e peça a revisão** no Claude Code, com a branch do PR aberta:

   ```text
   /revisar-pr 12
   ```

   Você lê o relatório e, com o seu ok, os achados viram conversas no PR. Veja [como a revisão funciona](docs/revisao-de-pr.md).

5. **Trate as conversas.** Corrija em um commit novo ou responda por que não vai mudar. Depois rode a revisão de novo: ela olha só o que mudou.

6. **Faça o merge** com squash:

   ```bash
   gh pr merge 12 --squash --delete-branch
   ```

Mantenha o PR em até 400 linhas alteradas, sem contar o `uv.lock`. Se passar disso, veja se dá para dividir.

## Branches

`main` guarda só versões publicadas, cada uma com uma tag. `develop` guarda a próxima versão.

| Branch | Nasce de | Vai para | Merge | Para quê |
|---|---|---|---|---|
| `feature/rf02-retomada` | `develop` | `develop` | squash | Um requisito, ou parte dele |
| `bugfix/filtro-de-uf` | `develop` | `develop` | squash | Erro que ainda não foi publicado |
| `docs/guia-de-uso` | `develop` | `develop` | squash | Documentação |
| `chore/python-3.13` | `develop` | `develop` | squash | Ferramentas, dependências e refatoração |
| `release/0.1.0` | `develop` | `main` | merge commit | Ajustes finais de uma versão |
| `hotfix/0.1.1` | `main` | `main` | merge commit | Erro em versão publicada |

O nome usa letras minúsculas sem acento, números, ponto e hífen. Em `release` e `hotfix`, ele é o número da versão.

## Título do PR

O título segue o [Conventional Commits](https://www.conventionalcommits.org/pt-br/v1.0.0/): `tipo(módulo): descrição`.

```text
feat(coletor): retoma a janela depois de uma queda (RF02)
```

O módulo é opcional. Um `!` antes dos dois-pontos, como em `feat(api)!: …`, avisa que a mudança quebra quem já usa.

| Tipo | Quando |
|---|---|
| `feat` | Comportamento novo |
| `fix` | Correção de erro |
| `refactor` | Código reorganizado, com o mesmo comportamento |
| `perf` | Mesmo resultado, mais rápido ou com menos recursos |
| `test` | Só testes |
| `docs` | Só documentação |
| `build` | Dependências e imagem Docker |
| `ci` | GitHub Actions |
| `chore` | O resto, como preparar uma versão |

O check `titulo-e-branch` confere o título, o nome da branch e o destino do PR. Título e destino você corrige na página do PR, e o check roda de novo sozinho. Já o nome da branch pede outro PR, porque renomear a branch fecha o atual.

## Publicar uma versão

Cada fase do [plano](docs/plano.md) fecha uma versão: a fase 1 vira a `0.1.0`, a fase 2 vira a `0.2.0`.

1. Crie `release/0.1.0` a partir de `develop` e faça nela só os ajustes finais.
2. Abra o PR para `main`. Depois da revisão, faça o merge **sem squash**:

   ```bash
   gh pr create --base main --title "chore(release): 0.1.0"
   ```

   ```bash
   gh pr merge --merge --delete-branch
   ```

3. Marque a versão em `main`:

   ```bash
   git switch main
   git pull
   git tag -a v0.1.0 -m "v0.1.0"
   git push origin v0.1.0
   ```

4. Leve `main` de volta para `develop`. Quando o CI passar, faça o merge sem squash e sem `--delete-branch`, porque a branch desse PR é a própria `main`:

   ```bash
   gh pr create --base develop --head main --title "chore: traz a v0.1.0 para develop"
   ```

   ```bash
   gh pr merge main --merge
   ```

Se o passo 4 der conflito, não resolva em `main`, porque ela receberia o que ainda não foi publicado. Crie `chore/volta-0.1.0` a partir de `main`, faça nela o merge de `develop`, resolva e abra o PR dessa branch, também sem squash.

**Erro em versão publicada:** crie `hotfix/0.1.1` a partir de `main`, somando 1 ao último número, e siga os passos 2 a 4. O título do PR usa o tipo `fix`.
