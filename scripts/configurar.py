"""
Configura pela API do GitHub o que o template não copia.

O GitHub copia só os arquivos do modelo. Este script liga no repositório copiado o resto: alertas
e correções do Dependabot, relato privado de vulnerabilidade, secret scanning e push protection,
Actions só por SHA completo, token do Actions só de leitura, merge só por squash e o ruleset que
protege a branch principal. Rodar de novo é seguro: o que já está certo fica como está. Com
``--conferir``, o script só lê e mostra o que diverge.

Toda chamada passa pelo ``gh api``: a autenticação é a do GitHub CLI, e o script nunca lê nem
mostra o token. Usa só a biblioteca-padrão.

Uso::

    uv run scripts/configurar.py                    # aplica no repositório deste clone
    uv run scripts/configurar.py --conferir         # só confere, sem gravar nada
    uv run scripts/configurar.py --repo dono/nome   # outro repositório

Saída: 0 sem pendência; 1 com algum item que falhou ou diverge; 2 quando falta uma pré-condição
(``gh`` instalado e autenticado, repositório existente, permissão de administração).
"""

from __future__ import annotations

import argparse
import enum
import io
import json
import os
import re
import shutil
import subprocess
import sys
from abc import ABC, abstractmethod
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, ClassVar, Final, override

# ---------------------------------------------------------------------------
# Constantes
# ---------------------------------------------------------------------------

# Quanto uma chamada ao gh pode levar antes de virar falha: a API responde em menos de um segundo,
# e 30 s cobrem uma rede ruim sem deixar o script parado.
TEMPO_LIMITE: Final = 30

# Os checks que o ruleset exige: o primeiro e o último Python da matriz do job `qualidade` do
# ci.yml. Um teste amarra esta tupla ao workflow; mudar um sem o outro faz o teste falhar.
CHECKS_OBRIGATORIOS: Final = ("Qualidade (Python 3.12)", "Qualidade (Python 3.15)")

# O id do app GitHub Actions no github.com. Prende cada check obrigatório a essa origem, para outra
# integração não conseguir publicar um check verde com o mesmo nome.
ID_DO_GITHUB_ACTIONS: Final = 15368

# O nome do ruleset que o script cria. Outro ruleset, de outro nome, nunca é lido nem alterado.
NOME_DO_RULESET: Final = "proteger-main"

# Os códigos de saída do script.
SAIDA_OK: Final = 0
SAIDA_PENDENCIA: Final = 1
SAIDA_PRECONDICAO: Final = 2

# Os códigos com que a API recusa um recurso que o plano não oferece. Só valem como "indisponível"
# num item que depende do plano e num repositório que não é público: em qualquer outro caso, a
# mesma recusa é uma falha de verdade e não pode se esconder.
_RECUSAS_DE_PLANO: Final = frozenset({403, 404, 422})

# O motivo de um item de plano desligado num repositório privado, no modo que não grava: sem tentar
# ligar, não há como saber se o plano o oferece.
_MOTIVO_DA_CONFERENCIA = "repositório não público: depende do plano; o modo padrão tenta ligar"

# O motivo de uma resposta de sucesso que não tem a forma esperada.
_MOTIVO_DO_CORPO_INESPERADO = "a API devolveu um corpo inesperado"

# `dono/nome` como o GitHub aceita: o dono não começa por hífen, o nome aceita ponto e sublinhado.
# Sem âncora: quem a usa chama `fullmatch`, porque o `$` aceitaria uma quebra de linha no fim.
_FORMATO_DO_REPO: Final = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")

# A primeira linha da saída do `gh api --include`: `HTTP/2.0 204 No Content`.
_LINHA_DE_STATUS: Final = re.compile(r"^HTTP/[\d.]+ (\d{3})\b")

# O valor de um campo que a resposta da API não trouxe; diferente de `None`, que é um valor.
_AUSENTE: Final = object()


# ---------------------------------------------------------------------------
# Tipos
# ---------------------------------------------------------------------------


class Estado(enum.Enum):
    """
    O rótulo de cada linha do relatório.

    Attributes:
        JA_ESTAVA (str): O item já tinha o valor esperado; nada foi gravado.
        APLICADO (str): O item foi gravado, e a releitura confirmou o valor.
        OK (str): No modo que só confere, o item tem o valor esperado.
        DIVERGE (str): O item difere do esperado e não foi gravado.
        INDISPONIVEL (str): O plano ou a visibilidade do repositório não oferece o item.
        FALHOU (str): A chamada falhou, ou a API aceitou o pedido sem aplicá-lo.
    """

    JA_ESTAVA = "já estava"
    APLICADO = "aplicado"
    OK = "ok"
    DIVERGE = "diverge"
    INDISPONIVEL = "indisponível"
    FALHOU = "falhou"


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


@dataclass(frozen=True)
class Resposta:
    """
    Uma resposta da API, lida da saída do ``gh api --include``.

    Attributes:
        status (int): O código HTTP.
        dados (Any): O corpo decodificado de JSON, o texto quando não é JSON, ou ``None`` sem corpo.
    """

    status: int
    dados: Any

    @property
    def mensagem(self) -> str:
        """
        Resume o motivo de uma recusa, para o relatório.

        Returns:
            str: O campo ``message`` do corpo, o próprio corpo quando é texto, ou o código HTTP.
        """
        if isinstance(self.dados, dict) and isinstance(self.dados.get("message"), str):
            return f"HTTP {self.status}: {self.dados['message']}"
        if isinstance(self.dados, str) and self.dados:
            return f"HTTP {self.status}: {self.dados[:200]}"
        return f"HTTP {self.status}"


@dataclass(frozen=True)
class Resultado:
    """
    Uma linha do relatório.

    Attributes:
        item (str): O nome do item.
        estado (Estado): O rótulo da linha.
        detalhe (str): O motivo, a mensagem da API ou as diferenças; vazio quando não há o
            que dizer.
    """

    item: str
    estado: Estado
    detalhe: str = ""


# Quem executa o processo do `gh`: recebe os argumentos e o stdin e devolve o resultado, ou levanta
# `subprocess.TimeoutExpired`. A suíte de testes troca esta função por um GitHub falso.
Executor = Callable[[Sequence[str], str | None], Processo]


class ErroDePrecondicao(Exception):
    """Falta algo para começar: o ``gh``, o login, o repositório ou a permissão de administração."""


class FalhaDeChamada(Exception):
    """O ``gh`` não rodou, não respondeu a tempo ou respondeu o que não é uma resposta da API."""


class Recusa(Exception):
    """
    A API respondeu com um código que o item não aceita.

    Attributes:
        resposta (Resposta): A resposta recusada.
    """

    def __init__(self, resposta: Resposta) -> None:
        """
        Guarda a resposta recusada.

        Args:
            resposta (Resposta): A resposta da API.
        """
        super().__init__(resposta.mensagem)
        self.resposta = resposta


# ---------------------------------------------------------------------------
# Chamada ao gh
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


def executar_processo(argumentos: Sequence[str], entrada: str | None) -> Processo:
    """
    Executa um processo sem shell, com tempo-limite.

    Args:
        argumentos (Sequence[str]): O executável e os argumentos.
        entrada (str | None): O que vai no stdin, ou ``None``.

    Returns:
        Processo: O código de saída, o stdout e o stderr.

    Raises:
        subprocess.TimeoutExpired: Se o processo passar de ``TEMPO_LIMITE`` segundos.
    """
    # Sem shell e com o caminho absoluto do gh, vindo de `localizar_executavel`: nenhum
    # argumento é interpretado por um shell, e o repositório vem validado.
    concluido = subprocess.run(  # noqa: S603
        list(argumentos),
        input=entrada,
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=TEMPO_LIMITE,
        check=False,
    )
    return Processo(concluido.returncode, concluido.stdout, concluido.stderr)


def interpretar(saida: str, erro: str = "") -> Resposta:
    """
    Lê a saída do ``gh api --include``: a linha de status, os cabeçalhos e o corpo.

    Os cabeçalhos são descartados aqui e nunca chegam ao relatório.

    Args:
        saida (str): O stdout do ``gh api --include``.
        erro (str): O stderr, usado só quando não há linha de status.

    Returns:
        Resposta: O código HTTP e o corpo decodificado.

    Raises:
        FalhaDeChamada: Se a saída não começar por uma linha de status HTTP.
    """
    texto = saida.replace("\r\n", "\n")
    cabecalho, _, corpo = texto.partition("\n\n")
    encontrado = _LINHA_DE_STATUS.match(cabecalho.split("\n", 1)[0])
    if encontrado is None:
        motivo = erro.strip().splitlines()[-1] if erro.strip() else "sem resposta da API"
        raise FalhaDeChamada(f"o gh não trouxe resposta da API ({motivo})")

    corpo = corpo.strip()
    dados: Any = None
    if corpo:
        try:
            dados = json.loads(corpo)
        except (ValueError, RecursionError):
            # Além do JSONDecodeError, o ValueError de um inteiro grande demais e o RecursionError
            # de um aninhamento extremo: o corpo fica como texto, que nenhum item aceita.
            dados = corpo
    return Resposta(int(encontrado.group(1)), dados)


class Gh:
    """
    O ponto único por onde o script fala com o GitHub.

    Attributes:
        executavel (str): O caminho do ``gh``.
    """

    def __init__(self, executavel: str, executor: Executor = executar_processo) -> None:
        """
        Prepara as chamadas.

        Args:
            executavel (str): O caminho do ``gh``.
            executor (Executor): Quem executa o processo; os testes passam um GitHub falso.
        """
        self.executavel = executavel
        self._executor = executor

    def comando(self, *argumentos: str) -> Processo:
        """
        Roda um comando do ``gh`` que não é ``api`` (``auth status``, ``repo view``).

        Args:
            *argumentos (str): Os argumentos depois de ``gh``.

        Returns:
            Processo: O resultado do comando.

        Raises:
            FalhaDeChamada: Se o ``gh`` passar do tempo-limite ou não puder ser executado.
        """
        try:
            return self._executor([self.executavel, *argumentos], None)
        except subprocess.TimeoutExpired:
            raise FalhaDeChamada(f"o gh não respondeu em {TEMPO_LIMITE} s") from None
        except OSError as erro:
            raise FalhaDeChamada(f"não foi possível executar o gh: {erro}") from None

    def chamar(self, metodo: str, caminho: str, corpo: object | None = None) -> Resposta:
        """
        Faz uma chamada à API REST pelo ``gh api --include``.

        Args:
            metodo (str): ``GET``, ``PUT``, ``PATCH`` ou ``POST``.
            caminho (str): O caminho na API, sem a barra inicial (``repos/dono/nome``).
            corpo (object | None): O corpo em JSON, enviado pelo stdin; ``None`` sem corpo.

        Returns:
            Resposta: O código HTTP e o corpo, também quando é um erro (4xx, 5xx).

        Raises:
            FalhaDeChamada: Se o ``gh`` passar do tempo-limite, não puder ser executado ou não
                trouxer resposta da API.
        """
        argumentos = [self.executavel, "api", "--include", "--method", metodo, caminho]
        entrada = None
        if corpo is not None:
            argumentos += ["--input", "-"]
            entrada = json.dumps(corpo)
        try:
            processo = self._executor(argumentos, entrada)
        except subprocess.TimeoutExpired:
            raise FalhaDeChamada(
                f"o gh não respondeu em {TEMPO_LIMITE} s ({metodo} {caminho})"
            ) from None
        except OSError as erro:
            raise FalhaDeChamada(f"não foi possível executar o gh: {erro}") from None
        # O gh sai com código diferente de zero em 4xx e 5xx; a linha de status é o que vale.
        return interpretar(processo.saida, processo.erro)


@dataclass(frozen=True)
class Contexto:
    """
    O que as pré-condições descobriram, passado a cada item.

    Attributes:
        repo (str): O repositório, como ``dono/nome``.
        publico (bool): Se o repositório é público.
        gh (Gh): O ponto de chamada.
    """

    repo: str
    publico: bool
    gh: Gh

    def caminho(self, sufixo: str = "") -> str:
        """
        Monta um caminho da API dentro do repositório.

        Args:
            sufixo (str): O que vem depois de ``repos/dono/nome/``; vazio para o próprio
                repositório.

        Returns:
            str: O caminho, sem a barra inicial.
        """
        return f"repos/{self.repo}/{sufixo}" if sufixo else f"repos/{self.repo}"


# ---------------------------------------------------------------------------
# Auxiliares
# ---------------------------------------------------------------------------


def _exigir(resposta: Resposta, *aceitos: int) -> Resposta:
    """
    Confere o código HTTP de uma resposta.

    Args:
        resposta (Resposta): A resposta da API.
        *aceitos (int): Os códigos que o item aceita.

    Returns:
        Resposta: A mesma resposta, quando o código é aceito.

    Raises:
        Recusa: Se o código não estiver entre os aceitos.
    """
    if resposta.status not in aceitos:
        raise Recusa(resposta)
    return resposta


def _objeto(dados: Any) -> dict[str, Any]:
    """
    Confere que o corpo é um objeto JSON.

    Args:
        dados (Any): O corpo decodificado.

    Returns:
        dict[str, Any]: O mesmo corpo.

    Raises:
        FalhaDeChamada: Se o corpo não for um objeto.
    """
    if not isinstance(dados, dict):
        raise FalhaDeChamada(_MOTIVO_DO_CORPO_INESPERADO)
    return dados


def _formatar(valor: object) -> str:
    """
    Escreve um valor para o relatório.

    Args:
        valor (object): O valor lido ou esperado.

    Returns:
        str: O valor em JSON, ou ``ausente`` para o campo que a API não trouxe.
    """
    if valor is _AUSENTE:
        return "ausente"
    return json.dumps(valor, ensure_ascii=False, sort_keys=True)


def _normalizar(valor: Any) -> Any:
    """
    Põe as listas em ordem estável, para a comparação não depender da ordem da API.

    Args:
        valor (Any): Um valor JSON.

    Returns:
        Any: O mesmo valor, com as listas ordenadas em todos os níveis.
    """
    if isinstance(valor, dict):
        return {chave: _normalizar(item) for chave, item in valor.items()}
    if isinstance(valor, list):
        itens = [_normalizar(item) for item in valor]
        return sorted(itens, key=lambda item: json.dumps(item, sort_keys=True))
    return valor


def _ler_repositorio(contexto: Contexto) -> dict[str, Any]:
    """
    Lê os campos do próprio repositório (``GET /repos/{repo}``).

    Args:
        contexto (Contexto): O repositório e o ponto de chamada.

    Returns:
        dict[str, Any]: O corpo da resposta.

    Raises:
        Recusa: Se a API não responder 200.
        FalhaDeChamada: Se a chamada falhar ou o corpo não for um objeto.
    """
    return _objeto(_exigir(contexto.gh.chamar("GET", contexto.caminho()), 200).dados)


# ---------------------------------------------------------------------------
# Itens
# ---------------------------------------------------------------------------


class Item(ABC):
    """
    Uma peça da configuração: sabe ler o estado atual, compará-lo e gravar o esperado.

    Attributes:
        nome (str): O nome no relatório.
        depende_do_plano (bool): Se o plano ou a visibilidade podem deixar o item indisponível.
    """

    nome: ClassVar[str]
    depende_do_plano: ClassVar[bool] = False

    @abstractmethod
    def esperado(self) -> dict[str, Any]:
        """
        Diz os valores que o item deve ter.

        Returns:
            dict[str, Any]: Campo e valor esperado.
        """

    @abstractmethod
    def ler(self, contexto: Contexto) -> dict[str, Any]:
        """
        Lê o estado atual do item na API.

        Args:
            contexto (Contexto): O repositório e o ponto de chamada.

        Returns:
            dict[str, Any]: Os campos lidos, com ``_AUSENTE`` no que a API não trouxe.

        Raises:
            Recusa: Se a API recusar a leitura.
            FalhaDeChamada: Se a chamada falhar.
        """

    @abstractmethod
    def gravar(self, contexto: Contexto, atual: dict[str, Any]) -> None:
        """
        Grava os valores esperados.

        Args:
            contexto (Contexto): O repositório e o ponto de chamada.
            atual (dict[str, Any]): O estado lido antes, para preservar o que não é do item.

        Raises:
            Recusa: Se a API recusar a gravação.
            FalhaDeChamada: Se a chamada falhar.
        """

    def diferencas(self, atual: dict[str, Any]) -> list[str]:
        """
        Compara o estado atual com o esperado.

        Args:
            atual (dict[str, Any]): O estado lido.

        Returns:
            list[str]: Uma frase por campo divergente; vazia quando o item está certo.
        """
        return [
            f"{campo}: {_formatar(atual.get(campo, _AUSENTE))}, esperado {_formatar(valor)}"
            for campo, valor in self.esperado().items()
            if atual.get(campo, _AUSENTE) != valor
        ]

    def desligado(self, atual: dict[str, Any]) -> bool:
        """
        Diz se o item está desligado (e não só diferente), para a conferência em privado.

        Args:
            atual (dict[str, Any]): O estado lido.

        Returns:
            bool: Verdadeiro quando o item difere do esperado.
        """
        return bool(self.diferencas(atual))

    def ausente(self, atual: dict[str, Any]) -> bool:
        """
        Diz se a API deixou de trazer algum campo do item.

        Args:
            atual (dict[str, Any]): O estado lido.

        Returns:
            bool: Verdadeiro quando falta um campo esperado na resposta.
        """
        return any(atual.get(campo, _AUSENTE) is _AUSENTE for campo in self.esperado())

    def bloqueia(self, atual: dict[str, Any]) -> bool:
        """
        Diz se o script deve relatar a diferença em vez de gravar.

        Args:
            atual (dict[str, Any]): O estado lido.

        Returns:
            bool: Falso por padrão: o item grava o que falta.
        """
        return False


class AlertasDoDependabot(Item):
    """Os alertas de vulnerabilidade do Dependabot (``vulnerability-alerts``)."""

    nome = "Alertas do Dependabot"

    @override
    def esperado(self) -> dict[str, Any]:
        return {"enabled": True}

    @override
    def ler(self, contexto: Contexto) -> dict[str, Any]:
        # A leitura não tem corpo: 204 é ligado, 404 é desligado.
        resposta = contexto.gh.chamar("GET", contexto.caminho("vulnerability-alerts"))
        if resposta.status in (204, 404):
            return {"enabled": resposta.status == 204}
        raise Recusa(resposta)

    @override
    def gravar(self, contexto: Contexto, atual: dict[str, Any]) -> None:
        _exigir(contexto.gh.chamar("PUT", contexto.caminho("vulnerability-alerts")), 204)


class CorrecoesDeSeguranca(Item):
    """As correções automáticas de segurança do Dependabot (``automated-security-fixes``)."""

    nome = "Correções de segurança do Dependabot"

    @override
    def esperado(self) -> dict[str, Any]:
        # Pausadas, as correções seguem com `enabled` verdadeiro, mas não abrem pull request.
        return {"enabled": True, "paused": False}

    @override
    def ler(self, contexto: Contexto) -> dict[str, Any]:
        resposta = contexto.gh.chamar("GET", contexto.caminho("automated-security-fixes"))
        # 404 quando os alertas estão desligados: conta como desligado.
        if resposta.status == 404:
            return {"enabled": False, "paused": False}
        dados = _objeto(_exigir(resposta, 200).dados)
        return {campo: dados.get(campo, _AUSENTE) for campo in self.esperado()}

    @override
    def gravar(self, contexto: Contexto, atual: dict[str, Any]) -> None:
        _exigir(contexto.gh.chamar("PUT", contexto.caminho("automated-security-fixes")), 204)


class RelatoPrivado(Item):
    """O relato privado de vulnerabilidade (``private-vulnerability-reporting``)."""

    nome = "Relato privado de vulnerabilidade"
    depende_do_plano = True

    @override
    def esperado(self) -> dict[str, Any]:
        return {"enabled": True}

    @override
    def ler(self, contexto: Contexto) -> dict[str, Any]:
        resposta = contexto.gh.chamar("GET", contexto.caminho("private-vulnerability-reporting"))
        return {"enabled": _objeto(_exigir(resposta, 200).dados).get("enabled", _AUSENTE)}

    @override
    def gravar(self, contexto: Contexto, atual: dict[str, Any]) -> None:
        caminho = contexto.caminho("private-vulnerability-reporting")
        _exigir(contexto.gh.chamar("PUT", caminho), 204)


class _AnaliseDeSeguranca(Item):
    """
    Um campo de ``security_and_analysis`` do repositório, ligado por ``PATCH``.

    Attributes:
        campo (str): O nome do campo em ``security_and_analysis``.
    """

    campo: ClassVar[str]
    depende_do_plano = True

    @override
    def esperado(self) -> dict[str, Any]:
        return {self.campo: "enabled"}

    @override
    def ler(self, contexto: Contexto) -> dict[str, Any]:
        analise = _ler_repositorio(contexto).get("security_and_analysis")
        valor = analise.get(self.campo) if isinstance(analise, dict) else None
        # Sem o campo na resposta, a API não oferece o recurso neste repositório.
        return {self.campo: valor.get("status", _AUSENTE) if isinstance(valor, dict) else _AUSENTE}

    @override
    def gravar(self, contexto: Contexto, atual: dict[str, Any]) -> None:
        corpo = {"security_and_analysis": {self.campo: {"status": "enabled"}}}
        _exigir(contexto.gh.chamar("PATCH", contexto.caminho(), corpo), 200)


class SecretScanning(_AnaliseDeSeguranca):
    """O secret scanning do repositório."""

    nome = "Secret scanning"
    campo = "secret_scanning"


class PushProtection(_AnaliseDeSeguranca):
    """O push protection, que barra o push com segredo; pede o secret scanning ligado antes."""

    nome = "Push protection"
    campo = "secret_scanning_push_protection"


class ActionsPorSha(Item):
    """A exigência de Actions fixadas por SHA completo (``actions/permissions``)."""

    nome = "Actions só por SHA completo"

    @override
    def esperado(self) -> dict[str, Any]:
        return {"sha_pinning_required": True}

    @override
    def ler(self, contexto: Contexto) -> dict[str, Any]:
        resposta = contexto.gh.chamar("GET", contexto.caminho("actions/permissions"))
        return _objeto(_exigir(resposta, 200).dados)

    @override
    def gravar(self, contexto: Contexto, atual: dict[str, Any]) -> None:
        # O PUT exige `enabled` e redefine `allowed_actions`: os dois vão com o valor lido, para só
        # a exigência de SHA mudar. Com o Actions desligado, `allowed_actions` não existe.
        habilitado = atual.get("enabled", True)
        corpo: dict[str, Any] = {"enabled": habilitado, "sha_pinning_required": True}
        if habilitado and "allowed_actions" in atual:
            corpo["allowed_actions"] = atual["allowed_actions"]
        _exigir(contexto.gh.chamar("PUT", contexto.caminho("actions/permissions"), corpo), 204)


class TokenDoActions(Item):
    """O token padrão do Actions: só leitura e sem aprovar pull request."""

    nome = "Token do Actions só de leitura"

    @override
    def esperado(self) -> dict[str, Any]:
        return {"default_workflow_permissions": "read", "can_approve_pull_request_reviews": False}

    @override
    def ler(self, contexto: Contexto) -> dict[str, Any]:
        resposta = contexto.gh.chamar("GET", contexto.caminho("actions/permissions/workflow"))
        return _objeto(_exigir(resposta, 200).dados)

    @override
    def gravar(self, contexto: Contexto, atual: dict[str, Any]) -> None:
        caminho = contexto.caminho("actions/permissions/workflow")
        _exigir(contexto.gh.chamar("PUT", caminho, self.esperado()), 204)


class MergeSoPorSquash(Item):
    """O merge de pull request só por squash, com a branch apagada depois."""

    nome = "Merge só por squash"

    @override
    def esperado(self) -> dict[str, Any]:
        return {
            "allow_squash_merge": True,
            "allow_merge_commit": False,
            "allow_rebase_merge": False,
            "delete_branch_on_merge": True,
        }

    @override
    def ler(self, contexto: Contexto) -> dict[str, Any]:
        dados = _ler_repositorio(contexto)
        return {campo: dados.get(campo, _AUSENTE) for campo in self.esperado()}

    @override
    def gravar(self, contexto: Contexto, atual: dict[str, Any]) -> None:
        _exigir(contexto.gh.chamar("PATCH", contexto.caminho(), self.esperado()), 200)


def ruleset_esperado() -> dict[str, Any]:
    """
    Monta o ruleset que protege a branch principal.

    Bloqueia a exclusão e o push forçado, exige histórico linear, pull request (sem aprovação
    mínima, para quem mantém sozinho) e os checks da matriz, presos ao app do GitHub Actions. Não
    tem bypass: ninguém mergeia com check vermelho.

    Returns:
        dict[str, Any]: O corpo do ``POST /repos/{repo}/rulesets``.
    """
    return {
        "name": NOME_DO_RULESET,
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "required_linear_history"},
            {
                "type": "pull_request",
                "parameters": {
                    "required_approving_review_count": 0,
                    "dismiss_stale_reviews_on_push": False,
                    "require_code_owner_review": False,
                    "require_last_push_approval": False,
                    "required_review_thread_resolution": False,
                    "allowed_merge_methods": ["squash"],
                },
            },
            {
                "type": "required_status_checks",
                "parameters": {
                    "strict_required_status_checks_policy": False,
                    "do_not_enforce_on_create": False,
                    "required_status_checks": [
                        {"context": check, "integration_id": ID_DO_GITHUB_ACTIONS}
                        for check in CHECKS_OBRIGATORIOS
                    ],
                },
            },
        ],
    }


def diferencas_do_ruleset(atual: dict[str, Any], esperado: dict[str, Any]) -> list[str]:
    """
    Compara um ruleset lido com o esperado, só pelo que o script define.

    Os campos do topo e o conjunto de regras se comparam por igualdade; dentro de cada regra, só as
    chaves de ``parameters`` que o esperado define. Um campo novo que o GitHub acrescente com valor
    padrão não conta como diferença; uma regra a mais conta.

    Args:
        atual (dict[str, Any]): O ruleset lido da API.
        esperado (dict[str, Any]): O ruleset de ``ruleset_esperado()``.

    Returns:
        list[str]: Uma frase por diferença; vazia quando batem.
    """
    diferencas = []
    for campo in ("target", "enforcement", "conditions", "bypass_actors"):
        valor = atual.get(campo, _AUSENTE)
        if _normalizar(valor) != _normalizar(esperado[campo]):
            diferencas.append(f"{campo}: {_formatar(valor)}, esperado {_formatar(esperado[campo])}")

    regras = atual.get("rules")
    atuais = {
        regra["type"]: regra
        for regra in (regras if isinstance(regras, list) else [])
        if isinstance(regra, dict) and "type" in regra
    }
    esperadas = {regra["type"]: regra for regra in esperado["rules"]}

    for tipo in sorted(atuais.keys() - esperadas.keys()):
        diferencas.append(f"regra a mais: {tipo}")
    for tipo, regra in esperadas.items():
        if tipo not in atuais:
            diferencas.append(f"falta a regra {tipo}")
            continue
        parametros = atuais[tipo].get("parameters")
        parametros = parametros if isinstance(parametros, dict) else {}
        for chave, valor in regra.get("parameters", {}).items():
            lido = parametros.get(chave, _AUSENTE)
            if _normalizar(lido) != _normalizar(valor):
                diferencas.append(f"{tipo}.{chave}: {_formatar(lido)}, esperado {_formatar(valor)}")
    return diferencas


class RulesetDaBranchPrincipal(Item):
    """O ruleset ``proteger-main``: criado quando falta, nunca sobrescrito."""

    nome = f"Ruleset {NOME_DO_RULESET}"
    depende_do_plano = True

    @override
    def esperado(self) -> dict[str, Any]:
        return ruleset_esperado()

    @override
    def ler(self, contexto: Contexto) -> dict[str, Any]:
        # Só os rulesets do próprio repositório: os herdados de uma organização ficam de fora.
        caminho = contexto.caminho("rulesets?includes_parents=false")
        lista = _exigir(contexto.gh.chamar("GET", caminho), 200).dados
        if not isinstance(lista, list):
            # Lido como lista vazia, um corpo inesperado criaria um segundo ruleset.
            raise FalhaDeChamada(_MOTIVO_DO_CORPO_INESPERADO)
        for resumo in lista:
            if not isinstance(resumo, dict) or resumo.get("name") != NOME_DO_RULESET:
                continue
            if resumo.get("source_type", "Repository") != "Repository":
                continue
            # A lista traz um resumo; as regras vêm na leitura por id.
            resposta = contexto.gh.chamar("GET", contexto.caminho(f"rulesets/{resumo['id']}"))
            return {"existe": True, "ruleset": _objeto(_exigir(resposta, 200).dados)}
        return {"existe": False}

    @override
    def diferencas(self, atual: dict[str, Any]) -> list[str]:
        if not atual.get("existe"):
            return [f"o ruleset {NOME_DO_RULESET} não existe"]
        return diferencas_do_ruleset(atual["ruleset"], ruleset_esperado())

    @override
    def desligado(self, atual: dict[str, Any]) -> bool:
        return not atual.get("existe")

    @override
    def ausente(self, atual: dict[str, Any]) -> bool:
        return False

    @override
    def bloqueia(self, atual: dict[str, Any]) -> bool:
        # Um ruleset existente e diferente pode ser um endurecimento da pessoa: não se sobrescreve.
        return bool(atual.get("existe"))

    @override
    def gravar(self, contexto: Contexto, atual: dict[str, Any]) -> None:
        caminho = contexto.caminho("rulesets")
        _exigir(contexto.gh.chamar("POST", caminho, ruleset_esperado()), 201)


# A ordem atende às dependências da plataforma: as correções do Dependabot pedem os alertas ligados,
# e o push protection pede o secret scanning.
ITENS: Final[tuple[Item, ...]] = (
    AlertasDoDependabot(),
    CorrecoesDeSeguranca(),
    RelatoPrivado(),
    SecretScanning(),
    PushProtection(),
    ActionsPorSha(),
    TokenDoActions(),
    MergeSoPorSquash(),
    RulesetDaBranchPrincipal(),
)


# ---------------------------------------------------------------------------
# Avaliação
# ---------------------------------------------------------------------------


def _resultado_da_recusa(item: Item, contexto: Contexto, recusa: Recusa) -> Resultado:
    """
    Classifica uma recusa da API como indisponível ou como falha.

    Args:
        item (Item): O item recusado.
        contexto (Contexto): O repositório.
        recusa (Recusa): A recusa.

    Returns:
        Resultado: ``INDISPONIVEL`` só para item de plano, em repositório não público, com um dos
        códigos de recusa de plano; ``FALHOU`` em qualquer outro caso.
    """
    resposta = recusa.resposta
    de_plano = item.depende_do_plano and not contexto.publico
    if de_plano and resposta.status in _RECUSAS_DE_PLANO:
        motivo = f"o plano ou a visibilidade não oferece o recurso ({resposta.mensagem})"
        return Resultado(item.nome, Estado.INDISPONIVEL, motivo)
    return Resultado(item.nome, Estado.FALHOU, resposta.mensagem)


def avaliar(item: Item, contexto: Contexto, *, conferir: bool) -> Resultado:
    """
    Lê um item, compara com o esperado e, fora do modo de conferência, grava o que falta.

    Args:
        item (Item): O item.
        contexto (Contexto): O repositório e o ponto de chamada.
        conferir (bool): Verdadeiro para só ler.

    Returns:
        Resultado: A linha do relatório. Nenhuma exceção da API sai daqui: cada uma vira o
        resultado do item, e os outros itens seguem.
    """
    # 1. O estado atual. O RecursionError é o de um corpo aninhado demais para comparar.
    try:
        atual = item.ler(contexto)
        diferencas = item.diferencas(atual)
    except Recusa as recusa:
        return _resultado_da_recusa(item, contexto, recusa)
    except FalhaDeChamada as falha:
        return Resultado(item.nome, Estado.FALHOU, str(falha))
    except RecursionError:
        return Resultado(item.nome, Estado.FALHOU, _MOTIVO_DO_CORPO_INESPERADO)

    if not diferencas:
        return Resultado(item.nome, Estado.OK if conferir else Estado.JA_ESTAVA)

    # 2. A conferência para aqui, sem gravar.
    de_plano = item.depende_do_plano and not contexto.publico
    if conferir:
        if de_plano and item.desligado(atual):
            return Resultado(item.nome, Estado.INDISPONIVEL, _MOTIVO_DA_CONFERENCIA)
        return Resultado(item.nome, Estado.DIVERGE, "; ".join(diferencas))

    # 3. O que não se grava: o ruleset existente e diferente, e o recurso que a API não traz.
    if item.bloqueia(atual):
        detalhe = "; ".join(diferencas) + " (o script não altera um ruleset que já existe)"
        return Resultado(item.nome, Estado.DIVERGE, detalhe)
    if de_plano and item.ausente(atual):
        return Resultado(
            item.nome, Estado.INDISPONIVEL, "a API não traz o recurso neste repositório"
        )

    # 4. A gravação, confirmada por uma releitura: a API às vezes aceita o pedido sem aplicá-lo.
    try:
        item.gravar(contexto, atual)
        restantes = item.diferencas(item.ler(contexto))
    except Recusa as recusa:
        return _resultado_da_recusa(item, contexto, recusa)
    except FalhaDeChamada as falha:
        return Resultado(item.nome, Estado.FALHOU, str(falha))
    except RecursionError:
        return Resultado(item.nome, Estado.FALHOU, _MOTIVO_DO_CORPO_INESPERADO)
    if restantes:
        if de_plano:
            motivo = "a API aceitou o pedido sem ligar o recurso: depende do plano"
            return Resultado(item.nome, Estado.INDISPONIVEL, motivo)
        detalhe = "a API aceitou o pedido, mas ficou: " + "; ".join(restantes)
        return Resultado(item.nome, Estado.FALHOU, detalhe)
    return Resultado(item.nome, Estado.APLICADO)


# ---------------------------------------------------------------------------
# Pré-condições
# ---------------------------------------------------------------------------


def _repo_do_clone(gh: Gh) -> str:
    """
    Descobre o repositório do diretório atual pelo remoto do clone.

    Args:
        gh (Gh): O ponto de chamada.

    Returns:
        str: O repositório, como ``dono/nome``.

    Raises:
        ErroDePrecondicao: Se o diretório não for um clone de um repositório do GitHub.
        FalhaDeChamada: Se o ``gh`` passar do tempo-limite.
    """
    processo = gh.comando("repo", "view", "--json", "nameWithOwner", "--jq", ".nameWithOwner")
    repo = processo.saida.strip()
    if processo.codigo != 0 or not _FORMATO_DO_REPO.fullmatch(repo):
        raise ErroDePrecondicao(
            "não achei o repositório deste diretório no GitHub: rode dentro do clone ou use "
            "--repo dono/nome"
        )
    return repo


def verificar_precondicoes(
    repo: str | None,
    executor: Executor,
    localizar: Callable[[str], str | None],
) -> Contexto:
    """
    Confere, antes de qualquer gravação, tudo de que o script precisa.

    Args:
        repo (str | None): O repositório do ``--repo``, ou ``None`` para o do clone.
        executor (Executor): Quem executa o ``gh``.
        localizar (Callable[[str], str | None]): Acha um executável no ``PATH``
            (``localizar_executavel``).

    Returns:
        Contexto: O repositório, a visibilidade e o ponto de chamada.

    Raises:
        ErroDePrecondicao: Com a mensagem do que falta.
    """
    # 1. O gh instalado.
    executavel = localizar("gh")
    if executavel is None:
        raise ErroDePrecondicao(
            "o GitHub CLI (gh) não foi encontrado: instale-o (https://cli.github.com) e rode "
            "de novo"
        )
    gh = Gh(executavel, executor)

    try:
        # 2. O login.
        if gh.comando("auth", "status", "--active").codigo != 0:
            raise ErroDePrecondicao(
                "o gh não está autenticado: rode `gh auth login` e tente de novo"
            )

        # 3. O repositório.
        alvo = repo if repo is not None else _repo_do_clone(gh)
        resposta = gh.chamar("GET", f"repos/{alvo}")
    except FalhaDeChamada as falha:
        raise ErroDePrecondicao(str(falha)) from None

    # 4. A existência e a permissão de administração.
    if resposta.status == 404:
        raise ErroDePrecondicao(f"o repositório {alvo} não existe, ou a sua conta não o vê")
    if resposta.status != 200 or not isinstance(resposta.dados, dict):
        raise ErroDePrecondicao(f"não consegui ler o repositório {alvo} ({resposta.mensagem})")
    dados = resposta.dados
    permissoes = dados.get("permissions")
    if not isinstance(permissoes, dict) or permissoes.get("admin") is not True:
        raise ErroDePrecondicao(
            f"a sua conta não administra {alvo}: mudar a configuração pede permissão de "
            "administração"
        )
    nome = dados.get("full_name")
    return Contexto(
        repo=nome if isinstance(nome, str) else alvo,
        publico=dados.get("visibility") == "public",
        gh=gh,
    )


# ---------------------------------------------------------------------------
# Relatório e linha de comando
# ---------------------------------------------------------------------------


def imprimir_relatorio(resultados: Sequence[Resultado]) -> None:
    """
    Imprime uma linha por item e os totais.

    Args:
        resultados (Sequence[Resultado]): Os resultados, na ordem dos itens.
    """
    largura = max(len(estado.value) for estado in Estado) + 2
    for resultado in resultados:
        rotulo = f"[{resultado.estado.value}]"
        linha = f"  {rotulo:<{largura}}  {resultado.item}"
        if resultado.detalhe:
            linha += f": {resultado.detalhe}"
        print(linha)

    totais = Counter(resultado.estado for resultado in resultados)
    partes = [f"{totais[estado]} {estado.value}" for estado in Estado if totais[estado]]
    print("Total: " + ", ".join(partes))
    if totais[Estado.FALHOU]:
        print("Rodar de novo é seguro: o que já está certo fica como está.")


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
        prog="configurar.py",
        description=(
            "Liga no repositório do GitHub a configuração que o template não copia. Rodar de novo "
            "é seguro."
        ),
        formatter_class=_FormatoDaAjuda,
        add_help=False,
    )
    opcoes = analisador.add_argument_group("opções")
    opcoes.add_argument("-h", "--help", action="help", help="mostra esta ajuda e sai")
    opcoes.add_argument(
        "--repo",
        type=_repo,
        metavar="DONO/NOME",
        help="o repositório a configurar (padrão: o do clone no diretório atual)",
    )
    opcoes.add_argument(
        "--conferir",
        action="store_true",
        help="só lê a configuração e mostra o que diverge, sem gravar nada",
    )
    return analisador


def main(
    argv: Sequence[str] | None = None,
    *,
    executor: Executor = executar_processo,
    localizar: Callable[[str], str | None] = localizar_executavel,
) -> int:
    """
    Roda o script.

    Args:
        argv (Sequence[str] | None): Os argumentos; ``None`` para os da linha de comando.
        executor (Executor): Quem executa o ``gh``; os testes passam um GitHub falso.
        localizar (Callable[[str], str | None]): Acha o ``gh`` no ``PATH``.

    Returns:
        int: ``0`` sem pendência, ``1`` com item que falhou ou diverge, ``2`` sem pré-condição.
    """
    try:
        argumentos = _analisador().parse_args(argv)
    except SystemExit as saida:
        return saida.code if isinstance(saida.code, int) else SAIDA_PRECONDICAO
    conferir: bool = argumentos.conferir

    try:
        contexto = verificar_precondicoes(argumentos.repo, executor, localizar)
    except ErroDePrecondicao as erro:
        print(f"erro: {erro}", file=sys.stderr)
        return SAIDA_PRECONDICAO

    visibilidade = "público" if contexto.publico else "não público"
    print(f"Repositório: {contexto.repo} ({visibilidade})")
    print("Modo: conferir (só leitura)" if conferir else "Modo: aplicar")

    resultados = [avaliar(item, contexto, conferir=conferir) for item in ITENS]
    imprimir_relatorio(resultados)
    pendente = any(r.estado in (Estado.FALHOU, Estado.DIVERGE) for r in resultados)
    return SAIDA_PENDENCIA if pendente else SAIDA_OK


if __name__ == "__main__":
    # Um console que não represente um acento troca o caractere em vez de derrubar o relatório.
    if isinstance(sys.stdout, io.TextIOWrapper):
        sys.stdout.reconfigure(errors="replace")
    sys.exit(main())
