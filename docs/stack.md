# A stack, e por quê

Cada tecnologia que sustenta o RepoBlindado: o que faz, por que foi escolhida no lugar da alternativa e os conceitos que valem estudar primeiro.

Esta página não é exaustiva: o grafo de versões está no `uv.lock`, e as decisões de cada funcionalidade ficam nos blocos `### ADR-N` de `specs/*/design.md`. Aqui está o mapa: a forma do projeto e o raciocínio por trás de cada peça.

O projeto é um repositório-modelo: um pacote Python mínimo, só para o portão de qualidade ter o que checar, cercado pela trilha de segurança.

```text
Código (src/ + tests/)
  └─► portão local (.githooks/pre-commit): ruff · mypy · pytest
        └─► o mesmo portão no CI (ci.yml), em Python 3.12 a 3.15
              └─► trilha de segurança: CodeQL · dependency-review · pip-audit · Scorecard · zizmor
                    └─► Dependabot mantém tudo atualizado, com 7 dias de espera
```

---

## Linguagem e empacotamento

### Python 3.12+

A linguagem do pacote de exemplo e dos testes. O CI testa da 3.12 até a 3.15.

**Por que esta:** o piso 3.12 segue no ar em distribuições LTS e em ambientes corporativos, e recebe correção de segurança até 2028-10. Subir o piso cortaria quem ainda roda esses ambientes.

**Estudar:** anotações de tipo (`X | None`, `list[str]`, `from __future__ import annotations`), módulos e o layout `src/`, `pathlib` e `re` da biblioteca-padrão.

**Docs:** <https://docs.python.org/3.12/>

### uv

Gerenciador de pacotes e de ambientes virtuais do Python (da Astral, a mesma do Ruff). Substitui `pip`, `pip-tools` e `virtualenv`. `uv sync` instala o grafo travado, `uv run` executa dentro do ambiente e `uv lock` resolve as versões. O `[tool.uv] exclude-newer = "7 days"` faz o `uv lock` aceitar só versão publicada há pelo menos uma semana; o CI instala com `uv sync --locked`, que falha quando o `uv.lock` não bate com o `pyproject.toml`.

**Por que esta:** Poetry, PDM e `pip` puro foram as alternativas. O uv é muito mais rápido, usa o `pyproject.toml` padrão (PEP 621) com um lockfile de verdade e não precisa de plugin. O corte de 7 dias dá tempo de uma versão sequestrada ser retirada antes de chegar ao lock.

**Estudar:** `uv sync` e `uv run`, `uv add` e `uv lock`, a diferença entre `[project.dependencies]` (runtime) e `[dependency-groups]` (ferramentas de desenvolvimento), `exclude-newer`, `uvx` para rodar uma ferramenta sem instalá-la.

**Docs:** <https://docs.astral.sh/uv/>

### Hatchling

O backend de build (PEP 517) que transforma o `pyproject.toml` em sdist e wheel. A versão mínima 1.27 é a primeira que grava a licença como expressão SPDX (PEP 639).

**Por que esta:** é o backend que o guia de empacotamento da PyPA usa como exemplo, lê tudo do `[project]` sem arquivo extra e aceita a lista de inclusão explícita do sdist, que deixa testes, CI e caches fora da distribuição. O setuptools pede mais configuração para o mesmo resultado; o `uv_build`, que o `uv init` gera, é mais novo e não aceita plugins de build.

**Estudar:** `[build-system]`, `[tool.hatch.build.targets.sdist]` e `.wheel` (o que entra em cada artefato), metadados de licença (`license`, `license-files`).

**Docs:** <https://hatch.pypa.io/latest/>

---

## Qualidade

### Ruff 0.x

Linter e formatador numa ferramenta só, escrito em Rust. Roda as regras de pycodestyle, pyflakes, isort, pyupgrade, bugbear, simplify, comprehensions, pydocstyle (convenção Google) e flake8-bandit (grupo `S`, segurança). `ruff format` formata o código e os exemplos dentro das docstrings.

**Por que esta:** a alternativa era a trinca flake8 + isort + black. O Ruff cobre as três com uma configuração só e roda em milissegundos. O `ruff format` substitui o black de propósito (ADR-1): é compatível com ele e evita uma ferramenta a mais. As regras `S` pegam padrões inseguros já no lint.

**Estudar:** `[tool.ruff.lint] select` e `ignore`, `per-file-ignores`, `ruff check` contra `ruff format --check`, as famílias de regra (`E`, `F`, `I`, `B`, `S`, `D`).

**Docs:** <https://docs.astral.sh/ruff/>

### mypy 2.x (strict)

Verificador estático de tipos. A configuração liga o `strict` mais os códigos de erro `ignore-without-code`, `redundant-expr`, `truthy-bool` e `possibly-undefined`, e confere o código e os testes contra o piso (`python_version = "3.12"`).

**Por que esta:** é o verificador de referência da linguagem, roda pelo `uv run` como as outras ferramentas, sem Node.js, e tem um modo `strict` estável. O pyright depende de Node.js, e o pyrefly ainda é novo demais para servir de padrão a quem copia o modelo.

**Estudar:** `--strict` e o que ele liga, `# type: ignore[codigo]`, `Protocol`, `TypedDict`, o arquivo `py.typed` (PEP 561), que o pacote publica para quem o importa ver os tipos.

**Docs:** <https://mypy.readthedocs.io/en/stable/>

### pytest 9.x

Framework de testes. A configuração usa `strict = true` (marcador ou opção desconhecida vira erro), `filterwarnings = ["error"]` (aviso vira falha) e `--durations=15` (os 15 testes mais lentos fecham toda rodada).

**Por que esta:** o `unittest` da biblioteca-padrão pede mais cerimônia (classes, métodos `assertX`). O pytest usa `assert` puro, fixtures e parametrização, e é o que a comunidade espera encontrar.

**Estudar:** fixtures (`tmp_path`, `monkeypatch`), `@pytest.mark.parametrize`, `pytest.raises`, `pytest.skip`, a seção `[tool.pytest]` do `pyproject.toml`.

**Docs:** <https://docs.pytest.org/en/stable/>

### pytest-cov e coverage.py

Medem a cobertura dos testes, com `branch = true` (conta também o ramo que nunca rodou) e relatório que lista só o que falta. Fica fora da rodada padrão: `uv run pytest --cov` mede, e o CI e o hook usam essa forma.

**Por que esta:** cobertura de linha sozinha deixa passar um `else` nunca executado; a de ramo não. O `pytest-cov` integra o `coverage.py` ao pytest sem passo à parte.

**Estudar:** `[tool.coverage.run]` e `[tool.coverage.report]`, `--cov-report=term-missing`, a diferença entre cobertura de linha e de ramo, e o limite do número: cobertura mede o que executou, não o que foi verificado.

**Docs:** <https://pytest-cov.readthedocs.io/en/latest/> · <https://coverage.readthedocs.io/>

### Hook de pre-commit do Git (`.githooks/`)

Um script Bash versionado que roda `ruff check`, `ruff format --check`, `mypy` e `pytest --cov` antes de cada commit, em modo de conferência (não altera arquivo). Ativa-se uma vez por clone com `git config core.hooksPath .githooks`.

**Por que esta:** o framework `pre-commit` e o nox/tox ficaram de fora: o `uv run` já é o único ponto de entrada, e um script curto e legível dispensa instalar outra ferramenta. O CI roda a mesma sequência, então o hook só antecipa o resultado.

**Estudar:** `core.hooksPath`, `set -euo pipefail`, o que um hook de pre-commit pode e não pode garantir (quem passa `--no-verify` o pula; o CI é a barreira real).

**Docs:** <https://git-scm.com/docs/githooks>

---

## Integração contínua e segurança

### GitHub Actions

O CI: `ci.yml` (qualidade em Python 3.12 a 3.15) e os workflows de segurança abaixo. Roda em `ubuntu-26.04`, nunca em `ubuntu-latest`; só as suítes dos scripts rodam também em `windows-2025`. Cada ação de terceiros é fixada pelo SHA do commit, com a versão num comentário.

**Por que esta:** o repositório mora no GitHub, e é onde o CodeQL, o dependency-review e o ruleset funcionam sem serviço externo. Fixar por SHA fecha o ataque em que uma tag móvel é reapontada para código malicioso; o Dependabot sobe o SHA e o comentário juntos.

**Estudar:** `on:` (`push`, `pull_request`, `schedule`), `permissions:` por job, `needs:` e `if:` entre jobs, `matrix`, e por que o `schedule` não traz `github.event.repository` (o job de visibilidade consulta a API no lugar, ADR-4).

**Docs:** <https://docs.github.com/en/actions>

### setup-uv

Ação oficial da Astral que instala o uv no runner e prepara a versão do Python pedida pela matriz.

**Por que esta:** fixada por SHA como toda Action, ela instala o uv com checksum conferido e liga o cache dele. Com `version: latest-known`, a versão do uv é a mais nova que aquela Action já conhece: sobe com o SHA, depois dos mesmos 7 dias de espera. O `curl | sh` executaria um script baixado na hora, sem pin, e o `pip install uv` depende de um Python já pronto no runner.

**Estudar:** os parâmetros `version`, `python-version` e de cache, e como o `uv sync --locked` se encaixa depois dela.

**Docs:** <https://github.com/astral-sh/setup-uv>

### CodeQL

Análise estática de segurança do GitHub: segue o caminho do dado até pontos perigosos (injeção, desserialização insegura) no código Python. Roda no push, no PR e uma vez por semana.

**Por que esta:** é gratuito em repositório público, publica no painel de segurança do GitHub e acompanha a linguagem. O Ruff já cobre os padrões simples do flake8-bandit; o CodeQL pega o fluxo de dados que o lint não vê. Em repositório privado no plano gratuito ele não roda, por isso o workflow tem guarda por visibilidade (ADR-4).

**Estudar:** os conjuntos de consultas (`default` e `security-extended`), o formato SARIF, a aba Security > Code scanning, como triar um alerta.

**Docs:** <https://codeql.github.com/docs/>

### dependency-review

Em todo PR compara as dependências que mudam e barra a que traz vulnerabilidade conhecida.

**Por que esta:** o `pip-audit` olha o que já está no lock; o dependency-review olha o que o PR está prestes a introduzir, antes do merge. São complementares. Exige repositório público (ou licença paga), então também fica atrás da guarda de visibilidade.

**Estudar:** o que o `fail-on-severity` e o `fail-on-scopes` controlam, como ler o comentário que a ação posta no PR, a diferença entre dependência direta e transitiva.

**Docs:** <https://github.com/actions/dependency-review-action>

### pip-audit

Confere o grafo travado contra o banco de vulnerabilidades de pacotes Python. O workflow exporta o `uv.lock` para um requirements e roda o `pip-audit` por `uvx`, toda semana e a cada mudança de dependência. O `pip-audit` não informa a severidade, então o `scripts/auditoria_severidade.py` a busca na API do OSV e só reprova com alta, crítica ou desconhecida; baixa e moderada saem no log e esperam a atualização normal, depois da espera de 7 dias.

**Por que esta:** o `uv audit` ainda está em preview, então o `pip-audit` segue como a ferramenta estável (ADR-2). A execução semanal pega a CVE publicada depois do merge.

**Estudar:** `uv export` (gerar o requirements a partir do lock), `--no-deps` e `--disable-pip` (auditar o lock sem resolver de novo), a diferença entre alerta de dependência direta e transitiva.

**Docs:** <https://github.com/pypa/pip-audit>

### zizmor

Linter de segurança para workflows do GitHub Actions: acha injeção por expressão, permissão larga demais, ação sem SHA e credencial persistida. Roda no CI por `uvx`, com token para as auditorias online (ADR-6).

**Por que esta:** o CodeQL também olha workflows, mas o zizmor conhece as armadilhas específicas do Actions e dá mensagem de correção direta. Um linter próprio para o YAML evita que a trilha de segurança seja ela mesma o ponto fraco.

**Estudar:** as regras `template-injection`, `excessive-permissions` e `unpinned-uses`, `persist-credentials` no `actions/checkout`, o modo online contra o offline.

**Docs:** <https://docs.zizmor.sh/>

### OpenSSF Scorecard

Nota automática de boas práticas de segurança do repositório (revisão de código, ações fixadas, política de segurança, permissões mínimas nos workflows). O workflow roda toda semana e publica o resultado no painel de segurança.

**Por que esta:** dá uma medida externa e comparável, em vez de uma lista de verificação própria. Só roda em repositório público (ADR-7).

**Estudar:** as checagens que mais pesam (`Token-Permissions`, `Pinned-Dependencies`, `Branch-Protection`), como o resultado chega como SARIF, o que a nota não mede.

**Docs:** <https://securityscorecards.dev/>

### Dependabot

Abre PRs de atualização das dependências do `uv` e das ações do GitHub, com agenda semanal (domingo), um PR agrupado para minor e patch e cooldown de 7 dias. As atualizações de segurança seguem os alertas e ignoram o cooldown.

**Por que esta:** é nativo do GitHub, entende o `uv.lock` e atualiza o SHA e o comentário de versão das ações juntos, sem app nem hospedagem à parte (o Renovate, mais configurável, exigiria os dois). O cooldown espelha o `exclude-newer` do uv, para as duas camadas aceitarem a mesma janela.

**Estudar:** `dependabot.yml` (`groups`, `cooldown`, `commit-message`), a diferença entre atualização de versão e de segurança, como revisar um PR de major.

**Docs:** <https://docs.github.com/en/code-security/dependabot>

### Ruleset do GitHub

Regras de proteção da branch `main`. Um template do GitHub só copia arquivos, então o ruleset, os alertas do Dependabot e o `sha_pinning_required` não vêm na cópia: o `scripts/configurar.py` liga cada um pela API, e o README lista onde ligar à mão, na seção "O que o template não copia".

**Por que esta:** o ruleset é a forma atual de proteger branch, no lugar da branch protection clássica, e aceita camadas. Responde 403 em repositório privado no plano gratuito, e a documentação diz esse limite.

**Estudar:** a diferença entre ruleset e branch protection, `required_status_checks`, o modo `evaluate` para testar sem bloquear, `gh api` com `--input`.

**Docs:** <https://docs.github.com/en/repositories/configuring-branches-and-merges-in-your-repository/managing-rulesets/about-rulesets>

### GitHub CLI (`gh`)

O `scripts/configurar.py` faz cada leitura e cada gravação na API REST por `gh api --include`, que devolve a linha de status HTTP junto do corpo. A guarda de visibilidade dos workflows usa o `gh` que vem no runner.

**Por que esta:** a autenticação fica inteira com o `gh` (`gh auth login`), e o script nunca lê nem mostra o token. Falar HTTP direto pediria um token numa variável de ambiente, e uma biblioteca cliente (PyGithub) seria uma dependência a mais; o script fica só com a biblioteca-padrão.

**Estudar:** `gh api` (`--method`, `--input -`, `--include`, `--jq`), `gh auth status`, os escopos do token e a permissão de administração que a configuração do repositório pede.

**Docs:** <https://cli.github.com/manual/gh_api>

---

## Peças menores

| Peça                                | Para que serve aqui                                                                       |
| ----------------------------------- | ----------------------------------------------------------------------------------------- |
| `actions/checkout`                  | Baixa o código no runner.                                                                 |
| Bash                                | O hook de pre-commit, os `run:` dos workflows e o teste da guarda.                        |
| `.gitattributes`                    | Normaliza o fim de linha para o repositório não mudar entre Windows e Linux.              |
| Modelos de issue e PR               | `.github/ISSUE_TEMPLATE/` e `pull_request_template.md` padronizam o que chega.            |
| `SECURITY.md`                       | Diz como reportar vulnerabilidade em privado (Private Vulnerability Reporting).           |
| `tests/test_readmes.py`             | Mantém o `README.en.md` com a mesma estrutura do `README.md` (títulos e tabelas).         |
| `tests/test_guarda_visibilidade.py` | Executa a guarda de visibilidade com um `gh` falso e confere a ligação dela à análise.    |
| `tests/test_workflows.py`           | Confere a versão do uv, os escopos da revisão de dependências e a concorrência do CI.    |
| `tests/test_configurar.py`          | Roda o script de configuração contra um GitHub falso em memória, sem rede nem `gh` real.  |
| `tests/test_partida.py`             | Roda o script de partida sobre uma cópia da árvore, com o Git de verdade e sem rede.      |
| `tests/test_impessoalidade.py`      | Barra o nome do mantenedor, comando de skill pessoal e caminho da máquina nos arquivos.   |
| `.github/workflows/partida.yml`     | Faz a partida num checkout do modelo e roda o portão na cópia, e a suíte no Windows.      |
| Runner `windows-2025`               | Os jobs das suítes dos scripts, que prometem rodar também no Windows.                     |

---

## O que deliberadamente não está na stack

- **black:** o `ruff format` o substitui (ADR-1); um formatador a menos.
- **flake8, isort, pylint:** o Ruff cobre as regras úteis com uma configuração só.
- **Framework `pre-commit`:** o hook em Bash chama o `uv run`; outra ferramenta para instalar não traz ganho.
- **nox e tox:** o `uv run` mais a matriz do CI já cobrem as versões do Python.
- **cookiecutter e copier:** o modelo é um template do GitHub, copiado pelo botão "Use this template", sem gerador de projeto à parte para instalar.
- **Poetry, PDM e `requirements.txt`:** o uv com `pyproject.toml` e `uv.lock` é o único caminho.
- **gitleaks no CI:** o secret scanning e o push protection do GitHub já barram segredo conhecido no push, sem workflow a mais.
- **PyPI e Docker:** o modelo é copiado, não instalado nem executado como imagem; publicação não faz parte dele.
- **mkdocs e Sphinx:** o `README` e este `docs/` bastam para um projeto deste tamanho.
- **Windows e macOS no CI para o pacote:** o pacote de exemplo é testado só em Linux, porque não tem código dependente de sistema; no Windows rodam só as suítes dos scripts.
