"""Parte fixa da revisão de PR: travas, escolha das frentes, gravidade, limites e publicação.

O que depende de julgamento fica com os agentes. O que precisa sair igual toda vez fica aqui.

Uso: python3 revisao.py preparar|juntar|relatorio|publicar [número do PR]
"""

from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

RAIZ = Path(__file__).resolve().parents[3]
STATUS = "revisao"
TEMPO_LIMITE_SEGUNDOS = 60

GRAVIDADES = {"🔴": "bug", "🟡": "risco", "❓": "dúvida", "🔵": "nit"}
PRECISAM_DE_VERIFICACAO = ("🔴", "🟡")
ACHADOS_POR_VERIFICADOR = 6
MAXIMO_DE_NITS = 5
ALVO_DE_LINHAS = 400

# Cada frente só roda quando o PR muda algum arquivo que ela sabe julgar.
COMPOSE = r"compose[^/]*\.ya?ml$"
FRENTES = {
    "arquitetura": rf"^src/.+\.py$|^migrations/|^pyproject\.toml$|{COMPOSE}",
    "dados": rf"^src/.+/(adapters|use_cases|coletor|shared)/|^migrations/|{COMPOSE}",
    "seguranca": r"^(src|migrations|\.github)/|^tests/.+\.json$|^\.env\.example$"
    rf"|^(uv\.lock|pyproject\.toml)$|Dockerfile|{COMPOSE}",
    "requisitos": r"\.py$",
    "qualidade": r"\.py$",
}

# Um PR que muda isto mexe no que decide se ele mesmo passa.
REGRAS_DO_PR = (".claude/", ".github/")

LINHA_DE_REGRA = re.compile(r"^\| ([A-Z]{3}-\d{2}) \| (🔴|🟡|🔵) \|", re.MULTILINE)
CODIGO_OU_MENCAO = re.compile(r"(`[^`]*`)|@(?=\w)")
CAMPOS_DO_ACHADO = {
    "regra": str,
    "arquivo": str,
    "trecho": str,
    "problema": str,
    "quando": str,
    "correcao": str,
}
RESULTADOS = ("confirmado", "derrubado", "incerto")

CAMPOS_DO_PR = "number,title,body,state,isCrossRepository,baseRefName,headRefName,headRefOid,statusCheckRollup"
COMMITS_REVISADOS = """
query($owner: String!, $name: String!, $pr: Int!) {
  repository(owner: $owner, name: $name) {
    pullRequest(number: $pr) {
      commits(last: 100) { nodes { commit { oid status { context(name: "revisao") { state } } } } }
    }
  }
}
"""

Dados = dict[str, Any]


class Recusa(Exception):
    """A revisão não pode seguir. A mensagem diz por quê e o que fazer."""


# --- Git, GitHub e arquivos ---------------------------------------------------------------


def executar(*comando: str, entrada: str | None = None) -> str:
    nome = " ".join(comando[:3])
    try:
        saida = subprocess.run(
            comando,
            cwd=RAIZ,
            input=entrada,
            capture_output=True,
            encoding="utf-8",
            errors="replace",  # o diff pode trazer arquivo em outra codificação
            timeout=TEMPO_LIMITE_SEGUNDOS,
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as erro:
        raise Recusa(f"`{nome}` não rodou: {erro}") from erro
    if saida.returncode != 0:
        raise Recusa(f"`{nome}` falhou: {saida.stderr.strip()}")
    return saida.stdout


def git(*argumentos: str) -> str:
    return executar("git", "-c", "core.quotepath=off", *argumentos).strip()


def consultar_pr(referencia: str | None) -> Dados:
    alvo = [referencia] if referencia else []
    pr: Dados = json.loads(executar("gh", "pr", "view", *alvo, "--json", CAMPOS_DO_PR))
    return pr


def enviar(caminho: str, dados: Dados) -> str:
    endereco = f"repos/{{owner}}/{{repo}}/{caminho}"
    return executar(
        "gh",
        "api",
        endereco,
        "--method",
        "POST",
        "--input",
        "-",
        entrada=json.dumps(dados),
    )


def gravar(arquivo: Path, dados: Any) -> None:
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text(
        json.dumps(dados, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def ler(arquivo: Path, se_faltar: str) -> Any:
    if not arquivo.exists():
        raise Recusa(se_faltar)
    return json.loads(arquivo.read_text(encoding="utf-8"))


def ler_resposta(arquivo: Path) -> Dados:
    """Agentes às vezes cercam o JSON de texto ou crases: vale da primeira à última chave."""
    texto = arquivo.read_text(encoding="utf-8")
    try:
        resposta: Dados = json.loads(texto[texto.index("{") : texto.rindex("}") + 1])
    except ValueError as erro:
        raise Recusa(f"`{arquivo.name}` não tem um JSON válido: {erro}") from erro
    return resposta


def ler_lista(arquivo: Path, nome: str) -> list[Dados]:
    itens = ler_resposta(arquivo).get(nome)
    if not isinstance(itens, list) or not all(isinstance(item, dict) for item in itens):
        raise Recusa(f"`{arquivo.name}` não tem a lista `{nome}` no formato pedido")
    return [
        {campo: sem_escape(valor) for campo, valor in item.items()} for item in itens
    ]


def sem_escape(valor: Any) -> Any:
    """A resposta do agente pode chegar a quem conduz com `<` trocado por `&lt;`."""
    return html.unescape(valor) if isinstance(valor, str) else valor


def pasta_do_pr(numero: int) -> Path:
    return RAIZ / ".revisao" / f"pr-{numero}"


def abrir(referencia: str | None) -> tuple[Path, Dados]:
    digitado = (referencia or "").lstrip("#")
    numero = int(digitado) if digitado.isdigit() else consultar_pr(referencia)["number"]
    pasta = pasta_do_pr(numero)
    return pasta, ler(
        pasta / "estado.json", f"o PR {numero} não foi preparado: rode `preparar`"
    )


# --- Preparar -----------------------------------------------------------------------------


def preparar(referencia: str | None) -> None:
    pr = consultar_pr(referencia)
    impedimentos = listar_impedimentos(
        pr,
        commit_local=git("rev-parse", "HEAD"),
        mudancas_locais=git("status", "--porcelain", "--untracked-files=no"),
    )
    if impedimentos:
        raise Recusa(
            "\n- ".join(
                [f"o PR {pr['number']} não pode ser revisado agora:", *impedimentos]
            )
        )

    inicio = inicio_do_diff(pr)
    arquivos = git("diff", "--name-only", f"{inicio}..HEAD").splitlines()
    estado = {
        "pr": pr["number"],
        "commit": pr["headRefOid"],
        "arquivos": arquivos,
        "frentes": escolher_frentes(pr, arquivos),
        "avisos": listar_avisos(pr, arquivos, contar_linhas(inicio)),
    }

    pasta = criar_pasta(pr["number"])
    gravar(pasta / "estado.json", estado)
    (pasta / "pr.md").write_text(descrever_pr(pr, inicio, arquivos), encoding="utf-8")
    (pasta / "diff.patch").write_text(ler_diff(inicio), encoding="utf-8")

    print(f"PR {pr['number']} preparado.")
    print(f"Pasta: {pasta.relative_to(RAIZ)}")
    print(
        f"Frentes: {', '.join(estado['frentes']) or 'nenhuma, os arquivos não pedem revisão'}"
    )
    for aviso in estado["avisos"]:
        print(f"Aviso: {aviso}")


def listar_impedimentos(
    pr: Dados, commit_local: str, mudancas_locais: str
) -> list[str]:
    reprovados = [
        nome_do_check(check) for check in checks_do_ci(pr) if not passou(check)
    ]
    return os_que_valem(
        [
            (pr["state"] != "OPEN", "ele não está aberto"),
            (
                pr["isCrossRepository"],
                "ele vem de um fork, e os agentes leem arquivos desta máquina",
            ),
            (
                pr["headRefOid"] != commit_local,
                "a pasta não está no último commit dele. Envie o que falta ou rode "
                f"`gh pr checkout {pr['number']}`",
            ),
            (
                bool(mudancas_locais),
                "há mudanças sem commit, que os agentes leriam como parte dele",
            ),
            (bool(reprovados), f"o CI não passou: {', '.join(reprovados)}"),
        ]
    )


def listar_avisos(pr: Dados, arquivos: list[str], linhas: int) -> list[str]:
    return os_que_valem(
        [
            (
                linhas > ALVO_DE_LINHAS,
                f"são {linhas} linhas alteradas, acima do alvo de {ALVO_DE_LINHAS}",
            ),
            (
                any(arquivo.startswith(REGRAS_DO_PR) for arquivo in arquivos),
                "o PR muda as próprias regras da revisão ou do CI",
            ),
            (not checks_do_ci(pr), "nenhum check de CI rodou"),
        ]
    )


def os_que_valem(situacoes: list[tuple[bool, str]]) -> list[str]:
    return [texto for vale, texto in situacoes if vale]


def nome_do_check(check: Dados) -> str:
    return check.get("name") or check.get("context") or "check sem nome"


def checks_do_ci(pr: Dados) -> list[Dados]:
    """Só o último resultado de cada check: rodar de novo no mesmo commit mantém o antigo."""
    por_inicio = sorted(
        pr["statusCheckRollup"], key=lambda check: check.get("startedAt") or ""
    )
    ultimos = {
        (check.get("workflowName"), nome_do_check(check)): check for check in por_inicio
    }
    return [check for check in ultimos.values() if nome_do_check(check) != STATUS]


def passou(check: Dados) -> bool:
    return (check.get("conclusion") or check.get("state")) in {
        "SUCCESS",
        "NEUTRAL",
        "SKIPPED",
    }


def e_volta_para_develop(pr: Dados) -> bool:
    return (pr["headRefName"], pr["baseRefName"]) == ("main", "develop")


def escolher_frentes(pr: Dados, arquivos: list[str]) -> list[str]:
    if e_volta_para_develop(pr):  # tudo o que vem de main já foi revisado
        return []
    return [
        frente
        for frente, padrao in FRENTES.items()
        if any(re.search(padrao, arquivo) for arquivo in arquivos)
    ]


def inicio_do_diff(pr: Dados) -> str:
    """Parte do último commit revisado, para não repetir comentário já feito.

    Na primeira vez, parte de onde a branch nasceu. Também quando ela recebeu um merge depois da
    última revisão, porque o merge traz o trabalho de outros PRs.
    """
    revisado = ultimo_commit_revisado(pr["number"])
    if revisado == pr["headRefOid"]:
        raise Recusa(f"o PR {pr['number']} já foi revisado neste commit")
    if revisado and not git("rev-list", "--merges", f"{revisado}..HEAD"):
        return revisado
    # A branch de release nasce de develop, e o que veio de lá já foi revisado.
    origem = (
        "develop" if pr["headRefName"].startswith("release/") else pr["baseRefName"]
    )
    git("fetch", "--quiet", "origin", origem)
    return git("merge-base", f"origin/{origem}", "HEAD")


def ler_diff(inicio: str) -> str:
    """Sempre no mesmo formato, seja qual for a configuração do git de quem roda."""
    formato = ("--no-color", "--no-ext-diff", "--src-prefix=a/", "--dst-prefix=b/")
    return git("diff", *formato, f"{inicio}..HEAD") + "\n"


def contar_linhas(inicio: str) -> int:
    contagem = git(
        "diff", "--numstat", f"{inicio}..HEAD", "--", ".", ":(exclude)*.lock"
    )
    pares = re.findall(r"^(\d+)\t(\d+)\t", contagem, re.MULTILINE)
    return sum(int(novas) + int(removidas) for novas, removidas in pares)


def ultimo_commit_revisado(numero: int) -> str | None:
    resposta = executar(
        "gh", "api", "graphql",
        "-F", "owner={owner}", "-F", "name={repo}", "-F", f"pr={numero}",
        "-f", f"query={COMMITS_REVISADOS}",
    )  # fmt: skip
    nos = json.loads(resposta)["data"]["repository"]["pullRequest"]["commits"]["nodes"]
    revisados = [no["commit"]["oid"] for no in nos if tem_revisao(no["commit"])]
    return revisados[-1] if revisados else None


def tem_revisao(commit: Dados) -> bool:
    contexto = (commit["status"] or {}).get("context") or {}
    return contexto.get("state") == "SUCCESS"


def criar_pasta(numero: int) -> Path:
    pasta = pasta_do_pr(numero)
    shutil.rmtree(pasta, ignore_errors=True)
    for nome in ("achados", "vereditos"):
        (pasta / nome).mkdir(parents=True)
    (pasta.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    return pasta


def descrever_pr(pr: Dados, inicio: str, arquivos: list[str]) -> str:
    lista = "\n".join(f"- `{arquivo}`" for arquivo in arquivos)
    return f"""# PR {pr["number"]}: {pr["title"]}

- Branch: `{pr["headRefName"]}` para `{pr["baseRefName"]}`
- Commits nesta revisão: `{inicio[:7]}..{pr["headRefOid"][:7]}`

## Arquivos alterados

{lista}

## Descrição escrita por quem abriu o PR

{pr["body"] or "Sem descrição."}
"""


# --- Juntar -------------------------------------------------------------------------------


def juntar(referencia: str | None) -> None:
    pasta, estado = abrir(referencia)
    for nome in ("verificar", "vereditos"):  # de uma rodada anterior, já não valem
        shutil.rmtree(pasta / nome, ignore_errors=True)
        (pasta / nome).mkdir()

    achados = reunir_achados(pasta, estado)
    gravar(pasta / "achados.json", achados)

    a_verificar = [a for a in achados if a["gravidade"] in PRECISAM_DE_VERIFICACAO]
    print(f"Achados: {len(achados)}, sendo {len(a_verificar)} a verificar.")
    for inicio in range(0, len(a_verificar), ACHADOS_POR_VERIFICADOR):
        lote = pasta / "verificar" / f"{inicio // ACHADOS_POR_VERIFICADOR + 1}.json"
        gravar(lote, a_verificar[inicio : inicio + ACHADOS_POR_VERIFICADOR])
        print(f"Lote: {lote.relative_to(RAIZ)}")


def reunir_achados(pasta: Path, estado: Dados) -> list[Dados]:
    no_diff = linhas_do_diff((pasta / "diff.patch").read_text(encoding="utf-8"))
    unicos: dict[tuple[str, str, int], Dados] = {}
    for frente in estado["frentes"]:
        arquivo = pasta / "achados" / f"{frente}.json"
        if arquivo.exists():
            for achado in ler_achados(arquivo, frente, estado["arquivos"], no_diff):
                unicos.setdefault(
                    (achado["regra"], achado["arquivo"], achado["linha"]), achado
                )
    ordem = list(GRAVIDADES)
    em_ordem = sorted(
        unicos.values(), key=lambda achado: ordem.index(achado["gravidade"])
    )
    return [
        {"id": posicao, **achado} for posicao, achado in enumerate(em_ordem, start=1)
    ]


def ler_achados(
    arquivo: Path, frente: str, arquivos_do_pr: list[str], no_diff: dict[str, list[int]]
) -> list[Dados]:
    """A gravidade vem da tabela da skill, para o agente não decidir caso a caso."""
    gravidades = gravidades_da_frente(frente)
    achados = []
    for achado in ler_lista(arquivo, "achados"):
        if defeito := defeito_do_achado(achado, gravidades, arquivos_do_pr):
            raise Recusa(f"`{arquivo.name}`: {defeito}")
        achados.append(
            {
                "frente": frente,
                "gravidade": gravidades[achado["regra"]],
                "linha": localizar(achado, no_diff.get(achado["arquivo"], [])),
                **{campo: achado[campo] for campo in CAMPOS_DO_ACHADO},
            }
        )
    return achados


def localizar(achado: Dados, no_diff: list[int]) -> int:
    """O número da linha sai daqui, porque o agente copia bem e conta mal.

    Só vale linha do diff, mudada pelo PR ou vizinha de uma. Código antigo não é assunto dele.
    """
    procurado = [simplificar(linha) for linha in achado["trecho"].strip().splitlines()]
    linhas = [simplificar(linha) for linha in ler_linhas(RAIZ / achado["arquivo"])]
    encontradas = [
        inicio + 1
        for inicio in range(len(linhas) - len(procurado) + 1)
        if all(parte in linhas[inicio + n] for n, parte in enumerate(procurado))
    ]
    citacao = f"o trecho do {achado['regra']} não está"
    if not encontradas:
        raise Recusa(
            f"{citacao} em `{achado['arquivo']}`. Copie a linha como ela é: {achado['trecho']}"
        )
    if not (do_pr := [linha for linha in encontradas if linha in no_diff]):
        raise Recusa(
            f"{citacao} no diff. Se o problema é antigo, tire o achado. Se foi o PR que o "
            f"causou, cite a linha que ele mudou: {achado['trecho']}"
        )
    return do_pr[0]


def simplificar(linha: str) -> str:
    """Sem recuo e sem o `+` do diff, que o agente pode trazer junto na cópia."""
    return html.unescape(linha).strip("+ \t")


def ler_linhas(arquivo: Path) -> list[str]:
    if not arquivo.exists():  # apagado pelo PR
        return []
    return arquivo.read_text(encoding="utf-8", errors="replace").splitlines()


def gravidades_da_frente(frente: str) -> dict[str, str]:
    skill = RAIZ / ".claude" / "skills" / f"revisao-{frente}" / "SKILL.md"
    return dict(LINHA_DE_REGRA.findall(skill.read_text(encoding="utf-8")))


def defeito_do_achado(
    achado: Dados, gravidades: dict[str, str], arquivos_do_pr: list[str]
) -> str | None:
    for campo, tipo in CAMPOS_DO_ACHADO.items():
        if not isinstance(achado.get(campo), tipo) or not achado[campo]:
            return f"um achado está sem `{campo}` ou com o tipo errado: {achado}"
    if achado["regra"] not in gravidades:
        return f"`{achado['regra']}` não é regra desta frente"
    if achado["arquivo"] not in arquivos_do_pr:
        return f"`{achado['arquivo']}` não foi alterado pelo PR; aponte a linha que criou o problema"
    return None


# --- Relatório ----------------------------------------------------------------------------


@dataclass(frozen=True)
class Revisao:
    estado: Dados
    conversas: list[Dados]
    nits: list[Dados]
    derrubados: list[Dados]
    nao_revisadas: list[str]

    @property
    def sem_verificacao(self) -> int:
        return sum("resultado" not in achado for achado in self.conversas)

    @property
    def completa(self) -> bool:
        return not self.nao_revisadas and not self.sem_verificacao


def relatorio(referencia: str | None) -> None:
    revisao = montar_revisao(*abrir(referencia))
    partes = [resumir(revisao)]
    if revisao.conversas:
        partes.append(
            "### Para tratar\n\n"
            + "\n\n".join(map(redigir_com_local, revisao.conversas))
        )
    if revisao.nits:
        partes.append(resumir_nits(revisao.nits))
    if revisao.derrubados:
        motivos = [
            f"- {local(a)} [{a['regra']}]: {a['motivo']}" for a in revisao.derrubados
        ]
        partes.append(
            "### Derrubados na verificação (não são publicados)\n\n"
            + "\n".join(motivos)
        )
    print("\n\n".join(partes))


def montar_revisao(pasta: Path, estado: Dados) -> Revisao:
    achados = ler(
        pasta / "achados.json", "os achados ainda não foram juntados: rode `juntar`"
    )
    vereditos = ler_vereditos(pasta)
    verificaveis = [
        {**achado, **vereditos.get(achado["id"], {})}
        for achado in achados
        if achado["gravidade"] in PRECISAM_DE_VERIFICACAO
    ]
    return Revisao(
        estado=estado,
        conversas=[
            com_duvida(a) for a in verificaveis if a.get("resultado") != "derrubado"
        ],
        nits=[a for a in achados if a["gravidade"] not in PRECISAM_DE_VERIFICACAO],
        derrubados=[a for a in verificaveis if a.get("resultado") == "derrubado"],
        nao_revisadas=[
            frente
            for frente in estado["frentes"]
            if not (pasta / "achados" / f"{frente}.json").exists()
        ],
    )


def com_duvida(achado: Dados) -> Dados:
    return (
        {**achado, "gravidade": "❓"}
        if achado.get("resultado") == "incerto"
        else achado
    )


def ler_vereditos(pasta: Path) -> dict[int, Dados]:
    vereditos: dict[int, Dados] = {}
    for arquivo in sorted((pasta / "vereditos").glob("*.json")):
        for veredito in ler_lista(arquivo, "vereditos"):
            identificador, resultado = veredito.get("id"), veredito.get("resultado")
            motivo = veredito.get("motivo")
            if (
                not isinstance(identificador, int)
                or resultado not in RESULTADOS
                or not motivo
            ):
                raise Recusa(
                    f"`{arquivo.name}` tem veredito incompleto ou inválido: {veredito}"
                )
            vereditos[identificador] = {"resultado": resultado, "motivo": motivo}
    return vereditos


def resumir(revisao: Revisao) -> str:
    """Texto que abre o relatório e também o corpo da revisão no GitHub."""
    estado, quantidade = revisao.estado, len(revisao.conversas)
    linhas = [
        f"**Revisão automática do PR {estado['pr']}**, no commit `{estado['commit'][:7]}`.",
        "",
        f"- Frentes: {citar(estado['frentes']) or 'nenhuma se aplica aos arquivos alterados'}",
        f"- Para tratar: {quantidade or 'nada'}",
    ]
    if revisao.nao_revisadas:
        linhas.append(f"- **Não revisadas: {citar(revisao.nao_revisadas)}**")
    if revisao.sem_verificacao:
        linhas.append(f"- **Achados sem verificação: {revisao.sem_verificacao}**")
    if not revisao.completa:
        linhas.append(f"- **Revisão incompleta:** o status `{STATUS}` não será marcado")
    linhas += [f"- Aviso: {aviso}" for aviso in estado["avisos"]]
    return "\n".join(linhas)


def citar(frentes: list[str]) -> str:
    return ", ".join(frentes).replace("seguranca", "segurança")


def resumir_nits(nits: list[Dados]) -> str:
    linhas = [f"- {redigir_com_local(nit)}" for nit in nits[:MAXIMO_DE_NITS]]
    if len(nits) > MAXIMO_DE_NITS:
        linhas.append(f"- e mais {len(nits) - MAXIMO_DE_NITS}")
    return "### Detalhes, para tratar se quiser\n\n" + "\n".join(linhas)


def local(achado: Dados) -> str:
    return f"`{achado['arquivo']}:{achado['linha']}`"


def redigir(achado: Dados) -> str:
    frases = [achado["problema"], achado["quando"], achado["correcao"]]
    if achado["gravidade"] == "❓":
        frases.append(f"Falta saber: {achado['motivo']}")
    marca = achado["gravidade"]
    return f"{marca} {GRAVIDADES[marca]} [{achado['regra']}]: {' '.join(frases)}"


def redigir_com_local(achado: Dados) -> str:
    return f"{local(achado)} {redigir(achado)}"


# --- Publicar -----------------------------------------------------------------------------


def publicar(referencia: str | None) -> None:
    pasta, estado = abrir(referencia)
    revisao = montar_revisao(pasta, estado)
    if consultar_pr(str(estado["pr"]))["headRefOid"] != estado["commit"]:
        raise Recusa(
            "o PR ganhou commit depois desta revisão. Revise de novo antes de publicar"
        )

    recibo = pasta / "publicado.json"
    if not recibo.exists():  # repetir o comando não pode repetir os comentários
        linhas = linhas_do_diff(executar("gh", "pr", "diff", str(estado["pr"])))
        resposta = enviar(
            f"pulls/{estado['pr']}/reviews", montar_publicacao(revisao, linhas)
        )
        recibo.write_text(resposta, encoding="utf-8")
    print(
        f"Revisão publicada: {json.loads(recibo.read_text(encoding='utf-8')).get('html_url')}"
    )

    if revisao.completa:
        status = {
            "state": "success",
            "context": STATUS,
            "description": "Todas as frentes revisadas",
        }
        enviar(f"statuses/{estado['commit']}", status)
        print(f"Status `{STATUS}` marcado no commit {estado['commit'][:7]}.")
    else:
        print(f"Status `{STATUS}` não marcado: a revisão está incompleta.")


def montar_publicacao(revisao: Revisao, linhas: dict[str, list[int]]) -> Dados:
    por_linha: dict[tuple[str, int], list[str]] = {}
    sem_linha: list[str] = []
    for achado in revisao.conversas:
        linha = linha_comentavel(achado, linhas)
        if linha is None:
            sem_linha.append(f"- {redigir_com_local(achado)}")
        else:
            texto = (
                redigir(achado)
                if linha == achado["linha"]
                else redigir_com_local(achado)
            )
            por_linha.setdefault((achado["arquivo"], linha), []).append(texto)

    partes = [resumir(revisao)]
    if sem_linha:
        partes.append("### Para tratar, sem linha no diff\n\n" + "\n".join(sem_linha))
    if revisao.nits:
        partes.append(resumir_nits(revisao.nits))
    return {
        "commit_id": revisao.estado["commit"],
        "event": "COMMENT",
        "body": sem_mencoes("\n\n".join(partes)),
        "comments": [
            {
                "path": arquivo,
                "line": linha,
                "side": "RIGHT",
                "body": sem_mencoes("\n\n".join(textos)),
            }
            for (arquivo, linha), textos in por_linha.items()
        ],
    }


def sem_mencoes(texto: str) -> str:
    """Fora de crases, um decorador como @router avisaria uma pessoa com esse nome no GitHub."""
    return CODIGO_OU_MENCAO.sub(lambda parte: parte[1] or "@\u200b", texto)


def linhas_do_diff(diff: str) -> dict[str, list[int]]:
    """Linhas em que o GitHub aceita comentário: só as que aparecem no diff do PR."""
    linhas: dict[str, list[int]] = {}
    arquivo = ""
    for texto in diff.splitlines():
        if texto.startswith("+++ "):
            arquivo = texto.removeprefix("+++ b/")
        elif trecho := re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", texto):
            inicio, quantidade = int(trecho[1]), int(trecho[2] or 1)
            linhas.setdefault(arquivo, []).extend(range(inicio, inicio + quantidade))
    return linhas


def linha_comentavel(achado: Dados, linhas: dict[str, list[int]]) -> int | None:
    """A linha mais próxima da apontada, para o achado virar conversa mesmo fora do diff."""
    do_arquivo = linhas.get(achado["arquivo"])
    if not do_arquivo:
        return None
    return min(do_arquivo, key=lambda linha: abs(linha - achado["linha"]))


COMANDOS = {
    "preparar": preparar,
    "juntar": juntar,
    "relatorio": relatorio,
    "publicar": publicar,
}


def main() -> None:
    leitor = argparse.ArgumentParser(
        description="Parte fixa da revisão de PR do Radar."
    )
    leitor.add_argument("comando", choices=COMANDOS)
    leitor.add_argument(
        "pr", nargs="?", help="número do PR; sem ele, vale o da branch atual"
    )
    pedido = leitor.parse_args()
    try:
        COMANDOS[pedido.comando](pedido.pr)
    except Recusa as recusa:
        sys.exit(f"Recusado: {recusa}")


if __name__ == "__main__":
    main()
