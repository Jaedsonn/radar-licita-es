---
name: revisar-pr
description: Revisa um pull request do Radar com um agente por frente (arquitetura, dados, segurança, requisitos e qualidade), confere cada achado e monta o relatório. Use quando pedirem para revisar, avaliar ou conferir um PR deste projeto, com ou sem o número.
argument-hint: "[número do PR]"
---

# Revisar PR

PR pedido: $ARGUMENTS

Você conduz a revisão. Os agentes procuram os problemas, o script aplica as regras fixas e a pessoa decide o merge. Passe o trabalho de um para o outro sem mudar o conteúdo, porque um achado cortado ou suavizado no caminho ninguém fica sabendo que existiu.

Nos passos, `revisao.py` é `python3 "${CLAUDE_SKILL_DIR}/revisao.py"`. Use o número do PR no lugar de `N`. Se a pessoa não disse o número, omita: o script usa o PR da branch atual.

Grave as respostas dos agentes com a ferramenta `Write`. Pelo terminal, as aspas e crases do texto são barradas ou se perdem.

## 1. Preparar

Rode `revisao.py preparar N`. Ele confere se dá para revisar, separa o diff e diz a pasta, as frentes e os avisos.

Se ele recusar, mostre o motivo e pare. Uma revisão feita sobre o código errado é pior do que nenhuma.

## 2. Revisar

Chame, em uma só mensagem, um agente `revisor-<frente>` para cada frente listada. O pedido é só este:

> Revise o PR preparado em `<pasta>`.

Não some a sua opinião ao pedido: o valor está em cada um olhar sem influência. Espere todos terminarem.

Grave a resposta de cada um, como veio, em `<pasta>/achados/<frente>.json`. Se um agente falhar, não crie o arquivo dele, e a frente aparece no relatório como não revisada.

## 3. Juntar

Rode `revisao.py juntar N`. Ele confere os campos, acha a linha de cada trecho, dá a gravidade de cada regra e separa em lotes o que precisa de verificação.

Se ele recusar uma resposta, mande o erro ao mesmo agente e grave a nova. Se falhar de novo, apague o arquivo dessa frente e siga.

## 4. Verificar

Para cada lote listado, chame um agente `verificador`, todos na mesma mensagem:

> Verifique os achados de `<lote>`. O PR está preparado em `<pasta>`.

Grave cada resposta, como veio, em `<pasta>/vereditos/`, com o mesmo nome do lote.

## 5. Mostrar

Rode `revisao.py relatorio N` e copie a saída inteira na sua mensagem, sem resumir. A pessoa não vê o resultado dos comandos, então "o relatório acima" não existe para ela. Se discordar de um achado, diga depois do relatório, como opinião sua.

## 6. Publicar

Pergunte se pode publicar a revisão no PR. Os comentários saem com o nome da pessoa e qualquer um pode ler, então espere um sim. Com ele, rode `revisao.py publicar N`.

Durante a revisão, não corrija o código, não aprove o PR e não faça merge. A correção vem depois, se a pessoa pedir, em commit novo. Aí basta rodar `/revisar-pr` outra vez: ele olha só o que mudou desde a última revisão publicada.
