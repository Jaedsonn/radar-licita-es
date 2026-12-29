"""Prova que os contratos do import-linter reprovam o que devem reprovar.

Um nome errado em `source_modules` desliga a regra sem aviso, e o `lint-imports`
continua verde. Por isso cada teste cria uma violação e espera a reprovação.
"""

import shutil
import subprocess
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).parent.parent
LINT_IMPORTS = Path(sys.executable).parent / "lint-imports"


@pytest.fixture
def projeto(tmp_path: Path) -> Path:
    """Copia o projeto, para que a violação nunca toque no código real."""
    shutil.copytree(RAIZ / "src", tmp_path / "src")
    shutil.copy(RAIZ / "pyproject.toml", tmp_path)
    (tmp_path / "src/radar/catalogo/publico.py").touch()
    return tmp_path


def verificar_import(
    projeto: Path, arquivo: str, importado: str
) -> subprocess.CompletedProcess[str]:
    (projeto / "src/radar" / arquivo).write_text(f"import {importado}\n")
    return subprocess.run(
        [LINT_IMPORTS, "--no-cache"],
        cwd=projeto,
        env={"PYTHONPATH": str(projeto / "src")},
        capture_output=True,
        text=True,
        check=False,
    )


@pytest.mark.parametrize("importado", ["radar.catalogo.publico", "radar.common"])
def test_aceita_import_permitido_entre_modulos(projeto: Path, importado: str) -> None:
    resultado = verificar_import(projeto, "alertas/domain.py", importado)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr


def test_reprova_import_interno_de_outro_modulo(projeto: Path) -> None:
    resultado = verificar_import(
        projeto, "alertas/domain.py", "radar.catalogo.adapters"
    )

    assert resultado.returncode == 1
    assert "radar.alertas.domain -> radar.catalogo.adapters" in resultado.stdout


@pytest.mark.parametrize("biblioteca", ["sqlalchemy", "httpx"])
@pytest.mark.parametrize(
    ("arquivo", "modulo"),
    [
        ("alertas/domain.py", "radar.alertas.domain"),
        ("alertas/ports.py", "radar.alertas.ports"),
        ("alertas/use_cases/__init__.py", "radar.alertas.use_cases"),
    ],
)
def test_reprova_infraestrutura_no_nucleo(
    projeto: Path, arquivo: str, modulo: str, biblioteca: str
) -> None:
    resultado = verificar_import(projeto, arquivo, biblioteca)

    assert resultado.returncode == 1
    assert f"{modulo} -> {biblioteca}" in resultado.stdout
