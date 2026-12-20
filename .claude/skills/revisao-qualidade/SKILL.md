---
name: revisao-qualidade
description: Clean Code no Radar, com nomes, funções, duplicação, erros, abstrações e comentários. Use ao escrever, refatorar ou revisar código Python deste projeto.
---

# Qualidade (Clean Code)

Seguimos o *Clean Code* (Robert C. Martin, 2008) com um objetivo: a próxima pessoa entende e muda o código sem medo. Os códigos entre parênteses são do capítulo 17 do livro.

## Regras

| ID | Grav. | Regra |
|---|---|---|
| QUA-01 | 🔵 | O nome diz a intenção e usa o vocabulário do projeto (N1, N3, N4, N7, G20) |
| QUA-02 | 🟡 | A função faz uma coisa, em um nível de abstração (G30, G34) |
| QUA-03 | 🟡 | Cada regra de negócio existe em um lugar só (G5) |
| QUA-04 | 🟡 | Falha vira exceção do domínio. `None` não significa erro (cap. 7) |
| QUA-05 | 🔵 | Nada de camada, opção ou classe para um uso que ainda não existe (cap. 12) |
| QUA-06 | 🔵 | Comentário explica o motivo, não repete o código (C2, C3) |

**Vocabulário:** o domínio fica em português, sem acento, como no PNCP e no plano (`contratacao`, `janela`, `orgao`). Termo técnico fica em inglês (`repository`, `outbox`, `use_case`).

## Onde não seguimos o livro ao pé da letra

- **Tamanho de função.** Não há limite de linhas. Valem a complexidade, que o CI mede, e um só nível de abstração. Função picada demais também atrapalha a leitura.
- **Comentário.** O que explica um motivo é bem-vindo. Ler as páginas de trás para a frente, por exemplo, parece erro para quem não conhece o PNCP.
- **Interface.** O livro usa Java. Aqui, `Protocol` só em `ports.py`.

## Como procurar

- **QUA-01:** `dados`, `info`, `aux`, `processar`. Função com nome de consulta que também grava.
- **QUA-02:** SQL e regra de negócio no mesmo corpo. Blocos separados por comentários como `# valida` e `# salva` costumam ser funções escondidas.
- **QUA-03:** a mesma conta, lista de situações ou conversão em dois arquivos. Duas linhas parecidas que mudam por motivos diferentes não são duplicação.
- **QUA-04:** `return None` ou `return False` no caminho de erro, ou `except` que troca a falha por um valor vazio. Quem chama não sabe se "não existe" ou "quebrou".
- **QUA-05:** parâmetro que ninguém passa, classe base com uma filha só, configuração sem uso.
- **QUA-06:** comentário que descreve a linha, ou que ficou falso depois da mudança.

## O que não é problema

- `buscar_edital()` devolver `None` quando o edital não existe, com o tipo `Edital | None`. Ausência não é falha.
- Função longa que só lista passos no mesmo nível.
- Repetição pequena em teste, quando deixa cada caso legível sozinho.

## Exemplo

```python
# Errado (QUA-04): a busca parou de funcionar e a tela mostra "nenhum edital"
try:
    return await cliente.buscar(termos)
except httpx.HTTPError:
    return []

# Certo: quem chama decide o que fazer com a falha
try:
    return await cliente.buscar(termos)
except httpx.HTTPError as erro:
    raise BuscaIndisponivel(termos) from erro
```
