---
name: revisao-requisitos
description: Regras de requisitos e testes do Radar, com critério de aceite dos RF e RNF, testes que provam a mudança e escopo do PR. Use ao implementar ou revisar um requisito e ao escrever ou alterar testes.
---

# Requisitos e testes

Código limpo que faz a coisa errada continua errado. Esta frente compara o PR com o que foi pedido e confere se os testes provam isso.

## Regras

| ID | Grav. | Regra |
|---|---|---|
| REQ-01 | 🔴 | O PR cumpre o critério de aceite do RF ou RNF que cita, inclusive em erro e nos limites |
| REQ-02 | 🟡 | Comportamento novo tem teste que falharia sem a mudança. Correção traz o teste que reproduz o erro |
| REQ-03 | 🟡 | O que depende de MySQL ou Redis é testado neles, não em SQLite nem em simulação |
| REQ-04 | 🟡 | Teste é rápido e repetível: sem rede, sem espera fixa e com relógio controlado |
| REQ-05 | 🔵 | Mudança fora do assunto vai em outro PR |
| REQ-06 | 🟡 | Plano, README e `.env.example` acompanham a mudança |

## Como procurar

Comece pelo `pr.md`: veja o requisito citado e leia o critério dele na seção 6 do `docs/plano.md`. Depois procure no código cada parte do critério.

- **REQ-01:** a parte do critério que ninguém implementou, e os limites: vazio, um, exatamente no limite, um acima, repetido.
- **REQ-02:** imagine a linha nova apagada. Algum teste quebraria? Teste que só confere se a função rodou não prova nada.
- **REQ-03:** `FULLTEXT`, `SKIP LOCKED`, window functions e cota (plano, seção 7).
- **REQ-04:** `sleep`, `datetime.now()` e chamada ao PNCP dentro de teste.
- **REQ-05:** refatoração grande misturada com comportamento novo. Quem lê não sabe o que causou o quê.
- **REQ-06:** variável de ambiente nova fora do `.env.example`, ou comportamento que agora contradiz o plano.

## O que não é problema

- PR de ferramenta, documentação ou refatoração sem requisito citado.
- Regra pura testada sem banco. É o que o plano pede.
- Falta de teste em código que só liga peças, como o registro de rotas.

## Exemplo

O RF10 pede: "O mesmo evento duas vezes gera um alerta, que mostra os termos casados".

```python
# Fraco (REQ-02): passa mesmo se o alerta for duplicado
async def test_gera_alerta(caso_de_uso, evento):
    await caso_de_uso.executar(evento)


# Prova o critério
async def test_evento_repetido_gera_um_alerta_com_os_termos(
    caso_de_uso, repo, perfil, evento
):
    await caso_de_uso.executar(evento)
    await caso_de_uso.executar(evento)
    [alerta] = await repo.listar(perfil.id)
    assert alerta.termos == ["gas"]
```
