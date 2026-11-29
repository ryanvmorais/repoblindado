---
feature: Configuração do repositório copiado pela API do GitHub
status: concluído
date: 2026-11-29
related:
  - 002-configuracao-pela-api/requirements.md
  - 002-configuracao-pela-api/design.md
origin: conception
---

# 002 — Configuração do repositório copiado pela API do GitHub — Tarefas

Todo teste novo é visto falhando uma vez, com a sabotagem da estratégia de testes do design, antes de a tarefa virar `[x]`; a sabotagem fica anotada nas notas de implementação.

## Etapa 0 — Ponto de chamada e linha de comando

- [x] `pyproject.toml`: `scripts` no `files` do mypy e no `source` da cobertura; `pythonpath = ["scripts"]` no `[tool.pytest]`. — RNF-01
- [x] `scripts/configurar.py`: docstring do módulo, `Resposta`, `Estado`, `Resultado` e a CLI (`--repo`, `--conferir`, ajuda em português, códigos `0`, `1` e `2`, `sys.stdout` com `errors="replace"`). — RF-01, RF-03, RNF-02, RNF-05
- [x] `scripts/configurar.py`: `Gh` com a função de processo injetável, `gh api --include --method`, corpo por `--input -`, `timeout=30`, e a função pura `interpretar`. — RNF-03, RNF-04, ADR-1, ADR-5
- [x] `tests/test_configurar.py`: `interpretar` com saídas de 200 com corpo, 204 sem corpo e 404 com mensagem; `TimeoutExpired` levantado na hora pela função de processo. — RF-10, RNF-04, ADR-1
- [x] Portão de qualidade: `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy`, `uv run pytest --cov`. — o script das etapas 0 a 3 foi escrito de uma vez, e os portões delas rodaram sobre esse estado: ruff check, ruff format e mypy verdes; os 35 testes do script verdes na primeira rodada; os do ponto de chamada vistos falhando com `interpretar` lendo a linha errada e com o tempo-limite sem tratamento

## Etapa 1 — Pré-condições e o GitHub falso

- [x] `tests/test_configurar.py`: `GitHubFalso`, com o estado de um repositório, respostas no formato do `--include`, `PUT`, `PATCH` e `POST` aplicados ao estado e o registro de cada chamada. — ADR-5
- [x] `scripts/configurar.py`: as quatro pré-condições, na ordem do design, com a mensagem de cada falta, a linha `Repositório: dono/nome (público|privado)` e o `Contexto`. — RF-01
- [x] `tests/test_configurar.py`: sem `gh`, sem login, `--repo` malformado, 404 e `admin: false`, cada um com saída `2` e nenhuma gravação; o caso feliz como controle positivo, e o `GET /repos/{repo}` no registro do caso `admin: false`. — RF-01, RF-10
- [x] Portão de qualidade. — o mesmo estado da etapa 0; cada pré-condição vista falhando com a checagem dela tirada

## Etapa 2 — Itens, modos e relatório

- [x] `scripts/configurar.py`: `Item` e os itens 1 a 8 da tabela do design, na ordem dela, com a releitura depois de gravar e as frases de `diferencas`. — RF-04, RF-05, RF-06, RF-07
- [x] `scripts/configurar.py`: o laço que roda todos os itens mesmo depois de uma falha, o modo `--conferir` só com leituras, a regra de `INDISPONIVEL` e o relatório com os totais. — RF-02, RF-03, RF-05, ADR-2
- [x] `tests/test_configurar.py`: ciclo completo (aplicar, reaplicar sem gravação, conferir), `--conferir` sem gravação com controle positivo, falha no meio, `indisponível` em privado com os controles do público e do item que não é de plano, Actions com `selected` e desligado, e o token fora do relatório com controle positivo. — RF-02, RF-03, RF-04, RF-05, RF-06, RF-07, RF-10, RNF-03, ADR-2
- [x] Portão de qualidade. — o mesmo estado da etapa 0; as sabotagens dos itens e dos modos estão nas notas de implementação

## Etapa 3 — Ruleset

- [x] `scripts/configurar.py`: `CHECKS_OBRIGATORIOS`, `ruleset_esperado()` e o item 9 (lista com `includes_parents=false`, leitura por id, comparação do ADR-3, `POST` só quando falta). — RF-08, ADR-3, ADR-7
- [x] `tests/test_configurar.py`: ruleset ausente, igual, com uma aprovação a mais, com campo desconhecido em `parameters` e outro ruleset de outro nome. — RF-08, RF-10, ADR-3
- [x] `tests/test_configurar.py`: os nomes montados do `name:` do job `qualidade` e do primeiro e do último Python da matriz do `ci.yml` iguais a `CHECKS_OBRIGATORIOS`, com o controle de que a matriz tem ao menos dois itens. — RF-10, ADR-4
- [x] Portão de qualidade. — 39 testes do script e 58 da suíte verdes, com os 4 acrescentados depois da leitura da cobertura; ruff check, ruff format e mypy verdes

## Etapa 4 — CI no Windows e documentação

- [x] `.github/workflows/ci.yml`: job `scripts` (`Scripts (Windows)`, `windows-2025`, `uv sync --locked`, `uv run pytest tests/test_configurar.py`), com o comentário da exceção ao `ubuntu-26.04`, `timeout-minutes:` e Actions por SHA. — RNF-02, ADR-6
- [x] `README.md` e `README.en.md`: os comandos de aplicar e conferir antes da tabela, a pré-condição de administração, o `indisponível` em repositório privado e a frase dos checks revista. — RF-09
- [x] `SECURITY.md` (o script no escopo), `CLAUDE.md` (comandos, árvore e a exceção do Windows no "Não regredir") e `docs/stack.md` (o `gh` como pré-requisito do script). — RF-09
- [x] `specs/README.md` (linha da 002 no roadmap) e `CHANGELOG.md` (`[Unreleased]`). — RF-09
- [x] Portão de qualidade e `uvx --exclude-newer "7 days" zizmor --persona pedantic .github/workflows` sem achado. — 58 passed; ruff check, ruff format e mypy verdes; zizmor `--persona pedantic` sem achado

## Etapa 5 — Conferência contra a API real

O modelo ainda não está marcado como template, e o script não depende dos arquivos do repositório: a conferência usa dois repositórios de teste descartáveis, criados vazios pela API, um público e um privado. Os dois são apagados depois.

- [x] Repositório público: `--conferir` (divergências esperadas, saída `1`), aplicação (saída `0`), reaplicação (tudo `já estava`) e `--conferir` (saída `0`); conferir cada item com `gh api` só de leitura. — RF-02, RF-03, RF-04 a RF-08
- [x] Repositório privado: aplicação e `--conferir`, com os itens de plano em `indisponível` e a saída `0`. — RF-05, ADR-2
- [x] Ruleset alterado à mão no repositório público (uma aprovação obrigatória): a aplicação sai `diverge`, saída `1`, e o ruleset continua como estava. — RF-08, ADR-3
- [x] Portão da etapa: resultados anotados nas notas de implementação; o job `Scripts (Windows)` verde no pull request. — RNF-02 — os 13 checks do pull request verdes; `Scripts (Windows)` com 39 passed em `win32`, Python 3.12.10
