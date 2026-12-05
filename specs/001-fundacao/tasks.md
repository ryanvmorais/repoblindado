---
feature: Fundação do repositório-modelo
status: concluído
date: 2026-11-29
related:
  - 001-fundacao/requirements.md
  - 001-fundacao/design.md
origin: concepção
---

# 001 — Fundação do repositório-modelo — Tarefas

## Etapa 0 — Esqueleto e portão local

- [x] `pyproject.toml`: metadados PEP 621 com Hatchling, licença `MIT-0` em SPDX, `requires-python = ">=3.12"`, classifiers de 3.12 a 3.15, grupo `dev` com ruff, mypy, pytest e pytest-cov só com piso, e a configuração de ruff, mypy, coverage e pytest do design. — RF-02, RNF-03, RNF-06, ADR-1, ADR-5
- [x] `pyproject.toml` (`[tool.uv]`): `exclude-newer = "7 days"` e `required-version`; gerar o `uv.lock`. — RF-02, RNF-02
- [x] `.python-version` (3.15), `.gitattributes` (LF em todo texto) e `.gitignore`. — RF-02
- [x] `src/repoblindado/`: `saudacao.py` com `saudar`, `__init__.py` com `__version__` dos metadados e `py.typed`. — RF-03
- [x] `tests/test_saudacao.py`: saudação, descarte dos espaços e recusa do nome vazio (parametrizada); cada teste visto falhando com uma sabotagem de `saudar`. — RF-03, RF-16
- [x] `.githooks/pre-commit`: o portão em modo de conferência, versionado com `100755`. — RF-01, ADR-8
- [x] Portão de qualidade: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run pytest --cov`. — 4 passed; ruff check, ruff format e mypy verdes (conferido no estado da etapa)

## Etapa 1 — CI e trilha de segurança

- [x] `.github/workflows/ci.yml`: jobs `qualidade` (matriz 3.12 a 3.15, `uv sync --locked` e a sequência do hook), `seguranca` (`uv export` + `pip-audit` por `uvx`) e `workflows` (zizmor por `uvx` com o token do run). — RF-04, RF-05, RF-06, ADR-2, ADR-6
- [x] `.github/workflows/pip-audit.yml`: a auditoria do lock, semanal e manual. — RF-05, ADR-2
- [x] `.github/workflows/codeql.yml`: job `visibilidade` e job `analise` por linguagem (`actions`, `python`), `build-mode: none`. — RF-07, RF-10, ADR-4, ADR-9
- [x] `.github/workflows/dependency-review.yml`: `visibilidade` e `revisao` com `fail-on-severity: high`. — RF-08, RF-10, ADR-4, ADR-10
- [x] `.github/workflows/scorecard.yml`: `visibilidade` e `analise` com `publish_results: true`, sem passo `run` no job da análise. — RF-09, RF-10, ADR-4, ADR-7
- [x] `.github/dependabot.yml`: blocos `uv` e `github-actions`, semanais, `cooldown` de 7 dias, minor e patch agrupados. — RF-11, RNF-02
- [x] Todos os workflows: `uses:` por SHA com `# vX.Y.Z`, `permissions:` mínimo, `timeout-minutes:`, `concurrency:`, runner `ubuntu-26.04`; `uvx --exclude-newer "7 days" zizmor --persona pedantic .github/workflows` sem achado. — RNF-01
- [x] Portão de qualidade e zizmor. — 4 passed; ruff check, ruff format e mypy verdes; zizmor `--persona pedantic` sem achado (conferido no estado da etapa; os workflows não mudaram depois dela)

## Etapa 2 — Teste da guarda de visibilidade

- [x] `tests/test_guarda_visibilidade.py`: extrair o passo "Consulta a visibilidade pela API" de `codeql.yml`, `dependency-review.yml` e `scorecard.yml`; conferir que é idêntico nos três; executá-lo em Bash com um `gh` falso no `PATH` respondendo `public`, `private` e `internal`, e ler o `$GITHUB_OUTPUT`. O `gh` falso grava os argumentos, e o teste confere a consulta a `repos/<dono>/<repo>`. Pular quando não houver Bash. — RF-10, RF-17, ADR-11
- [x] Ver o teste falhar: trocar `public` por outro valor na comparação de um workflow; fazer um dos três divergir dos outros. — RF-16, ADR-11
- [x] Portão de qualidade. — 19 passed (10 novos); ruff check, ruff format e mypy verdes

## Etapa 3 — Comunidade e documentação

- [x] `SECURITY.md`, `CODE_OF_CONDUCT.md` e `CONTRIBUTING.md` (com "Mudando um workflow"). — RF-13
- [x] `.github/ISSUE_TEMPLATE/` (`bug_report.yml`, `feature_request.yml`, `config.yml` sem issue em branco) e `.github/pull_request_template.md`. — RF-13
- [x] `README.md` e `README.en.md`: como usar, o que cada camada confere, o que o template não copia, repositório privado, comparação com data, desenvolvimento. — RF-14, RNF-05
- [x] `tests/test_readmes.py`: títulos, tabelas, link de troca e links relativos; cada teste visto falhando. — RF-14, RF-16
- [x] `docs/stack.md` e `CLAUDE.md`. — RF-15
- [x] `specs/README.md` com o roadmap, e `CHANGELOG.md` com `[Unreleased]` e a abertura dos marcos. — ADR-5
- [x] Varredura de segredos no histórico local (gitleaks) e zizmor `--persona pedantic`, antes do primeiro push com este conteúdo. — RNF-01
- [x] Portão de qualidade. — 19 passed; ruff check, ruff format e mypy verdes; gitleaks 8.30.1 sem achado nos 6 commits e na árvore; zizmor `--persona pedantic` sem achado

## Etapa 4 — Configuração e aceite no GitHub

- [x] Configuração do repositório do modelo pela API: ruleset `proteger-main` (PR, histórico linear, sem push forçado nem exclusão), relato privado, alertas e correções do Dependabot, secret scanning e push protection, `sha_pinning_required`, token do Actions só de leitura e sem aprovar PR. — RF-12
- [x] Depois do primeiro CI no PR: ler os nomes em `commits/<sha>/check-runs` e acrescentar ao ruleset `Qualidade (Python 3.12)` e `Qualidade (Python 3.15)` como checks obrigatórios. — RF-12. Feito: os dois checks, do app GitHub Actions, no ruleset; os 12 check-runs do PR verdes
- [x] Depois do merge: conferir o primeiro run na `main` de `ci.yml`, `codeql.yml` e `scorecard.yml`, e disparar `pip-audit.yml` à mão. — RF-04, RF-05, RF-07, RF-09. Feito: CI, CodeQL e Scorecard verdes no commit do merge; `pip-audit.yml` disparado à mão, verde.
- [x] Depois do merge: conferir, com login, o seletor de issues (só os dois formulários e o relato de vulnerabilidade, sem issue em branco). — RF-13. Feito: os dois formulários e "Report a security vulnerability"; a issue em branco aparece só a quem tem escrita, com o selo "Maintainers only".
- [x] Portão da etapa, conferência final por `gh api`, só leitura: ruleset com os checks, `private-vulnerability-reporting`, `security_and_analysis`, permissões do Actions. — RF-12 — ruleset com exclusão, push forçado, histórico linear, pull request e os dois checks da matriz; relato privado, secret scanning, push protection, alertas e correções do Dependabot e `sha_pinning_required` ligados; token do Actions só de leitura, sem aprovar PR
