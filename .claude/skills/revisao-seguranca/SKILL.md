---
name: revisao-seguranca
description: Regras de segurança do Radar, com isolamento entre organizações, CPF, segredos, webhooks, texto de fora e permissão de rotas. Use ao escrever ou revisar rotas, consultas, templates, webhooks, login, dependências e GitHub Actions.
---

# Segurança

O Radar guarda dados de várias empresas no mesmo banco, mostra texto que veio de fora e chama endereços escolhidos pelo cliente. Um erro aqui passa nos testes comuns, e quem o encontra é outra pessoa.

## Regras

| ID | Grav. | Regra |
|---|---|---|
| SEG-01 | 🔴 | Dado de organização é filtrado pelo `organizacao_id` da sessão, nunca do corpo ou da URL. Recurso de outra organização responde `404` |
| SEG-02 | 🔴 | CPF nunca é gravado em claro: nem em coluna, log, dado de teste ou JSON bruto |
| SEG-03 | 🔴 | Webhook de saída assina corpo e horário, e recusa destino em rede interna |
| SEG-04 | 🔴 | Senha, refresh token e chave de API são guardados só como hash. Segredo não aparece em código, log nem resposta |
| SEG-05 | 🔴 | Texto de fora, inclusive do PNCP, não vira SQL, HTML nem comando sem tratamento |
| SEG-06 | 🔴 | Rota nova declara quem pode usá-la: pública, `membro` ou `admin` |
| SEG-07 | 🟡 | Dependência ou ação do GitHub nova tem motivo no PR e versão fixada |

## Como procurar

Siga o valor até a origem. O que importa é de onde ele veio, não o nome da variável.

- **SEG-01:** cada consulta em tabela de organização (`perfis`, `alertas`, `participacoes`, `webhook_destinos` e outras). O filtro precisa estar na própria consulta. Responder `403` também falha, porque confirma que o recurso existe.
- **SEG-02:** o resultado de um item pode trazer CPF de fornecedor pessoa física. Confira a coluna, o log, `documentos_brutos`, que guarda o JSON inteiro, e as respostas gravadas para teste.
- **SEG-03:** endereço conferido só no cadastro. O DNS pode mudar depois, então a checagem vale no envio e após cada redirecionamento.
- **SEG-04:** segredo em mensagem de erro ou em log de requisição, e comparação com `==` no lugar de `hmac.compare_digest`.
- **SEG-05:** `text()` com f-string, mesmo quando o texto foi montado antes em outra variável. Em template, `|safe` ou `Markup` com dado de edital.
- **SEG-06:** rota sem dependência de sessão e sem nada que diga que ela é pública de propósito.
- **SEG-07:** `uses: acao@main`, ou pacote novo no `pyproject.toml` sem explicação no PR.

## O que não é problema

- Edital sem `organizacao_id`: é dado público.
- CNPJ em claro.
- Senha ou chave de mentira em teste, quando dá para ver que é de mentira.

## Exemplo

```python
# Errado (SEG-01): quem chama escolhe a organização
@router.get("/alertas")
async def listar(organizacao_id: int, repo: Repo): ...


# Certo: a organização vem da sessão
@router.get("/alertas")
async def listar(membro: MembroAtual, repo: Repo):
    return await repo.listar(membro.organizacao_id)
```
