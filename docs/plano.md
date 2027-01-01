# Plano do Radar de Licitações

> **Status:** proposta de 2026-12-19, para revisão.
> As medições são desse dia. Onde o número é estimativa ou premissa, o texto diz.

## 1. Resumo

Empresas pequenas que vendem para prefeituras e órgãos públicos precisam achar editais compatíveis com o que vendem e perceber a tempo quando um prazo muda. Os editais saem no PNCP (Portal Nacional de Contratações Públicas), que permite pesquisar sem cadastro, mas alguém precisa lembrar de procurar todo dia.

O Radar faz essa vigília:

1. Copia do PNCP os editais da Bahia e acompanha as mudanças de cada um.
2. Compara cada edital novo ou alterado com o perfil da empresa: termos, região, modalidade e faixa de valor.
3. Avisa quando há algo compatível e mostra por que aquele edital apareceu.
4. Organiza a participação da equipe: tarefas, prazos e certidões que vencem.

**Usuário da primeira versão (hipótese a validar):** quem cuida de licitações em uma empresa pequena da Bahia. Antes da fase 3, converse com pelo menos uma pessoa nesse papel.

### Fora do escopo

- Envio de proposta e robô de lances.
- Parecer jurídico. O edital oficial sempre prevalece sobre o que o Radar mostra.
- Leitura do PDF do edital com IA generativa.

### Trabalho parecido

O **Licita.AI** é um TCC do IFBA de Salvador (Alda Monique Gonçalves de Alcantara Santos, orientação de Grinaldo Lopes de Oliveira, julho de 2026, [PDF](https://ads.ifba.edu.br/dl2947)). Também usa FastAPI e o PNCP. O foco dele é IA: conversa com o edital e análise de compatibilidade com modelos da OpenAI.

Nos trabalhos futuros, o TCC lista o que falta: limite de taxa, novas tentativas com espera crescente, fila de reprocessamento, cache persistente, testes de carga, observabilidade, agendador, migrações, histórico de preços e uso por equipes com papéis. **O Radar cobre esse outro lado: dados confiáveis e operação.** Vale citá-lo no README.

## 2. O que já foi medido

| # | Medição | Consequência no projeto |
|---|---|---|
| 1 | A API responde sem login em `www.pncp.gov.br`. Nesse dia, o certificado de `pncp.gov.br`, endereço do manual, só cobria o nome com `www` | URL base configurável; verificação de TLS sempre ligada |
| 2 | `palavraChave=ambulancia` devolveu os mesmos 12.605 pregões da consulta sem filtro. Um parâmetro inventado também foi aceito | A busca é nossa. O coletor confere se os registros respeitam o filtro pedido |
| 3 | `/contratacoes/atualizacao` filtra por **dia** e ordena por `dataAtualizacaoGlobal` crescente. O campo `dataAtualizacao` pode ser meses mais antigo | `dataAtualizacaoGlobal` é a versão do edital; a sincronização anda por dia |
| 4 | Ao ser atualizado, um edital vai para o fim da lista e puxa os outros uma posição. Na simulação com 3 mudanças por página, ler para frente perdeu em média 25 de 1.000 registros; de trás para frente, nenhum | Paginar da última página para a primeira |
| 5 | Página de até 50 registros (100 devolve 400), janela de até 365 dias (acima devolve 422), resultado vazio é 204 sem corpo | Tratar 204 como lista vazia, não como erro |
| 6 | Bahia, 07 a 11/12, cinco modalidades: 1.248 editais publicados e 1.996 atualizados. Brasil: 24.889 e 42.973 | Começar pela Bahia |
| 7 | Itens exigem uma chamada por edital; o resultado exige uma por item. Em 12 editais sorteados: mediana de 6,5 itens, média de 14,8 | Preço homologado é o dado mais caro de buscar |
| 8 | Uma chamada levou 11,6 s; as outras 13 cronometradas, menos de 1 s | Nenhuma requisição do usuário espera pelo PNCP |
| 9 | Chamar rápido demais bloqueia: com 2 s de intervalo, veio erro 429 depois de 8 chamadas, e 10 s de espera não bastaram. Cerca de 1 minuto depois, 12 chamadas com 5 s de intervalo passaram. Mais cedo, 26 chamadas com 2,5 s também tinham passado, então o limite exato é desconhecido. [Outro desenvolvedor](https://www.tabnews.com.br/dmanoel/a-api-do-pncp-ignora-filtros-em-silencio-o-que-aprendi-montando-um-servidor-mcp-de-licitacoes) relata o mesmo erro após cerca de 15 chamadas seguidas e usa 12 por minuto | Cota inicial de 12 por minuto. Ao receber 429, esperar ao menos 1 minuto e continuar da mesma página. Não encontrei limite oficial |
| 10 | Um edital ocupa cerca de 2 KB de JSON | O JSON bruto cabe no MySQL: perto de 4 MB por semana na Bahia |
| 11 | O `arq`, fila usada na captura do veriditi, está em modo só manutenção. O FastAPI 0.162 já traz SSE (`fastapi.sse`) | Agendador próprio no MySQL; SSE sem biblioteca extra |

### Busca em português

Teste com os 708 pregões abertos da Bahia e 14 consultas, no MySQL 8.4. O gabarito veio de expressões regulares que conhecem as flexões de cada termo.

| Estratégia | Achou | Precisão |
|---|---|---|
| `FULLTEXT` no texto original | 168 de 590 (28%) | 100% |
| `FULLTEXT` no texto original, com curinga (`veículo*`) | 461 de 590 (78%) | 99% |
| `FULLTEXT` em coluna normalizada | 590 de 590 | 100% |

O curinga falha em plurais irregulares, como *refeição/refeições* e *combustível/combustíveis*. O normalizador põe em minúsculas, tira acentos, remove palavras vazias e reduz o plural (`ões` vira `ão`, `eis` vira `el`, `ais` vira `al`).

Dois ajustes foram necessários: aceitar palavras de 2 letras (`innodb-ft-min-token-size=2`), senão "ar condicionado" não acha nada, e um dicionário de exceções, como *gases/gás*. **Os 590 de 590 foram medidos no mesmo conjunto usado para ajustar as regras.** A fase 2 repete o teste com editais e consultas novos.

### Cota de chamadas

A 12 por minuto, cabem 17.280 chamadas por dia. Estimativas com os volumes acima:

| Uso | Bahia | Brasil |
|---|---|---|
| Itens dos editais atualizados | 2% da cota | 50% |
| Resultado de cada item, para preços (supondo que todos tenham resultado) | 21% | 4,3 vezes a cota |

Reler a janela de hoje a cada 30 minutos e buscar os itens custa até cerca de 1.200 chamadas por dia na Bahia, 7% da cota.

Como a API é a única fonte (decisão 6 da seção 8), o histórico de preços cresce a partir da coleta. Recuperar um ano da Bahia custaria perto de 56 dias de cota inteira. Se essa carga for feita, ela usa só a cota que sobrar.

## 3. Arquitetura

**Monólito modular**: um código, uma imagem, um banco e três processos.

```mermaid
flowchart LR
    PNCP["API do PNCP"] --> COL["coletor"]
    COL --> DB[("MySQL 8.4")]
    DB -- "outbox" --> RS["Redis Streams"]
    RS --> WK["worker"]
    WK --> DB
    WK --> MAIL["e-mail"]
    WK --> HOOK["webhooks de clientes"]
    WEB["navegador"] --> API["api"]
    API --> DB
    API <--> CACHE["Redis: cache e cotas"]
    API -- "SSE" --> WEB
```

- **`api`**: rotas HTTP e SSE. Nunca chama o PNCP.
- **`coletor`**: o único que fala com o PNCP.
- **`worker`**: publica a outbox, consome eventos, executa agendamentos e envia e-mails e webhooks.

### Módulos

| Módulo | Responsabilidade | Tabelas | Dono do dado |
|---|---|---|---|
| `coletor` | Janelas, leitura e retomada | `janelas_sync`, `execucoes_sync`, `documentos_brutos` | global |
| `catalogo` | Editais, versões, itens e busca | `orgaos`, `unidades`, `contratacoes`, `contratacao_versoes`, `itens`, `contratacao_busca` | global |
| `identidade` | Conta, organização e dois papéis | `usuarios`, `organizacoes`, `membros`, `refresh_tokens`, `chaves_api` | organização |
| `alertas` | Perfis e cruzamento com editais | `perfis`, `perfil_termos`, `perfil_regioes`, `alertas` | organização |
| `participacao` | Quadro, tarefas, certidões e lembretes | `participacoes`, `participacao_tarefas`, `certidoes`, `agendamentos` | organização |
| `notificacao` | E-mail e webhooks de saída | `notificacoes`, `webhook_destinos`, `webhook_entregas` | organização |
| `precos` | Valores homologados e resumos | `item_resultados`, `precos_mensais` | global |
| `shared` | Outbox, streams, relógio e normalizador de texto | `outbox` | — |

São 28 tabelas. O código de cada módulo fica em `src/radar/modules/<modulo>/`, com portas e adaptadores: `domain.py`, `ports.py`, `use_cases/`, `adapters/inbound/` (quem chama o módulo, como as rotas HTTP), `adapters/outbound/` (quem o módulo chama, como o MySQL), `dependencies.py` (monta os casos de uso) e `publico.py` (o que os outros módulos podem usar). `src/radar/main.py` é a entrada da `api`, e `src/radar/shared/` guarda configuração e banco. Cada módulo é criado junto com sua primeira função, e cada processo ganha seu arquivo de entrada quando existir.

**Regra de fronteira:** um módulo só usa outro pelo `publico.py` dele, nunca pelas tabelas. A exceção é `shared`, que todos usam. O `import-linter` no CI reprova o import proibido, e a [revisão de PR](revisao-de-pr.md) procura o que ele não enxerga, como SQL em tabela de outro módulo. É isso que permite separar um módulo em serviço depois, se surgir motivo.

### Stack

| Igual ao veriditi | Diferente |
|---|---|
| Python 3.12, FastAPI, Pydantic Settings | Sem `arq`: agendamentos em tabela, com `SKIP LOCKED` |
| SQLAlchemy 2 assíncrono, Alembic, MySQL 8.4 | Sem MinIO no começo: entra só se guardarmos PDFs |
| Redis Streams com outbox e DLQ | Redis também para cache e cotas |
| httpx, structlog, uv, ruff, mypy, pytest, Docker Compose | Métricas com Prometheus, Hypothesis e teste de carga |

## 4. Fluxos principais

### 4.1 Sincronização

Uma **janela** é um dia, uma UF e uma modalidade.

1. O agendador cria as janelas. A de hoje é relida a cada 30 minutos.
2. O coletor pega uma janela com `FOR UPDATE SKIP LOCKED` e grava `reservada_ate`. Se ele cair, a reserva vence e outro processo assume.
3. Ele lê a primeira página para saber o total e depois pagina da última para a primeira.
4. Cada edital só é gravado se `dataAtualizacaoGlobal` for mais nova que a do banco. Na mesma transação entram a versão, com o que mudou, e o evento na outbox.
5. A janela só é marcada como lida **depois** de todas as páginas gravadas.
6. O dia só fecha quando uma leitura completa tiver começado depois da meia-noite daquele dia.
7. Uma conferência diária compara o `totalRegistros` da API com a contagem local. Se divergir, a janela volta para a fila.

A carga inicial usa `/contratacoes/proposta` sem modalidade: 1.535 editais abertos na Bahia em 31 páginas.

**Proteções nas chamadas:** cota compartilhada no Redis, tempo limite de 30 s, novas tentativas com espera crescente e aleatória, e circuit breaker, que suspende as chamadas depois de falhas seguidas e testa com uma só antes de voltar.

### 4.2 Alerta

1. O worker recebe `edital.publicado` ou `edital.alterado`.
2. O objeto e os itens passam pelo mesmo normalizador da busca.
3. Um índice em memória, de termo para perfis, devolve os candidatos. Depois entram região, modalidade, valor e termos de exclusão.
4. O alerta é gravado com chave única de perfil, edital e versão. Reprocessar o evento não duplica.
5. O alerta guarda os termos que casaram, para a tela explicar o motivo.

No teste, o índice cruzou 708 editais com 10 mil perfis em 26 ms. Uma consulta `FULLTEXT` por perfil levaria 3,5 s. Com poucos perfis as duas servem; o índice ganha por já devolver o motivo e por ser testável sem banco.

Só geram aviso de mudança: prazo, situação, valor, itens e documentos. O endpoint `/historico` informa inclusões e retificações, algumas com justificativa, e serve para detalhar editais acompanhados.

### 4.3 Participação

Estados: `triagem`, `preparando`, `enviada`, `em_disputa`, `ganha`, `perdida` e `desistiu`. Cada linha tem um número de versão. Quem salva sobre uma versão antiga recebe `409` com o estado atual e decide o que fazer.

Lembretes são linhas em `agendamentos` com `executar_em`. Dois workers podem rodar juntos sem enviar o mesmo lembrete duas vezes.

### 4.4 Webhooks de saída

Corpo assinado com HMAC e horário, tentativas com espera crescente, desativação do destino após falhas repetidas e reenvio manual. O cliente informa a URL, então o envio precisa da mesma proteção contra SSRF que o veriditi usa na captura.

## 5. Decisões de dados

- **Dado global e dado da organização não se misturam.** Editais são públicos e não têm `organizacao_id`. Perfis, alertas, participações e webhooks têm, sempre como primeira coluna dos índices.
- **`contratacao_busca` fica separada de `contratacoes`**, só com a chave e os termos normalizados. No MySQL 8.4, [tabela particionada não aceita `FULLTEXT` nem chave estrangeira](https://dev.mysql.com/doc/refman/8.4/en/partitioning-limitations.html), então a separação deixa livre a escolha de particionar a tabela principal.
- **Chave natural:** `numeroControlePNCP` com índice único, mais uma chave interna `BIGINT`.
- **Dinheiro em `DECIMAL`**, nunca `float`.
- **Datas em UTC no banco.** A API devolve data sem fuso, como `2026-12-22T10:00:00`. A premissa é horário de Brasília; confirmar na fase 1.
- **Resumo mensal de preços** é recalculável a partir de `item_resultados`. O MySQL não tem função de mediana, então ela sai de `ROW_NUMBER()`.

## 6. Requisitos

### Funcionais

| ID | Requisito | Fase | Critério de aceite |
|---|---|---|---|
| RF01 | Sincronizar os editais da Bahia em cinco modalidades | 1 | Ler a mesma semana duas vezes deixa o mesmo total, sem duplicar |
| RF02 | Retomar depois de uma queda | 1 | Matar o coletor no meio da janela e religar chega ao mesmo estado final |
| RF03 | Guardar versões | 1 | Prazo alterado cria uma versão com o campo, o valor antigo e o novo |
| RF04 | Buscar os itens de cada edital | 1 | Edital com mais de 50 itens é salvo inteiro |
| RF05 | Conferir totais por janela | 1 | Divergência vira métrica e a janela é relida |
| RF06 | Buscar por texto e filtros | 2 | "refeição" acha "refeições"; "ar condicionado" devolve resultados |
| RF07 | Consulta pública com cache | 2 | A segunda consulta igual não vai ao MySQL; edital alterado sai do cache |
| RF08 | Conta e organização, com papéis `admin` e `membro` | 3 | Perfil de outra organização responde `404` |
| RF09 | Perfil de interesse com termos de exclusão | 3 | "gás" com exclusão de "medicinal" acha gás de cozinha e ignora gases medicinais |
| RF10 | Alerta de edital compatível | 3 | O mesmo evento duas vezes gera um alerta, que mostra os termos casados |
| RF11 | Aviso de mudança relevante | 3 | Mudança fora da lista da seção 4.2 não gera aviso |
| RF12 | Resumo diário por e-mail | 3 | Um por pessoa por dia, mesmo com dois workers |
| RF13 | Quadro de participação | 4 | Em duas edições simultâneas, a segunda recebe `409` e nada se perde |
| RF14 | Certidões com lembrete de vencimento | 4 | Um aviso 15 dias antes e outro 5 dias antes |
| RF15 | Quadro ao vivo | 4 | A mudança de uma pessoa aparece para a outra sem recarregar |
| RF16 | Webhooks de saída | 5 | Assinatura confere; destino em rede interna é recusado |
| RF17 | Chaves de API com cota | 5 | Acima da cota: `429` com `Retry-After` |
| RF18 | Histórico de preços homologados | 5 | Mediana e quartis por item e período |

### Não funcionais

| ID | Requisito | Como medir |
|---|---|---|
| RNF01 | 95% das mudanças da Bahia visíveis em até 60 minutos | Diferença entre `dataAtualizacaoGlobal` e a gravação local |
| RNF02 | No máximo 12 chamadas por minuto ao PNCP, somando os processos | Métrica de chamadas |
| RNF03 | Busca com p95 abaixo de 200 ms, com 100 mil editais e 50 pessoas simultâneas | Teste de carga |
| RNF04 | Queda do PNCP não derruba a busca nem o quadro | Teste com o PNCP simulado fora do ar |
| RNF05 | Nenhum CPF gravado em claro, nem no JSON de `documentos_brutos` | Teste no coletor de resultados |
| RNF06 | Nenhum dado de uma organização aparece para outra | Teste automático em todas as rotas |

As metas do RNF01 e do RNF03 são ponto de partida. Ajuste depois da primeira medição.

## 7. Fases

Cada fase termina com algo que roda e com um critério objetivo. **A primeira versão utilizável é o fim da fase 3.**

| Fase | Entrega | Pronta quando |
|---|---|---|
| **0. Fundação** | Repositório, Compose, CI, uma rota de saúde e uma migração | O CI passa com lint, tipos, testes e regra de fronteira |
| **1. Coletor e catálogo** | RF01 a RF05 | Uma semana da Bahia sincronizada duas vezes, com queda forçada no meio, bate com o total da API |
| **2. Busca pública** | RF06, RF07 e publicação na internet | O teste de busca acha ao menos 95% em editais e consultas não usados no ajuste |
| **3. Perfis e alertas** | RF08 a RF12 | Uma pessoa real recebe alertas por uma semana e diz quais serviram |
| **4. Participação** | RF13 a RF15 | Edição simultânea e lembrete com dois workers passam nos testes |
| **5. Integrações e preços** | RF16 a RF18 | Um sistema externo recebe o webhook e valida a assinatura |
| **6. Operação** | Painel de métricas e teste de carga | RNF01 a RNF04 medidos e registrados |

As métricas do coletor nascem na fase 1. A fase 6 junta tudo em um painel e testa os limites.

### Testes

- **Regras puras** (normalizador, cruzamento, diferença entre versões, circuit breaker): sem banco, com Hypothesis. Exemplo de propriedade: normalizar duas vezes dá o mesmo resultado que normalizar uma. **O normalizador do teste da seção 2 ainda viola essa regra em 78 dos 708 editais:** "bens" vira "bem", que estava entre as palavras vazias, e por isso uma busca por "bem" ficaria sem termos. É o primeiro caso de teste da fase 2.
- **MySQL e Redis reais**, com marcadores como no veriditi: `FULLTEXT`, `SKIP LOCKED`, window functions e cota. O SQLite não cobre esses casos.
- **Contrato com o PNCP:** respostas reais gravadas rodam no CI. Um teste noturno, fora do CI, confere se a API ainda se comporta como na seção 2.

## 8. Decisões e premissas

### Decisões

Esta tabela é o registro das decisões do projeto. Quem muda uma delas atualiza a linha no mesmo PR.

| # | Decisão | Alternativa descartada | Motivo |
|---|---|---|---|
| 1 | Monólito modular com três processos | Um serviço por módulo, como no veriditi | Projeto de uma pessoa; menos rede e publicação mais simples |
| 2 | Sincronizar por janela, da última página para a primeira | Paginar para frente | Medição 4 |
| 3 | `FULLTEXT` em texto normalizado | Elasticsearch ou busca semântica | O MySQL bastou no teste e não adiciona um servidor |
| 4 | Cruzar perfis com índice em memória | Uma consulta por perfil | Devolve o motivo do alerta e testa sem banco |
| 5 | Agendamentos em tabela do MySQL | `arq` | Medição 11; a outbox já usa a mesma técnica |
| 6 | API do PNCP como única fonte | Arquivos do [Compras.gov.br](https://repositorio.dados.gov.br/seges/comprasgov/pncp/LEIAME.md), [Base dos Dados](https://basedosdados.org/dataset/81d89c04-120e-4b7d-aae0-41428f199811) e [painel do PNCP](https://www.gov.br/pncp/pt-br/acesso-a-informacao/painel-pncp-em-numeros/exportar-dados) | Só ela está completa e em dia. De 956 editais da Bahia em uma semana, o Compras.gov.br tinha 109; a cópia gratuita da Base dos Dados para em 24/03/2026; o painel não exporta objeto, prazo nem itens |

### Premissas que você pode mudar

1. **Uma pessoa desenvolvendo.** Com equipe, separar o `coletor` em serviço passa a fazer sentido.
2. **Só Bahia.** Trocar ou somar UFs é configuração, dentro da cota.
3. **Back-end primeiro.** Na fase 2, páginas simples em Jinja2. Uma web em Next.js pode vir depois, sobre a mesma API.
4. **Identidade mínima.** Cadastro, login e dois papéis, sem MFA: esse tema já foi estudado no veriditi.
5. **Nome provisório.**

## 9. Riscos

| Risco | Resposta |
|---|---|
| A API muda ou fica instável | JSON bruto guardado permite reprocessar; teste noturno avisa; circuit breaker isola |
| Dado pessoal de fornecedor pessoa física nos resultados | O coletor guarda só pessoa jurídica ou mascara o CPF (RNF05) |
| Escopo maior que o tempo disponível | Parar na fase 3 já entrega um produto completo |
| Já existem soluções pagas e gratuitas | Vale como estudo; para uso real, focar em um setor da Bahia |
| Alertas demais, que ninguém lê | Registrar "serviu" ou "não serviu" desde a fase 3 e medir a proporção |
| Reaproveitar código do veriditi | Há outros autores e não há licença: combinar com a equipe antes ou reescrever |
