---
name: revisao-dados
description: Regras de dados e confiabilidade do Radar, com transação, concorrência, repetição, sincronização com o PNCP, consultas e migrações. Use ao escrever ou revisar adaptadores, casos de uso, tabelas, migrações e chamadas externas.
---

# Dados e confiabilidade

O Radar copia dados de uma API instável, com processos que podem cair no meio e rodar em dobro. As regras evitam três estragos que ninguém percebe na hora: dado perdido, dado duplicado e dado velho por cima do novo.

## Regras

| ID | Grav. | Regra |
|---|---|---|
| DAD-01 | 🔴 | Dado, versão e evento da outbox são gravados na mesma transação |
| DAD-02 | 🔴 | Um edital só é substituído por `dataAtualizacaoGlobal` mais nova, e a comparação acontece na própria escrita |
| DAD-03 | 🔴 | A janela é lida da última página para a primeira e só fecha depois de todas gravadas |
| DAD-04 | 🔴 | Trabalho que dois processos podem pegar é reservado com `FOR UPDATE SKIP LOCKED` e prazo de validade |
| DAD-05 | 🔴 | Evento ou tentativa repetida não repete o efeito, e quem garante é uma chave única no banco |
| DAD-06 | 🔴 | Edição simultânea confere a versão na própria escrita e responde `409` |
| DAD-07 | 🟡 | Chamada externa tem tempo limite e só repete erro temporário, com espera crescente. A do PNCP respeita a cota |
| DAD-08 | 🟡 | Consulta tem limite e usa índice, sem uma consulta por item |
| DAD-09 | 🟡 | Dinheiro é `DECIMAL`, e data é gravada em UTC |
| DAD-10 | 🟡 | Migração já aplicada não muda, e a nova funciona com a tabela cheia |

## Como procurar

Duas perguntas acham quase tudo: "se o processo cair entre estas duas linhas, o que fica?" e "se dois processos passarem aqui juntos, o que acontece?".

- **DAD-01:** dois `commit()` no mesmo caminho, ou evento publicado antes do `commit`.
- **DAD-02:** `SELECT` para comparar e `UPDATE` depois, sem trava. Cuidado também com `dataAtualizacao`, que pode ser meses mais antiga (plano, medição 3).
- **DAD-03:** laço da página 1 até a última. Um edital alterado vai para o fim da lista e puxa os outros, então ler para a frente pula registros (plano, medição 4).
- **DAD-04:** reserva sem prazo. Se o processo cair, o trabalho fica preso para sempre.
- **DAD-05:** `if not existe: inserir`. Dois processos passam juntos pelo `if`. Procure a chave única na migração.
- **DAD-06:** `UPDATE` sem a versão no `WHERE`, ou sem conferir se alguma linha mudou.
- **DAD-07:** repetir erro 4xx que não seja 429. No PNCP, 429 espera ao menos 1 minuto e continua da mesma página, 204 é lista vazia, e o teto é de 12 chamadas por minuto somando os processos.
- **DAD-08:** consulta dentro de laço, lista sem `LIMIT`, índice de tabela da organização que não começa por `organizacao_id`.
- **DAD-09:** `float` em valor, `datetime.now()` sem fuso, data do PNCP gravada sem converter. Ela chega sem fuso, e a premissa é horário de Brasília.
- **DAD-10:** edição de migração que já está em `develop`, ou coluna obrigatória nova sem valor para as linhas antigas.

## O que não é problema

- Ler sem transação, quando nada é gravado a partir da leitura.
- Gravar à parte um resumo que dá para recalcular, como `precos_mensais`.
- Limpar o cache depois do `commit`.

## Exemplo

```python
# Errado (DAD-02): outra leitura pode gravar entre as duas linhas
if novo.atualizada_em > await repo.atualizada_em(novo.numero):
    await repo.salvar(novo)

# Certo: o banco compara e grava em um passo só
resultado = await sessao.execute(
    update(contratacoes)
    .where(
        contratacoes.c.numero == novo.numero,
        contratacoes.c.atualizada_em < novo.atualizada_em,
    )
    .values(objeto=novo.objeto, atualizada_em=novo.atualizada_em)
)
```
