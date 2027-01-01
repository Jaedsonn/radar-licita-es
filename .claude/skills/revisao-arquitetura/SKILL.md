---
name: revisao-arquitetura
description: Regras de arquitetura do Radar, com fronteira entre módulos, direção das dependências, papel de cada processo e outbox. Use ao escrever, mover ou revisar qualquer código em src/radar e ao criar módulo, tabela ou serviço.
---

# Arquitetura

A arquitetura está em `docs/plano.md`, seções 3 e 8, e é requisito do projeto: quebrar uma regra daqui é sempre 🔴.

O Radar é um monólito dividido em módulos. Ele só continua dividido se ninguém atravessar as divisas, e uma exceção "só desta vez" vira o caminho que todos copiam.

```text
src/radar/main.py     entrada da api: cria o app e liga os módulos
src/radar/shared/     configuração e banco, sem conhecer módulo nenhum
src/radar/modules/<modulo>/
  publico.py          o que os outros módulos podem usar
  domain.py           regras de negócio, sem infraestrutura
  ports.py            interfaces de que os casos de uso precisam
  use_cases/          os passos de cada operação
  adapters/inbound/   quem chama o módulo: rotas HTTP, agendador
  adapters/outbound/  quem o módulo chama: MySQL, Redis, PNCP, e-mail
  dependencies.py     monta os casos de uso com os adapters reais
```

## Regras

| ID | Grav. | Regra |
|---|---|---|
| ARQ-01 | 🔴 | Um módulo só usa outro por `publico.py`, nunca pelas tabelas. A exceção é `shared`, que todos usam |
| ARQ-02 | 🔴 | A dependência aponta para dentro: `domain`, `ports` e `use_cases` não conhecem banco, HTTP nem Redis |
| ARQ-03 | 🔴 | Cada processo no seu papel: só o `coletor` chama o PNCP, a `api` não faz trabalho lento na requisição, e e-mail e webhook saem do `worker` |
| ARQ-04 | 🔴 | Evento entre módulos passa pela outbox, nunca direto no Redis Streams |
| ARQ-05 | 🔴 | Mudança que contraria uma decisão do plano, ou soma um servidor, traz o plano atualizado no mesmo PR |

## Como procurar

O `import-linter` já pega import proibido. O trabalho aqui é achar o que um import não mostra.

- **ARQ-01:** consulta, `JOIN`, escrita ou chave estrangeira em tabela de outro módulo, dentro de `text()`, `Table()` ou `select()`. A tabela "Módulos" do plano diz de quem é cada tabela.
- **ARQ-02:** regra de negócio fora do lugar, como um `if` em `adapters/` que decide prazo, compatibilidade ou permissão. Também conta o tipo de infraestrutura que passa pela porta: `Row`, `AsyncSession`, `httpx.Response` ou o JSON cru do PNCP na assinatura de `ports.py`.
- **ARQ-03:** e-mail, webhook ou carga pesada dentro de uma rota. `BackgroundTasks` do FastAPI também conta, porque roda no processo da `api`.
- **ARQ-04:** `xadd` fora de `shared` e do publicador da outbox.
- **ARQ-05:** compare o PR com a tabela de decisões da seção 8 do plano. Servidor novo no Compose é o caso mais comum.

## O que não é problema

- Um módulo chamar `outro.publico`, mesmo que pareça uma volta.
- Guardar o `id` de um edital em tabela de `alertas`, sem chave estrangeira.
- SQL no adaptador, quando a tabela é do próprio módulo.

## Exemplo

```python
# alertas/adapters/outbound/mysql.py

# Errado (ARQ-01): contratacoes é do catalogo
consulta = text(
    "SELECT a.id, c.objeto FROM alertas a JOIN contratacoes c ON c.id = a.contratacao_id"
)

# Certo: cada módulo lê o que é seu, e o outro é chamado uma vez só
alertas = await self._alertas_do_perfil(perfil_id)
editais = await catalogo.publico.buscar_editais([a.contratacao_id for a in alertas])
```
