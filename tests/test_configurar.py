"""
Testes do script que configura pela API o repositório copiado (``scripts/configurar.py``).

Isolamento: nenhum teste chama o ``gh`` real nem a rede. No lugar da função que executa o processo,
o script recebe um ``GitHubFalso``, que guarda em memória o estado de um repositório, responde a
cada ``gh api`` no formato do ``--include`` (linha de status, cabeçalhos, corpo), aplica a si mesmo
os ``PUT``, ``PATCH`` e ``POST`` e registra cada chamada. Os testes conferem o relatório, o código
de saída, o estado final do falso e o registro, que mostra o que foi lido e o que foi gravado. O
tempo-limite é simulado levantando ``TimeoutExpired`` na hora, sem espera.
"""

from __future__ import annotations

import copy
import json
import os
import re
import shutil
import subprocess
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

import configurar

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# O repositório que o falso conhece; qualquer outro responde 404.
_REPO = "dono-exemplo/repo-exemplo"

# O caminho que o `localizar` falso devolve para o gh.
_GH = "/caminho/falso/gh"

# Um valor que o falso põe nos cabeçalhos de toda resposta: não pode aparecer no relatório.
_MARCA = "cabecalho-que-nao-pode-vazar-8f3a"

# O ci.yml, de onde saem os nomes dos checks obrigatórios.
_CI = Path(__file__).resolve().parents[1] / ".github" / "workflows" / "ci.yml"

# O texto da linha de status de cada código que o falso usa.
_RAZOES = {
    200: "OK",
    201: "Created",
    204: "No Content",
    403: "Forbidden",
    404: "Not Found",
    422: "Unprocessable Entity",
    500: "Internal Server Error",
}

# Os nomes dos itens, na ordem em que o script os roda.
_NOMES = [item.nome for item in configurar.ITENS]

# Os itens que o plano pode deixar indisponíveis.
_DE_PLANO = {item.nome for item in configurar.ITENS if item.depende_do_plano}

# Uma linha do relatório: `  [estado]  Nome do item: detalhe`.
_LINHA = re.compile(r"^  \[(?P<estado>[^\]]+)\]\s+(?P<item>[^:]+?)(?::\s(?P<detalhe>.*))?$")


# ---------------------------------------------------------------------------
# GitHub falso
# ---------------------------------------------------------------------------


def _analise_desligada() -> dict[str, Any]:
    """
    Monta o ``security_and_analysis`` de um repositório recém-criado.

    Returns:
        dict[str, Any]: O secret scanning e o push protection desligados.
    """
    return {
        "secret_scanning": {"status": "disabled"},
        "secret_scanning_push_protection": {"status": "disabled"},
    }


def _como_o_github_devolve(corpo: dict[str, Any], identificador: int) -> dict[str, Any]:
    """
    Transforma o corpo de um ``POST`` de ruleset no que a leitura por id devolve.

    Como a API real, acrescenta o id, a origem e um parâmetro com valor padrão que o script não
    define, para a comparação provar que ignora campo novo.

    Args:
        corpo (dict[str, Any]): O corpo enviado.
        identificador (int): O id atribuído.

    Returns:
        dict[str, Any]: O ruleset como a API o devolve.
    """
    ruleset = copy.deepcopy(corpo)
    ruleset.update({"id": identificador, "source_type": "Repository", "source": _REPO})
    for regra in ruleset["rules"]:
        if regra["type"] == "pull_request":
            regra["parameters"]["require_extra_approval_for_unattributed_changes"] = False
    return ruleset


@dataclass
class GitHubFalso:
    """
    Um repositório do GitHub em memória, no lugar do ``gh``.

    Attributes:
        visibilidade (str): ``public``, ``private`` ou ``internal``.
        admin (bool): Se a conta administra o repositório.
        logado (bool): Se o ``gh auth status`` passa.
        repo_do_clone (str | None): O que o ``gh repo view`` responde; ``None`` fora de um clone.
        existe (bool): Se o repositório existe.
        alertas (bool): Os alertas do Dependabot.
        correcoes (bool): As correções de segurança do Dependabot.
        pausadas (bool): Se o GitHub pausou as correções; o ``PUT`` as retoma.
        relato (bool): O relato privado de vulnerabilidade.
        analise (dict[str, Any] | None): O ``security_and_analysis``; sem um campo, a API não o
            oferece; ``None`` para a resposta sem o objeto inteiro.
        actions (dict[str, Any]): O ``actions/permissions``.
        workflow (dict[str, Any]): O ``actions/permissions/workflow``.
        merge (dict[str, Any]): Os campos de merge do repositório.
        rulesets (list[dict[str, Any]]): Os rulesets, como a leitura por id os devolve.
        recusas (dict[tuple[str, str], int]): Código de erro por ``(método, caminho)``.
        sem_efeito (set[tuple[str, str]]): Gravações aceitas (código de sucesso) e não aplicadas.
        brutos (dict[tuple[str, str], str]): Corpo literal de uma resposta 200, sem passar pelo
            JSON.
        estouros (set[tuple[str, str]]): Chamadas que estouram o tempo-limite.
        chamadas (list[tuple[str, str]]): Cada ``gh api``, como ``(método, caminho)`` sem o prefixo
            do repositório.
        corpos (list[tuple[str, str, Any]]): Cada corpo enviado, com o método e o caminho.
        comandos (list[list[str]]): Cada comando que não é ``api``.
        saidas (list[str]): A saída bruta de cada resposta, com os cabeçalhos.
    """

    visibilidade: str = "public"
    admin: bool = True
    logado: bool = True
    repo_do_clone: str | None = _REPO
    existe: bool = True
    alertas: bool = False
    correcoes: bool = False
    pausadas: bool = False
    relato: bool = False
    analise: dict[str, Any] | None = field(default_factory=_analise_desligada)
    actions: dict[str, Any] = field(
        default_factory=lambda: {
            "enabled": True,
            "allowed_actions": "all",
            "sha_pinning_required": False,
        }
    )
    workflow: dict[str, Any] = field(
        default_factory=lambda: {
            "default_workflow_permissions": "write",
            "can_approve_pull_request_reviews": True,
        }
    )
    merge: dict[str, Any] = field(
        default_factory=lambda: {
            "allow_squash_merge": True,
            "allow_merge_commit": True,
            "allow_rebase_merge": True,
            "delete_branch_on_merge": False,
        }
    )
    rulesets: list[dict[str, Any]] = field(default_factory=list)
    recusas: dict[tuple[str, str], int] = field(default_factory=dict)
    sem_efeito: set[tuple[str, str]] = field(default_factory=set)
    brutos: dict[tuple[str, str], str] = field(default_factory=dict)
    estouros: set[tuple[str, str]] = field(default_factory=set)
    chamadas: list[tuple[str, str]] = field(default_factory=list)
    corpos: list[tuple[str, str, Any]] = field(default_factory=list)
    comandos: list[list[str]] = field(default_factory=list)
    saidas: list[str] = field(default_factory=list)

    def __call__(self, argumentos: Sequence[str], entrada: str | None) -> configurar.Processo:
        """
        Responde a um comando do ``gh``, como o executor do script espera.

        Args:
            argumentos (Sequence[str]): O executável e os argumentos.
            entrada (str | None): O stdin.

        Returns:
            configurar.Processo: O código de saída, o stdout e o stderr.

        Raises:
            subprocess.TimeoutExpired: Nas chamadas de ``estouros``.
        """
        args = list(argumentos)
        assert args[0] == _GH
        if args[1] != "api":
            self.comandos.append(args[1:])
            return self._comando(args[1:])

        # A forma exata do pedido: o `--input -` só com corpo, e o caminho sem barra nas pontas.
        assert args[1:4] == ["api", "--include", "--method"]
        assert args[6:] == ([] if entrada is None else ["--input", "-"])
        metodo, caminho = args[4], args[5]
        assert caminho == caminho.strip("/")
        prefixo = f"repos/{_REPO}"
        do_repo = caminho == prefixo or caminho.startswith(f"{prefixo}/")
        relativo = caminho[len(prefixo) + 1 :] if do_repo else caminho
        corpo = json.loads(entrada) if entrada is not None else None
        assert entrada is None or isinstance(corpo, dict)
        self.chamadas.append((metodo, relativo))
        if corpo is not None:
            self.corpos.append((metodo, relativo, corpo))
        if (metodo, relativo) in self.estouros:
            raise subprocess.TimeoutExpired(cmd=args, timeout=configurar.TEMPO_LIMITE)

        if not do_repo or not self.existe:
            status, dados = 404, {"message": "Not Found"}
        elif (metodo, relativo) in self.recusas:
            status = self.recusas[(metodo, relativo)]
            dados = {"message": f"recusado com {status}"}
        elif (metodo, relativo) in self.brutos:
            status, dados = 200, None
        else:
            status, dados = self._responder(metodo, relativo, corpo)

        texto = (
            f"HTTP/2.0 {status} {_RAZOES[status]}\r\n"
            "Content-Type: application/json; charset=utf-8\r\n"
            f"X-Marca: {_MARCA}\r\n"
            "\r\n"
        )
        if dados is not None:
            texto += json.dumps(dados)
        elif status == 200:
            texto += self.brutos[(metodo, relativo)]
        self.saidas.append(texto)
        erro = "" if status < 400 else f"gh: {_RAZOES[status]} (HTTP {status})"
        return configurar.Processo(0 if status < 400 else 1, texto, erro)

    def _comando(self, args: list[str]) -> configurar.Processo:
        """
        Responde ao ``auth status`` e ao ``repo view``.

        Args:
            args (list[str]): Os argumentos depois de ``gh``.

        Returns:
            configurar.Processo: O resultado do comando.
        """
        if args[:2] == ["auth", "status"]:
            # Sem o `--active`, o login vencido de outra conta da máquina reprovaria a ativa.
            assert args[2:] == ["--active"]
            if self.logado:
                return configurar.Processo(0, "", "Logged in to github.com")
            return configurar.Processo(1, "", "You are not logged into any GitHub hosts.")
        assert args == ["repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner"]
        if self.repo_do_clone is None:
            return configurar.Processo(1, "", "no git remotes found")
        return configurar.Processo(0, self.repo_do_clone + "\n", "")

    def _repositorio(self) -> dict[str, Any]:
        """
        Monta o corpo do ``GET /repos/{repo}``.

        Returns:
            dict[str, Any]: Os campos do repositório.
        """
        repositorio = {
            "full_name": _REPO,
            "visibility": self.visibilidade,
            "permissions": {"admin": self.admin, "push": True, "pull": True},
            **self.merge,
        }
        if self.analise is not None:
            repositorio["security_and_analysis"] = copy.deepcopy(self.analise)
        return repositorio

    def _responder(self, metodo: str, relativo: str, corpo: Any) -> tuple[int, Any]:
        """
        Responde a uma chamada à API e aplica as gravações ao estado.

        Args:
            metodo (str): O método HTTP.
            relativo (str): O caminho sem ``repos/{repo}/``.
            corpo (Any): O corpo decodificado, ou ``None``.

        Returns:
            tuple[int, Any]: O código HTTP e o corpo da resposta.
        """
        aplicar = (metodo, relativo) not in self.sem_efeito
        match (metodo, relativo):
            case ("GET", ""):
                return 200, self._repositorio()
            case ("PATCH", ""):
                for campo, valor in corpo.get("security_and_analysis", {}).items():
                    if self.analise is None or campo not in self.analise:
                        return 422, {"message": f"{campo} não está disponível"}
                    if aplicar:
                        self.analise[campo] = {"status": valor["status"]}
                for campo in self.merge:
                    if campo in corpo and aplicar:
                        self.merge[campo] = corpo[campo]
                return 200, self._repositorio()
            case ("GET", "vulnerability-alerts"):
                return (204, None) if self.alertas else (404, {"message": "Not Found"})
            case ("PUT", "vulnerability-alerts"):
                self.alertas = self.alertas or aplicar
                return 204, None
            case ("GET", "automated-security-fixes"):
                if not self.alertas:
                    return 404, {"message": "Not Found"}
                return 200, {"enabled": self.correcoes, "paused": self.pausadas}
            case ("PUT", "automated-security-fixes"):
                if not self.alertas:
                    return 422, {"message": "os alertas estão desligados"}
                self.correcoes = self.correcoes or aplicar
                self.pausadas = self.pausadas and not aplicar
                return 204, None
            case ("GET", "private-vulnerability-reporting"):
                return 200, {"enabled": self.relato}
            case ("PUT", "private-vulnerability-reporting"):
                self.relato = self.relato or aplicar
                return 204, None
            case ("GET", "actions/permissions"):
                return 200, copy.deepcopy(self.actions)
            case ("PUT", "actions/permissions"):
                if aplicar:
                    # Como a API real: o PUT redefine `allowed_actions`, e sem ele volta a `all`.
                    novo: dict[str, Any] = {"enabled": corpo["enabled"]}
                    if corpo["enabled"]:
                        novo["allowed_actions"] = corpo.get("allowed_actions", "all")
                    novo["sha_pinning_required"] = corpo.get("sha_pinning_required", False)
                    self.actions = novo
                return 204, None
            case ("GET", "actions/permissions/workflow"):
                return 200, copy.deepcopy(self.workflow)
            case ("PUT", "actions/permissions/workflow"):
                if aplicar:
                    self.workflow.update(corpo)
                return 204, None
            case ("GET", "rulesets?includes_parents=false"):
                resumos = [
                    {"id": r["id"], "name": r["name"], "source_type": r["source_type"]}
                    for r in self.rulesets
                ]
                return 200, resumos
            case ("POST", "rulesets"):
                criado = _como_o_github_devolve(corpo, 1000 + len(self.rulesets))
                if aplicar:
                    self.rulesets.append(criado)
                return 201, criado
            case ("GET", caminho) if caminho.startswith("rulesets/"):
                identificador = int(caminho.removeprefix("rulesets/"))
                for ruleset in self.rulesets:
                    if ruleset["id"] == identificador:
                        return 200, copy.deepcopy(ruleset)
                return 404, {"message": "Not Found"}
            case _:
                return 404, {"message": "Not Found"}


# ---------------------------------------------------------------------------
# Auxiliares
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Rodada:
    """
    O resultado de uma execução do script.

    Attributes:
        saida (int): O código de saída.
        estados (dict[str, str]): O estado de cada item, pelo nome.
        detalhes (dict[str, str]): O detalhe de cada item, pelo nome.
        stdout (str): O que foi impresso.
        stderr (str): O que foi impresso como erro.
    """

    saida: int
    estados: dict[str, str]
    detalhes: dict[str, str]
    stdout: str
    stderr: str


def _rodar(
    falso: GitHubFalso,
    capsys: pytest.CaptureFixture[str],
    *argv: str,
    com_gh: bool = True,
) -> Rodada:
    """
    Executa o script contra o GitHub falso e lê o relatório.

    Args:
        falso (GitHubFalso): O repositório em memória.
        capsys (pytest.CaptureFixture[str]): A captura do pytest.
        *argv (str): Os argumentos da linha de comando.
        com_gh (bool): Falso para simular o ``gh`` ausente do ``PATH``.

    Returns:
        Rodada: O código de saída e o estado de cada item.
    """
    saida = configurar.main(
        list(argv),
        executor=falso,
        localizar=lambda nome: _GH if com_gh and nome == "gh" else None,
    )
    capturado = capsys.readouterr()
    estados: dict[str, str] = {}
    detalhes: dict[str, str] = {}
    for linha in capturado.out.splitlines():
        encontrado = _LINHA.match(linha)
        if encontrado:
            estados[encontrado["item"]] = encontrado["estado"]
            detalhes[encontrado["item"]] = encontrado["detalhe"] or ""
    return Rodada(saida, estados, detalhes, capturado.out, capturado.err)


def _gravacoes(falso: GitHubFalso) -> list[tuple[str, str]]:
    """
    Separa as chamadas que gravam.

    Args:
        falso (GitHubFalso): O repositório em memória.

    Returns:
        list[tuple[str, str]]: As chamadas com método diferente de ``GET``.
    """
    return [chamada for chamada in falso.chamadas if chamada[0] != "GET"]


def _ruleset_igual_ao_esperado() -> dict[str, Any]:
    """
    Monta um ruleset existente idêntico ao que o script cria.

    Returns:
        dict[str, Any]: O ruleset, como a leitura por id o devolve.
    """
    return _como_o_github_devolve(configurar.ruleset_esperado(), 42)


# ---------------------------------------------------------------------------
# Ponto de chamada (interpretar, Gh)
# ---------------------------------------------------------------------------


def test_interpretar_le_o_status_e_o_corpo_json() -> None:
    saida = 'HTTP/2.0 200 OK\r\nContent-Type: application/json\r\n\r\n{"enabled": true}'
    assert configurar.interpretar(saida) == configurar.Resposta(200, {"enabled": True})


def test_interpretar_aceita_204_sem_corpo() -> None:
    saida = "HTTP/2.0 204 No Content\r\nX-GitHub-Request-Id: ABC\r\n\r\n"
    assert configurar.interpretar(saida) == configurar.Resposta(204, None)


def test_interpretar_le_o_404_e_a_mensagem() -> None:
    saida = (
        'HTTP/2.0 404 Not Found\r\nContent-Type: application/json\r\n\r\n{"message": "Not Found"}'
    )
    resposta = configurar.interpretar(saida, "gh: Not Found (HTTP 404)")
    assert resposta == configurar.Resposta(404, {"message": "Not Found"})
    assert resposta.mensagem == "HTTP 404: Not Found"


def test_interpretar_sem_linha_de_status_levanta_falha_com_o_motivo_do_gh() -> None:
    with pytest.raises(configurar.FalhaDeChamada, match="could not resolve host"):
        configurar.interpretar("", "error connecting to api.github.com\ncould not resolve host")


def test_interpretar_sem_saida_nem_erro_diz_que_nao_houve_resposta() -> None:
    with pytest.raises(configurar.FalhaDeChamada, match=r"\(sem resposta da API\)$"):
        configurar.interpretar("", " \n")


@pytest.mark.parametrize(
    ("corpo", "mensagem"),
    [
        pytest.param("", "HTTP 502", id="sem-corpo"),
        pytest.param('{"erro": "x"}', "HTTP 502", id="objeto-sem-message"),
        pytest.param('{"message": 7}', "HTTP 502", id="message-que-nao-e-texto"),
        pytest.param("Bad Gateway", "HTTP 502: Bad Gateway", id="texto"),
        pytest.param("a" * 199 + "bc", "HTTP 502: " + "a" * 199 + "b", id="cortado-em-200"),
    ],
)
def test_mensagem_da_recusa_sem_o_message_da_api(corpo: str, mensagem: str) -> None:
    resposta = configurar.interpretar(f"HTTP/2.0 502 Bad Gateway\r\n\r\n{corpo}")
    assert resposta.status == 502
    assert resposta.mensagem == mensagem


@pytest.mark.parametrize(
    "corpo",
    [
        pytest.param("[" * 200_000 + "]" * 200_000, id="aninhado-demais"),
        pytest.param("1" * 5000, id="inteiro-enorme"),
        pytest.param("{", id="json-cortado"),
    ],
)
def test_interpretar_devolve_como_texto_o_json_que_nao_consegue_ler(corpo: str) -> None:
    assert configurar.interpretar(f"HTTP/2.0 200 OK\r\n\r\n{corpo}").dados == corpo


def test_chamar_envia_o_corpo_pelo_stdin() -> None:
    recebido: list[tuple[list[str], str | None]] = []

    def executor(argumentos: Sequence[str], entrada: str | None) -> configurar.Processo:
        recebido.append((list(argumentos), entrada))
        return configurar.Processo(0, "HTTP/2.0 204 No Content\r\n\r\n", "")

    gh = configurar.Gh(_GH, executor)
    assert gh.chamar("PUT", "repos/a/b/x", {"chave": True}).status == 204
    argumentos, entrada = recebido[0]
    assert argumentos == [_GH, "api", "--include", "--method", "PUT", "repos/a/b/x", "--input", "-"]
    assert entrada is not None
    assert json.loads(entrada) == {"chave": True}


def test_chamar_que_estoura_o_tempo_vira_falha_de_chamada() -> None:
    def executor(argumentos: Sequence[str], entrada: str | None) -> configurar.Processo:
        raise subprocess.TimeoutExpired(cmd=list(argumentos), timeout=configurar.TEMPO_LIMITE)

    with pytest.raises(configurar.FalhaDeChamada, match="não respondeu"):
        configurar.Gh(_GH, executor).chamar("GET", "repos/a/b")


def test_gh_que_nao_pode_ser_executado_vira_falha_de_chamada() -> None:
    def executor(argumentos: Sequence[str], entrada: str | None) -> configurar.Processo:
        raise PermissionError(13, "sem permissão", _GH)

    gh = configurar.Gh(_GH, executor)
    with pytest.raises(configurar.FalhaDeChamada, match=r"executar o gh: .*sem permissão"):
        gh.chamar("GET", "repos/a/b")
    with pytest.raises(configurar.FalhaDeChamada, match=r"executar o gh: .*sem permissão"):
        gh.comando("auth", "status")


# ---------------------------------------------------------------------------
# Localização do gh
# ---------------------------------------------------------------------------


def _plantar(pasta: Path) -> Path:
    """
    Cria um arquivo executável com o nome do gh; nenhum teste o executa.

    Args:
        pasta (Path): Onde criar.

    Returns:
        Path: O arquivo.
    """
    pasta.mkdir(exist_ok=True)
    arquivo = pasta / ("gh.exe" if os.name == "nt" else "gh")
    arquivo.write_bytes(b"")
    arquivo.chmod(0o755)
    return arquivo


def _nunca_executado(argumentos: Sequence[str], entrada: str | None) -> configurar.Processo:
    del entrada
    raise AssertionError(f"nada devia ser executado: {argumentos}")


@pytest.mark.parametrize("entrada", [os.pathsep, ".", "sub", "vazia"])
def test_o_gh_do_diretorio_atual_nunca_e_usado(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    entrada: str,
) -> None:
    # O diretório atual e uma subpasta têm um gh; o PATH só os alcança por entrada relativa, ou,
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
        assert shutil.which("gh") is not None

    assert configurar.localizar_executavel("gh") is None

    # E é essa a busca que a linha de comando usa por padrão.
    codigo = configurar.main([], executor=_nunca_executado)
    assert codigo == configurar.SAIDA_PRECONDICAO
    assert "o GitHub CLI (gh) não foi encontrado" in capsys.readouterr().err


def test_o_gh_de_uma_pasta_absoluta_do_path_e_achado(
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

    achado = configurar.localizar_executavel("gh")

    assert achado is not None
    assert Path(achado).samefile(primeiro)


# ---------------------------------------------------------------------------
# Pré-condições
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("ajuste", "argv", "mensagem"),
    [
        pytest.param({}, (), "GitHub CLI", id="sem-gh"),
        pytest.param({"logado": False}, (), "gh auth login", id="sem-login"),
        pytest.param({}, ("--repo", "sem-barra"), "dono/nome", id="repo-malformado"),
        pytest.param({"repo_do_clone": None}, (), "rode dentro do clone", id="fora-do-clone"),
        pytest.param(
            {"repo_do_clone": "sem-barra"}, (), "rode dentro do clone", id="view-estranho"
        ),
        pytest.param({"existe": False}, (), "não existe", id="repo-inexistente"),
        pytest.param(
            {"recusas": {("GET", ""): 500}},
            (),
            f"não consegui ler o repositório {_REPO} (HTTP 500: recusado com 500)",
            id="leitura-recusada",
        ),
        pytest.param({"admin": False}, (), "não administra", id="sem-admin"),
    ],
)
def test_precondicao_que_falta_para_antes_de_gravar(
    capsys: pytest.CaptureFixture[str],
    ajuste: dict[str, Any],
    argv: tuple[str, ...],
    mensagem: str,
) -> None:
    falso = GitHubFalso(**ajuste)
    rodada = _rodar(falso, capsys, *argv, com_gh=mensagem != "GitHub CLI")
    assert rodada.saida == configurar.SAIDA_PRECONDICAO
    assert mensagem in rodada.stderr
    assert _gravacoes(falso) == []
    assert rodada.estados == {}


@pytest.mark.parametrize(
    "repo",
    [
        "sem-barra",
        "-dono/nome",
        "dono_x/nome",
        "dono.x/nome",
        "dono/",
        "/nome",
        "dono/nome/resto",
        "dono/nome resto",
        "dono/nome?x",
        "dono/nome\n",
    ],
)
def test_repo_fora_do_formato_nem_chega_ao_gh(
    capsys: pytest.CaptureFixture[str], repo: str
) -> None:
    falso = GitHubFalso()
    rodada = _rodar(falso, capsys, f"--repo={repo}")
    assert rodada.saida == configurar.SAIDA_PRECONDICAO
    assert f"use o formato dono/nome, não {repo!r}" in rodada.stderr
    assert (falso.comandos, falso.chamadas) == ([], [])


@pytest.mark.parametrize("repo", ["d/n", "0-Dono/.nome_1-x.Y"])
def test_repo_no_formato_e_consultado(capsys: pytest.CaptureFixture[str], repo: str) -> None:
    # O falso não conhece estes: o 404 prova que o nome passou pela validação e foi consultado.
    falso = GitHubFalso()
    rodada = _rodar(falso, capsys, f"--repo={repo}")
    assert f"o repositório {repo} não existe" in rodada.stderr
    assert falso.chamadas == [("GET", f"repos/{repo}")]


def test_sem_admin_a_leitura_do_repositorio_rodou_e_nada_mais(
    capsys: pytest.CaptureFixture[str],
) -> None:
    falso = GitHubFalso(admin=False)
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PRECONDICAO
    # A pré-condição foi decidida pela leitura do repositório, não por um atalho.
    assert falso.chamadas == [("GET", "")]


def test_com_as_precondicoes_o_script_chega_aos_itens(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso()
    rodada = _rodar(falso, capsys)
    assert f"Repositório: {_REPO} (público)" in rodada.stdout
    assert ("GET", "vulnerability-alerts") in falso.chamadas
    assert list(rodada.estados) == _NOMES


def test_repo_da_opcao_vence_o_do_clone(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(repo_do_clone="outro-dono/outro-repo")
    rodada = _rodar(falso, capsys, "--repo", _REPO)
    assert rodada.saida == configurar.SAIDA_OK
    assert not any(comando[:2] == ["repo", "view"] for comando in falso.comandos)
    # Controle: sem a opção, o do clone (que o falso não conhece) é o usado, e dá 404.
    assert _rodar(GitHubFalso(repo_do_clone="outro-dono/outro-repo"), capsys).saida == 2


# ---------------------------------------------------------------------------
# Itens e modos
# ---------------------------------------------------------------------------


def test_primeira_aplicacao_liga_tudo(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso()
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_OK
    assert rodada.estados == dict.fromkeys(_NOMES, "aplicado")
    assert (falso.alertas, falso.correcoes, falso.relato) == (True, True, True)
    assert falso.analise == {
        "secret_scanning": {"status": "enabled"},
        "secret_scanning_push_protection": {"status": "enabled"},
    }
    assert falso.actions == {
        "enabled": True,
        "allowed_actions": "all",
        "sha_pinning_required": True,
    }
    assert falso.workflow == {
        "default_workflow_permissions": "read",
        "can_approve_pull_request_reviews": False,
    }
    assert falso.merge == {
        "allow_squash_merge": True,
        "allow_merge_commit": False,
        "allow_rebase_merge": False,
        "delete_branch_on_merge": True,
    }
    assert [r["name"] for r in falso.rulesets] == ["proteger-main"]


def test_segunda_aplicacao_nao_grava_nada(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso()
    _rodar(falso, capsys)
    falso.chamadas.clear()
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_OK
    assert rodada.estados == dict.fromkeys(_NOMES, "já estava")
    assert _gravacoes(falso) == []
    # Controle positivo: cada item foi lido nesta segunda rodada.
    assert ("GET", "rulesets?includes_parents=false") in falso.chamadas
    assert ("GET", "actions/permissions/workflow") in falso.chamadas


def test_conferir_depois_de_aplicar_sai_zero(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso()
    _rodar(falso, capsys)
    rodada = _rodar(falso, capsys, "--conferir")
    assert rodada.saida == configurar.SAIDA_OK
    assert rodada.estados == dict.fromkeys(_NOMES, "ok")


def test_conferir_nao_grava_e_mostra_cada_divergencia(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso()
    rodada = _rodar(falso, capsys, "--conferir")
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados == dict.fromkeys(_NOMES, "diverge")
    assert _gravacoes(falso) == []
    # Controle positivo: o laço rodou e leu cada item, então "nada gravado" não é um laço vazio.
    lidos = {caminho for metodo, caminho in falso.chamadas if metodo == "GET"}
    assert lidos >= {
        "vulnerability-alerts",
        "private-vulnerability-reporting",
        "",
        "actions/permissions",
        "actions/permissions/workflow",
        "rulesets?includes_parents=false",
    }
    assert rodada.detalhes["Token do Actions só de leitura"] == (
        'default_workflow_permissions: "write", esperado "read"; '
        "can_approve_pull_request_reviews: true, esperado false"
    )


def test_item_que_falha_nao_interrompe_os_seguintes(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(recusas={("PUT", "private-vulnerability-reporting"): 500})
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Relato privado de vulnerabilidade"] == "falhou"
    assert "HTTP 500" in rodada.detalhes["Relato privado de vulnerabilidade"]
    depois = _NOMES[_NOMES.index("Relato privado de vulnerabilidade") + 1 :]
    assert {rodada.estados[nome] for nome in depois} == {"aplicado"}
    assert "Rodar de novo é seguro" in rodada.stdout


def test_chamada_que_estoura_o_tempo_falha_so_o_item(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(estouros={("GET", "actions/permissions")})
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Actions só por SHA completo"] == "falhou"
    assert "não respondeu" in rodada.detalhes["Actions só por SHA completo"]
    assert rodada.estados["Token do Actions só de leitura"] == "aplicado"


def test_gravacao_aceita_sem_efeito_vira_falha(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(sem_efeito={("PUT", "actions/permissions/workflow")})
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Token do Actions só de leitura"] == "falhou"
    assert "aceitou o pedido" in rodada.detalhes["Token do Actions só de leitura"]


def test_correcoes_pausadas_divergem_na_conferencia(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(alertas=True, correcoes=True, pausadas=True)
    rodada = _rodar(falso, capsys, "--conferir")
    assert rodada.estados["Correções de segurança do Dependabot"] == "diverge"
    assert rodada.detalhes["Correções de segurança do Dependabot"] == "paused: true, esperado false"
    assert _gravacoes(falso) == []


def test_correcoes_pausadas_sao_retomadas(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(alertas=True, correcoes=True, pausadas=True)
    rodada = _rodar(falso, capsys)
    assert rodada.estados["Correções de segurança do Dependabot"] == "aplicado"
    assert falso.pausadas is False
    # Controle: sem a pausa, o mesmo item já estava certo e não é gravado.
    em_dia = GitHubFalso(alertas=True, correcoes=True)
    rodada = _rodar(em_dia, capsys)
    assert rodada.estados["Correções de segurança do Dependabot"] == "já estava"
    assert ("PUT", "automated-security-fixes") not in em_dia.chamadas


def test_correcoes_que_seguem_pausadas_sao_falha(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(
        alertas=True,
        correcoes=True,
        pausadas=True,
        sem_efeito={("PUT", "automated-security-fixes")},
    )
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Correções de segurança do Dependabot"] == "falhou"
    assert "paused: true" in rodada.detalhes["Correções de segurança do Dependabot"]


def _privado_gratuito() -> GitHubFalso:
    """
    Monta um repositório privado em que o plano não oferece os itens de plano.

    Returns:
        GitHubFalso: Sem os campos de secret scanning e com o relato e o ruleset recusados.
    """
    return GitHubFalso(
        visibilidade="private",
        analise={},
        recusas={("PUT", "private-vulnerability-reporting"): 422, ("POST", "rulesets"): 403},
    )


def test_privado_tem_itens_de_plano_indisponiveis_e_sai_zero(
    capsys: pytest.CaptureFixture[str],
) -> None:
    falso = _privado_gratuito()
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_OK
    assert "(não público)" in rodada.stdout
    assert {nome for nome, estado in rodada.estados.items() if estado == "indisponível"} == (
        _DE_PLANO
    )
    assert {rodada.estados[nome] for nome in _NOMES if nome not in _DE_PLANO} == {"aplicado"}
    assert "HTTP 403" in rodada.detalhes["Ruleset proteger-main"]

    # A conferência logo depois também sai zero: nada que ela acuse é corrigível ali.
    conferencia = _rodar(falso, capsys, "--conferir")
    assert conferencia.saida == configurar.SAIDA_OK
    assert {n for n, e in conferencia.estados.items() if e == "indisponível"} == _DE_PLANO


def test_a_mesma_recusa_em_repositorio_publico_e_falha(capsys: pytest.CaptureFixture[str]) -> None:
    falso = _privado_gratuito()
    falso.visibilidade = "public"
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert {rodada.estados[nome] for nome in _DE_PLANO} == {"falhou"}


def test_recusa_de_item_que_nao_e_de_plano_e_falha_mesmo_em_privado(
    capsys: pytest.CaptureFixture[str],
) -> None:
    falso = _privado_gratuito()
    falso.recusas[("PUT", "actions/permissions/workflow")] = 422
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Token do Actions só de leitura"] == "falhou"


def test_leitura_recusada_de_item_de_plano_em_privado_e_indisponivel(
    capsys: pytest.CaptureFixture[str],
) -> None:
    falso = _privado_gratuito()
    falso.recusas[("GET", "private-vulnerability-reporting")] = 404
    rodada = _rodar(falso, capsys)
    assert rodada.estados["Relato privado de vulnerabilidade"] == "indisponível"
    # Controle: a mesma leitura recusada num repositório público é falha.
    falso.visibilidade = "public"
    assert _rodar(falso, capsys).estados["Relato privado de vulnerabilidade"] == "falhou"


@pytest.mark.parametrize("status", [403, 404, 422])
def test_cada_recusa_de_plano_em_privado_e_indisponivel(
    capsys: pytest.CaptureFixture[str], status: int
) -> None:
    falso = GitHubFalso(
        visibilidade="private", recusas={("PUT", "private-vulnerability-reporting"): status}
    )
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_OK
    assert rodada.estados["Relato privado de vulnerabilidade"] == "indisponível"


def test_erro_do_servidor_em_item_de_plano_e_falha_mesmo_em_privado(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Um 500 não é recusa de plano: não pode se esconder como "indisponível" e sair zero.
    falso = GitHubFalso(
        visibilidade="private", recusas={("PUT", "private-vulnerability-reporting"): 500}
    )
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Relato privado de vulnerabilidade"] == "falhou"
    assert rodada.detalhes["Relato privado de vulnerabilidade"] == "HTTP 500: recusado com 500"


def test_ruleset_diferente_em_privado_diverge_na_conferencia(
    capsys: pytest.CaptureFixture[str],
) -> None:
    # Só o item desligado é indisponível na conferência; o ruleset que existe e difere diverge.
    diferente = _ruleset_igual_ao_esperado()
    diferente["enforcement"] = "disabled"
    falso = GitHubFalso(visibilidade="private", rulesets=[diferente])
    rodada = _rodar(falso, capsys, "--conferir")
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Ruleset proteger-main"] == "diverge"
    assert rodada.detalhes["Ruleset proteger-main"] == 'enforcement: "disabled", esperado "active"'


def test_repositorio_interno_conta_como_nao_publico(capsys: pytest.CaptureFixture[str]) -> None:
    falso = _privado_gratuito()
    falso.visibilidade = "internal"
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_OK
    assert "(não público)" in rodada.stdout
    assert {n for n, e in rodada.estados.items() if e == "indisponível"} == _DE_PLANO


@pytest.mark.parametrize(
    "analise", [pytest.param({}, id="sem-o-campo"), pytest.param(None, id="sem-o-objeto")]
)
def test_recurso_que_a_api_nao_traz_em_privado_nao_e_gravado(
    capsys: pytest.CaptureFixture[str], analise: dict[str, Any] | None
) -> None:
    falso = GitHubFalso(visibilidade="private", analise=analise)
    rodada = _rodar(falso, capsys)
    for nome in ("Secret scanning", "Push protection"):
        assert rodada.estados[nome] == "indisponível"
        assert rodada.detalhes[nome] == "a API não traz o recurso neste repositório"
    enviados = [corpo for metodo, _, corpo in falso.corpos if metodo == "PATCH"]
    # Controle: houve um PATCH, o do merge, que não depende do plano.
    assert enviados
    assert not any("security_and_analysis" in corpo for corpo in enviados)


@pytest.mark.parametrize("status", [403, 500])
def test_leitura_dos_alertas_com_erro_e_falha_e_nada_e_gravado(
    capsys: pytest.CaptureFixture[str], status: int
) -> None:
    # Só o 404 quer dizer "desligado"; outro código não pode virar uma gravação às cegas.
    falso = GitHubFalso(recusas={("GET", "vulnerability-alerts"): status})
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Alertas do Dependabot"] == "falhou"
    assert ("PUT", "vulnerability-alerts") not in falso.chamadas


def test_item_de_plano_aceito_sem_efeito_em_privado_e_indisponivel(
    capsys: pytest.CaptureFixture[str],
) -> None:
    falso = GitHubFalso(
        visibilidade="private", sem_efeito={("PUT", "private-vulnerability-reporting")}
    )
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_OK
    assert rodada.estados["Relato privado de vulnerabilidade"] == "indisponível"
    assert "depende do plano" in rodada.detalhes["Relato privado de vulnerabilidade"]
    assert ("PUT", "private-vulnerability-reporting") in falso.chamadas


def test_precondicao_que_estoura_o_tempo_sai_dois(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(estouros={("GET", "")})
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PRECONDICAO
    assert "não respondeu" in rodada.stderr
    assert falso.chamadas == [("GET", "")]


def test_actions_mantem_a_lista_de_permitidas(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(
        actions={"enabled": True, "allowed_actions": "selected", "sha_pinning_required": False}
    )
    _rodar(falso, capsys)
    assert falso.actions == {
        "enabled": True,
        "allowed_actions": "selected",
        "sha_pinning_required": True,
    }


def test_actions_desligado_continua_desligado(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(actions={"enabled": False, "sha_pinning_required": False})
    rodada = _rodar(falso, capsys)
    assert rodada.estados["Actions só por SHA completo"] == "aplicado"
    assert falso.actions == {"enabled": False, "sha_pinning_required": True}


def test_cabecalhos_da_api_nao_chegam_ao_relatorio(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(recusas={("PUT", "vulnerability-alerts"): 403})
    rodada = _rodar(falso, capsys)
    # Controle positivo: o valor estava na saída bruta que o script recebeu.
    assert any(_MARCA in saida for saida in falso.saidas)
    assert _MARCA not in rodada.stdout
    assert _MARCA not in rodada.stderr


# ---------------------------------------------------------------------------
# Ruleset
# ---------------------------------------------------------------------------


def test_ruleset_ausente_e_criado_com_o_corpo_esperado(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso()
    rodada = _rodar(falso, capsys)
    assert rodada.estados["Ruleset proteger-main"] == "aplicado"
    enviados = [corpo for metodo, caminho, corpo in falso.corpos if caminho == "rulesets"]
    assert enviados == [configurar.ruleset_esperado()]
    corpo = enviados[0]
    assert corpo["bypass_actors"] == []
    checks = next(r for r in corpo["rules"] if r["type"] == "required_status_checks")
    assert checks["parameters"]["required_status_checks"] == [
        {"context": "Qualidade (Python 3.12)", "integration_id": 15368},
        {"context": "Qualidade (Python 3.15)", "integration_id": 15368},
    ]


def test_ruleset_igual_nao_e_recriado(capsys: pytest.CaptureFixture[str]) -> None:
    falso = GitHubFalso(rulesets=[_ruleset_igual_ao_esperado()])
    rodada = _rodar(falso, capsys)
    assert rodada.estados["Ruleset proteger-main"] == "já estava"
    assert ("POST", "rulesets") not in falso.chamadas
    assert ("GET", "rulesets/42") in falso.chamadas


def test_ruleset_diferente_diverge_e_fica_como_estava(capsys: pytest.CaptureFixture[str]) -> None:
    endurecido = _ruleset_igual_ao_esperado()
    regra = next(r for r in endurecido["rules"] if r["type"] == "pull_request")
    regra["parameters"]["required_approving_review_count"] = 1
    falso = GitHubFalso(rulesets=[copy.deepcopy(endurecido)])
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Ruleset proteger-main"] == "diverge"
    assert (
        "required_approving_review_count: 1, esperado 0" in rodada.detalhes["Ruleset proteger-main"]
    )
    assert not any("rulesets" in caminho for _, caminho in _gravacoes(falso))
    assert falso.rulesets == [endurecido]


@pytest.mark.parametrize(
    ("campo", "valor", "detalhe"),
    [
        pytest.param("target", "tag", 'target: "tag", esperado "branch"', id="target"),
        pytest.param(
            "enforcement", "disabled", 'enforcement: "disabled", esperado "active"', id="desligado"
        ),
        pytest.param(
            "enforcement", "evaluate", 'enforcement: "evaluate", esperado "active"', id="avaliacao"
        ),
        pytest.param(
            "conditions",
            {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": ["refs/heads/main"]}},
            'conditions: {"ref_name": {"exclude": ["refs/heads/main"], "include": '
            '["~DEFAULT_BRANCH"]}}, esperado {"ref_name": {"exclude": [], "include": '
            '["~DEFAULT_BRANCH"]}}',
            id="conditions",
        ),
        pytest.param(
            "bypass_actors",
            [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "always"}],
            'bypass_actors: [{"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": '
            '"always"}], esperado []',
            id="bypass",
        ),
    ],
)
def test_cada_campo_do_topo_do_ruleset_que_difere_diverge(
    capsys: pytest.CaptureFixture[str], campo: str, valor: Any, detalhe: str
) -> None:
    diferente = _ruleset_igual_ao_esperado()
    diferente[campo] = valor
    falso = GitHubFalso(rulesets=[diferente])
    rodada = _rodar(falso, capsys, "--conferir")
    assert rodada.estados["Ruleset proteger-main"] == "diverge"
    assert rodada.detalhes["Ruleset proteger-main"] == detalhe


def test_ruleset_sem_um_campo_do_topo_diverge(capsys: pytest.CaptureFixture[str]) -> None:
    incompleto = _ruleset_igual_ao_esperado()
    del incompleto["bypass_actors"]
    falso = GitHubFalso(rulesets=[incompleto])
    rodada = _rodar(falso, capsys, "--conferir")
    assert rodada.estados["Ruleset proteger-main"] == "diverge"
    assert rodada.detalhes["Ruleset proteger-main"] == "bypass_actors: ausente, esperado []"


def test_ruleset_com_as_listas_em_outra_ordem_ainda_bate(
    capsys: pytest.CaptureFixture[str],
) -> None:
    reordenado = _ruleset_igual_ao_esperado()
    regra = next(r for r in reordenado["rules"] if r["type"] == "required_status_checks")
    checks = regra["parameters"]["required_status_checks"]
    checks.reverse()
    # Controle: a ordem mudou de fato.
    esperados = configurar.ruleset_esperado()["rules"]
    assert regra["parameters"]["required_status_checks"] != next(
        r["parameters"]["required_status_checks"]
        for r in esperados
        if r["type"] == "required_status_checks"
    )
    rodada = _rodar(GitHubFalso(rulesets=[reordenado]), capsys)
    assert rodada.estados["Ruleset proteger-main"] == "já estava"


def test_ruleset_da_organizacao_com_o_mesmo_nome_nao_conta(
    capsys: pytest.CaptureFixture[str],
) -> None:
    da_organizacao = _ruleset_igual_ao_esperado()
    da_organizacao["source_type"] = "Organization"
    falso = GitHubFalso(rulesets=[da_organizacao])
    rodada = _rodar(falso, capsys)
    assert rodada.estados["Ruleset proteger-main"] == "aplicado"
    assert ("GET", "rulesets/42") not in falso.chamadas
    # Controle: o ruleset do repositório foi criado e lido por id.
    assert ("GET", "rulesets/1001") in falso.chamadas


def test_ruleset_com_bypass_ou_sem_uma_regra_diverge(capsys: pytest.CaptureFixture[str]) -> None:
    com_bypass = _ruleset_igual_ao_esperado()
    com_bypass["bypass_actors"] = [
        {"actor_id": 5, "actor_type": "RepositoryRole", "bypass_mode": "pull_request"}
    ]
    com_bypass["rules"] = [r for r in com_bypass["rules"] if r["type"] != "non_fast_forward"]
    falso = GitHubFalso(rulesets=[com_bypass])
    rodada = _rodar(falso, capsys, "--conferir")
    detalhe = rodada.detalhes["Ruleset proteger-main"]
    assert rodada.estados["Ruleset proteger-main"] == "diverge"
    assert 'bypass_actors: [{"actor_id": 5' in detalhe
    assert "esperado []" in detalhe
    assert "falta a regra non_fast_forward" in detalhe


# Aninhado além do que a comparação percorre. No Python mais novo o leitor de JSON ainda o aceita;
# no mais antigo, já ele o recusa: os dois caminhos dão no mesmo resultado.
_CORPO_ANINHADO = '{"conditions": ' + "[" * 3000 + "]" * 3000 + "}"


@pytest.mark.parametrize(
    ("rulesets", "caminho", "corpo"),
    [
        pytest.param([], "rulesets?includes_parents=false", '{"message": "x"}', id="lista-objeto"),
        pytest.param([], "rulesets?includes_parents=false", "", id="lista-sem-corpo"),
        pytest.param(["igual"], "rulesets/42", _CORPO_ANINHADO, id="leitura-aninhada"),
        pytest.param([], "rulesets/1000", _CORPO_ANINHADO, id="releitura-aninhada"),
    ],
)
def test_corpo_inesperado_do_ruleset_falha_so_o_item(
    capsys: pytest.CaptureFixture[str], rulesets: list[str], caminho: str, corpo: str
) -> None:
    falso = GitHubFalso(
        rulesets=[_ruleset_igual_ao_esperado() for _ in rulesets], brutos={("GET", caminho): corpo}
    )
    rodada = _rodar(falso, capsys)
    assert rodada.saida == configurar.SAIDA_PENDENCIA
    assert rodada.estados["Ruleset proteger-main"] == "falhou"
    assert rodada.detalhes["Ruleset proteger-main"] == "a API devolveu um corpo inesperado"
    assert rodada.estados["Merge só por squash"] == "aplicado"
    # Só a releitura vem depois de uma criação: uma lista ilegível nunca leva a um ruleset novo.
    assert ("GET", caminho) in falso.chamadas
    assert (("POST", "rulesets") in falso.chamadas) == (caminho == "rulesets/1000")


def test_ruleset_com_regra_a_mais_diverge(capsys: pytest.CaptureFixture[str]) -> None:
    com_regra_a_mais = _ruleset_igual_ao_esperado()
    com_regra_a_mais["rules"].append({"type": "required_signatures"})
    falso = GitHubFalso(rulesets=[com_regra_a_mais])
    rodada = _rodar(falso, capsys, "--conferir")
    assert rodada.estados["Ruleset proteger-main"] == "diverge"
    assert "regra a mais: required_signatures" in rodada.detalhes["Ruleset proteger-main"]


def test_ruleset_com_campo_novo_da_api_ainda_bate(capsys: pytest.CaptureFixture[str]) -> None:
    com_campo_novo = _ruleset_igual_ao_esperado()
    regra = next(r for r in com_campo_novo["rules"] if r["type"] == "required_status_checks")
    regra["parameters"]["campo_que_o_github_acrescentou"] = True
    falso = GitHubFalso(rulesets=[com_campo_novo])
    rodada = _rodar(falso, capsys)
    assert rodada.estados["Ruleset proteger-main"] == "já estava"


def test_ruleset_de_outro_nome_nao_e_lido_nem_alterado(capsys: pytest.CaptureFixture[str]) -> None:
    outro = {"id": 7, "name": "outro", "source_type": "Repository", "rules": []}
    falso = GitHubFalso(rulesets=[copy.deepcopy(outro)])
    rodada = _rodar(falso, capsys)
    assert rodada.estados["Ruleset proteger-main"] == "aplicado"
    assert falso.rulesets[0] == outro
    assert ("GET", "rulesets/7") not in falso.chamadas
    # Controle: o ruleset do script foi lido por id depois de criado.
    assert any(caminho.startswith("rulesets/10") for _, caminho in falso.chamadas)


def test_checks_obrigatorios_batem_com_a_matriz_do_ci() -> None:
    texto = _CI.read_text(encoding="utf-8")
    nome = re.search(r"^\s+name: (.*)\$\{\{ matrix\.python-version \}\}(.*)$", texto, re.M)
    matriz = re.search(r"^\s+python-version: \[(.*)\]\s*$", texto, re.M)
    assert nome is not None
    assert matriz is not None
    versoes = json.loads(f"[{matriz[1]}]")
    # Controle: há uma matriz de verdade, com piso e topo distintos.
    assert len(versoes) >= 2
    esperados = tuple(f"{nome[1]}{versao}{nome[2]}" for versao in (versoes[0], versoes[-1]))
    assert esperados == configurar.CHECKS_OBRIGATORIOS
