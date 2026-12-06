"""
Testes do script de partida da cópia (``scripts/partida.py``).

Isolamento: cada teste roda o script sobre uma cópia dos arquivos do modelo numa pasta temporária,
com um repositório Git próprio (ADR-9). A lista de arquivos vem, uma vez por sessão, do
``git ls-files`` do repositório real (os rastreados e os novos ainda não commitados, sem os
ignorados); do repositório real o Git só lê. O repositório da cópia roda com a configuração global
vazia (``GIT_CONFIG_GLOBAL`` para um arquivo vazio e ``GIT_CONFIG_NOSYSTEM=1``) e sem as variáveis
``GIT_*`` herdadas (o hook de pre-commit define ``GIT_INDEX_FILE``), para que nem o hook, nem a
assinatura de commit, nem o ``user.name`` de quem roda a suíte mudem o resultado.

"Árvore intocada" é o hash de todos os arquivos fora de ``.git/``, antes e depois. Nenhum teste usa
a rede, e o tempo-limite do git é simulado levantando ``TimeoutExpired`` na hora, sem espera.
"""

from __future__ import annotations

import dataclasses
import datetime
import hashlib
import os
import re
import shutil
import subprocess
import sys
import tomllib
from collections.abc import Callable, Sequence
from pathlib import Path
from types import SimpleNamespace

import pytest

import partida

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# O repositório real, de onde sai a lista de arquivos da cópia.
_REPO_REAL = Path(__file__).resolve().parents[1]

# O git da máquina; a suíte precisa dele (ADR-9).
_GIT = shutil.which("git")

# O remoto da cópia de exemplo e o que sai dele.
_REMOTO = "https://github.com/exemplo/projeto-exemplo.git"
_PACOTE = "projeto_exemplo"

# O autor que os testes passam quando o autor não é o assunto.
_AUTOR = "Pessoa Exemplo"

# O ano que os testes injetam no aviso de copyright.
_ANO = 2031

# O que a cópia não leva, na ordem em que a partida apaga. Escrita aqui, e não lida do script: um
# item que saísse da lista do script sairia junto da conferência.
_APAGADOS = [
    "CLAUDE.md",
    "specs",
    "CHANGELOG.md",
    "README.en.md",
    "docs/images",
    "docs/stability.md",
    "tests/test_readmes.py",
    "tests/test_partida.py",
    "tests/test_impessoalidade.py",
    ".github/workflows/partida.yml",
    "scripts/arquivos-da-copia",
    "scripts/partida.py",
]

# A identidade dos commits que os testes fazem, passada por `-c`: a configuração continua sem
# `user.name`, o que o teste do autor ausente precisa.
_IDENTIDADE = ("-c", "user.name=Teste", "-c", "user.email=teste@exemplo.invalid")


# ---------------------------------------------------------------------------
# Ambiente e cópia da árvore
# ---------------------------------------------------------------------------


def _git_da_maquina() -> str:
    """
    Devolve o caminho do git, ou pula o teste quando ele falta.

    Returns:
        str: O caminho do executável.
    """
    if _GIT is None:
        pytest.skip("a suíte do script de partida precisa do git instalado")
    return _GIT


def _ambiente_isolado(configuracao: Path) -> dict[str, str]:
    """
    Monta o ambiente de um git isolado, sem as variáveis ``GIT_*`` de quem roda a suíte.

    Args:
        configuracao (Path): Um arquivo vazio, usado como configuração global.

    Returns:
        dict[str, str]: O ambiente para o ``subprocess``.
    """
    ambiente = {chave: valor for chave, valor in os.environ.items() if not chave.startswith("GIT_")}
    ambiente["GIT_CONFIG_GLOBAL"] = str(configuracao)
    ambiente["GIT_CONFIG_NOSYSTEM"] = "1"
    return ambiente


def _arquivos_do_modelo() -> list[str]:
    """
    Lista os arquivos do modelo: os rastreados e os novos, sem os ignorados.

    Returns:
        list[str]: Os caminhos relativos à raiz que existem na árvore de trabalho.
    """
    saida = subprocess.run(  # noqa: S603
        [_git_da_maquina(), "-C", str(_REPO_REAL), "ls-files", "-z", "-co", "--exclude-standard"],
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout
    return sorted({c for c in saida.split("\0") if c and (_REPO_REAL / c).is_file()})


@pytest.fixture(scope="session")
def base(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """
    Monta, uma vez por sessão, o repositório da cópia com um commit e o remoto de exemplo.

    Args:
        tmp_path_factory (pytest.TempPathFactory): A fábrica de pastas temporárias.

    Returns:
        Path: A raiz do repositório base, que cada teste copia.
    """
    pasta = tmp_path_factory.mktemp("base")
    configuracao = pasta / "gitconfig-vazio"
    configuracao.touch()
    raiz = pasta / "copia"
    for caminho in _arquivos_do_modelo():
        destino = raiz / caminho
        destino.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(_REPO_REAL / caminho, destino)
    ambiente = _ambiente_isolado(configuracao)
    for argumentos in (
        ("init", "-q", "-b", "main"),
        ("remote", "add", "origin", _REMOTO),
        ("add", "-A"),
        (*_IDENTIDADE, "commit", "-q", "-m", "base"),
    ):
        subprocess.run(  # noqa: S603
            [_git_da_maquina(), "-C", str(raiz), *argumentos], env=ambiente, check=True
        )
    return raiz


@pytest.fixture
def copia(base: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """
    Copia o repositório base para a pasta do teste, com o git isolado no ambiente.

    Args:
        base (Path): O repositório base da sessão.
        tmp_path (Path): A pasta do teste.
        monkeypatch (pytest.MonkeyPatch): Isola as variáveis de ambiente do git.

    Returns:
        Path: A raiz da cópia, pronta para a partida.
    """
    configuracao = tmp_path / "gitconfig-vazio"
    configuracao.touch()
    for chave in [chave for chave in os.environ if chave.startswith("GIT_")]:
        monkeypatch.delenv(chave)
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(configuracao))
    monkeypatch.setenv("GIT_CONFIG_NOSYSTEM", "1")
    raiz = tmp_path / "copia"
    shutil.copytree(base, raiz)
    return raiz


def git(raiz: Path, *argumentos: str) -> str:
    """
    Roda um comando do git na cópia, com o ambiente isolado do teste.

    Args:
        raiz (Path): A raiz da cópia.
        *argumentos (str): Os argumentos depois de ``git -C <raiz>``.

    Returns:
        str: O stdout.
    """
    return subprocess.run(  # noqa: S603
        [_git_da_maquina(), "-C", str(raiz), *argumentos],
        capture_output=True,
        encoding="utf-8",
        check=True,
    ).stdout


def commitar(raiz: Path) -> None:
    """
    Commita tudo o que mudou na cópia, para a árvore voltar a ficar limpa.

    Args:
        raiz (Path): A raiz da cópia.
    """
    git(raiz, "add", "-A")
    git(raiz, *_IDENTIDADE, "commit", "-q", "-m", "preparo do teste")


def hash_da_arvore(raiz: Path) -> dict[str, str]:
    """
    Tira a impressão de cada arquivo e pasta fora de ``.git/``.

    Args:
        raiz (Path): A raiz da cópia.

    Returns:
        dict[str, str]: Caminho → hash do conteúdo, ou ``"pasta"``.
    """
    impressao = {}
    for caminho in sorted(raiz.rglob("*")):
        relativo = caminho.relative_to(raiz)
        if relativo.parts[0] == ".git":
            continue
        if caminho.is_dir():
            impressao[relativo.as_posix()] = "pasta"
        else:
            impressao[relativo.as_posix()] = hashlib.sha256(caminho.read_bytes()).hexdigest()
    return impressao


def rodar(
    raiz: Path,
    capsys: pytest.CaptureFixture[str],
    *argumentos: str,
    executor: partida.Executor = partida.executar_processo,
    localizar: Callable[[str], str | None] = partida.localizar_executavel,
) -> tuple[int, str, str]:
    """
    Roda a partida pela ``main``, com o ano injetado.

    Args:
        raiz (Path): A raiz da cópia.
        capsys (pytest.CaptureFixture[str]): Captura a saída.
        *argumentos (str): Os argumentos da linha de comando.
        executor (partida.Executor): Quem executa o git.
        localizar (Callable[[str], str | None]): Acha o git no ``PATH``.

    Returns:
        tuple[int, str, str]: O código de saída, o stdout e o stderr.
    """
    codigo = partida.main(
        list(argumentos), raiz=raiz, executor=executor, localizar=localizar, ano=_ANO
    )
    capturado = capsys.readouterr()
    return codigo, capturado.out, capturado.err


def ler_entradas(
    raiz: Path,
    *,
    repo: str | None = None,
    pacote: str | None = None,
    autor: str | None = _AUTOR,
    descricao: str | None = None,
    gravar: bool = False,
) -> partida.Entradas:
    """
    Chama ``partida.ler_entradas`` com os padrões da linha de comando e o ano injetado.

    Args:
        raiz (Path): A raiz da cópia.
        repo (str | None): O ``--repo``.
        pacote (str | None): O ``--pacote``.
        autor (str | None): O ``--autor``; ``None`` para usar o ``git config``.
        descricao (str | None): O ``--descricao``.
        gravar (bool): Se é o modo que grava.

    Returns:
        partida.Entradas: As entradas validadas.
    """
    return partida.ler_entradas(
        raiz,
        partida.Git(raiz, _git_da_maquina()),
        repo=repo,
        pacote=pacote,
        autor=autor,
        descricao=descricao,
        gravar=gravar,
        ano=_ANO,
    )


def montar_plano(raiz: Path, *, descricao: str | None = None) -> partida.Plano:
    """
    Monta o plano da cópia de exemplo sem gravar nada.

    Args:
        raiz (Path): A raiz da cópia.
        descricao (str | None): O ``--descricao``.

    Returns:
        partida.Plano: O plano.
    """
    entradas = ler_entradas(raiz, descricao=descricao)
    return partida.montar_plano(raiz, entradas, partida.Git(raiz, _git_da_maquina()))


# ---------------------------------------------------------------------------
# Nomes (RF-01, RF-02)
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("url", "esperado"),
    [
        ("https://github.com/exemplo/projeto-exemplo", ("exemplo", "projeto-exemplo")),
        ("https://github.com/exemplo/projeto-exemplo.git", ("exemplo", "projeto-exemplo")),
        ("git@github.com:exemplo/projeto-exemplo.git", ("exemplo", "projeto-exemplo")),
        ("ssh://git@github.com/exemplo/projeto-exemplo.git", ("exemplo", "projeto-exemplo")),
        ("git@github.com:Pessoa-1/Meu.Projeto_X\n", ("Pessoa-1", "Meu.Projeto_X")),
    ],
)
def test_repo_do_remoto_aceita_as_tres_formas_do_github(
    url: str, esperado: tuple[str, str]
) -> None:
    assert partida.repo_do_remoto(url) == esperado


@pytest.mark.parametrize(
    "url",
    [
        "https://gitlab.com/exemplo/projeto-exemplo.git",
        "https://usuario:token@github.com/exemplo/projeto-exemplo.git",
        "https://github.com/exemplo",
        "https://github.com/exemplo/projeto/outra-coisa",
        "https://github.com/-exemplo/projeto",
        "",
    ],
)
def test_repo_do_remoto_recusa_o_que_nao_e_repositorio_do_github(url: str) -> None:
    assert partida.repo_do_remoto(url) is None


def test_o_remoto_ssh_vira_o_repositorio_da_copia(copia: Path) -> None:
    git(copia, "remote", "set-url", "origin", "git@github.com:outra-pessoa/Outro.Nome.git")

    entradas = ler_entradas(copia)

    assert (entradas.dono, entradas.nome) == ("outra-pessoa", "Outro.Nome")
    assert (entradas.distribuicao, entradas.pacote) == ("outro-nome", "outro_nome")


def test_o_nome_do_repositorio_e_normalizado_pela_pep_503(copia: Path) -> None:
    entradas = ler_entradas(copia, repo="exemplo/Meu.Projeto_X")

    assert entradas.distribuicao == "meu-projeto-x"
    assert entradas.pacote == "meu_projeto_x"


def test_o_pacote_dado_vence_o_derivado(copia: Path) -> None:
    entradas = ler_entradas(copia, pacote="outro_pacote")

    assert entradas.pacote == "outro_pacote"
    assert entradas.distribuicao == "projeto-exemplo"


def test_o_repo_dado_vence_o_remoto(copia: Path) -> None:
    entradas = ler_entradas(copia, repo="outra-pessoa/outra-coisa")

    assert (entradas.dono, entradas.nome, entradas.pacote) == (
        "outra-pessoa",
        "outra-coisa",
        "outra_coisa",
    )


def test_o_autor_vem_do_git_config_e_o_dado_vence(copia: Path) -> None:
    git(copia, "config", "user.name", "Pessoa do Git")

    assert ler_entradas(copia, autor=None).autor == "Pessoa do Git"
    assert ler_entradas(copia, autor="Outra Pessoa").autor == "Outra Pessoa"


def test_a_versao_do_modelo_vem_do_pyproject(copia: Path) -> None:
    projeto = copia / "pyproject.toml"
    plantado, trocas = re.subn(
        r'^version = ".*"$',
        'version = "9.8.7"',
        projeto.read_text(encoding="utf-8"),
        flags=re.MULTILINE,
    )
    assert trocas == 1
    projeto.write_text(plantado, encoding="utf-8")

    entradas = ler_entradas(copia)

    assert entradas.versao_modelo == "9.8.7"
    assert entradas.ano == _ANO


# ---------------------------------------------------------------------------
# Pré-condições (RF-03, ADR-8)
# ---------------------------------------------------------------------------


def _remoto(url: str) -> Callable[[Path], None]:
    """
    Prepara a cópia com outro remoto ``origin``.

    Args:
        url (str): A URL nova.

    Returns:
        Callable[[Path], None]: O preparo.
    """

    def preparar(raiz: Path) -> None:
        git(raiz, "remote", "set-url", "origin", url)

    return preparar


def _sem_remoto(raiz: Path) -> None:
    git(raiz, "remote", "remove", "origin")


def _arquivo_modificado(raiz: Path) -> None:
    with (raiz / "README.md").open("a", encoding="utf-8") as arquivo:
        arquivo.write("mudança não commitada\n")


def _arquivo_novo(raiz: Path) -> None:
    (raiz / "rascunho.txt").write_text("não rastreado\n", encoding="utf-8")


def _arquivo_novo_escondido(raiz: Path) -> None:
    git(raiz, "config", "status.showUntrackedFiles", "no")
    _arquivo_novo(raiz)
    # Controle: sem opção na linha de comando, o git deste clone não mostra o arquivo.
    assert git(raiz, "status", "--porcelain") == ""


def _submodulo_mudado_escondido(raiz: Path) -> None:
    interno = raiz / "interno"
    interno.mkdir()
    git(interno, "init", "-q")
    git(interno, *_IDENTIDADE, "commit", "-q", "--allow-empty", "-m", "um")
    git(raiz, "-c", "advice.addEmbeddedRepo=false", "add", "interno")
    git(raiz, *_IDENTIDADE, "commit", "-q", "-m", "submódulo")
    git(interno, *_IDENTIDADE, "commit", "-q", "--allow-empty", "-m", "dois")
    git(raiz, "config", "diff.ignoreSubmodules", "all")
    # Controle: sem opção na linha de comando, o git deste clone não mostra a mudança.
    assert git(raiz, "status", "--porcelain") == ""


def _pyproject_trocado(conteudo: bytes) -> Callable[[Path], None]:
    """
    Prepara a cópia com outro conteúdo no ``pyproject.toml``.

    Args:
        conteudo (bytes): O conteúdo novo.

    Returns:
        Callable[[Path], None]: O preparo.
    """

    def preparar(raiz: Path) -> None:
        (raiz / "pyproject.toml").write_bytes(conteudo)

    return preparar


def _pacote_novo_ja_existe(raiz: Path) -> None:
    (raiz / "src" / _PACOTE).mkdir()
    (raiz / "src" / _PACOTE / "outro.py").write_text("", encoding="utf-8")
    commitar(raiz)


def _nada(raiz: Path) -> None:
    del raiz


_PRECONDICOES: list[tuple[str, Sequence[str], Callable[[Path], None], str]] = [
    ("pacote-invalido", ["--pacote", "1abc"], _nada, "não é um nome de import aceito"),
    ("pacote-maiusculo", ["--pacote", "Pacote"], _nada, "não é um nome de import aceito"),
    ("pacote-com-hifen", ["--pacote", "meu-pacote"], _nada, "não é um nome de import aceito"),
    ("pacote-com-espaco", ["--pacote", "meu pacote"], _nada, "não é um nome de import aceito"),
    ("pacote-com-quebra", ["--pacote", "pacote\n"], _nada, "não é um nome de import aceito"),
    ("pacote-ja-existe", [], _pacote_novo_ja_existe, f"src/{_PACOTE}/ já existe"),
    ("pacote-reservado", ["--pacote", "class"], _nada, "palavra reservada"),
    ("pacote-reservado-brando", ["--pacote", "match"], _nada, "palavra reservada"),
    ("pacote-da-stdlib", ["--pacote", "json"], _nada, "biblioteca-padrão"),
    ("pacote-configurar", ["--pacote", "configurar"], _nada, "colide com um módulo"),
    ("pacote-tests", ["--pacote", "tests"], _nada, "colide com um módulo"),
    ("pacote-do-modelo", ["--pacote", "repoblindado"], _nada, "é o do modelo"),
    ("repo-do-modelo", ["--repo", "exemplo/repoblindado"], _nada, "é o do modelo"),
    ("distribuicao-invalida", ["--repo", "exemplo/_x"], _nada, "nome de distribuição válido"),
    ("distribuicao-fim-hifen", ["--repo", "exemplo/x-"], _nada, "nome de distribuição válido"),
    (
        "clone-do-modelo",
        [],
        _remoto("https://github.com/ryanvmorais/repoblindado.git"),
        "é o próprio repoblindado ou um fork dele",
    ),
    (
        "fork-do-modelo",
        [],
        _remoto("git@github.com:outra-pessoa/repoblindado.git"),
        "é o próprio repoblindado ou um fork dele",
    ),
    ("remoto-fora-do-github", [], _remoto("https://gitlab.com/a/b.git"), "não é um repositório"),
    ("sem-remoto", [], _sem_remoto, "não tem o remoto origin"),
    ("repo-mal-formado", ["--repo", "sem-barra"], _nada, "use o formato dono/nome"),
    ("repo-com-resto", ["--repo", "exemplo/projeto/x"], _nada, "use o formato dono/nome"),
    ("repo-com-espaco", ["--repo", "exemplo/projeto x"], _nada, "use o formato dono/nome"),
    ("repo-com-quebra", ["--repo", "exemplo/projeto\n"], _nada, "use o formato dono/nome"),
    ("repo-dono-com-hifen", ["--repo=-exemplo/projeto"], _nada, "use o formato dono/nome"),
    ("repo-dono-com-ponto", ["--repo", "exemplo.x/projeto"], _nada, "use o formato dono/nome"),
    ("autor-com-quebra", ["--autor", "Pessoa\nExemplo"], _nada, "quebra de linha"),
    ("autor-com-controle", ["--autor", "Pessoa‮Exemplo"], _nada, "caractere de controle"),
    ("autor-com-substituto", ["--autor", "Pessoa\udcff"], _nada, "caractere inválido"),
    ("autor-com-separador", ["--autor", "Pessoa\u2028Exemplo"], _nada, "quebra de linha"),
    ("descricao-com-paragrafo", ["--descricao", "uma\u2029duas"], _nada, "quebra de linha"),
    ("autor-vazio", ["--autor", "   "], _nada, "o autor está vazio"),
    ("descricao-com-quebra", ["--descricao", "uma\nduas"], _nada, "quebra de linha"),
    ("arvore-modificada", [], _arquivo_modificado, "mudanças não commitadas"),
    ("arvore-com-arquivo-novo", [], _arquivo_novo, "mudanças não commitadas"),
    ("arvore-escondida", [], _arquivo_novo_escondido, "mudanças não commitadas"),
    ("submodulo-escondido", [], _submodulo_mudado_escondido, "mudanças não commitadas"),
    (
        "pyproject-fora-do-utf8",
        [],
        _pyproject_trocado(b'[project]\nname = "\xff"\n'),
        "não foi possível ler pyproject.toml",
    ),
    (
        "pyproject-invalido",
        [],
        _pyproject_trocado(b"[project\n"),
        "não foi possível ler o pyproject.toml",
    ),
    (
        "pyproject-aninhado",
        [],
        _pyproject_trocado(b"x = " + b"[" * 5000 + b"]" * 5000),
        "não foi possível ler o pyproject.toml",
    ),
    (
        "pyproject-inteiro-enorme",
        [],
        _pyproject_trocado(b"x = " + b"1" * 5000),
        "não foi possível ler o pyproject.toml",
    ),
]


@pytest.mark.parametrize(
    ("argumentos", "preparar", "mensagem"),
    [pytest.param(*caso[1:], id=caso[0]) for caso in _PRECONDICOES],
)
def test_precondicao_que_falha_para_com_2_sem_gravar(
    copia: Path,
    capsys: pytest.CaptureFixture[str],
    argumentos: Sequence[str],
    preparar: Callable[[Path], None],
    mensagem: str,
) -> None:
    preparar(copia)
    antes = hash_da_arvore(copia)
    if "--autor" not in argumentos:
        argumentos = [*argumentos, "--autor", _AUTOR]

    codigo, saida, erro = rodar(copia, capsys, *argumentos)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert mensagem in erro
    assert saida == ""
    assert hash_da_arvore(copia) == antes


def test_sem_autor_nem_user_name_para_com_2(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    antes = hash_da_arvore(copia)

    codigo, _, erro = rodar(copia, capsys, "--simular")

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "falta o autor" in erro
    assert hash_da_arvore(copia) == antes


def test_controle_a_mesma_copia_com_as_entradas_certas_faz_a_partida(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A árvore limpa, o remoto de exemplo e o autor: a partida roda e muda a árvore, o que prova
    # que a árvore intocada dos casos acima vem da pré-condição, não de um teste que não fez nada.
    antes = hash_da_arvore(copia)

    codigo, saida, erro = rodar(copia, capsys, "--autor", _AUTOR)

    assert codigo == partida.SAIDA_OK
    assert erro == ""
    assert "Repositório: exemplo/projeto-exemplo" in saida
    assert "Modo: partida" in saida.splitlines()
    assert hash_da_arvore(copia) != antes


def test_a_simulacao_nao_exige_a_arvore_limpa(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _arquivo_modificado(copia)

    codigo, _, erro = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    assert codigo == partida.SAIDA_OK
    assert erro == ""


def test_fora_da_raiz_do_repositorio_para_com_2(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    codigo, _, erro = rodar(copia / "src", capsys, "--simular", "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "não é a raiz do repositório Git" in erro


def test_fora_de_um_repositorio_git_para_com_2(
    copia: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    (copia / ".git").rename(copia.parent / "git-fora")
    # O git não sobe além da pasta do teste: a resposta não depende de onde a pasta está.
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(copia.parent))

    codigo, _, erro = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert f"{copia} não é um repositório Git;" in erro


def test_sem_git_no_path_para_com_2(copia: Path, capsys: pytest.CaptureFixture[str]) -> None:
    codigo, _, erro = rodar(
        copia, capsys, "--simular", "--autor", _AUTOR, localizar=lambda _nome: None
    )

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "o git não está instalado" in erro


def test_git_que_passa_do_tempo_limite_para_com_2(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    chamadas: list[Sequence[str]] = []

    def lento(argumentos: Sequence[str]) -> partida.Processo:
        chamadas.append(argumentos)
        raise subprocess.TimeoutExpired(argumentos, partida.TEMPO_LIMITE)

    codigo, _, erro = rodar(copia, capsys, "--simular", "--autor", _AUTOR, executor=lento)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert f"o git não respondeu em {partida.TEMPO_LIMITE} s" in erro
    assert len(chamadas) == 1


# ---------------------------------------------------------------------------
# Localização do git
# ---------------------------------------------------------------------------


def _plantar(pasta: Path) -> Path:
    """
    Cria um arquivo executável com o nome do git; nenhum teste o executa.

    Args:
        pasta (Path): Onde criar.

    Returns:
        Path: O arquivo.
    """
    pasta.mkdir(exist_ok=True)
    arquivo = pasta / ("git.exe" if os.name == "nt" else "git")
    arquivo.write_bytes(b"")
    arquivo.chmod(0o755)
    return arquivo


def _nunca_executado(argumentos: Sequence[str]) -> partida.Processo:
    raise AssertionError(f"nada devia ser executado: {argumentos}")


@pytest.mark.parametrize("entrada", [os.pathsep, ".", "sub", "vazia"])
def test_o_git_do_diretorio_atual_nunca_e_usado(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entrada: str,
) -> None:
    # O diretório atual e uma subpasta têm um git; o PATH só os alcança por entrada relativa, ou,
    # no Windows, pela busca no diretório atual que o `which` faz com qualquer PATH ("vazia" é uma
    # pasta absoluta sem nada).
    _plantar(tmp_path)
    _plantar(tmp_path / "sub")
    (tmp_path / "vazia").mkdir()
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("NoDefaultCurrentDirectoryInExePath", raising=False)
    monkeypatch.setenv("PATH", str(tmp_path / "vazia") if entrada == "vazia" else entrada)
    # Controle: o `which` sozinho acharia o arquivo plantado.
    if os.name == "nt" or entrada != "vazia":
        assert shutil.which("git") is not None

    assert partida.localizar_executavel("git") is None

    # E é essa a busca que a linha de comando usa por padrão.
    codigo = partida.main(["--simular"], raiz=tmp_path, executor=_nunca_executado)
    assert codigo == partida.SAIDA_PRECONDICAO
    assert "o git não está instalado" in capsys.readouterr().err


def test_o_git_de_uma_pasta_absoluta_do_path_e_achado(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # As entradas relativas de antes são puladas, e vale a primeira pasta absoluta que o tem.
    _plantar(tmp_path)
    primeiro = _plantar(tmp_path / "primeira")
    _plantar(tmp_path / "segunda")
    (tmp_path / "vazia").mkdir()
    pastas = ["", ".", *(str(tmp_path / nome) for nome in ("vazia", "primeira", "segunda"))]
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("PATH", os.pathsep.join(pastas))

    achado = partida.localizar_executavel("git")

    assert achado is not None
    assert Path(achado).samefile(primeiro)


# ---------------------------------------------------------------------------
# Partida já feita (RF-05)
# ---------------------------------------------------------------------------


def _trocar_nome_no_pyproject(raiz: Path) -> None:
    pyproject = raiz / "pyproject.toml"
    texto = pyproject.read_text(encoding="utf-8")
    pyproject.write_text(texto.replace('name = "repoblindado"', 'name = "outro"'), encoding="utf-8")


def test_partida_ja_feita_sai_0_sem_mudar_nada(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _trocar_nome_no_pyproject(copia)
    (copia / "src" / "repoblindado").rename(copia / "src" / "outro")
    commitar(copia)
    antes = hash_da_arvore(copia)

    codigo, saida, _ = rodar(copia, capsys, "--autor", _AUTOR)

    assert codigo == partida.SAIDA_OK
    assert "A partida já foi feita" in saida
    assert hash_da_arvore(copia) == antes


@pytest.mark.parametrize("metade", ["so-o-nome", "so-a-pasta"])
def test_partida_pela_metade_para_com_2(
    copia: Path, capsys: pytest.CaptureFixture[str], metade: str
) -> None:
    if metade == "so-o-nome":
        _trocar_nome_no_pyproject(copia)
    else:
        (copia / "src" / "repoblindado").rename(copia / "src" / "outro")
    commitar(copia)

    codigo, _, erro = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "a partida ficou pela metade" in erro
    assert "git reset --hard" in erro


# ---------------------------------------------------------------------------
# Plano: trocas, simulação, sobras e caminhos (RF-04, RF-07, RNF-03, ADR-3, ADR-4, ADR-5)
# ---------------------------------------------------------------------------


def test_troca_que_nao_bate_para_com_2_sem_gravar(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    pyproject = copia / "pyproject.toml"
    texto = pyproject.read_text(encoding="utf-8")
    pyproject.write_text(
        texto.replace('packages = ["src/repoblindado"]', 'packages = ["src/repoblindado", "x"]'),
        encoding="utf-8",
    )
    commitar(copia)
    antes = hash_da_arvore(copia)

    codigo, saida, erro = rodar(copia, capsys, "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "pyproject.toml: a partida procurava 'packages = [\"src/repoblindado\"]'" in erro
    assert "achou 0" in erro
    assert saida == ""
    assert hash_da_arvore(copia) == antes


def test_troca_com_contagem_conferida_recusa_ocorrencia_a_mais() -> None:
    troca = partida.Troca("arquivo.txt", "nome", "outro")
    escritos: list[str] = []

    assert partida.aplicar_troca("o nome aqui", troca, escritos) == "o outro aqui"
    assert escritos == ["outro"]
    with pytest.raises(partida.ErroDePrecondicao, match="achou 2"):
        partida.aplicar_troca("nome e nome", troca, [])


def test_troca_de_uma_ou_mais_vezes_recusa_nenhuma() -> None:
    troca = partida.Troca("arquivo.txt", "nome", "outro", None)

    # Controle: uma e duas ocorrências passam.
    assert partida.aplicar_troca("o nome", troca, []) == "o outro"
    assert partida.aplicar_troca("nome e nome", troca, []) == "outro e outro"
    with pytest.raises(partida.ErroDePrecondicao, match="uma ou mais vezes e achou 0"):
        partida.aplicar_troca("nada aqui", troca, [])


def test_troca_escreve_o_texto_literal_sem_interpretar_barras() -> None:
    troca = partida.Troca("pyproject.toml", re.compile(r"^autor$"), r"a\1b\\c")

    assert partida.aplicar_troca("autor", troca, []) == r"a\1b\\c"


def test_simulacao_lista_o_plano_e_nao_grava_nada(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    antes = hash_da_arvore(copia)

    codigo, saida, erro = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    linhas = saida.splitlines()
    assert codigo == partida.SAIDA_OK
    assert erro == ""
    assert "Modo: simulação (nada é gravado)" in linhas
    assert f"  renomear    src/repoblindado → src/{_PACOTE}" in linhas
    assert "  apagar      specs" in linhas
    assert "  reescrever  SECURITY.md" in linhas
    assert f"  alterar     src/{_PACOTE}/__init__.py" in linhas
    assert hash_da_arvore(copia) == antes


def test_as_operacoes_seguem_a_ordem_da_execucao(copia: Path) -> None:
    plano = montar_plano(copia)

    acoes = [operacao.acao for operacao in plano.operacoes]
    renomear = acoes.index(partida.Acao.RENOMEAR)
    assert set(acoes[:renomear]) == {partida.Acao.REESCREVER}
    assert acoes.count(partida.Acao.RENOMEAR) == 1
    assert partida.Acao.ALTERAR in acoes[renomear:]
    apagados = [op.caminho for op in plano.operacoes if op.acao is partida.Acao.APAGAR]
    assert apagados == _APAGADOS


def test_item_da_lista_que_ja_nao_existe_fica_fora_do_plano(copia: Path) -> None:
    (copia / "CHANGELOG.md").unlink()
    commitar(copia)

    plano = montar_plano(copia)

    apagados = [op.caminho for op in plano.operacoes if op.acao is partida.Acao.APAGAR]
    assert apagados == [item for item in _APAGADOS if item != "CHANGELOG.md"]


@pytest.mark.parametrize("descricao", [None, "Faz uma coisa útil."])
def test_a_descricao_so_vira_pendencia_quando_falta(copia: Path, descricao: str | None) -> None:
    pendencias = montar_plano(copia, descricao=descricao).pendencias

    da_descricao = [p for p in pendencias if p.startswith("escreva a descrição do projeto")]
    assert len(da_descricao) == (1 if descricao is None else 0)
    # Controle: as outras pendências continuam nos dois casos.
    assert [p.split(" ")[0] for p in pendencias if p not in da_descricao] == ["a", "revise"]


def test_cada_decisao_citada_na_stack_diz_que_e_do_modelo(copia: Path) -> None:
    stack = copia / "docs" / "stack.md"
    texto = stack.read_text(encoding="utf-8")
    # Uma referência de dois dígitos, para as duas larguras do padrão rodarem.
    assert "(ADR-1)" in texto
    stack.write_text(texto.replace("(ADR-1)", "(ADR-12)", 1), encoding="utf-8", newline="\n")
    commitar(copia)

    plano = montar_plano(copia)

    novo = next(op.conteudo or "" for op in plano.operacoes if op.caminho == "docs/stack.md")
    assert re.findall(r"ADR-\d+\)", novo) == []
    assert "(ADR-12 do modelo)" in novo
    assert "(ADR-2 do modelo)" in novo


def test_os_arquivos_da_copia_saem_preenchidos(copia: Path) -> None:
    plano = montar_plano(copia, descricao="Faz uma coisa útil.")

    conteudo = {op.caminho: op.conteudo or "" for op in plano.operacoes if op.conteudo is not None}
    assert (
        "[formulário de relato privado](https://github.com/exemplo/projeto-exemplo/security/"
        in conteudo["SECURITY.md"]
    )
    assert "\nFaz uma coisa útil.\n" in conteudo["README.md"]
    assert all("{{" not in texto for texto in conteudo.values())


def test_a_arvore_do_modelo_nao_deixa_sobra(copia: Path) -> None:
    plano = montar_plano(copia)

    assert plano.sobras == []


@pytest.mark.parametrize(
    "linha",
    [
        "Veio do RepoBlindado.",
        "Feito por https://github.com/RyanVMorais.",
        "Criado a partir de um Repositório-modelo.",
    ],
)
def test_controle_arquivo_novo_que_cita_o_modelo_vira_sobra(
    copia: Path, capsys: pytest.CaptureFixture[str], linha: str
) -> None:
    # A linha de antes é o quase-acerto: fala de repositório e de modelo, sem citar este.
    texto = f"# Notas\nUm repositório e um modelo.\n{linha}\n"
    (copia / "notas.md").write_text(texto, encoding="utf-8")
    commitar(copia)

    plano = montar_plano(copia)
    _, saida, _ = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    assert plano.sobras == [partida.Sobra("notas.md", 3, linha)]
    assert f"menção ao modelo que a partida não tratou: notas.md:3: {linha}" in saida


def test_link_simbolico_no_caminho_para_com_2(
    copia: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fora = tmp_path / "fora.md"
    fora.write_text("fora da raiz\n", encoding="utf-8")
    (copia / "SECURITY.md").unlink()
    try:
        (copia / "SECURITY.md").symlink_to(fora)
    except OSError as erro:
        pytest.skip(f"o sistema não deixa criar link simbólico sem privilégio: {erro}")
    antes = hash_da_arvore(copia)

    codigo, _, erro_impresso = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "SECURITY.md: o caminho passa por um link simbólico (SECURITY.md)" in erro_impresso
    assert fora.read_text(encoding="utf-8") == "fora da raiz\n"
    assert hash_da_arvore(copia) == antes


def _ligar_pasta(link: Path, alvo: Path) -> None:
    """
    Põe um link de pasta no lugar de um caminho: junção no Windows, link simbólico nos outros.

    Args:
        link (Path): O link a criar.
        alvo (Path): A pasta para onde ele aponta.
    """
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(alvo), str(link))
    else:
        link.symlink_to(alvo, target_is_directory=True)


def test_pyproject_que_e_um_link_para_com_2_antes_de_ser_lido(
    copia: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Uma pasta no lugar do arquivo: lido antes da conferência, o erro seria o da leitura.
    fora = tmp_path / "fora"
    fora.mkdir()
    (copia / "pyproject.toml").unlink()
    _ligar_pasta(copia / "pyproject.toml", fora)

    codigo, _, erro = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "pyproject.toml: o caminho passa por um link simbólico (pyproject.toml)" in erro


def test_a_busca_de_sobras_nao_le_por_um_link_de_pasta(
    copia: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (copia / "notas" / "a").mkdir(parents=True)
    linha = "RepoBlindado marca-fora-da-raiz"
    (copia / "notas" / "a" / "nota.md").write_text(f"{linha}\n", encoding="utf-8")
    commitar(copia)
    # Controle: sem o link, a busca lê o arquivo e o relatório mostra a linha.
    _, saida, _ = rodar(copia, capsys, "--simular", "--autor", _AUTOR)
    assert f"notas/a/nota.md:1: {linha}" in saida

    # A pasta do meio vira um link; o arquivo, o último componente, continua comum.
    fora = tmp_path / "notas-fora"
    (copia / "notas").rename(fora)
    _ligar_pasta(copia / "notas", fora)
    codigo, saida, erro = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "notas/a: o caminho passa por um link simbólico (notas)" in erro
    assert "marca-fora-da-raiz" not in saida + erro


@pytest.mark.skipif(sys.platform != "win32", reason="a junção é um recurso do Windows")
def test_juncao_do_windows_no_caminho_para_com_2(
    copia: Path, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # A junção é o link de pasta que o Windows cria sem privilégio: o mesmo risco, sem o skip.
    fora = tmp_path / "docs-fora"
    (copia / "docs").rename(fora)
    _ligar_pasta(copia / "docs", fora)
    texto = (fora / "stack.md").read_bytes()

    codigo, _, erro = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "docs/stack.md: o caminho passa por um link simbólico (docs)" in erro
    assert (fora / "stack.md").read_bytes() == texto


def test_remoto_com_token_nao_aparece_na_mensagem(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    git(copia, "remote", "set-url", "origin", "https://x:segredo-123@github.com/exemplo/p.git")

    codigo, saida, erro = rodar(copia, capsys, "--simular", "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "o remoto origin não é um repositório do GitHub" in erro
    assert "segredo-123" not in erro + saida


@pytest.mark.parametrize("distribuicao", ["aaa", "projeto-exemplo", "zzz"])
def test_o_lock_troca_o_projeto_e_o_mantem_em_ordem(copia: Path, distribuicao: str) -> None:
    lock = (copia / "uv.lock").read_text(encoding="utf-8")
    entradas = dataclasses.replace(ler_entradas(copia), distribuicao=distribuicao)

    novo = partida.trocar_lock(lock, entradas)

    blocos = novo.split(partida._INICIO_DE_BLOCO)[1:]
    nomes = [partida._nome_do_bloco(bloco) for bloco in blocos]
    projeto = next(bloco for bloco in blocos if partida._FONTE_DO_PROJETO in bloco)
    assert nomes == sorted(nomes)
    assert projeto.startswith(f'name = "{distribuicao}"\nversion = "0.1.0"\n')
    assert "repoblindado" not in novo
    assert set(blocos) - {projeto} == set(lock.split(partida._INICIO_DE_BLOCO)[1:]) - {
        next(b for b in lock.split(partida._INICIO_DE_BLOCO) if partida._FONTE_DO_PROJETO in b)
    }
    assert novo.endswith("]\n")


@pytest.mark.parametrize(
    ("modelo", "mensagem"),
    [("{{nome}} e {{outra}}", "chave desconhecida outra"), ("{{nome}} e {{ x }}", "não é chave")],
)
def test_preencher_recusa_chave_que_nao_existe(modelo: str, mensagem: str) -> None:
    assert partida.preencher("{{nome}}!", {"nome": "projeto"}, "x.md") == "projeto!"
    with pytest.raises(partida.ErroDePrecondicao, match=mensagem):
        partida.preencher(modelo, {"nome": "projeto"}, "x.md")


# ---------------------------------------------------------------------------
# Execução e relatório (RF-04 a RF-11, ADR-5, ADR-6)
# ---------------------------------------------------------------------------

# Uma linha de operação do relatório: o verbo em coluna e o caminho.
_LINHA_DE_OPERACAO = re.compile(r"^  (reescrever|alterar|renomear|apagar) +(\S.*)$")

# O repositório da cópia de exemplo no GitHub.
_URL = "https://github.com/exemplo/projeto-exemplo"


def _operacoes(saida: str) -> list[tuple[str, str]]:
    """
    Separa as linhas de operação do relatório.

    Args:
        saida (str): O stdout da partida ou da simulação.

    Returns:
        list[tuple[str, str]]: O verbo e o caminho de cada operação, na ordem.
    """
    return [
        (achado[1], achado[2])
        for achado in map(_LINHA_DE_OPERACAO.match, saida.splitlines())
        if achado
    ]


def _arquivos(raiz: Path) -> dict[str, bytes]:
    """
    Lê cada arquivo da cópia fora de ``.git/``.

    Args:
        raiz (Path): A raiz da cópia.

    Returns:
        dict[str, bytes]: Caminho relativo → conteúdo.
    """
    return {
        caminho.relative_to(raiz).as_posix(): caminho.read_bytes()
        for caminho in sorted(raiz.rglob("*"))
        if caminho.is_file() and caminho.relative_to(raiz).parts[0] != ".git"
    }


def test_partida_completa_deixa_a_copia_pronta(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Aspas e barra invertida na descrição: o escape de TOML precisa sobreviver ao tomllib.
    descricao = 'Faz uma coisa "útil" com C:\\pasta.'

    codigo, saida, erro = rodar(copia, capsys, "--autor", _AUTOR, "--descricao", descricao)

    assert codigo == partida.SAIDA_OK
    assert erro == ""
    assert "Partida feita, com tudo no índice do Git e nada commitado. Próximos passos:" in saida
    assert "  1. revise o que mudou: git diff --staged" in saida.splitlines()

    # O pyproject.toml, lido como TOML: nomes, versão, descrição, autor e URLs (RF-06 a RF-08).
    with (copia / "pyproject.toml").open("rb") as arquivo:
        pyproject = tomllib.load(arquivo)
    projeto, ferramentas = pyproject["project"], pyproject["tool"]
    assert projeto["name"] == "projeto-exemplo"
    assert projeto["version"] == "0.1.0"
    assert projeto["description"] == descricao
    assert projeto["authors"] == [{"name": _AUTOR}]
    assert projeto["urls"] == {"Homepage": _URL, "Repository": _URL, "Issues": f"{_URL}/issues"}
    assert ferramentas["hatch"]["build"]["targets"]["wheel"]["packages"] == [f"src/{_PACOTE}"]
    assert ferramentas["coverage"]["run"]["source"] == [f"src/{_PACOTE}", "scripts"]
    assert ferramentas["ruff"]["lint"]["isort"]["known-first-party"] == [
        _PACOTE,
        "configurar",
        "auditoria_severidade",
    ]

    # O pacote renomeado e o que o cita.
    assert not (copia / "src" / "repoblindado").exists()
    inicio = (copia / "src" / _PACOTE / "__init__.py").read_text(encoding="utf-8")
    assert 'version("projeto-exemplo")' in inicio
    assert f"from {_PACOTE}." in (copia / "tests" / "test_saudacao.py").read_text(encoding="utf-8")

    # O que é só do modelo sumiu; o que serve à cópia ficou (RF-09).
    assert [item for item in _APAGADOS if (copia / item).exists()] == []
    for fica in ("scripts/configurar.py", "tests/test_configurar.py", ".github/workflows/ci.yml"):
        assert (copia / fica).is_file(), fica
    # A tabela de peças do docs/stack.md não descreve o que a cópia não tem.
    pecas = (copia / "docs" / "stack.md").read_text(encoding="utf-8")
    assert "| `tests/test_configurar.py`" in pecas
    assert [item for item in _APAGADOS if f"| `{item}`" in pecas] == []

    arquivos = _arquivos(copia)
    # Nenhuma chave sobrou; o `${{ }}` é do Actions.
    assert [c for c, b in arquivos.items() if re.search(rb"(?<!\$)\{\{", b)] == []
    assert f"Copyright {_ANO} {_AUTOR}\n".encode() in arquivos["LICENSE"]
    assert f"{_URL}/security/advisories/new".encode() in arquivos["SECURITY.md"]

    # O uv.lock sem o nome do modelo e com os blocos em ordem alfabética (ADR-5).
    lock = arquivos["uv.lock"].decode()
    nomes = [partida._nome_do_bloco(b) for b in lock.split(partida._INICIO_DE_BLOCO)[1:]]
    assert "repoblindado" not in lock
    assert "projeto-exemplo" in nomes
    assert nomes == sorted(nomes)

    # Cada arquivo gravado tem LF; o modelo só aparece nos dois créditos (RF-07, RNF-02).
    gravados = [c for verbo, c in _operacoes(saida) if verbo in {"reescrever", "alterar"}]
    assert {"README.md", "pyproject.toml", "uv.lock", f"src/{_PACOTE}/__init__.py"} <= set(gravados)
    assert [c for c in gravados if b"\r" in arquivos[c]] == []
    citam = {c for c, b in arquivos.items() if partida.MENCOES_AO_MODELO.search(b.decode())}
    assert citam == {"README.md", "docs/stack.md"}

    # Tudo no índice, nada fora dele, e o pacote visto pelo Git como renomeação (ADR-6).
    status = git(copia, "status", "--porcelain").splitlines()
    assert status
    assert [linha for linha in status if linha[1] != " "] == []
    assert f"R  src/repoblindado/saudacao.py -> src/{_PACOTE}/saudacao.py" in status
    assert git(copia, "log", "--oneline").count("\n") == 1


def test_sem_o_ano_injetado_vale_o_corrente(
    copia: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    # O relógio parado num ano diferente do real e do injetado nos outros testes.
    relogio = SimpleNamespace(date=SimpleNamespace(today=lambda: datetime.date(2044, 5, 6)))
    monkeypatch.setattr(partida, "datetime", relogio)

    codigo = partida.main(["--autor", _AUTOR], raiz=copia)

    capsys.readouterr()
    assert codigo == partida.SAIDA_OK
    licenca = (copia / "LICENSE").read_text(encoding="utf-8")
    assert f"Copyright 2044 {_AUTOR}\n" in licenca


def test_a_simulacao_lista_o_mesmo_que_a_partida_faz(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    _, simulada, _ = rodar(copia, capsys, "--simular", "--autor", _AUTOR)
    codigo, feita, _ = rodar(copia, capsys, "--autor", _AUTOR)

    assert codigo == partida.SAIDA_OK
    assert _operacoes(feita) == _operacoes(simulada)
    assert ("apagar", "specs") in _operacoes(feita)
    assert "Próximos passos" not in simulada


def test_segunda_execucao_diz_que_a_partida_ja_foi_feita(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert rodar(copia, capsys, "--autor", _AUTOR)[0] == partida.SAIDA_OK
    commitar(copia)
    antes = hash_da_arvore(copia)

    # Nos dois modos (RF-05).
    for modo in ([], ["--simular"]):
        codigo, saida, erro = rodar(copia, capsys, "--autor", _AUTOR, *modo)

        assert codigo == partida.SAIDA_OK
        assert saida == "A partida já foi feita neste repositório: nada a mudar.\n"
        assert erro == ""
    assert hash_da_arvore(copia) == antes


def test_partida_feita_com_o_pyproject_revertido_para_com_2(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert rodar(copia, capsys, "--autor", _AUTOR)[0] == partida.SAIDA_OK
    commitar(copia)
    git(copia, "checkout", "-q", "HEAD~1", "--", "pyproject.toml")
    commitar(copia)
    antes = hash_da_arvore(copia)

    codigo, _, erro = rodar(copia, capsys, "--autor", _AUTOR)

    assert codigo == partida.SAIDA_PRECONDICAO
    assert "a partida ficou pela metade" in erro
    assert hash_da_arvore(copia) == antes


def test_erro_de_gravacao_sai_1_e_o_git_devolve_a_arvore(
    copia: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    # Uma pasta no lugar de um arquivo que a partida reescreve: a gravação falha sem depender de
    # permissão do sistema, depois de outros cinco arquivos já gravados.
    (copia / "SECURITY.md").unlink()
    (copia / "SECURITY.md").mkdir()
    (copia / "SECURITY.md" / "leia.txt").write_text("uma pasta no lugar\n", encoding="utf-8")
    commitar(copia)
    antes = hash_da_arvore(copia)

    codigo, saida, erro = rodar(copia, capsys, "--autor", _AUTOR)

    assert codigo == partida.SAIDA_ERRO_DE_GRAVACAO
    assert "erro: a partida parou em «reescrever  SECURITY.md»" in erro
    assert erro.endswith("\n  git reset --hard\n  git clean -fd\n")
    assert saida == ""
    # Controle: a falha veio no meio, com parte do plano gravada; as duas linhas a desfazem.
    assert hash_da_arvore(copia) != antes
    git(copia, "reset", "-q", "--hard")
    git(copia, "clean", "-q", "-fd")
    assert hash_da_arvore(copia) == antes


def test_falha_depois_da_renomeacao_o_git_ainda_devolve_a_arvore(copia: Path) -> None:
    plano = montar_plano(copia)
    antes = hash_da_arvore(copia)
    exclusao = next(i for i, op in enumerate(plano.operacoes) if op.acao is partida.Acao.APAGAR)
    # Depois das gravações e da renomeação, um passo que grava numa pasta.
    quebrado = dataclasses.replace(
        plano,
        operacoes=[
            *plano.operacoes[:exclusao],
            partida.Operacao(partida.Acao.ALTERAR, "docs", conteudo="x"),
        ],
    )

    with pytest.raises(partida.ErroDeGravacao, match=r"^alterar +docs: "):
        partida.executar(quebrado, copia, partida.Git(copia, _git_da_maquina()))

    assert (copia / "src" / _PACOTE).is_dir()
    git(copia, "reset", "-q", "--hard")
    git(copia, "clean", "-q", "-fd")
    assert hash_da_arvore(copia) == antes


def test_texto_que_nao_se_grava_em_utf8_e_erro_de_gravacao(copia: Path) -> None:
    plano = montar_plano(copia)
    antes = hash_da_arvore(copia)
    quebrado = dataclasses.replace(
        plano,
        operacoes=[
            *plano.operacoes[:1],
            partida.Operacao(partida.Acao.ALTERAR, "LICENSE", conteudo="\udcff"),
        ],
    )

    with pytest.raises(partida.ErroDeGravacao, match=r"^alterar +LICENSE: .*surrogates"):
        partida.executar(quebrado, copia, partida.Git(copia, _git_da_maquina()))

    # Controle: a operação de antes já estava gravada.
    assert hash_da_arvore(copia) != antes


def test_executar_nao_apaga_o_que_esta_fora_da_lista_fixa(copia: Path) -> None:
    plano = montar_plano(copia)
    antes = hash_da_arvore(copia)
    estranho = dataclasses.replace(
        plano, operacoes=[*plano.operacoes, partida.Operacao(partida.Acao.APAGAR, "pyproject.toml")]
    )
    git_da_copia = partida.Git(copia, _git_da_maquina())

    with pytest.raises(
        partida.ErroDePrecondicao, match=r"não está na lista fixa: pyproject\.toml$"
    ):
        partida.executar(estranho, copia, git_da_copia)
    assert hash_da_arvore(copia) == antes

    # Controle: o mesmo plano, sem o passo estranho, apaga o que está na lista.
    partida.executar(plano, copia, git_da_copia)
    assert not (copia / "specs").exists()
    assert (copia / "pyproject.toml").is_file()


def test_git_add_que_falha_e_erro_de_gravacao(copia: Path) -> None:
    # O índice travado por outro git: tudo já foi gravado, e o erro precisa do caminho de volta.
    def indice_travado(argumentos: Sequence[str]) -> partida.Processo:
        if "add" in argumentos:
            return partida.Processo(128, "", "fatal: Unable to create '.git/index.lock'")
        return partida.executar_processo(argumentos)

    plano = montar_plano(copia)

    with pytest.raises(partida.ErroDeGravacao, match=r"^git add -A: .*index\.lock"):
        partida.executar(plano, copia, partida.Git(copia, _git_da_maquina(), indice_travado))
    assert not (copia / "specs").exists()
