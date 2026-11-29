"""
Testes da guarda de visibilidade que abre o CodeQL, a revisão de dependências e o Scorecard.

Em repositório privado no plano gratuito, essas três análises não estão disponíveis, e cada
workflow começa por um passo que pergunta a visibilidade à API e grava ``publico=true`` só para
``public``. Esse caminho privado não roda no CI do próprio modelo, que é público, então os testes
executam o passo fora do GitHub e conferem, no texto do workflow, a ligação do passo à análise: o
``id``, a saída do job e o ``needs`` e o ``if`` de cada job que ela libera.
Isolamento: o trecho de shell é lido dos workflows como texto (sem biblioteca de YAML) e roda em
Bash, com um ``gh`` falso na frente do ``PATH``, que devolve a visibilidade pedida e grava os
argumentos recebidos; nada fala com a rede. Sem Bash na máquina, os testes que executam o trecho
são pulados.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# A pasta dos workflows, a partir da raiz do repositório (um nível acima da pasta de testes).
_WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"

# Os três workflows que abrem com a guarda; o primeiro é a referência dos outros dois.
_COM_GUARDA = ["codeql.yml", "dependency-review.yml", "scorecard.yml"]

# O nome do passo procurado em cada workflow: renomeá-lo quebra a extração, de propósito.
_NOME_DO_PASSO = "Consulta a visibilidade pela API"

# O repositório que o GitHub informaria ao passo; o ``gh`` falso precisa recebê-lo na consulta.
_REPOSITORIO = "dono-exemplo/repo-exemplo"

# O Bash que executa o trecho: no Linux, o do sistema; no Windows, o do Git for Windows.
_BASH = shutil.which("bash")

# O ``gh`` falso: grava um argumento por linha e responde a visibilidade, como o ``--jq`` faria.
_GH_FALSO = """\
#!/usr/bin/env bash
printf '%s\\n' "$@" > "${GH_ARGUMENTOS}"
printf '%s\\n' "${GH_RESPOSTA}"
"""

# Os testes que executam o trecho precisam de Bash, então a marca é compartilhada.
_precisa_de_bash = pytest.mark.skipif(_BASH is None, reason="não há Bash nesta máquina")


# ---------------------------------------------------------------------------
# Auxiliares
# ---------------------------------------------------------------------------


def _recuo(linha: str) -> int:
    """
    Mede o recuo de uma linha.

    Args:
        linha (str): A linha do arquivo.

    Returns:
        int: Quantos espaços vêm antes do primeiro caractere visível.
    """
    return len(linha) - len(linha.lstrip(" "))


def _trecho_da_consulta(workflow: str) -> str | None:
    """
    Extrai o bloco ``run: |`` do passo da guarda de um workflow.

    Args:
        workflow (str): O nome do arquivo em ``.github/workflows``.

    Returns:
        str | None: O shell do passo, sem o recuo do YAML; ``None`` quando o passo ou o bloco
        ``run: |`` dele não está no arquivo.
    """
    linhas = (_WORKFLOWS / workflow).read_text(encoding="utf-8").splitlines()

    # 1. A linha que abre o passo, pelo nome.
    abertura = f"- name: {_NOME_DO_PASSO}"
    inicio = next((i for i, linha in enumerate(linhas) if linha.strip() == abertura), None)
    if inicio is None:
        return None

    # 2. O `run: |` do mesmo passo: a busca para no próximo item da lista de passos.
    recuo_do_passo = _recuo(linhas[inicio])
    run = None
    for i in range(inicio + 1, len(linhas)):
        linha = linhas[i]
        if linha.strip() and _recuo(linha) <= recuo_do_passo:
            break
        if linha.strip() == "run: |":
            run = i
            break
    if run is None:
        return None

    # 3. O corpo do bloco: as linhas mais recuadas que o `run:`, até a primeira que não é.
    corpo: list[str] = []
    for linha in linhas[run + 1 :]:
        if linha.strip() and _recuo(linha) <= _recuo(linhas[run]):
            break
        corpo.append(linha)
    return textwrap.dedent("\n".join(corpo)).strip() + "\n"


def _jobs(workflow: str) -> dict[str, list[str]]:
    """
    Separa os jobs de um workflow, cada um com as próprias linhas.

    Args:
        workflow (str): O nome do arquivo em ``.github/workflows``.

    Returns:
        dict[str, list[str]]: O nome de cada job (a chave de dois espaços abaixo de ``jobs:``) e as
        linhas dele, sem a linha do nome.
    """
    linhas = (_WORKFLOWS / workflow).read_text(encoding="utf-8").splitlines()
    jobs: dict[str, list[str]] = {}
    atual: list[str] | None = None
    for linha in linhas[linhas.index("jobs:") + 1 :]:
        if linha.strip() and _recuo(linha) == 0:
            break
        cabecalho = re.fullmatch(r"  ([\w-]+):", linha)
        if cabecalho:
            atual = jobs.setdefault(cabecalho[1], [])
        elif atual is not None:
            atual.append(linha)
    return jobs


def _chaves(linhas: list[str], recuo: int) -> list[str]:
    """
    Lista as linhas de um bloco que estão num recuo exato.

    Args:
        linhas (list[str]): As linhas do bloco.
        recuo (int): O recuo das chaves procuradas.

    Returns:
        list[str]: As linhas nesse recuo, sem o recuo.
    """
    return [linha.strip() for linha in linhas if linha.strip() and _recuo(linha) == recuo]


def _bloco(linhas: list[str], chave: str) -> list[str]:
    """
    Extrai as linhas filhas de uma chave do YAML.

    Args:
        linhas (list[str]): As linhas em que a chave está.
        chave (str): A linha da chave, sem o recuo (``outputs:``).

    Returns:
        list[str]: As linhas mais recuadas que a chave, até a primeira que não é; vazia quando a
        chave não está nas linhas.
    """
    inicio = next((i for i, linha in enumerate(linhas) if linha.strip() == chave), None)
    if inicio is None:
        return []
    filhas = []
    for linha in linhas[inicio + 1 :]:
        if linha.strip() and _recuo(linha) <= _recuo(linhas[inicio]):
            break
        filhas.append(linha)
    return filhas


def _executar(trecho: str, resposta: str, pasta: Path) -> tuple[str, list[str]]:
    """
    Executa o trecho da guarda em Bash, com o ``gh`` falso respondendo uma visibilidade.

    Args:
        trecho (str): O shell extraído do workflow.
        resposta (str): A visibilidade que o ``gh`` falso devolve.
        pasta (Path): Uma pasta temporária vazia, só deste teste.

    Returns:
        tuple[str, list[str]]: O conteúdo do ``$GITHUB_OUTPUT`` e os argumentos que o ``gh`` falso
        recebeu, um por item.
    """
    assert _BASH is not None
    binarios = pasta / "bin"
    binarios.mkdir()
    gh = binarios / "gh"
    gh.write_text(_GH_FALSO, encoding="utf-8", newline="\n")
    gh.chmod(0o755)
    script = pasta / "passo.sh"
    script.write_text(trecho, encoding="utf-8", newline="\n")
    saida = pasta / "github_output"
    argumentos = pasta / "argumentos"

    ambiente = {
        **os.environ,
        "PATH": f"{binarios}{os.pathsep}{os.environ.get('PATH', '')}",
        "GITHUB_REPOSITORY": _REPOSITORIO,
        # Barras normais servem ao Bash do Linux e ao do Git for Windows.
        "GITHUB_OUTPUT": saida.as_posix(),
        "GH_ARGUMENTOS": argumentos.as_posix(),
        "GH_RESPOSTA": resposta,
    }
    # As mesmas opções com que o GitHub executa um passo `run:` com `shell: bash`. O S603 não se
    # aplica: o executável é o Bash achado no PATH, e o script vem dos workflows do repositório.
    subprocess.run(  # noqa: S603
        [_BASH, "--noprofile", "--norc", "-eo", "pipefail", script.as_posix()],
        env=ambiente,
        check=True,
        capture_output=True,
        timeout=30,
    )
    return (
        saida.read_text(encoding="utf-8"),
        argumentos.read_text(encoding="utf-8").splitlines(),
    )


# ---------------------------------------------------------------------------
# Testes
# ---------------------------------------------------------------------------


def test_o_trecho_da_consulta_e_o_mesmo_nos_tres_workflows() -> None:
    trechos = {nome: _trecho_da_consulta(nome) for nome in _COM_GUARDA}
    referencia = trechos[_COM_GUARDA[0]]

    # Controle positivo: o passo foi achado e é a consulta, então a igualdade não é entre vazios.
    assert referencia is not None
    assert "gh api" in referencia
    assert "GITHUB_OUTPUT" in referencia
    assert {nome: trecho for nome, trecho in trechos.items() if trecho != referencia} == {}


@pytest.mark.parametrize("workflow", _COM_GUARDA)
def test_a_saida_da_consulta_chega_a_condicao_de_cada_analise(workflow: str) -> None:
    jobs = _jobs(workflow)
    guarda = jobs.pop("visibilidade")

    # 1. O passo da consulta, com o id que a saída do job cita e nenhuma chave que o condicione.
    passo = _bloco(guarda, f"- name: {_NOME_DO_PASSO}")
    assert _chaves(passo, 8) == ["id: consulta", "env:", "run: |"]

    # 2. A saída do job, lida do passo.
    saidas = [linha.strip() for linha in _bloco(guarda, "outputs:") if linha.strip()]
    assert saidas == ["publico: ${{ steps.consulta.outputs.publico }}"]

    # 3. Todo outro job depende da guarda e só roda com `publico` verdadeiro.
    assert jobs
    for nome, linhas in jobs.items():
        ligacao = [c for c in _chaves(linhas, 4) if c.startswith(("needs:", "if:"))]
        assert sorted(ligacao) == [
            "if: needs.visibilidade.outputs.publico == 'true'",
            "needs: visibilidade",
        ], nome


@_precisa_de_bash
@pytest.mark.parametrize("workflow", _COM_GUARDA)
@pytest.mark.parametrize(
    ("resposta", "esperado"),
    [("public", "true"), ("private", "false"), ("internal", "false")],
    ids=["publico", "privado", "interno"],
)
def test_a_guarda_libera_a_analise_so_em_repositorio_publico(
    workflow: str, resposta: str, esperado: str, tmp_path: Path
) -> None:
    # O caso público é o controle positivo dos outros dois: o mesmo trecho grava `true` quando deve.
    trecho = _trecho_da_consulta(workflow)
    assert trecho is not None

    saida, argumentos = _executar(trecho, resposta, tmp_path)

    # Os argumentos provam que o `gh` falso rodou e que a consulta foi ao repositório do run.
    assert argumentos == ["api", f"repos/{_REPOSITORIO}", "--jq", ".visibility"]
    assert saida == f"publico={esperado}\n"


@_precisa_de_bash
@pytest.mark.parametrize("workflow", _COM_GUARDA)
@pytest.mark.parametrize("resposta", ["", "null", "outra"], ids=["vazia", "nula", "desconhecida"])
def test_uma_visibilidade_inesperada_falha_em_vez_de_pular_a_analise(
    workflow: str, resposta: str, tmp_path: Path
) -> None:
    trecho = _trecho_da_consulta(workflow)
    assert trecho is not None

    with pytest.raises(subprocess.CalledProcessError) as erro:
        _executar(trecho, resposta, tmp_path)

    # A falha é a do valor, com o aviso no log, e não a de um comando que nem rodou.
    assert b"::error::Visibilidade inesperada" in erro.value.stdout
    assert (tmp_path / "argumentos").exists()
    assert not (tmp_path / "github_output").exists()
