---
feature: Script de partida da cópia do modelo
status: concluído
date: 2026-11-29
related:
  - 003-script-de-partida/requirements.md
  - 003-script-de-partida/design.md
origin: conception
---

# 003 — Script de partida da cópia do modelo — Tarefas

Todo teste novo é visto falhando uma vez, com a sabotagem da estratégia de testes do design, antes de a tarefa virar `[x]`; a sabotagem fica anotada nas notas de implementação. O portão de qualidade de cada etapa é `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy` e `uv run pytest --cov`.

## Etapa 0 — Linha de comando, Git e entradas

- [x] `pyproject.toml`: `partida` no `known-first-party`, ao lado de `configurar`. — RNF-01
- [x] `scripts/partida.py`: docstring do módulo, a CLI (`--simular`, `--repo`, `--pacote`, `--autor`, `--descricao`, ajuda em português, códigos `0`, `1` e `2`, `sys.stdout` com `errors="replace"`) e a raiz conferida contra `git rev-parse --show-toplevel`. — RF-03, RF-04, RNF-02, RNF-04
- [x] `scripts/partida.py`: `Git` com a função de processo injetável, `git -C <raiz>`, `timeout=30`, e o tempo-limite e o `git` ausente como erro de pré-condição. — RNF-01, ADR-9
- [x] `scripts/partida.py`: `Entradas` e a descoberta na ordem do design: partida já feita (inteira ou pela metade), repositório pelo `--repo` ou pelo remoto nas três formas de URL, distribuição e pacote com as recusas (reservado, biblioteca-padrão, `configurar`, `tests`, `repoblindado` com a mensagem de modelo ou fork), autor, descrição, árvore limpa só no modo que grava e a versão do modelo pelo `tomllib`. — RF-01, RF-02, RF-03, RF-05, ADR-8
- [x] `tests/test_partida.py`: a fixture da cópia isolada (arquivos de `git ls-files` copiados para `tmp_path`, repositório novo com `GIT_CONFIG_GLOBAL` vazio e `GIT_CONFIG_NOSYSTEM=1`, remoto de exemplo e um commit) e o hash da árvore inteira para conferir "intocada". — RF-13, ADR-9
- [x] `tests/test_partida.py`: nomes (três formas de URL, `Meu.Projeto_X`, `--pacote` e `--repo` vencendo o derivado), cada pré-condição com saída `2`, mensagem e árvore intocada, o controle positivo da entrada corrigida, e o tempo-limite pela função injetada. — RF-01, RF-02, RF-03, RF-13, ADR-8
- [x] Portão de qualidade. — o código das etapas 0 e 1 foi escrito de uma vez, e os dois portões rodaram sobre esse estado: ruff check, ruff format e mypy (também com `--platform linux`) verdes; 120 testes verdes e 1 pulado (o link simbólico, sem privilégio no Windows); cada pré-condição vista falhando com a checagem dela tirada; o controle positivo, nesse estado, foi a mesma cópia passando das pré-condições no modo que grava e montando o plano na simulação; na etapa 2, passou a ser a partida inteira

## Etapa 1 — Arquivos da cópia, trocas e plano

- [x] `scripts/arquivos-da-copia/`: `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `.github/pull_request_template.md`, `.github/ISSUE_TEMPLATE/bug_report.yml` e `.github/ISSUE_TEMPLATE/feature_request.yml`, com as chaves `{{…}}` e o conteúdo da seção "Os arquivos da cópia" do design. — RF-07, RF-10, ADR-2
- [x] `docs/stack.md`: as duas frases neutras ("um projeto deste tamanho", "as suítes dos scripts") e as linhas de `tests/test_partida.py` e do `partida.yml` na tabela de peças menores (a do `partida.yml` entra na etapa 3, com o workflow). — RF-07
- [x] `scripts/partida.py`: `Troca`, a tabela `TROCAS` do design (`pyproject.toml`, `src/repoblindado/__init__.py`, `tests/test_saudacao.py`, `LICENSE`, `docs/stack.md`), com a contagem conferida e o escape de TOML. — RF-06, RF-07, RF-08, ADR-3
- [x] `scripts/partida.py`: a troca do `uv.lock` (nome e versão do bloco `editable`, reposicionado em ordem alfabética). — RF-06, ADR-5
- [x] `scripts/partida.py`: `Acao`, `Operacao`, `Sobra`, `Plano` e `montar_plano` nos seis passos do design (arquivos da cópia com as chaves preenchidas, trocas, renomeação, a lista fixa de exclusões com o script por último, sobras e pendências), com a conferência dos caminhos dentro da raiz e sem link simbólico. — RF-04, RF-06 a RF-10, RNF-03, ADR-1, ADR-4
- [x] `tests/test_partida.py`: troca que não bate (saída `2`, arquivo e texto na mensagem, árvore intocada), simulação (saída `0`, árvore intocada, com a renomeação do pacote e a exclusão de `specs/` na lista), sobras (zero na árvore real; o arquivo novo que cita o RepoBlindado relatado com arquivo e linha) e o link simbólico no caminho, pulado onde o sistema não permite criá-lo. — RF-04, RF-07, RF-13, RNF-03, ADR-3, ADR-4
- [x] Portão de qualidade. — o mesmo estado da etapa 0: 120 testes verdes e 1 pulado, cobertura de ramos do `scripts/partida.py` em 92% (o que falta é a gravação, da etapa 2, e ramos defensivos de leitura); a troca que não bate, a simulação, as sobras, a junção e o link simbólico (este no Linux) vistos falhando, nas notas de implementação

## Etapa 2 — Execução e relatório

- [x] `scripts/partida.py`: `executar` na ordem do plano (gravação UTF-8 com LF, renomeação, exclusões só da lista fixa, `git add -A` no fim) e o `OSError` com o passo que falhou, as linhas de `git reset --hard` e `git clean -fd` e saída `1`. — RF-09, RF-11, RNF-02, RNF-03, ADR-6
- [x] `scripts/partida.py`: o relatório (cabeçalho, uma linha por operação gerada pela mesma função nos dois modos, pendências e próximos passos só depois da partida). — RF-04, RF-11
- [x] `tests/test_partida.py`: partida completa com as conferências da estratégia de testes (`pyproject.toml` pelo `tomllib`, pacote renomeado, exclusões feitas e `configurar.py`, `test_configurar.py` e `ci.yml` mantidos, nenhum `{{`, `LICENSE`, `uv.lock`, `SECURITY.md` da cópia, nenhum `\r`, tudo no índice). — RF-06 a RF-10, RF-13, RNF-02, ADR-5, ADR-6
- [x] `tests/test_partida.py`: simulação igual à partida, segunda execução (já feita com saída `0`; pela metade com saída `2`) e erro de gravação provocado por um diretório no lugar do arquivo. — RF-04, RF-05, RF-11, RF-13
- [x] Portão de qualidade. — ruff check, ruff format e mypy (também com `--platform linux`) verdes; 128 testes verdes e 1 pulado (o link simbólico, sem privilégio no Windows); cobertura de ramos do `scripts/partida.py` em 93% (o que falta são guardas de plano malformado e ramos defensivos de leitura); 14 sabotagens da execução e do relatório vistas falhando, nas notas de implementação

## Etapa 3 — Workflow da partida e documentação

- [x] `.github/workflows/partida.yml`: `permissions: {}` no topo, `concurrency:`, os jobs `Partida (cópia de ponta a ponta)` em `ubuntu-26.04` (partida com `--repo exemplo/projeto-exemplo --autor "Pessoa Exemplo"`, depois `uv sync --locked` e o portão inteiro na árvore resultante) e `Partida (Windows)` em `windows-2025` com o Python 3.12 (`uv run pytest tests/test_partida.py`), `timeout-minutes:` e Actions por SHA completo. — RF-14, RNF-02, ADR-7
- [x] `README.md` e `README.en.md`: o passo 3 de "Como usar" com a simulação e a partida e as quatro opções; a frase da comparação citando o script. — RF-12
- [x] `SECURITY.md` (o script de partida no escopo), `CLAUDE.md` (comando, árvore e as duas linhas do "Não regredir") e `CONTRIBUTING.md` (arquivo que cita o modelo precisa de tratamento na partida; mudança no `CONTRIBUTING.md` ou nos formulários conferida também em `scripts/arquivos-da-copia/`). — RF-12, ADR-2, ADR-4
- [x] `specs/README.md` (linha da 003 no roadmap) e `CHANGELOG.md` (`[Unreleased]`). — RF-12
- [x] Portão de qualidade e `uvx --exclude-newer "7 days" zizmor --persona pedantic .github/workflows` sem achado. — o mesmo portão da etapa 2, de novo verde com o `partida.yml` e a linha nova do `docs/stack.md` na tabela `TROCAS`; zizmor pedante sem achado nos seis workflows; a simulação no próprio modelo (`--simular --repo exemplo/projeto-exemplo`) sai `0` sem mudar a árvore

## Etapa 4 — Conferência de ponta a ponta

- [x] Num clone descartável do modelo, fora do repositório: `--simular`, a partida com `--repo exemplo/projeto-exemplo`, `git diff --staged --stat`, `uv sync --locked` e o portão inteiro na árvore resultante, com o resultado anotado nas notas de implementação. O clone é apagado depois. — RF-04, RF-06, RF-14, ADR-5 — simulação e partida com saída `0`, 37 arquivos no índice, `uv sync --locked` e portão verdes na cópia (53 testes), nas notas de implementação
- [x] Portão da etapa: os dois jobs do `partida.yml` e o restante do CI verdes no pull request. — RF-14, RNF-02 — os 15 jobs do pull request com conclusão `success`, `Partida (cópia de ponta a ponta)` e `Partida (Windows)` entre eles
