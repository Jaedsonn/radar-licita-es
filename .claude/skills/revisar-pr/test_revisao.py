"""Testes da parte fixa da revisão. O GitHub e o git são simulados; as skills são as de verdade."""

import json
import re
from typing import Any

import pytest
import revisao

SQL = "src/radar/alertas/adapters/mysql.py"
COMMIT = "c" * 40


def novo_pr(**mudancas: Any) -> dict[str, Any]:
    pr = {
        "number": 12,
        "title": "feat(alertas): avisa mudança de prazo (RF11)",
        "body": "Atende o RF11.",
        "state": "OPEN",
        "isCrossRepository": False,
        "baseRefName": "develop",
        "headRefName": "feature/rf11-aviso",
        "headRefOid": COMMIT,
        "statusCheckRollup": [{"name": "testes", "conclusion": "SUCCESS"}],
    }
    return {**pr, **mudancas}


def codigo(linha: int) -> str:
    """O conteúdo de cada linha do arquivo `SQL` dos testes."""
    return f"valor_{linha:03} = ler()"


def novo_achado(linha: int = 11, **mudancas: Any) -> dict[str, Any]:
    achado = {
        "regra": "ARQ-01",
        "arquivo": SQL,
        "trecho": codigo(linha),
        "problema": "Lê tabela do `catalogo`.",
        "quando": "Se ela mudar, `alertas` quebra.",
        "correcao": "Use `catalogo.publico`.",
    }
    return {**achado, **mudancas}


def trecho_do_diff(linhas_novas: str) -> str:
    return f"--- a/{SQL}\n+++ b/{SQL}\n@@ -10,2 {linhas_novas} @@ def ler():\n"


class Simulado:
    """Responde no lugar do git e do GitHub, e guarda o que seria enviado."""

    def __init__(self) -> None:
        self.pr = novo_pr()
        self.commit_local = COMMIT
        self.mudancas_locais = ""
        self.revisados: list[str] = []
        self.arquivos = [SQL]
        self.diff_local = trecho_do_diff("+1,100")
        self.diff_do_pr = trecho_do_diff("+10,4")
        self.chamadas: list[str] = []
        self.enviados: list[tuple[str, dict[str, Any]]] = []

    def executar(self, *comando: str, entrada: str | None = None) -> str:
        chamada = " ".join(comando).replace("git -c core.quotepath=off", "git")
        self.chamadas.append(chamada)
        if entrada is not None:
            self.enviados.append((comando[2], json.loads(entrada)))
            return json.dumps({"html_url": "https://github.com/x/y/pull/12#review"})
        respostas = {
            "gh pr view": json.dumps(self.pr),
            "gh pr diff": self.diff_do_pr,
            "gh api graphql": json.dumps(self._commits()),
            "git rev-parse": self.commit_local,
            "git status": self.mudancas_locais,
            "git diff --name-only": "\n".join(self.arquivos),
            "git diff --numstat": "20\t3\tarquivo",
            "git rev-list": "",
            "git diff": self.diff_local,
            "git fetch": "",
            "git merge-base": "b" * 40,
        }
        return next(r for inicio, r in respostas.items() if chamada.startswith(inicio))

    def _commits(self) -> dict[str, Any]:
        nos = [
            {"commit": {"oid": oid, "status": {"context": {"state": "SUCCESS"}}}}
            for oid in self.revisados
        ]
        nos.append({"commit": {"oid": COMMIT, "status": None}})
        return {"data": {"repository": {"pullRequest": {"commits": {"nodes": nos}}}}}


@pytest.fixture
def github(monkeypatch, tmp_path):
    simulado = Simulado()
    skills_de_verdade = revisao.RAIZ / ".claude"
    (tmp_path / ".claude").symlink_to(skills_de_verdade)
    monkeypatch.setattr(revisao, "RAIZ", tmp_path)
    monkeypatch.setattr(revisao, "executar", simulado.executar)
    escrever(*(f"    {codigo(linha)}" for linha in range(1, 101)))
    return simulado


def escrever(*linhas: str) -> None:
    arquivo = revisao.RAIZ / SQL
    arquivo.parent.mkdir(parents=True, exist_ok=True)
    arquivo.write_text("\n".join(linhas) + "\n", encoding="utf-8")


def responder(frente: str, *achados: dict[str, Any]) -> None:
    arquivo = revisao.pasta_do_pr(12) / "achados" / f"{frente}.json"
    arquivo.write_text(json.dumps({"achados": achados}), encoding="utf-8")


def responder_todas(github, **achados: list[dict[str, Any]]) -> None:
    for frente in revisao.escolher_frentes(github.pr, github.arquivos):
        responder(frente, *achados.get(frente, []))


def julgar(*resultados: str, lote: int = 1) -> None:
    vereditos = [
        {"id": posicao, "resultado": resultado, "motivo": "motivo"}
        for posicao, resultado in enumerate(resultados, start=1)
    ]
    arquivo = revisao.pasta_do_pr(12) / "vereditos" / f"{lote}.json"
    arquivo.write_text(json.dumps({"vereditos": vereditos}), encoding="utf-8")


def revisado() -> revisao.Revisao:
    return revisao.montar_revisao(*revisao.abrir("12"))


# --- Preparar


@pytest.mark.parametrize(
    ("mudanca_no_pr", "motivo"),
    [
        ({"state": "MERGED"}, "não está aberto"),
        ({"isCrossRepository": True}, "fork"),
        ({"headRefOid": "d" * 40}, "gh pr checkout 12"),
        (
            {"statusCheckRollup": [{"name": "testes", "conclusion": "FAILURE"}]},
            "CI não passou: testes",
        ),
        (
            {"statusCheckRollup": [{"name": "testes", "conclusion": ""}]},
            "CI não passou: testes",
        ),
    ],
)
def test_recusa_pr_que_nao_da_para_revisar(github, mudanca_no_pr, motivo):
    github.pr = novo_pr(**mudanca_no_pr)
    with pytest.raises(revisao.Recusa, match=motivo):
        revisao.preparar("12")
    assert not revisao.pasta_do_pr(12).exists()


def test_recusa_mudanca_sem_commit(github):
    github.mudancas_locais = " M src/radar/alertas/domain.py"
    with pytest.raises(revisao.Recusa, match="sem commit"):
        revisao.preparar("12")


def test_recusa_commit_que_ja_foi_revisado(github):
    github.revisados = [COMMIT]
    with pytest.raises(revisao.Recusa, match="já foi revisado"):
        revisao.preparar("12")


def test_vale_o_ultimo_resultado_de_um_check_refeito(github):
    antigo = {
        "name": "titulo",
        "conclusion": "FAILURE",
        "startedAt": "2026-12-19T10:00:00Z",
    }
    refeito = {
        "name": "titulo",
        "conclusion": "SUCCESS",
        "startedAt": "2026-12-19T10:05:00Z",
    }
    github.pr = novo_pr(statusCheckRollup=[refeito, antigo])
    revisao.preparar("12")
    github.pr = novo_pr(
        statusCheckRollup=[{**refeito, "startedAt": "2026-12-19T09:00:00Z"}, antigo]
    )
    with pytest.raises(revisao.Recusa, match="CI não passou: titulo"):
        revisao.preparar("12")


@pytest.mark.parametrize(
    ("arquivo", "frentes"),
    [
        ("README.md", []),
        ("docs/plano.md", []),
        (
            "src/radar/catalogo/domain.py",
            ["arquitetura", "seguranca", "requisitos", "qualidade"],
        ),
        (SQL, list(revisao.FRENTES)),
        ("src/radar/coletor/domain.py", list(revisao.FRENTES)),
        ("migrations/versions/0004_alertas.py", list(revisao.FRENTES)),
        ("src/radar/catalogo/templates/busca.html", ["seguranca"]),
        ("docker-compose.yml", ["arquitetura", "dados", "seguranca"]),
        ("tests/coletor/test_janela.py", ["requisitos", "qualidade"]),
        ("tests/coletor/respostas/item.json", ["seguranca"]),
        (".github/workflows/ci.yml", ["seguranca"]),
    ],
)
def test_so_rodam_as_frentes_que_o_arquivo_pede(arquivo, frentes):
    assert revisao.escolher_frentes(novo_pr(), [arquivo]) == frentes


def test_volta_de_main_para_develop_nao_repete_revisao():
    volta = novo_pr(headRefName="main", baseRefName="develop")
    assert revisao.escolher_frentes(volta, [SQL]) == []


def test_segunda_revisao_parte_do_ultimo_commit_revisado(github):
    github.revisados = ["1" * 40, "2" * 40]
    assert revisao.inicio_do_diff(github.pr) == "2" * 40


@pytest.mark.parametrize(
    ("branch", "destino", "origem"),
    [
        ("feature/rf11-aviso", "develop", "develop"),
        ("release/0.1.0", "main", "develop"),
        ("hotfix/0.1.1", "main", "main"),
    ],
)
def test_primeira_revisao_parte_de_onde_a_branch_nasceu(
    github, branch, destino, origem
):
    revisao.inicio_do_diff(novo_pr(headRefName=branch, baseRefName=destino))
    assert github.chamadas[-1] == f"git merge-base origin/{origem} HEAD"


@pytest.mark.parametrize(
    ("mudanca_no_pr", "arquivo", "linhas", "aviso"),
    [
        ({}, SQL, 401, "401 linhas"),
        ({}, ".claude/agents/verificador.md", 400, "regras da revisão ou do CI"),
        ({}, ".github/workflows/pr.yml", 400, "regras da revisão ou do CI"),
        (
            {"statusCheckRollup": [{"context": "revisao"}]},
            SQL,
            400,
            "nenhum check de CI",
        ),
    ],
)
def test_avisa_sem_impedir(mudanca_no_pr, arquivo, linhas, aviso):
    [texto] = revisao.listar_avisos(novo_pr(**mudanca_no_pr), [arquivo], linhas)
    assert aviso in texto


def test_pr_comum_nao_gera_aviso():
    assert revisao.listar_avisos(novo_pr(), [SQL], linhas=400) == []


# --- Preparar, com um repositório git de verdade


class Repositorio:
    """Roda o git de verdade na pasta do teste. O GitHub continua simulado."""

    def __init__(self, github: Simulado, executar_de_verdade: Any) -> None:
        self.github = github
        self.executar_de_verdade = executar_de_verdade
        self.git("init", "--quiet", "--initial-branch=develop")
        self.git("remote", "add", "origin", ".")
        self.commitar("README.md")

    def executar(self, *comando: str, entrada: str | None = None) -> str:
        quem = self.executar_de_verdade if comando[0] == "git" else self.github.executar
        return quem(*comando, entrada=entrada)

    def git(self, *argumentos: str) -> str:
        return self.executar_de_verdade("git", *argumentos).strip()

    def commitar(self, arquivo: str, linhas: int = 1) -> str:
        caminho = revisao.RAIZ / arquivo
        caminho.parent.mkdir(parents=True, exist_ok=True)
        with caminho.open("a", encoding="utf-8") as aberto:
            aberto.write("linha\n" * linhas)
        self.git("add", arquivo)
        self.git("commit", "--quiet", "-m", arquivo)
        return self.git("rev-parse", "HEAD")

    def preparar(
        self, branch: str = "feature/rf11-aviso", destino: str = "develop"
    ) -> dict[str, Any]:
        commit = self.git("rev-parse", "HEAD")
        self.github.pr = novo_pr(
            headRefName=branch, baseRefName=destino, headRefOid=commit
        )
        revisao.preparar("12")
        return json.loads(
            (revisao.pasta_do_pr(12) / "estado.json").read_text(encoding="utf-8")
        )


@pytest.fixture
def repositorio(monkeypatch, tmp_path):
    for variavel in ("GIT_AUTHOR_NAME", "GIT_COMMITTER_NAME"):
        monkeypatch.setenv(variavel, "teste")
    for variavel in ("GIT_AUTHOR_EMAIL", "GIT_COMMITTER_EMAIL"):
        monkeypatch.setenv(variavel, "teste@exemplo.test")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", "/dev/null")
    monkeypatch.setattr(revisao, "RAIZ", tmp_path)
    repo = Repositorio(Simulado(), revisao.executar)
    monkeypatch.setattr(revisao, "executar", repo.executar)
    return repo


def test_segunda_revisao_olha_so_o_que_mudou(repositorio):
    repositorio.git("switch", "--quiet", "--create", "feature/rf11-aviso")
    repositorio.github.revisados = [repositorio.commitar("src/radar/alertas/domain.py")]
    repositorio.commitar("src/radar/alertas/api.py")
    assert repositorio.preparar()["arquivos"] == ["src/radar/alertas/api.py"]
    assert "domain.py" not in (revisao.pasta_do_pr(12) / "diff.patch").read_text(
        encoding="utf-8"
    )


def test_merge_de_develop_nao_traz_o_trabalho_de_outro_pr(repositorio):
    repositorio.git("switch", "--quiet", "--create", "feature/rf11-aviso")
    repositorio.github.revisados = [repositorio.commitar("src/radar/alertas/domain.py")]
    repositorio.git("switch", "--quiet", "develop")
    repositorio.commitar("src/radar/precos/domain.py")
    repositorio.git("switch", "--quiet", "feature/rf11-aviso")
    repositorio.git("merge", "--quiet", "--no-edit", "develop")
    assert repositorio.preparar()["arquivos"] == ["src/radar/alertas/domain.py"]


def test_release_so_revisa_o_que_foi_feito_nela(repositorio):
    repositorio.git("branch", "main")
    repositorio.commitar("src/radar/alertas/domain.py")
    repositorio.git("switch", "--quiet", "--create", "release/0.1.0")
    assert repositorio.preparar("release/0.1.0", "main")["frentes"] == []
    repositorio.commitar("src/radar/shared/versao.py")
    assert repositorio.preparar("release/0.1.0", "main")["arquivos"] == [
        "src/radar/shared/versao.py"
    ]


def test_tamanho_soma_linha_nova_e_removida_sem_lock_nem_binario(repositorio):
    repositorio.commitar("antigo.py")
    repositorio.git("switch", "--quiet", "--create", "feature/rf11-aviso")
    repositorio.commitar("uv.lock", linhas=5000)
    (revisao.RAIZ / "logo.png").write_bytes(b"\0" * 5000)
    repositorio.git("add", "logo.png")
    repositorio.commitar("src/radar/alertas/domain.py", linhas=400)
    assert repositorio.preparar()["avisos"] == []
    repositorio.git("rm", "--quiet", "antigo.py")
    repositorio.git("commit", "--quiet", "-m", "remove")
    assert "401 linhas" in repositorio.preparar()["avisos"][0]


# --- Juntar


def test_gravidade_vem_da_tabela_da_skill(github):
    revisao.preparar("12")
    responder("dados", novo_achado(regra="DAD-07"), novo_achado(regra="DAD-01"))
    revisao.juntar("12")
    achados = json.loads(
        (revisao.pasta_do_pr(12) / "achados.json").read_text(encoding="utf-8")
    )
    assert [(a["id"], a["regra"], a["gravidade"]) for a in achados] == [
        (1, "DAD-01", "🔴"),
        (2, "DAD-07", "🟡"),
    ]


def test_achado_repetido_conta_uma_vez(github):
    revisao.preparar("12")
    responder("arquitetura", novo_achado(), novo_achado(problema="De novo."))
    revisao.juntar("12")
    assert len(revisado().conversas) == 1


@pytest.mark.parametrize(
    ("defeito", "motivo"),
    [
        ({"regra": "ARQ-99"}, "não é regra desta frente"),
        ({"regra": "SEG-01"}, "não é regra desta frente"),
        ({"quando": ""}, "sem `quando`"),
        ({"trecho": 11}, "sem `trecho`"),
        ({"trecho": "valor_inventado = 1"}, "trecho do ARQ-01 não está"),
        ({"arquivo": "src/radar/outro.py"}, "não foi alterado pelo PR"),
    ],
)
def test_recusa_achado_fora_do_formato(github, defeito, motivo):
    revisao.preparar("12")
    responder("arquitetura", novo_achado(**defeito))
    with pytest.raises(revisao.Recusa, match=motivo):
        revisao.juntar("12")


@pytest.mark.parametrize(
    "trecho",
    [
        codigo(42),
        f"+    {codigo(42)}",
        f"{codigo(42)}\n{codigo(43)}",
        f"\n        {codigo(42)}\n        {codigo(43)}\n",
        "valor_042",
    ],
)
def test_o_numero_da_linha_sai_do_trecho_copiado(github, trecho):
    revisao.preparar("12")
    responder("arquitetura", novo_achado(trecho=trecho))
    revisao.juntar("12")
    assert [achado["linha"] for achado in revisado().conversas] == [42]


def test_trecho_repetido_vale_o_que_esta_no_diff(github):
    escrever(*["return None"] * 20)
    github.diff_local = trecho_do_diff("+10,4")
    revisao.preparar("12")
    responder("arquitetura", novo_achado(trecho="return None"))
    revisao.juntar("12")
    assert [achado["linha"] for achado in revisado().conversas] == [10]


def test_recusa_achado_em_codigo_que_o_pr_nao_mudou(github):
    github.diff_local = trecho_do_diff("+10,4")
    revisao.preparar("12")
    responder("arquitetura", novo_achado(linha=14))
    with pytest.raises(revisao.Recusa, match="Se o problema é antigo, tire o achado"):
        revisao.juntar("12")


def test_segunda_linha_do_trecho_desfaz_a_duvida(github):
    escrever("return None", "a = 1", "return None", "b = 2")
    revisao.preparar("12")
    responder("arquitetura", novo_achado(trecho="return None\nb = 2"))
    revisao.juntar("12")
    assert [achado["linha"] for achado in revisado().conversas] == [3]


def test_desfaz_o_escape_que_o_texto_ganhou_no_caminho(github):
    escrever("x = 1", 'if a < b and c != "&lt;":')
    revisao.preparar("12")
    trecho = 'if a &lt; b and c != "&amp;lt;":'
    responder("arquitetura", novo_achado(trecho=trecho, problema="Compara `a &lt; b`."))
    revisao.juntar("12")
    [achado] = revisado().conversas
    assert (achado["linha"], achado["problema"]) == (2, "Compara `a < b`.")


def test_achado_em_arquivo_apagado_pede_outra_linha(github):
    (revisao.RAIZ / SQL).unlink()
    revisao.preparar("12")
    responder("arquitetura", novo_achado())
    with pytest.raises(revisao.Recusa, match="Copie a linha como ela é"):
        revisao.juntar("12")


@pytest.mark.parametrize(
    "texto",
    ["não achei nada", '{"achados": ', '{"outra": []}', '{"achados": ["texto"]}'],
)
def test_recusa_resposta_que_nao_e_o_json_pedido(github, texto):
    revisao.preparar("12")
    (revisao.pasta_do_pr(12) / "achados" / "dados.json").write_text(
        texto, encoding="utf-8"
    )
    with pytest.raises(revisao.Recusa, match="dados.json"):
        revisao.juntar("12")


def test_aceita_json_cercado_de_texto(github):
    revisao.preparar("12")
    resposta = f"Segue:\n```json\n{json.dumps({'achados': [novo_achado()]})}\n```"
    (revisao.pasta_do_pr(12) / "achados" / "arquitetura.json").write_text(
        resposta, encoding="utf-8"
    )
    revisao.juntar("12")
    assert len(revisado().conversas) == 1


def test_divide_a_verificacao_em_lotes_de_seis(github):
    revisao.preparar("12")
    responder("dados", *[novo_achado(regra="DAD-07", linha=n) for n in range(1, 14)])
    revisao.juntar("12")
    lotes = sorted((revisao.pasta_do_pr(12) / "verificar").glob("*.json"))
    assert [len(json.loads(lote.read_text(encoding="utf-8"))) for lote in lotes] == [
        6,
        6,
        1,
    ]


def test_juntar_de_novo_descarta_os_vereditos_antigos(github):
    preparar_publicacao(github, novo_achado())
    assert revisado().completa
    revisao.juntar("12")
    assert revisado().sem_verificacao == 1


# --- Relatório


def test_derrubado_sai_e_incerto_vira_duvida(github):
    revisao.preparar("12")
    responder_todas(
        github,
        arquitetura=[novo_achado(linha=1), novo_achado(linha=2), novo_achado(linha=3)],
    )
    revisao.juntar("12")
    julgar("confirmado", "derrubado", "incerto")
    resultado = revisado()
    assert [(a["linha"], a["gravidade"]) for a in resultado.conversas] == [
        (1, "🔴"),
        (3, "❓"),
    ]
    assert [a["linha"] for a in resultado.derrubados] == [2]
    assert resultado.completa


def test_frente_sem_resposta_deixa_a_revisao_incompleta(github, capsys):
    revisao.preparar("12")
    for frente in ("arquitetura", "dados", "requisitos", "qualidade"):
        responder(frente)
    revisao.juntar("12")
    revisao.relatorio("12")
    assert revisado().nao_revisadas == ["seguranca"]
    texto = capsys.readouterr().out
    assert "Não revisadas: segurança" in texto
    assert "Revisão incompleta" in texto


def test_achado_sem_veredito_aparece_e_deixa_a_revisao_incompleta(github):
    revisao.preparar("12")
    responder_todas(github, arquitetura=[novo_achado()])
    revisao.juntar("12")
    assert len(revisado().conversas) == 1
    assert not revisado().completa


def test_relatorio_mostra_o_mais_grave_primeiro(github, capsys):
    revisao.preparar("12")
    responder_todas(
        github,
        arquitetura=[novo_achado(1), novo_achado(2)],
        qualidade=[novo_achado(regra="QUA-01")],
    )
    revisao.juntar("12")
    julgar("confirmado", "derrubado")
    capsys.readouterr()
    revisao.relatorio("12")
    texto = capsys.readouterr().out
    assert texto.index("🔴 bug") < texto.index("🔵 nit") < texto.index("Derrubados")


def test_nit_vai_no_corpo_da_revisao_e_nao_abre_conversa(github):
    revisao.preparar("12")
    responder_todas(github, qualidade=[novo_achado(regra="QUA-01")])
    revisao.juntar("12")
    revisao.publicar("12")
    dados = github.enviados[0][1]
    assert dados["comments"] == []
    assert "🔵 nit [QUA-01]" in dados["body"]


def test_relatorio_exige_que_os_achados_tenham_sido_juntados(github):
    revisao.preparar("12")
    responder_todas(github, arquitetura=[novo_achado()])
    with pytest.raises(revisao.Recusa, match="rode `juntar`"):
        revisao.relatorio("12")


@pytest.mark.parametrize(
    "veredito",
    [
        {"id": "1"},
        {"id": 1, "resultado": "talvez", "motivo": "m"},
        {"id": 1, "resultado": "confirmado"},
    ],
)
def test_recusa_veredito_invalido(github, veredito):
    revisao.preparar("12")
    responder_todas(github, arquitetura=[novo_achado()])
    revisao.juntar("12")
    (revisao.pasta_do_pr(12) / "vereditos" / "1.json").write_text(
        json.dumps({"vereditos": [veredito]}), encoding="utf-8"
    )
    with pytest.raises(revisao.Recusa, match="veredito"):
        revisado()


def test_mostra_no_maximo_cinco_nits_e_diz_quantos_faltam(github):
    revisao.preparar("12")
    responder_todas(
        github, qualidade=[novo_achado(regra="QUA-01", linha=n) for n in range(1, 9)]
    )
    revisao.juntar("12")
    texto = revisao.resumir_nits(revisado().nits)
    assert texto.count("🔵 nit") == 5
    assert "e mais 3" in texto


# --- Publicar


def preparar_publicacao(github, *achados: dict[str, Any]) -> None:
    revisao.preparar("12")
    responder_todas(github, arquitetura=list(achados))
    revisao.juntar("12")
    julgar(*["confirmado"] * len(achados))


def test_publica_comentario_na_linha_e_marca_o_status(github):
    preparar_publicacao(github, novo_achado())
    revisao.publicar("12")
    [(caminho_da_revisao, dados), (caminho_do_status, status)] = github.enviados
    assert caminho_da_revisao == "repos/{owner}/{repo}/pulls/12/reviews"
    assert (dados["event"], dados["commit_id"]) == ("COMMENT", COMMIT)
    [comentario] = dados["comments"]
    assert (comentario["path"], comentario["line"]) == (SQL, 11)
    assert comentario["body"].startswith("🔴 bug [ARQ-01]: Lê tabela do `catalogo`.")
    assert caminho_do_status == f"repos/{{owner}}/{{repo}}/statuses/{COMMIT}"
    assert (status["state"], status["context"]) == ("success", "revisao")


def test_dois_problemas_na_mesma_linha_viram_um_comentario(github):
    preparar_publicacao(github, novo_achado(), novo_achado(regra="ARQ-02"))
    revisao.publicar("12")
    [comentario] = github.enviados[0][1]["comments"]
    assert "ARQ-01" in comentario["body"]
    assert "ARQ-02" in comentario["body"]


def test_linha_fora_do_diff_vai_para_a_mais_proxima(github):
    preparar_publicacao(github, novo_achado(linha=90))
    revisao.publicar("12")
    [comentario] = github.enviados[0][1]["comments"]
    assert comentario["line"] == 13
    assert f"`{SQL}:90`" in comentario["body"]


def test_arquivo_sem_linha_no_diff_vai_para_o_corpo(github):
    preparar_publicacao(github, novo_achado())
    github.diff_do_pr = f"--- a/{SQL}\n+++ /dev/null\n@@ -1,3 +0,0 @@\n"
    revisao.publicar("12")
    dados = github.enviados[0][1]
    assert dados["comments"] == []
    assert "sem linha no diff" in dados["body"]
    assert "[ARQ-01]" in dados["body"]


def test_nome_com_acento_nao_empresta_linhas_ao_arquivo_anterior():
    diff = f'+++ b/{SQL}\n@@ -1 +1,2 @@\n+++ "b/pre\\303\\247o.py"\n@@ -0,0 +50,3 @@\n'
    assert revisao.linhas_do_diff(diff)[SQL] == [1, 2]


def test_decorador_citado_nao_avisa_ninguem_no_github(github):
    preparar_publicacao(
        github, novo_achado(problema="A rota @router.get lê `@property` demais.")
    )
    revisao.publicar("12")
    [comentario] = github.enviados[0][1]["comments"]
    assert "@\u200brouter.get lê `@property`" in comentario["body"]


def test_publicar_de_novo_nao_repete_os_comentarios(github):
    preparar_publicacao(github, novo_achado())
    revisao.publicar("12")
    revisao.publicar("12")
    assert sum("reviews" in caminho for caminho, _ in github.enviados) == 1


def test_revisao_incompleta_nao_marca_o_status(github):
    revisao.preparar("12")
    responder("arquitetura")
    revisao.juntar("12")
    revisao.publicar("12")
    assert all("statuses" not in caminho for caminho, _ in github.enviados)


def test_nao_publica_se_o_pr_ganhou_commit(github):
    preparar_publicacao(github, novo_achado())
    github.pr = novo_pr(headRefOid="d" * 40)
    with pytest.raises(revisao.Recusa, match="ganhou commit"):
        revisao.publicar("12")
    assert github.enviados == []


# --- As skills e os agentes combinam com o script


@pytest.mark.parametrize("frente", revisao.FRENTES)
def test_frente_tem_skill_com_regras_e_agente(frente):
    prefixos = {regra[:3] for regra in revisao.gravidades_da_frente(frente)}
    agente = (revisao.RAIZ / ".claude" / "agents" / f"revisor-{frente}.md").read_text(
        encoding="utf-8"
    )
    assert len(prefixos) == 1
    assert f"skills: [revisao-base, revisao-{frente}]" in agente
    assert "tools: Read, Grep, Glob\n" in agente


def exemplo_json(*caminho: str) -> dict[str, Any]:
    texto = revisao.RAIZ.joinpath(".claude", *caminho).read_text(encoding="utf-8")
    return json.loads(re.search(r"```json\n(.*?)```", texto, re.DOTALL)[1])


def test_exemplos_de_resposta_seguem_o_formato_que_o_script_aceita():
    [achado] = exemplo_json("skills", "revisao-base", "SKILL.md")["achados"]
    [veredito] = exemplo_json("agents", "verificador.md")["vereditos"]
    regras = revisao.gravidades_da_frente("dados")
    assert revisao.defeito_do_achado(achado, regras, [achado["arquivo"]]) is None
    assert veredito["resultado"] in revisao.RESULTADOS
