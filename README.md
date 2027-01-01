# Radar de Licitações

O Radar vigia os editais publicados no PNCP (Portal Nacional de Contratações Públicas) e avisa uma empresa pequena quando surge um compatível com o que ela vende, ou quando o prazo de um edital muda.

> **Em construção.** Hoje o repositório tem o módulo `auth`, com a rota de login, e as regras que protegem a estrutura. As tabelas ainda não têm migração, então o login não funciona com o banco recém-criado. O que vem a seguir está nas [fases do plano](docs/plano.md#7-fases).

## Preparar o ambiente

Você precisa do Git e do [uv](https://docs.astral.sh/uv/getting-started/installation/). O uv instala a versão certa do Python, se ela faltar.

```bash
git clone https://github.com/Jaedsonn/radar-licita-es.git
cd radar-licita-es
uv sync
```

## Rodar a API

Copie o `.env.example` para `.env` e preencha o `JWT_SECRET`. Depois suba o banco e a API:

```bash
docker compose up -d
uv run fastapi dev
```

A documentação das rotas fica em `http://127.0.0.1:8000/docs`.

## Verificar o código

| Comando | O que confere |
|---|---|
| `uv run ruff check src tests` | Erros comuns e ordem dos imports |
| `uv run ruff format --check src tests` | Formatação |
| `uv run mypy src tests` | Tipos |
| `uv run lint-imports` | Fronteira entre módulos e camadas |
| `uv run pytest` | Testes |

Para corrigir a formatação, rode `uv run ruff format src tests`.

## Como o código se organiza

O Radar é um monólito modular: um só projeto, dividido em módulos que não acessam o interior uns dos outros. Por enquanto existe só o `auth`, que serve de modelo. Os outros estão no [plano](docs/plano.md#módulos), e cada um nasce junto com sua primeira função.

```text
src/radar/
  main.py            única entrada da API: cria o app e liga os módulos
  shared/            configuração e banco, que todos podem usar
  modules/<modulo>/  um assunto do negócio
```

Cada módulo segue a arquitetura hexagonal, e seus arquivos surgem conforme ele precisa deles:

```text
domain.py           regras de negócio
ports.py            interfaces de que os casos de uso precisam
use_cases/          os passos de cada operação
adapters/inbound/   quem chama o módulo, como as rotas HTTP
adapters/outbound/  quem o módulo chama, como o MySQL
dependencies.py     monta os casos de uso com os adapters reais
publico.py          o que os outros módulos podem usar
```

Quatro regras são cobradas pelo `lint-imports`:

1. **Um módulo só usa outro pelo `publico.py`.**
2. **Dentro do módulo, a dependência aponta para o domínio.** Um caso de uso não importa um adapter.
3. **`domain.py`, `ports.py` e `use_cases/` não importam infraestrutura**, como SQLAlchemy ou FastAPI.
4. **`main.py` liga os módulos, e `shared/` não conhece nenhum deles.**

Os testes em [`tests/test_fronteira.py`](tests/test_fronteira.py) provam que essas regras funcionam.

## Documentação

- [Plano do projeto](docs/plano.md): escopo, arquitetura, requisitos e decisões.
- [Como contribuir](CONTRIBUTING.md): branches, commits e pull requests.

## Trabalho relacionado

O [Licita.AI](https://ads.ifba.edu.br/dl2947), TCC de Alda Monique Gonçalves de Alcantara Santos no IFBA de Salvador, também usa o PNCP, com foco em análise de editais por IA. O Radar se concentra em dados confiáveis e operação.
