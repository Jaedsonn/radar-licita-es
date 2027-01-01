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


MODULOS = "src/radar/modules"


@pytest.fixture
def projeto(tmp_path: Path) -> Path:
    """Copia o projeto com dois módulos de mentira, para não depender dos reais."""
    shutil.copytree(RAIZ / "src", tmp_path / "src")
    shutil.copy(RAIZ / "pyproject.toml", tmp_path)
    for modulo in ("origem", "destino"):
        for pasta in ("", "use_cases", "adapters", "adapters/outbound"):
            (tmp_path / MODULOS / modulo / pasta).mkdir()
            (tmp_path / MODULOS / modulo / pasta / "__init__.py").touch()
        for arquivo in ("domain.py", "ports.py", "publico.py"):
            (tmp_path / MODULOS / modulo / arquivo).touch()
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


@pytest.mark.parametrize("importado", ["radar.modules.destino.publico", "radar.shared"])
def test_aceita_import_permitido_entre_modulos(projeto: Path, importado: str) -> None:
    resultado = verificar_import(projeto, "modules/origem/domain.py", importado)

    assert resultado.returncode == 0, resultado.stdout + resultado.stderr


@pytest.mark.parametrize(
    ("arquivo", "importado"),
    [
        # Outro módulo, sem passar pelo publico.py
        ("modules/origem/domain.py", "radar.modules.destino.adapters"),
        # Núcleo que conhece a própria borda
        (
            "modules/origem/use_cases/__init__.py",
            "radar.modules.origem.adapters.outbound",
        ),
        ("modules/origem/domain.py", "radar.modules.origem.use_cases"),
        # Código compartilhado que conhece um módulo
        ("shared/__init__.py", "radar.modules.origem.publico"),
    ],
)
def test_reprova_dependencia_proibida(
    projeto: Path, arquivo: str, importado: str
) -> None:
    resultado = verificar_import(projeto, arquivo, importado)

    importador = arquivo.removesuffix(".py").removesuffix("/__init__").replace("/", ".")
    assert resultado.returncode == 1
    assert f"radar.{importador} -> {importado}" in resultado.stdout


@pytest.mark.parametrize("biblioteca", ["sqlalchemy", "fastapi", "jwt"])
@pytest.mark.parametrize("arquivo", ["domain.py", "ports.py", "use_cases/__init__.py"])
def test_reprova_infraestrutura_no_nucleo(
    projeto: Path, arquivo: str, biblioteca: str
) -> None:
    resultado = verificar_import(projeto, f"modules/origem/{arquivo}", biblioteca)

    nucleo = arquivo.removesuffix(".py").removesuffix("/__init__")
    assert resultado.returncode == 1
    assert f"radar.modules.origem.{nucleo} -> {biblioteca}" in resultado.stdout
