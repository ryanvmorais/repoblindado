"""
Faz a partida de uma cópia do RepoBlindado: o nome, o dono e o autor dela, sem o que é do modelo.

Um repositório criado pelo botão "Use this template" nasce com todos os arquivos do modelo. Este
script, rodado uma vez no clone da cópia, renomeia o pacote de exemplo, troca o nome, o dono e o
autor em cada arquivo que os cita, zera a versão, reescreve o README, a política de segurança, o
guia de contribuição e os formulários do GitHub para a cópia e apaga o que só serve ao modelo (as
specs, o CHANGELOG, o CLAUDE.md, o README em inglês e o próprio script).

Ele trabalha em duas fases. A primeira monta o plano inteiro em memória e valida tudo, sem gravar
nada; o ``--simular`` para aí e mostra o plano. A segunda grava, na ordem do plano, e põe tudo no
índice do Git, sem commitar: o ``git diff --staged`` é a revisão, e ``git reset --hard`` desfaz.
Não usa a rede nem o ``gh``; usa só a biblioteca-padrão e o ``git``.

Uso::

    uv run scripts/partida.py --simular                   # mostra o que mudaria, sem gravar nada
    uv run scripts/partida.py                             # faz a partida
    uv run scripts/partida.py --repo dono/nome --pacote nome --autor "Nome" --descricao "..."

Saída: 0 com a partida feita, simulada ou já feita antes; 1 quando uma gravação falha no meio; 2
quando uma entrada é inválida ou falta uma pré-condição, sempre sem nada gravado.
"""

from __future__ import annotations

import argparse
import datetime
import enum
import io
import keyword
import os
import re
import shutil
import subprocess
import sys
import tomllib
import unicodedata
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Final, override

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# A raiz do repositório: o script mora em `scripts/`. Conferida contra o `git` antes de tudo.
RAIZ: Final = Path(__file__).resolve().parents[1]

# Quanto um comando do git pode levar: todos são locais e respondem em milissegundos.
TEMPO_LIMITE: Final = 30

# Os códigos de saída, os mesmos do `scripts/configurar.py` no que coincidem.
SAIDA_OK: Final = 0
SAIDA_ERRO_DE_GRAVACAO: Final = 1
SAIDA_PRECONDICAO: Final = 2

# O nome do pacote e da distribuição do modelo, e o endereço dele no GitHub: o que a partida
# procura para trocar, e o crédito que ela põe no README e no docs/stack.md da cópia.
NOME_DO_MODELO: Final = "repoblindado"
URL_DO_MODELO: Final = "https://github.com/ryanvmorais/repoblindado"

# A versão com que a cópia começa (RF-08).
VERSAO_INICIAL: Final = "0.1.0"

# O que a cópia não leva, nesta ordem: o script por último, para que uma falha no meio o deixe na
# árvore, pronto para rodar de novo depois do `git reset --hard`.
APAGAR: Final = (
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
)

# A pasta com os arquivos que a cópia recebe inteiros, no mesmo caminho relativo à raiz.
ARQUIVOS_DA_COPIA: Final = "scripts/arquivos-da-copia"

# O que conta como menção ao modelo numa sobra: o nome, o dono dele no GitHub e o tipo de projeto.
MENCOES_AO_MODELO: Final = re.compile(
    "|".join(
        re.escape(termo)
        for termo in (NOME_DO_MODELO, URL_DO_MODELO.split("/")[-2], "repositório-modelo")
    ),
    re.IGNORECASE,
)

# As quatro expressões abaixo não têm âncora: quem as usa chama `fullmatch`, porque o `$` aceitaria
# uma quebra de linha no fim.

# As três formas de URL do GitHub que o remoto `origin` pode ter. O dono não começa por hífen; o
# nome aceita ponto e sublinhado, como o GitHub.
_REMOTO_DO_GITHUB: Final = re.compile(
    r"(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)"
    r"(?P<dono>[A-Za-z0-9][A-Za-z0-9-]*)/(?P<nome>[A-Za-z0-9._-]+?)(?:\.git)?"
)

# `dono/nome`, no formato do `--repo`.
_FORMATO_DO_REPO: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")

# Um nome de distribuição já normalizado (PEP 503) que também é válido (PEP 508): começa e
# termina por letra ou dígito.
_DISTRIBUICAO_VALIDA: Final = re.compile(r"[a-z0-9](?:[a-z0-9-]*[a-z0-9])?")

# Um nome de import aceito: minúsculas, dígitos e sublinhado, sem começar por dígito.
_PACOTE_VALIDO: Final = re.compile(r"[a-z_][a-z0-9_]*")

# Os nomes de import que colidiriam com o que a suíte da cópia importa.
_PACOTES_DA_SUITE: Final = frozenset({"configurar", "tests"})

# As categorias Unicode que não cabem num texto de uma linha: os controles (quebra de linha e
# tabulação), os invisíveis de formatação (como os de direção do texto), o substituto avulso, que
# não se grava em UTF-8, e os separadores de linha e de parágrafo.
_CATEGORIAS_RECUSADAS: Final = frozenset({"Cc", "Cf", "Cs", "Zl", "Zp"})

# Uma chave dos arquivos da cópia: `{{nome}}`.
_CHAVE: Final = re.compile(r"\{\{([a-z_]+)\}\}")

# O que o README da cópia mostra quando a descrição não veio pelo `--descricao`.
_DESCRICAO_A_ESCREVER: Final = (
    "<!-- Escreva aqui, em uma ou duas frases, o que o projeto faz e para quem. -->"
)

# A abertura do docs/stack.md do modelo, que a cópia troca por uma que credita o modelo.
_ABERTURA_DA_STACK: Final = (
    "Cada tecnologia que sustenta o RepoBlindado: o que faz, por que foi escolhida no lugar da "
    "alternativa e os conceitos que valem estudar primeiro.\n"
    "\n"
    "Esta página não é exaustiva: o grafo de versões está no `uv.lock`, e as decisões de cada "
    "funcionalidade ficam nos blocos `### ADR-N` de `specs/*/design.md`. Aqui está o mapa: a "
    "forma do projeto e o raciocínio por trás de cada peça.\n"
    "\n"
    "O projeto é um repositório-modelo: um pacote Python mínimo, só para o portão de qualidade ter "
    "o que checar, cercado pela trilha de segurança.\n"
)

# As linhas do docs/stack.md que descrevem o que só o modelo tem.
_LINHAS_DA_STACK_SO_DO_MODELO: Final = (
    "| `tests/test_readmes.py`             | Mantém o `README.en.md` com a mesma estrutura do "
    "`README.md` (títulos e tabelas).         |\n",
    "| `tests/test_partida.py`             | Roda o script de partida sobre uma cópia da árvore, "
    "com o Git de verdade e sem rede.      |\n",
    "| `tests/test_impessoalidade.py`      | Barra o nome do mantenedor, comando de skill pessoal "
    "e caminho da máquina nos arquivos.   |\n",
    "| `.github/workflows/partida.yml`     | Faz a partida num checkout do modelo e roda o portão "
    "na cópia, e a suíte no Windows.      |\n",
    "- **PyPI e Docker:** o modelo é copiado, não instalado nem executado como imagem; publicação "
    "não faz parte dele.\n",
)

# Um bloco do uv.lock começa por esta linha.
_INICIO_DE_BLOCO: Final = "\n[[package]]\n"

# O bloco do próprio projeto no uv.lock: o único instalado em modo editável.
_FONTE_DO_PROJETO: Final = '\nsource = { editable = "." }\n'


# ---------------------------------------------------------------------------
# Tipos
# ---------------------------------------------------------------------------


class ErroDePrecondicao(Exception):
    """Uma entrada inválida, uma pré-condição que falta ou uma troca que não bateu."""


class PartidaJaFeita(Exception):
    """A partida já rodou nesta cópia: não há nada a mudar."""


class ErroDeGravacao(Exception):
    """
    Uma gravação falhou no meio da execução: parte do plano já está na árvore.

    Attributes:
        passo (str): A linha do relatório da operação que falhou.
        motivo (str): O erro do sistema.
    """

    def __init__(self, passo: str, motivo: str) -> None:
        """
        Guarda o passo e o motivo.

        Args:
            passo (str): A linha do relatório da operação que falhou.
            motivo (str): O erro do sistema.
        """
        super().__init__(f"{passo}: {motivo}")
        self.passo = passo
        self.motivo = motivo


@dataclass(frozen=True)
class Processo:
    """
    O que um processo devolveu.

    Attributes:
        codigo (int): O código de saída.
        saida (str): O stdout, já decodificado.
        erro (str): O stderr, já decodificado.
    """

    codigo: int
    saida: str
    erro: str


# Quem executa o processo do `git`: recebe os argumentos e devolve o resultado, ou levanta
# `subprocess.TimeoutExpired`. A suíte troca esta função para simular o tempo-limite.
Executor = Callable[[Sequence[str]], Processo]


@dataclass(frozen=True)
class Entradas:
    """
    O que a cópia vai ser, já validado.

    Attributes:
        dono (str): O dono do repositório da cópia no GitHub.
        nome (str): O nome do repositório da cópia.
        distribuicao (str): O nome de distribuição, normalizado pela PEP 503.
        pacote (str): O nome de import do pacote.
        autor (str): O autor do ``pyproject.toml`` e o titular do ``LICENSE``.
        descricao (str | None): A descrição do projeto, ou ``None`` se não veio.
        ano (int): O ano do aviso de copyright.
        versao_modelo (str): A versão do modelo de que a cópia parte.
    """

    dono: str
    nome: str
    distribuicao: str
    pacote: str
    autor: str
    descricao: str | None
    ano: int
    versao_modelo: str

    @property
    def url(self) -> str:
        """
        O endereço da cópia no GitHub.

        Returns:
            str: ``https://github.com/<dono>/<nome>``.
        """
        return f"https://github.com/{self.dono}/{self.nome}"


@dataclass(frozen=True)
class Troca:
    """
    Uma troca pontual num arquivo que fica na cópia.

    Attributes:
        arquivo (str): O caminho do arquivo, relativo à raiz, antes da renomeação do pacote.
        antes (str | re.Pattern[str]): O texto exato, ou a expressão, que a troca procura.
        depois (str): O texto que entra no lugar, sem interpretação de grupos.
        vezes (int | None): Quantas vezes o texto aparece; ``None`` aceita uma ou mais.
    """

    arquivo: str
    antes: str | re.Pattern[str]
    depois: str
    vezes: int | None = 1


class Acao(enum.Enum):
    """
    O verbo de cada operação do plano.

    Attributes:
        REESCREVER: Grava o arquivo inteiro a partir de ``scripts/arquivos-da-copia/``.
        ALTERAR: Grava o arquivo com as trocas pontuais aplicadas.
        RENOMEAR: Renomeia a pasta do pacote.
        APAGAR: Apaga um arquivo ou uma pasta da lista fixa.
    """

    REESCREVER = "reescrever"
    ALTERAR = "alterar"
    RENOMEAR = "renomear"
    APAGAR = "apagar"


@dataclass(frozen=True)
class Operacao:
    """
    Um passo do plano.

    Attributes:
        acao (Acao): O que fazer.
        caminho (str): O caminho relativo à raiz, com ``/``.
        destino (str | None): O caminho novo, só em ``RENOMEAR``.
        conteudo (str | None): O conteúdo a gravar, só em ``REESCREVER`` e ``ALTERAR``.
    """

    acao: Acao
    caminho: str
    destino: str | None = None
    conteudo: str | None = None


@dataclass(frozen=True)
class Sobra:
    """
    Uma menção ao modelo que a partida não tratou.

    Attributes:
        arquivo (str): O caminho do arquivo na cópia.
        linha (int): O número da linha, a partir de 1.
        trecho (str): A linha, sem os espaços das pontas.
    """

    arquivo: str
    linha: int
    trecho: str


@dataclass(frozen=True)
class Plano:
    """
    O resultado da primeira fase: tudo o que a partida faria.

    Attributes:
        entradas (Entradas): As entradas validadas.
        operacoes (list[Operacao]): Os passos, na ordem em que a execução os faz.
        sobras (list[Sobra]): As menções ao modelo que nenhuma troca tratou.
        pendencias (list[str]): O que fica para a pessoa fazer depois da partida.
    """

    entradas: Entradas
    operacoes: list[Operacao] = field(default_factory=list)
    sobras: list[Sobra] = field(default_factory=list)
    pendencias: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Chamada ao git
# ---------------------------------------------------------------------------


def localizar_executavel(nome: str) -> str | None:
    """
    Acha um executável nas pastas absolutas do ``PATH``.

    Sozinho, o ``shutil.which`` olha também o diretório atual no Windows, e uma entrada vazia ou
    relativa do ``PATH`` aponta para ele em qualquer sistema. Aqui só vale uma pasta absoluta, para
    um arquivo de mesmo nome no diretório de onde o script roda nunca ser executado.

    Args:
        nome (str): O nome do executável, sem a extensão.

    Returns:
        str | None: O caminho absoluto, ou ``None`` se nenhuma pasta o tiver.
    """
    for entrada in os.environ.get("PATH", os.defpath).split(os.pathsep):
        pasta = Path(entrada)
        if not pasta.is_absolute():
            continue
        # Com a pasta no próprio nome, o `which` olha só ela, e ainda aplica o PATHEXT.
        achado = shutil.which(str(pasta / nome))
        if achado is not None:
            return achado
    return None


def executar_processo(argumentos: Sequence[str]) -> Processo:
    """
    Executa um processo sem shell, com tempo-limite.

    Args:
        argumentos (Sequence[str]): O executável e os argumentos.

    Returns:
        Processo: O código de saída, o stdout e o stderr.

    Raises:
        subprocess.TimeoutExpired: Se o processo passar de ``TEMPO_LIMITE`` segundos.
    """
    # Sem shell e com o caminho absoluto do git, vindo de `localizar_executavel`: nenhum
    # argumento é interpretado por um shell.
    concluido = subprocess.run(  # noqa: S603
        list(argumentos),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=TEMPO_LIMITE,
        check=False,
    )
    return Processo(concluido.returncode, concluido.stdout, concluido.stderr)


class Git:
    """
    O ponto único por onde o script fala com o Git.

    Attributes:
        raiz (Path): A raiz do repositório, passada ao ``git -C``.
        executavel (str): O caminho do ``git``.
    """

    def __init__(self, raiz: Path, executavel: str, executor: Executor = executar_processo) -> None:
        """
        Prepara as chamadas.

        Args:
            raiz (Path): A raiz do repositório.
            executavel (str): O caminho do ``git``.
            executor (Executor): Quem executa o processo; a suíte simula o tempo-limite.
        """
        self.raiz = raiz
        self.executavel = executavel
        self._executor = executor

    def rodar(self, *argumentos: str) -> Processo:
        """
        Roda ``git -C <raiz>`` com os argumentos.

        Args:
            *argumentos (str): Os argumentos depois de ``git -C <raiz>``.

        Returns:
            Processo: O resultado, também quando o código de saída não é zero.

        Raises:
            ErroDePrecondicao: Se o git passar do tempo-limite ou não puder ser executado.
        """
        comando = [self.executavel, "-C", str(self.raiz), *argumentos]
        try:
            return self._executor(comando)
        except subprocess.TimeoutExpired:
            raise ErroDePrecondicao(
                f"o git não respondeu em {TEMPO_LIMITE} s (git {' '.join(argumentos)})"
            ) from None
        except OSError as erro:
            raise ErroDePrecondicao(f"não foi possível executar o git: {erro}") from None

    def saida(self, *argumentos: str) -> str:
        """
        Roda um comando que precisa dar certo e devolve o stdout.

        Args:
            *argumentos (str): Os argumentos depois de ``git -C <raiz>``.

        Returns:
            str: O stdout, sem a quebra de linha do fim.

        Raises:
            ErroDePrecondicao: Se o comando falhar.
        """
        processo = self.rodar(*argumentos)
        if processo.codigo != 0:
            detalhe = processo.erro.strip() or f"código {processo.codigo}"
            raise ErroDePrecondicao(f"git {' '.join(argumentos)} falhou: {detalhe}")
        return processo.saida.rstrip("\n")


def conferir_raiz(raiz: Path, git: Git) -> None:
    """
    Confere que a raiz do script é a raiz do repositório Git.

    Args:
        raiz (Path): A raiz em que o script vai trabalhar.
        git (Git): O acesso ao git.

    Raises:
        ErroDePrecondicao: Se a pasta não for um repositório Git ou não for a raiz dele.
    """
    processo = git.rodar("rev-parse", "--show-toplevel")
    if processo.codigo != 0:
        raise ErroDePrecondicao(
            f"{raiz} não é um repositório Git; rode o script num clone da cópia"
        )
    topo = Path(processo.saida.strip())
    if not topo.is_dir() or not topo.samefile(raiz):
        raise ErroDePrecondicao(
            f"{raiz} não é a raiz do repositório Git ({topo}); rode o script do clone da cópia"
        )


# ---------------------------------------------------------------------------
# Entradas
# ---------------------------------------------------------------------------


def repo_do_remoto(url: str) -> tuple[str, str] | None:
    """
    Extrai o dono e o nome de um remoto do GitHub.

    Args:
        url (str): A URL do remoto.

    Returns:
        tuple[str, str] | None: O dono e o nome, ou ``None`` se a URL não for de um repositório
            do GitHub numa das três formas aceitas.
    """
    achado = _REMOTO_DO_GITHUB.fullmatch(url.strip())
    if achado is None:
        return None
    return achado["dono"], achado["nome"]


def normalizar(nome: str) -> str:
    """
    Normaliza um nome de distribuição pela PEP 503.

    Args:
        nome (str): O nome do repositório.

    Returns:
        str: Em minúsculas, com cada sequência de ``-``, ``_`` e ``.`` trocada por um ``-``.
    """
    return re.sub(r"[-_.]+", "-", nome).lower()


def _texto_de_uma_linha(valor: str, rotulo: str, opcao: str) -> str:
    """
    Valida um texto livre que entra nos arquivos da cópia.

    Args:
        valor (str): O texto.
        rotulo (str): O nome da entrada, para a mensagem.
        opcao (str): A opção que corrige a entrada.

    Returns:
        str: O texto sem os espaços das pontas.

    Raises:
        ErroDePrecondicao: Se o texto for vazio ou tiver quebra de linha, caractere de controle ou
            caractere inválido.
    """
    texto = valor.strip()
    if not texto:
        raise ErroDePrecondicao(f"{rotulo} está vazio; informe com {opcao}")
    if any(unicodedata.category(caractere) in _CATEGORIAS_RECUSADAS for caractere in texto):
        raise ErroDePrecondicao(
            f"{rotulo} tem quebra de linha, caractere de controle ou caractere inválido; informe "
            f"um texto de uma linha com {opcao}"
        )
    return texto


def _ler_pyproject(raiz: Path) -> dict[str, Any]:
    """
    Lê o ``pyproject.toml`` da raiz.

    Args:
        raiz (Path): A raiz do repositório.

    Returns:
        dict[str, Any]: A tabela ``[project]``.

    Raises:
        ErroDePrecondicao: Se o caminho não passar na conferência, o arquivo faltar, não for TOML
            válido ou não tiver ``[project]``.
    """
    texto = _ler_texto(raiz, "pyproject.toml")
    try:
        dados = tomllib.loads(texto)
    except (ValueError, RecursionError) as erro:
        # Além do TOMLDecodeError, o tomllib deixa passar o ValueError de um inteiro grande demais
        # e o RecursionError de um aninhamento extremo.
        raise ErroDePrecondicao(f"não foi possível ler o pyproject.toml: {erro}") from None
    projeto = dados.get("project")
    if not isinstance(projeto, dict):
        raise ErroDePrecondicao("o pyproject.toml não tem a tabela [project]")
    return projeto


def _conferir_partida_pendente(projeto: dict[str, Any], raiz: Path) -> None:
    """
    Confere se a partida ainda não rodou (RF-05).

    Args:
        projeto (dict[str, Any]): A tabela ``[project]`` do ``pyproject.toml``.
        raiz (Path): A raiz do repositório.

    Raises:
        PartidaJaFeita: Se o nome do projeto e a pasta do pacote já são os da cópia.
        ErroDePrecondicao: Se só um dos dois mudou: a partida ficou pela metade.
    """
    nome_trocado = projeto.get("name") != NOME_DO_MODELO
    pasta_trocada = not (raiz / "src" / NOME_DO_MODELO).is_dir()
    if nome_trocado and pasta_trocada:
        raise PartidaJaFeita
    if nome_trocado or pasta_trocada:
        raise ErroDePrecondicao(
            "a partida ficou pela metade: o nome do pyproject.toml e a pasta src/"
            f"{NOME_DO_MODELO}/ não concordam. Volte ao commit de antes da partida "
            "(git reset --hard <commit> e git clean -fd; o git log mostra qual) e rode de novo"
        )


def _ler_repo(git: Git, repo: str | None) -> tuple[str, str]:
    """
    Descobre o dono e o nome da cópia (RF-01).

    Args:
        git (Git): O acesso ao git.
        repo (str | None): O ``--repo``, já no formato ``dono/nome``, ou ``None``.

    Returns:
        tuple[str, str]: O dono e o nome.

    Raises:
        ErroDePrecondicao: Se não houver ``--repo`` e o remoto ``origin`` faltar ou não for do
            GitHub.
    """
    if repo is not None:
        dono, nome = repo.split("/")
        return dono, nome
    processo = git.rodar("remote", "get-url", "origin")
    if processo.codigo != 0:
        raise ErroDePrecondicao(
            "o clone não tem o remoto origin; informe o repositório com --repo dono/nome"
        )
    # A URL do remoto não aparece na mensagem: ela pode trazer um token embutido.
    achado = repo_do_remoto(processo.saida)
    if achado is None:
        raise ErroDePrecondicao(
            "o remoto origin não é um repositório do GitHub (https://github.com/dono/nome, "
            "git@github.com:dono/nome ou ssh://git@github.com/dono/nome); informe o repositório "
            "com --repo dono/nome"
        )
    return achado


def _validar_pacote(pacote: str, *, do_remoto: bool) -> None:
    """
    Recusa um nome de import que a cópia não pode usar (RF-03, ADR-8).

    Args:
        pacote (str): O nome de import.
        do_remoto (bool): Se o nome foi derivado do remoto ``origin``, sem ``--repo`` nem
            ``--pacote``.

    Raises:
        ErroDePrecondicao: Se o nome for inválido, reservado, da biblioteca-padrão, do modelo ou
            de um dos módulos que a suíte importa.
    """
    sugestao = "; escolha outro nome de import com --pacote nome"
    if pacote == NOME_DO_MODELO and do_remoto:
        raise ErroDePrecondicao(
            f"este clone é o próprio {NOME_DO_MODELO} ou um fork dele: a partida é para um "
            'repositório criado pelo botão "Use this template". Para experimentar, passe '
            "--repo dono/nome"
        )
    if pacote == NOME_DO_MODELO:
        raise ErroDePrecondicao(f"o nome de import {pacote} é o do modelo{sugestao}")
    if not _PACOTE_VALIDO.fullmatch(pacote):
        raise ErroDePrecondicao(
            f"{pacote!r} não é um nome de import aceito (minúsculas, dígitos e _, sem começar por "
            f"dígito){sugestao}"
        )
    if keyword.iskeyword(pacote) or keyword.issoftkeyword(pacote):
        raise ErroDePrecondicao(f"{pacote} é palavra reservada do Python{sugestao}")
    if pacote in sys.stdlib_module_names:
        raise ErroDePrecondicao(f"{pacote} é um módulo da biblioteca-padrão{sugestao}")
    if pacote in _PACOTES_DA_SUITE:
        raise ErroDePrecondicao(f"{pacote} colide com um módulo que os testes importam{sugestao}")


def ler_entradas(
    raiz: Path,
    git: Git,
    *,
    repo: str | None,
    pacote: str | None,
    autor: str | None,
    descricao: str | None,
    gravar: bool,
    ano: int,
) -> Entradas:
    """
    Descobre e valida as entradas, na ordem do design (RF-01 a RF-03, RF-05).

    Args:
        raiz (Path): A raiz do repositório.
        git (Git): O acesso ao git.
        repo (str | None): O ``--repo``, ou ``None`` para usar o remoto ``origin``.
        pacote (str | None): O ``--pacote``, ou ``None`` para derivar do nome do repositório.
        autor (str | None): O ``--autor``, ou ``None`` para usar o ``git config user.name``.
        descricao (str | None): O ``--descricao``, ou ``None``.
        gravar (bool): Se o modo grava; só ele exige a árvore limpa.
        ano (int): O ano do aviso de copyright.

    Returns:
        Entradas: As entradas validadas.

    Raises:
        PartidaJaFeita: Se a partida já rodou nesta cópia.
        ErroDePrecondicao: Se uma entrada for inválida ou faltar uma pré-condição.
    """
    # 1. A partida já feita, inteira ou pela metade.
    projeto = _ler_pyproject(raiz)
    _conferir_partida_pendente(projeto, raiz)

    # 2. O repositório, e 3. os nomes que saem dele.
    dono, nome = _ler_repo(git, repo)
    distribuicao = normalizar(nome)
    if not _DISTRIBUICAO_VALIDA.fullmatch(distribuicao):
        raise ErroDePrecondicao(
            f"o nome do repositório {nome!r} não dá um nome de distribuição válido "
            f"({distribuicao!r}): ele precisa começar e terminar por letra ou dígito"
        )
    nome_do_pacote = pacote if pacote is not None else distribuicao.replace("-", "_")
    _validar_pacote(nome_do_pacote, do_remoto=repo is None and pacote is None)

    # 4. O autor e a descrição.
    if autor is None:
        processo = git.rodar("config", "user.name")
        autor = processo.saida if processo.codigo == 0 else ""
        if not autor.strip():
            raise ErroDePrecondicao(
                'falta o autor: configure o git config user.name ou informe --autor "Nome"'
            )
    autor = _texto_de_uma_linha(autor, "o autor", '--autor "Nome"')
    if descricao is not None:
        descricao = _texto_de_uma_linha(descricao, "a descrição", '--descricao "Texto"')

    # 5. A árvore limpa, só no modo que grava: o `git diff` depois mostra só o que a partida fez.
    # As duas opções valem sobre a configuração de quem roda, que pode esconder arquivo não
    # rastreado e submódulo mudado.
    if gravar and git.saida(
        "status", "--porcelain", "--untracked-files=normal", "--ignore-submodules=none"
    ):
        raise ErroDePrecondicao(
            "a árvore tem mudanças não commitadas (git status mostra quais); commite ou descarte "
            "antes, para que o git diff depois mostre só o que a partida mudou"
        )

    # 6. A versão do modelo, lida antes de qualquer troca.
    versao_modelo = projeto.get("version")
    if not isinstance(versao_modelo, str):
        raise ErroDePrecondicao("o pyproject.toml não tem a version do [project]")

    return Entradas(
        dono=dono,
        nome=nome,
        distribuicao=distribuicao,
        pacote=nome_do_pacote,
        autor=autor,
        descricao=descricao,
        ano=ano,
        versao_modelo=versao_modelo,
    )


# ---------------------------------------------------------------------------
# Trocas pontuais
# ---------------------------------------------------------------------------


def _toml(texto: str) -> str:
    """
    Escapa um texto para dentro de uma string básica do TOML.

    Args:
        texto (str): Um texto de uma linha, já sem caractere de controle.

    Returns:
        str: O texto com a barra invertida e as aspas escapadas.
    """
    return texto.replace("\\", "\\\\").replace('"', '\\"')


def trocas_da_copia(entradas: Entradas) -> list[Troca]:
    """
    Monta a tabela de trocas pontuais dos arquivos que ficam na cópia (ADR-3).

    Args:
        entradas (Entradas): As entradas validadas.

    Returns:
        list[Troca]: As trocas, agrupadas por arquivo, na ordem em que se aplicam.
    """
    modelo = NOME_DO_MODELO
    pacote = entradas.pacote
    descricao = _toml(entradas.descricao or "")
    autor = _toml(entradas.autor)
    linha = re.MULTILINE
    abertura = (
        "Cada tecnologia que sustenta este projeto: o que faz, por que foi escolhida no lugar da "
        "alternativa e os conceitos que valem estudar primeiro.\n"
        "\n"
        f"A stack veio do [RepoBlindado]({URL_DO_MODELO}) {entradas.versao_modelo}, o modelo de "
        "que o projeto partiu. As decisões citadas como ADR estão no [design da fundação do "
        f"modelo]({URL_DO_MODELO}/blob/main/specs/001-fundacao/design.md), e o grafo de versões, "
        "no `uv.lock`. Esta página é o mapa: a forma do projeto e o raciocínio por trás de cada "
        "peça.\n"
    )
    return [
        # pyproject.toml: os nomes, a versão, a descrição, o autor e as URLs (RF-06 a RF-08).
        Troca("pyproject.toml", f'name = "{modelo}"', f'name = "{entradas.distribuicao}"'),
        Troca(
            "pyproject.toml",
            re.compile(r'^version = ".*"$', linha),
            f'version = "{VERSAO_INICIAL}"',
        ),
        Troca(
            "pyproject.toml",
            re.compile(r'^description = ".*"$', linha),
            f'description = "{descricao}"',
        ),
        Troca(
            "pyproject.toml",
            re.compile(r"^authors = \[.*\]$", linha),
            f'authors = [{{ name = "{autor}" }}]',
        ),
        Troca("pyproject.toml", URL_DO_MODELO, entradas.url, 3),
        Troca("pyproject.toml", f'packages = ["src/{modelo}"]', f'packages = ["src/{pacote}"]'),
        Troca(
            "pyproject.toml",
            f'source = ["src/{modelo}", "scripts"]',
            f'source = ["src/{pacote}", "scripts"]',
        ),
        Troca(
            "pyproject.toml",
            f'known-first-party = ["{modelo}", "configurar", "partida", "auditoria_severidade"]',
            f'known-first-party = ["{pacote}", "configurar", "auditoria_severidade"]',
        ),
        # O pacote e os testes dele (RF-06).
        Troca(f"src/{modelo}/__init__.py", '"""RepoBlindado:', f'"""{entradas.nome}:'),
        Troca(
            f"src/{modelo}/__init__.py",
            f'version("{modelo}")',
            f'version("{entradas.distribuicao}")',
        ),
        Troca("tests/test_saudacao.py", f"from {modelo}.", f"from {pacote}.", None),
        # O titular e o ano do aviso de copyright (RF-07).
        Troca(
            "LICENSE",
            re.compile(r"^Copyright \d{4} .+$", linha),
            f"Copyright {entradas.ano} {entradas.autor}",
        ),
        # A abertura e as referências às decisões do modelo, e o que só o modelo tem (RF-07).
        Troca("docs/stack.md", _ABERTURA_DA_STACK, abertura),
        Troca("docs/stack.md", re.compile(r"(?<=ADR-\d)\)|(?<=ADR-\d\d)\)"), " do modelo)", 7),
        *(Troca("docs/stack.md", texto, "") for texto in _LINHAS_DA_STACK_SO_DO_MODELO),
    ]


def aplicar_troca(texto: str, troca: Troca, escritos: list[str]) -> str:
    """
    Aplica uma troca, conferindo quantas vezes o texto aparece (ADR-3).

    Args:
        texto (str): O conteúdo do arquivo.
        troca (Troca): A troca.
        escritos (list[str]): Onde guardar o texto que a troca escreveu, para a busca de sobras.

    Returns:
        str: O conteúdo com a troca aplicada.

    Raises:
        ErroDePrecondicao: Se o número de ocorrências for diferente do esperado.
    """
    if isinstance(troca.antes, re.Pattern):
        padrao, procurado = troca.antes, troca.antes.pattern
    else:
        padrao, procurado = re.compile(re.escape(troca.antes)), troca.antes
    achados = sum(1 for _ in padrao.finditer(texto))
    esperado = "uma ou mais vezes" if troca.vezes is None else f"{troca.vezes} vez(es)"
    if (troca.vezes is None and achados == 0) or (
        troca.vezes is not None and achados != troca.vezes
    ):
        raise ErroDePrecondicao(
            f"{troca.arquivo}: a partida procurava {procurado.strip()!r} {esperado} e achou "
            f"{achados}. O arquivo mudou no modelo, e a tabela TROCAS do scripts/partida.py "
            "precisa acompanhar"
        )
    escritos.extend(linha for linha in troca.depois.split("\n") if linha)
    # Uma função no lugar do texto: o `depois` entra literal, sem `\1` nem `\\` interpretados.
    return padrao.sub(lambda _: troca.depois, texto)


def _nome_do_bloco(bloco: str) -> str:
    """
    Lê o nome do pacote de um bloco ``[[package]]`` do ``uv.lock``.

    Args:
        bloco (str): O bloco, sem a linha ``[[package]]``.

    Returns:
        str: O nome, ou vazio se o bloco não começar pela linha ``name``.
    """
    achado = re.match(r'name = "([^"]*)"', bloco)
    return achado[1] if achado else ""


def trocar_lock(texto: str, entradas: Entradas) -> str:
    """
    Troca o nome e a versão do projeto no ``uv.lock``, sem rodar o uv (ADR-5).

    O uv grava os blocos ``[[package]]`` em ordem alfabética, então o bloco do projeto muda de
    lugar junto com o nome.

    Args:
        texto (str): O conteúdo do ``uv.lock``.
        entradas (Entradas): As entradas validadas.

    Returns:
        str: O ``uv.lock`` com o bloco do projeto trocado e na posição certa.

    Raises:
        ErroDePrecondicao: Se o lock não tiver exatamente um bloco editável com nome e versão.
    """
    cabecalho, *blocos = texto.split(_INICIO_DE_BLOCO)
    do_projeto = [i for i, bloco in enumerate(blocos) if _FONTE_DO_PROJETO in bloco]
    if len(do_projeto) != 1:
        raise ErroDePrecondicao(
            f'uv.lock: a partida esperava um bloco do projeto (source = {{ editable = "." }}) e '
            f"achou {len(do_projeto)}; rode uv lock no modelo"
        )
    bloco = blocos.pop(do_projeto[0])
    novo, trocados = re.subn(
        r'\Aname = "[^"]*"\nversion = "[^"]*"\n',
        lambda _: f'name = "{entradas.distribuicao}"\nversion = "{VERSAO_INICIAL}"\n',
        bloco,
    )
    if trocados != 1:
        raise ErroDePrecondicao(
            "uv.lock: o bloco do projeto não começa pelas linhas name e version; rode uv lock no "
            "modelo"
        )
    posicao = next(
        (i for i, outro in enumerate(blocos) if _nome_do_bloco(outro) > entradas.distribuicao),
        len(blocos),
    )
    blocos.insert(posicao, novo)
    return _INICIO_DE_BLOCO.join([cabecalho, *blocos])


# ---------------------------------------------------------------------------
# Plano
# ---------------------------------------------------------------------------


def _conferir_caminho(raiz: Path, relativo: str) -> None:
    """
    Confere que um caminho do plano fica dentro da raiz, sem link simbólico (RNF-03).

    Args:
        raiz (Path): A raiz do repositório.
        relativo (str): O caminho relativo à raiz, com ``/``.

    Raises:
        ErroDePrecondicao: Se o caminho sair da raiz ou passar por um link simbólico.
    """
    partes = PurePosixPath(relativo).parts
    if PurePosixPath(relativo).is_absolute() or ".." in partes:
        raise ErroDePrecondicao(f"{relativo}: caminho fora da raiz do repositório")
    atual = raiz
    for parte in partes:
        atual = atual / parte
        if atual.is_symlink() or atual.is_junction():
            raise ErroDePrecondicao(
                f"{relativo}: o caminho passa por um link simbólico ({atual.relative_to(raiz)}), "
                "e a partida só lê e grava dentro da raiz"
            )
    if not (raiz / relativo).resolve().is_relative_to(raiz.resolve()):
        raise ErroDePrecondicao(f"{relativo}: caminho fora da raiz do repositório")


def _ler_texto(raiz: Path, relativo: str) -> str:
    """
    Lê um arquivo de texto do plano, conferindo o caminho antes.

    Args:
        raiz (Path): A raiz do repositório.
        relativo (str): O caminho relativo à raiz.

    Returns:
        str: O conteúdo, com as quebras de linha normalizadas para LF.

    Raises:
        ErroDePrecondicao: Se o caminho não passar na conferência ou a leitura falhar.
    """
    _conferir_caminho(raiz, relativo)
    try:
        return (raiz / relativo).read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as erro:
        raise ErroDePrecondicao(f"não foi possível ler {relativo}: {erro}") from None


def preencher(modelo: str, valores: dict[str, str], origem: str) -> str:
    """
    Troca cada ``{{chave}}`` de um arquivo da cópia pelo valor dela.

    Args:
        modelo (str): O conteúdo do arquivo de ``scripts/arquivos-da-copia/``.
        valores (dict[str, str]): O valor de cada chave.
        origem (str): O caminho do arquivo, para a mensagem.

    Returns:
        str: O conteúdo preenchido.

    Raises:
        ErroDePrecondicao: Se houver uma chave desconhecida ou um ``{{`` fora de uma chave.
    """
    desconhecidas = sorted({chave for chave in _CHAVE.findall(modelo) if chave not in valores})
    if desconhecidas:
        raise ErroDePrecondicao(f"{origem}: chave desconhecida {', '.join(desconhecidas)}")
    if "{{" in _CHAVE.sub("", modelo):
        raise ErroDePrecondicao(f"{origem}: um {{{{ que não é chave")
    return _CHAVE.sub(lambda achado: valores[achado[1]], modelo)


def _valores_das_chaves(entradas: Entradas) -> dict[str, str]:
    """
    Monta o valor de cada chave dos arquivos da cópia.

    Args:
        entradas (Entradas): As entradas validadas.

    Returns:
        dict[str, str]: Chave → valor.
    """
    return {
        "nome": entradas.nome,
        "dono": entradas.dono,
        "url": entradas.url,
        "url_modelo": URL_DO_MODELO,
        "distribuicao": entradas.distribuicao,
        "pacote": entradas.pacote,
        "autor": entradas.autor,
        "descricao": entradas.descricao or _DESCRICAO_A_ESCREVER,
        "versao_modelo": entradas.versao_modelo,
        "ano": str(entradas.ano),
    }


def _no_pacote_novo(caminho: str, entradas: Entradas) -> str:
    """
    Traduz um caminho da pasta do pacote do modelo para a pasta nova.

    Args:
        caminho (str): O caminho relativo à raiz, antes da renomeação.
        entradas (Entradas): As entradas validadas.

    Returns:
        str: O mesmo caminho depois da renomeação; os de fora do pacote não mudam.
    """
    antiga = f"src/{NOME_DO_MODELO}/"
    if caminho.startswith(antiga):
        return f"src/{entradas.pacote}/{caminho.removeprefix(antiga)}"
    return caminho


def _apagado(caminho: str) -> bool:
    """
    Diz se um caminho some na partida, por estar na lista fixa ou dentro de uma pasta dela.

    Args:
        caminho (str): O caminho relativo à raiz.

    Returns:
        bool: ``True`` se a partida o apaga.
    """
    return any(caminho == item or caminho.startswith(f"{item}/") for item in APAGAR)


def _procurar_sobras(
    raiz: Path,
    git: Git,
    reescritos: set[str],
    alterados: dict[str, tuple[str, list[str]]],
    entradas: Entradas,
) -> list[Sobra]:
    """
    Procura as menções ao modelo que a partida não tratou (ADR-4).

    Args:
        raiz (Path): A raiz do repositório.
        git (Git): O acesso ao git, para a lista dos arquivos rastreados.
        reescritos (set[str]): Os arquivos que a partida reescreve inteiros.
        alterados (dict[str, tuple[str, list[str]]]): Os arquivos com trocas, pelo caminho de
            origem: o conteúdo final e o texto que as trocas escreveram.
        entradas (Entradas): As entradas validadas.

    Returns:
        list[Sobra]: Cada linha que cita o modelo, com o arquivo já no caminho da cópia.

    Raises:
        ErroDePrecondicao: Se a pasta de um arquivo passar por um link ou a leitura falhar.
    """
    sobras: list[Sobra] = []
    for caminho in git.saida("ls-files", "-z").split("\0"):
        if not caminho or caminho in reescritos or _apagado(caminho):
            continue
        escritos: list[str] = []
        if caminho in alterados:
            conteudo, escritos = alterados[caminho]
        else:
            # Um link no lugar do arquivo fica de fora da busca; um link no lugar de uma pasta
            # levaria a leitura para fora da raiz.
            _conferir_caminho(raiz, PurePosixPath(caminho).parent.as_posix())
            arquivo = raiz / caminho
            if arquivo.is_symlink() or not arquivo.is_file():
                continue
            try:
                conteudo = arquivo.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                continue  # arquivo binário: não tem texto a conferir
            except OSError as erro:
                raise ErroDePrecondicao(f"não foi possível ler {caminho}: {erro}") from None
        for numero, linha in enumerate(conteudo.split("\n"), start=1):
            # O texto que uma troca escreveu é o crédito que a própria partida põe (RF-07).
            restante = linha
            for escrito in escritos:
                restante = restante.replace(escrito, "")
            if MENCOES_AO_MODELO.search(restante):
                sobras.append(Sobra(_no_pacote_novo(caminho, entradas), numero, linha.strip()))
    return sobras


def montar_plano(raiz: Path, entradas: Entradas, git: Git) -> Plano:
    """
    Monta o plano inteiro em memória, sem gravar nada (ADR-1).

    Args:
        raiz (Path): A raiz do repositório.
        entradas (Entradas): As entradas validadas.
        git (Git): O acesso ao git, para a lista dos arquivos rastreados.

    Returns:
        Plano: As operações na ordem da execução, as sobras e as pendências.

    Raises:
        ErroDePrecondicao: Se um arquivo da cópia tiver chave inválida, uma troca não bater ou um
            caminho sair da raiz.
    """
    # 1. Os arquivos que a cópia recebe inteiros, com as chaves preenchidas (ADR-2).
    valores = _valores_das_chaves(entradas)
    pasta = raiz / ARQUIVOS_DA_COPIA
    _conferir_caminho(raiz, ARQUIVOS_DA_COPIA)
    if not pasta.is_dir():
        raise ErroDePrecondicao(f"falta a pasta {ARQUIVOS_DA_COPIA}/, com os arquivos da cópia")
    reescritas: list[Operacao] = []
    for arquivo in sorted(p for p in pasta.rglob("*") if not p.is_dir()):
        origem = arquivo.relative_to(raiz).as_posix()
        destino = arquivo.relative_to(pasta).as_posix()
        conteudo = preencher(_ler_texto(raiz, origem), valores, origem)
        _conferir_caminho(raiz, destino)
        reescritas.append(Operacao(Acao.REESCREVER, destino, conteudo=conteudo))

    # 2. As trocas pontuais, arquivo por arquivo, e o uv.lock (ADR-3, ADR-5).
    alterados: dict[str, tuple[str, list[str]]] = {}
    for troca in trocas_da_copia(entradas):
        if troca.arquivo not in alterados:
            alterados[troca.arquivo] = (_ler_texto(raiz, troca.arquivo), [])
        conteudo, escritos = alterados[troca.arquivo]
        alterados[troca.arquivo] = (aplicar_troca(conteudo, troca, escritos), escritos)
    alterados["uv.lock"] = (trocar_lock(_ler_texto(raiz, "uv.lock"), entradas), [])
    alteracoes = [
        Operacao(Acao.ALTERAR, _no_pacote_novo(caminho, entradas), conteudo=conteudo)
        for caminho, (conteudo, _) in alterados.items()
    ]
    for operacao in alteracoes:
        _conferir_caminho(raiz, operacao.caminho)

    # 3. A pasta do pacote, renomeada antes das alterações, que já gravam no caminho novo.
    antiga, nova = f"src/{NOME_DO_MODELO}", f"src/{entradas.pacote}"
    _conferir_caminho(raiz, antiga)
    _conferir_caminho(raiz, nova)
    if (raiz / nova).exists():
        raise ErroDePrecondicao(f"{nova}/ já existe; escolha outro nome de import com --pacote")
    renomeacao = Operacao(Acao.RENOMEAR, antiga, destino=nova)

    # 4. O que é só do modelo, na ordem da lista fixa (RF-09).
    exclusoes = []
    for item in APAGAR:
        _conferir_caminho(raiz, item)
        if (raiz / item).exists():
            exclusoes.append(Operacao(Acao.APAGAR, item))

    # 5. As menções ao modelo que sobraram (ADR-4).
    reescritos = {operacao.caminho for operacao in reescritas}
    sobras = _procurar_sobras(raiz, git, reescritos, alterados, entradas)

    # 6. O que fica para a pessoa.
    pendencias = []
    if entradas.descricao is None:
        pendencias.append(
            "escreva a descrição do projeto no README.md (o comentário marca o lugar) e no "
            "description do pyproject.toml"
        )
    pendencias.append(
        "a licença continua a MIT-0 do modelo, com o seu nome no LICENSE; escolher outra é seu"
    )
    pendencias.append(
        "revise no SECURITY.md os prazos de resposta (7 dias para confirmar o relato, 14 para a "
        "primeira avaliação)"
    )
    pendencias.extend(
        f"menção ao modelo que a partida não tratou: {sobra.arquivo}:{sobra.linha}: {sobra.trecho}"
        for sobra in sobras
    )

    return Plano(
        entradas=entradas,
        operacoes=[*reescritas, renomeacao, *alteracoes, *exclusoes],
        sobras=sobras,
        pendencias=pendencias,
    )


# ---------------------------------------------------------------------------
# Execução
# ---------------------------------------------------------------------------


def _gravar(arquivo: Path, conteudo: str | None) -> None:
    """
    Grava um arquivo de texto em UTF-8 com LF, o fim de linha que o ``.gitattributes`` fixa.

    Args:
        arquivo (Path): O arquivo.
        conteudo (str | None): O conteúdo; ``None`` só num plano malformado.

    Raises:
        OSError: Se a gravação falhar.
    """
    if conteudo is None:
        raise OSError("a operação não traz o conteúdo a gravar")
    arquivo.write_text(conteudo, encoding="utf-8", newline="\n")


def _apagar(alvo: Path) -> None:
    """
    Apaga um arquivo, ou uma pasta com o que tem dentro.

    Args:
        alvo (Path): O caminho.

    Raises:
        OSError: Se a exclusão falhar.
    """
    if alvo.is_dir() and not alvo.is_symlink() and not alvo.is_junction():
        shutil.rmtree(alvo)
    else:
        alvo.unlink()


def executar(plano: Plano, raiz: Path, git: Git) -> None:
    """
    Grava o plano na ordem dele e põe tudo no índice do Git, sem commitar (ADR-6).

    Args:
        plano (Plano): O plano montado por ``montar_plano``.
        raiz (Path): A raiz do repositório.
        git (Git): O acesso ao git, para o ``git add -A`` do fim.

    Raises:
        ErroDePrecondicao: Se o plano mandar apagar algo fora da lista fixa; nada é gravado.
        ErroDeGravacao: Se um passo falhar, com a árvore já mudada até ele.
    """
    # Nada fora da lista fixa é apagado (RNF-03), conferido antes da primeira gravação.
    fora_da_lista = [
        op.caminho for op in plano.operacoes if op.acao is Acao.APAGAR and op.caminho not in APAGAR
    ]
    if fora_da_lista:
        raise ErroDePrecondicao(
            f"o plano manda apagar o que não está na lista fixa: {', '.join(fora_da_lista)}"
        )

    for operacao in plano.operacoes:
        alvo = raiz / operacao.caminho
        try:
            if operacao.acao is Acao.RENOMEAR:
                if operacao.destino is None:
                    raise OSError("a renomeação não traz o destino")
                alvo.rename(raiz / operacao.destino)
            elif operacao.acao is Acao.APAGAR:
                _apagar(alvo)
            else:
                _gravar(alvo, operacao.conteudo)
        except (OSError, ValueError) as erro:
            # O ValueError é o de um texto que não se grava em UTF-8 ou de um caminho inválido.
            raise ErroDeGravacao(_linha_da_operacao(operacao).strip(), str(erro)) from None

    try:
        git.saida("add", "-A")
    except ErroDePrecondicao as erro:
        raise ErroDeGravacao("git add -A", str(erro)) from None


# ---------------------------------------------------------------------------
# Relatório
# ---------------------------------------------------------------------------

# O que vem depois da partida, na ordem (RF-11).
PROXIMOS_PASSOS: Final = (
    "revise o que mudou: git diff --staged",
    "prepare o ambiente com o pacote novo: uv sync",
    'rode o portão de qualidade: os quatro comandos de "Desenvolvimento" no README.md',
    'commite: git commit -m "chore: ponto de partida do projeto"',
    "ligue a configuração do GitHub: uv run scripts/configurar.py --conferir, e depois sem o "
    "--conferir",
)


def _linha_da_operacao(operacao: Operacao) -> str:
    """
    Descreve uma operação numa linha, com o verbo alinhado em coluna.

    Args:
        operacao (Operacao): A operação.

    Returns:
        str: A linha, com o recuo do relatório.
    """
    largura = max(len(acao.value) for acao in Acao)
    caminho = operacao.caminho
    if operacao.destino is not None:
        caminho = f"{caminho} → {operacao.destino}"
    return f"  {operacao.acao.value:<{largura}}  {caminho}"


def linhas_das_operacoes(plano: Plano) -> list[str]:
    """
    Descreve cada operação numa linha, igual na simulação e na partida (RF-04).

    Args:
        plano (Plano): O plano.

    Returns:
        list[str]: Uma linha por operação, com o verbo alinhado em coluna.
    """
    return [_linha_da_operacao(operacao) for operacao in plano.operacoes]


def imprimir_plano(plano: Plano, *, simular: bool) -> None:
    """
    Imprime o cabeçalho, as operações, as pendências e, depois da partida, os próximos passos.

    Args:
        plano (Plano): O plano.
        simular (bool): Se é a simulação; senão, o plano já foi executado.
    """
    entradas = plano.entradas
    print(f"Repositório: {entradas.dono}/{entradas.nome}")
    print(f"Distribuição: {entradas.distribuicao}  ·  Pacote: {entradas.pacote}")
    print(f"Autor: {entradas.autor}")
    print(f"Modelo: RepoBlindado {entradas.versao_modelo}")
    print("Modo: simulação (nada é gravado)" if simular else "Modo: partida")
    print()
    print("\n".join(linhas_das_operacoes(plano)))
    print()
    print("Pendências:")
    for pendencia in plano.pendencias:
        print(f"  - {pendencia}")
    if simular:
        return
    print()
    print("Partida feita, com tudo no índice do Git e nada commitado. Próximos passos:")
    for numero, passo in enumerate(PROXIMOS_PASSOS, start=1):
        print(f"  {numero}. {passo}")


# ---------------------------------------------------------------------------
# Linha de comando
# ---------------------------------------------------------------------------


def _repo(valor: str) -> str:
    """
    Valida o ``--repo``.

    Args:
        valor (str): O texto passado.

    Returns:
        str: O mesmo texto.

    Raises:
        argparse.ArgumentTypeError: Se não estiver no formato ``dono/nome``.
    """
    if not _FORMATO_DO_REPO.fullmatch(valor):
        raise argparse.ArgumentTypeError(f"use o formato dono/nome, não {valor!r}")
    return valor


class _FormatoDaAjuda(argparse.HelpFormatter):
    """A ajuda com o prefixo do uso em português."""

    @override
    def add_usage(
        self,
        usage: str | None,
        actions: Any,
        groups: Any,
        prefix: str | None = None,
    ) -> None:
        super().add_usage(usage, actions, groups, prefix if prefix is not None else "uso: ")


class _Analisador(argparse.ArgumentParser):
    """O analisador de argumentos, com a mensagem de erro em português."""

    @override
    def error(self, message: str) -> Any:
        self.print_usage(sys.stderr)
        self.exit(SAIDA_PRECONDICAO, f"{self.prog}: erro: {message}\n")


def _analisador() -> argparse.ArgumentParser:
    """
    Monta a linha de comando.

    Returns:
        argparse.ArgumentParser: O analisador, com a ajuda em português.
    """
    analisador = _Analisador(
        prog="partida.py",
        description=(
            "Faz a partida de uma cópia do modelo: troca o nome do pacote, o dono e o autor e "
            "tira o que é só do modelo. Roda uma vez, no clone da cópia, com a árvore limpa."
        ),
        formatter_class=_FormatoDaAjuda,
        add_help=False,
    )
    opcoes = analisador.add_argument_group("opções")
    opcoes.add_argument("-h", "--help", action="help", help="mostra esta ajuda e sai")
    opcoes.add_argument(
        "--simular",
        action="store_true",
        help="mostra tudo o que mudaria, sem gravar nem apagar nada",
    )
    opcoes.add_argument(
        "--repo",
        type=_repo,
        metavar="DONO/NOME",
        help="o repositório da cópia (padrão: o do remoto origin)",
    )
    opcoes.add_argument(
        "--pacote",
        metavar="NOME",
        help="o nome de import do pacote (padrão: o nome do repositório, com _ no lugar de -)",
    )
    opcoes.add_argument(
        "--autor",
        metavar="NOME",
        help="o autor do pyproject.toml e do LICENSE (padrão: o git config user.name)",
    )
    opcoes.add_argument(
        "--descricao",
        metavar="TEXTO",
        help="a descrição do projeto, em uma linha, para o README.md e o pyproject.toml",
    )
    return analisador


def main(
    argv: Sequence[str] | None = None,
    *,
    raiz: Path = RAIZ,
    executor: Executor = executar_processo,
    localizar: Callable[[str], str | None] = localizar_executavel,
    ano: int | None = None,
) -> int:
    """
    Roda o script.

    Args:
        argv (Sequence[str] | None): Os argumentos; ``None`` para os da linha de comando.
        raiz (Path): A raiz do repositório; a suíte passa uma cópia da árvore.
        executor (Executor): Quem executa o ``git``; a suíte simula o tempo-limite.
        localizar (Callable[[str], str | None]): Acha o ``git`` no ``PATH``.
        ano (int | None): O ano do aviso de copyright; ``None`` para o ano corrente.

    Returns:
        int: ``0`` com a partida feita, simulada ou já feita antes, ``1`` com erro de gravação,
            ``2`` com entrada inválida ou pré-condição faltando.
    """
    try:
        argumentos = _analisador().parse_args(argv)
    except SystemExit as saida:
        return saida.code if isinstance(saida.code, int) else SAIDA_PRECONDICAO
    simular: bool = argumentos.simular

    try:
        executavel = localizar("git")
        if executavel is None:
            raise ErroDePrecondicao("o git não está instalado ou não está no PATH")
        git = Git(raiz, executavel, executor)
        conferir_raiz(raiz, git)
        entradas = ler_entradas(
            raiz,
            git,
            repo=argumentos.repo,
            pacote=argumentos.pacote,
            autor=argumentos.autor,
            descricao=argumentos.descricao,
            gravar=not simular,
            ano=ano if ano is not None else datetime.date.today().year,
        )
        plano = montar_plano(raiz, entradas, git)
        if not simular:
            executar(plano, raiz, git)
    except PartidaJaFeita:
        print("A partida já foi feita neste repositório: nada a mudar.")
        return SAIDA_OK
    except ErroDePrecondicao as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return SAIDA_PRECONDICAO
    except ErroDeGravacao as erro:
        print(
            f"erro: a partida parou em «{erro.passo}»: {erro.motivo}\n"
            "Parte do plano já foi gravada. Para devolver a árvore ao último commit, rode na raiz "
            "do repositório:\n"
            "  git reset --hard\n"
            "  git clean -fd",
            file=sys.stderr,
        )
        return SAIDA_ERRO_DE_GRAVACAO

    # A mesma função imprime a simulação e o que a partida fez (RF-04).
    imprimir_plano(plano, simular=simular)
    return SAIDA_OK


if __name__ == "__main__":
    # Um console que não represente um acento troca o caractere em vez de derrubar o relatório.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
