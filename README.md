# <img align="bottom" alt="RepoBlindado logo: um elmo fechado" src="docs/images/repoblindado-python-uv-template-logo.svg" width="27"> RepoBlindado

**Português (Brasil)** · [English](README.en.md)

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![CI](https://img.shields.io/github/actions/workflow/status/ryanvmorais/repoblindado/ci.yml?label=CI&logo=githubactions&logoColor=white)](https://github.com/ryanvmorais/repoblindado/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ryanvmorais/repoblindado?logo=github&logoColor=white)](https://github.com/ryanvmorais/repoblindado/releases)
[![license](https://img.shields.io/badge/license-MIT--0-green?logo=opensourceinitiative&logoColor=white)](LICENSE)

Template Python com `uv` (repositório-modelo do GitHub) que nasce com a trilha de qualidade e segurança ligada: ruff, mypy strict, pytest, pip-audit, CodeQL, revisão de dependências, OpenSSF Scorecard, zizmor e Dependabot, com as Actions fixadas por SHA e o mesmo portão no pre-commit e no CI.

É para quem começa um projeto Python e não quer montar do zero o CI, a auditoria de dependências e a proteção da `main`. Em quatro passos, do botão do GitHub à proteção da `main`, o primeiro pull request já passa pela trilha inteira. A documentação é em português.

![Terminal com a simulação da partida, que lista o que seria reescrito, renomeado, alterado e apagado, e com o configurar.py aplicando a configuração do GitHub](docs/images/repoblindado-python-uv-template-terminal-demo.svg)

## Como usar

1. [Crie a sua cópia](https://github.com/new?template_name=repoblindado&template_owner=ryanvmorais), pelo botão **Use this template** → **Create a new repository**, e clone. Com o [GitHub CLI](https://cli.github.com/), um comando faz as duas coisas (troque por `--private` se quiser, e veja [Repositório privado](#repositório-privado)):

   ```bash
   gh repo create meu-projeto --template ryanvmorais/repoblindado --public --clone
   ```

2. Dentro da cópia, prepare o ambiente (precisa do [uv](https://docs.astral.sh/uv/)):

   ```bash
   # Crie o ambiente, com as versões travadas no uv.lock (o arquivo de lock)
   uv sync

   # Ative o hook de pre-commit, uma vez por clone
   git config core.hooksPath .githooks

   # Confira que está tudo de pé
   uv run pytest
   ```

3. Faça a partida da cópia. O script troca o nome do pacote de exemplo, o dono e o autor, zera a versão, reescreve o README e a política de segurança da cópia e apaga o que é só do modelo. Ele só grava com a árvore limpa (nenhuma mudança sem commit), põe tudo no índice do Git sem commitar e termina com os próximos passos:

   ```bash
   # Veja o que mudaria, sem gravar nada
   uv run scripts/partida.py --simular

   # Faça a partida
   uv run scripts/partida.py

   # Revise antes do commit
   git diff --staged
   ```

   O repositório vem do remoto `origin`, e o autor, do `git config user.name`. `--repo dono/nome`, `--pacote nome` e `--autor "Nome"` trocam o que o script deduz, e `--descricao "..."` põe a descrição do projeto no README e no `pyproject.toml`. A saída é `0` quando dá certo, `1` quando a gravação parou no meio e `2` quando falta uma condição, como a árvore limpa. Para desfazer antes do commit: `git reset --hard` e `git clean -fd`.

4. Ligue no GitHub o que o template não copia, com `uv run scripts/configurar.py` (próxima seção).

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/repoblindado-python-uv-template-github-still.png">
  <img alt="Quatro passos: a cópia criada a partir do modelo, o commit da partida, o configurar.py ligando a configuração do GitHub e os checks verdes do primeiro pull request" src="docs/images/repoblindado-python-uv-template-github-demo.gif">
</picture>

*Páginas reais de um repositório de teste criado a partir do modelo; o passo 3 é a saída do terminal.*

## O que ele confere

| Camada                           | O que encontra                                                                                   | Quando roda                             |
| -------------------------------- | ------------------------------------------------------------------------------------------------ | --------------------------------------- |
| Lint (ruff)                      | erros comuns, imports fora de ordem, sintaxe antiga e código inseguro (regras do bandit)         | pre-commit, pull request e push na main |
| Formatação (ruff format)         | arquivo fora do padrão                                                                           | pre-commit, pull request e push na main |
| Tipos (mypy strict)              | erro de tipo em `src/` e `tests/`, conferido contra o piso, a 3.12                               | pre-commit, pull request e push na main |
| Testes (pytest)                  | teste que falha e aviso que vira erro, da 3.12 à 3.15; cobertura de linhas e ramos               | pre-commit, pull request e push na main |
| Dependências (pip-audit)         | vulnerabilidade conhecida em qualquer pacote do `uv.lock`                                        | pull request, push na main e semanal    |
| Dependência nova no pull request | pull request que acrescenta ou sobe dependência com vulnerabilidade alta ou crítica              | pull request                            |
| Código (CodeQL)                  | falha de segurança no código Python e nos próprios workflows                                     | pull request, push na main e semanal    |
| Workflows (zizmor)               | Action sem pin, permissão larga demais, injeção de expressão em `run:`                           | pull request e push na main             |
| Práticas (Scorecard)             | nota pública das práticas de segurança do repositório, em [scorecard.dev](https://scorecard.dev) | push na main e semanal                  |
| Atualizações (Dependabot)        | pull request semanal para pacotes do `uv.lock` e para Actions                                    | semanal                                 |

Em que você pode confiar:

- **O mesmo portão na máquina e no CI.** O hook de pre-commit roda ruff, mypy e pytest na ordem do CI, só conferindo, sem alterar arquivo.
- **Actions fixadas por SHA completo**, com a versão num comentário, e o Dependabot as mantém em dia.
- **Permissões mínimas.** O token padrão é só de leitura no topo de cada workflow, e cada job declara só o que usa. Nenhum workflow usa segredo além do token que o GitHub dá a cada run.
- **Sete dias de espera para versão nova**, no `uv lock`, nas ferramentas do CI e no Dependabot: uma versão sequestrada costuma ser retirada antes de chegar ao projeto.

## O que o template não copia

O GitHub copia os **arquivos** do modelo uma vez, na criação do repositório. A configuração do repositório não vem junto. O script `scripts/configurar.py` liga tudo pela API do GitHub; ele precisa do [GitHub CLI](https://cli.github.com/) autenticado (`gh auth login`) numa conta que administre o repositório:

```bash
# Veja o que diverge, sem gravar nada
uv run scripts/configurar.py --conferir

# Aplique no repositório deste clone
uv run scripts/configurar.py

# Aplique em outro repositório
uv run scripts/configurar.py --repo dono/nome
```

Cada item sai numa linha: `já estava`, `aplicado`, `indisponível` (o plano ou a visibilidade do repositório não oferece o item) ou `falhou`; no `--conferir`, `ok` ou `diverge`.

Rodar de novo é seguro: o que já está certo fica como está, e um ruleset (conjunto de regras que protege a branch) `proteger-main` que já exista com outro conteúdo é relatado, nunca sobrescrito.

A saída é `0` sem pendência, `1` com item que falhou ou diverge e `2` quando falta o `gh`, o login ou a permissão de administração.

Para ligar à mão, em **Settings**:

| O quê                                          | Onde                                                                                                         |
| ---------------------------------------------- | ------------------------------------------------------------------------------------------------------------ |
| Alertas e correções de segurança do Dependabot | Advanced Security → Dependabot alerts e Dependabot security updates                                          |
| Relato privado de vulnerabilidade              | Advanced Security → Private vulnerability reporting                                                          |
| Secret scanning e push protection              | Advanced Security → Secret Protection                                                                        |
| Actions só por SHA completo                    | Actions → General → Require actions to be pinned to a full-length commit SHA                                 |
| Token do Actions só de leitura                 | Actions → General → Workflow permissions → Read repository contents                                          |
| Merge só por squash                            | General → Pull Requests: só "Allow squash merging", e "Automatically delete head branches"                   |
| Proteção da `main` (ruleset)                   | Rules → Rulesets: pull request obrigatório e os checks `Qualidade (Python 3.12)` e `Qualidade (Python 3.15)` |

Pelo script, os checks obrigatórios entram no ruleset desde a criação. À mão, a interface só sugere os nomes depois que o CI rodou uma vez na cópia.

## Repositório privado

No plano gratuito do GitHub, CodeQL, revisão de dependências e Scorecard não estão disponíveis em repositório privado, e o ruleset não é aplicado. Os três workflows abrem com um job que consulta a visibilidade e pulam a análise em vez de falhar.

Lint, tipos, testes, pip-audit, zizmor e Dependabot rodam igual. O `scripts/configurar.py` relata como `indisponível`, sem falhar, o que o plano não oferece: o relato privado, o secret scanning, o push protection e o ruleset.

Em repositório público, o GitHub desliga um workflow agendado depois de 60 dias sem atividade no repositório; mergear os pull requests do Dependabot conta como atividade.

## Comparação com outros modelos

O que cada modelo entrega ao projeto criado a partir dele:

|                                         | RepoBlindado       | [cookiecutter-uv](https://github.com/osprey-oss/cookiecutter-uv) | [python-blueprint](https://github.com/johnthagen/python-blueprint) | [copier-uv](https://github.com/pawamoy/copier-uv) |
| --------------------------------------- | ------------------ | ---------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------- |
| Como se usa                             | template do GitHub | cookiecutter                                                     | cópia do repositório                                               | copier                                            |
| Python no CI                            | 3.12 a 3.15, Linux | 3.10 a 3.14                                                      | 3.11 a 3.15                                                        | 3.11 a 3.15, Linux, macOS e Windows               |
| Auditoria de dependências               | pip-audit          | não                                                              | não                                                                | `uv audit`                                        |
| CodeQL                                  | sim                | não                                                              | não                                                                | não                                               |
| Dependabot                              | sim                | não                                                              | não                                                                | não                                               |
| Revisão de dependências no pull request | sim                | não                                                              | não                                                                | não                                               |
| OpenSSF Scorecard                       | sim                | não                                                              | não                                                                | não                                               |
| Auditoria dos workflows                 | zizmor             | não                                                              | não                                                                | zizmor                                            |
| Actions fixadas por SHA                 | sim                | não                                                              | não                                                                | sim                                               |
| Documentação em português               | sim                | não                                                              | não                                                                | não                                               |

Conferido em 2026-11-29 nos arquivos de cada repositório. O cookiecutter-uv e o copier-uv geram um projeto com nome e opções escolhidos na hora; o RepoBlindado é uma cópia direta, e o nome do pacote se troca depois, num comando só (`scripts/partida.py`).

## Versões

As versões seguem o [Versionamento Semântico](https://semver.org/lang/pt-BR/): cada uma tem tag e Release, e o [CHANGELOG](CHANGELOG.md) traz o que mudou. O botão do GitHub copia a `main`, que pode estar à frente da última versão, e uma cópia já criada não recebe as seguintes.

- **Major:** tira ou quebra um comando, uma opção ou um código de saída do `scripts/configurar.py` ou do `scripts/partida.py`, uma camada da tabela "O que ele confere" ou o suporte a um Python que ainda recebe correção de segurança.
- **Minor:** acrescenta uma camada, um comando ou uma opção, ou muda a matriz do CI e, com ela, os nomes dos checks obrigatórios.
- **Patch:** corrige, sem mudar o que está acima.

Ficam fora do contrato o texto que os scripts imprimem, as funções internas deles, as versões exatas das ferramentas e o pacote de exemplo.

Uma correção de segurança ou de algo que impede o uso sai assim que fica pronta; o resto sai junto, em até quatro semanas. Mudança só de ferramenta de desenvolvimento, de CI do próprio modelo ou de documentação espera a versão seguinte.

## Desenvolvimento

O portão de qualidade, na mesma ordem do hook e do CI:

```bash
# Lint
uv run ruff check .

# Confira a formatação
uv run ruff format --check .

# Confira os tipos (modo estrito)
uv run mypy

# Rode os testes com cobertura
uv run pytest --cov
```

Para propor uma mudança, veja o [CONTRIBUTING.md](CONTRIBUTING.md); mexer num workflow tem regras próprias, na seção "Mudando um workflow". O que cada ferramenta faz e por que está aqui está em [docs/stack.md](docs/stack.md).

## Segurança

Vulnerabilidade no próprio RepoBlindado vai em privado, pelo relato do GitHub: veja o [SECURITY.md](SECURITY.md).

## Licença

[MIT-0](LICENSE): use, copie e adapte sem precisar manter o aviso de autoria.
