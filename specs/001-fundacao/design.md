---
feature: Fundação do repositório-modelo
status: concluído
date: 2026-11-29
related:
  - 001-fundacao/requirements.md
origin: conception
---

# 001 — Fundação do repositório-modelo — Design

## Visão geral da abordagem

O modelo é um repositório comum, marcado como template do GitHub: tudo o que ele entrega são arquivos que a cópia herda. O centro é um **portão único** (ruff, ruff format, mypy, pytest) que roda igual em três lugares: no hook de pre-commit, no job de qualidade do CI e na mão de quem desenvolve, sempre por `uv run`. Em volta dele, a **trilha de segurança** são workflows independentes, cada um com uma responsabilidade (dependências travadas, dependências novas no PR, código, workflows, práticas do repositório), e o Dependabot mantém tudo em dia.

Duas restrições da plataforma desenham o resto. Como o template só copia arquivos, a configuração do repositório fica documentada no README (e, depois, automatizada pela spec 002). Como CodeQL, revisão de dependências e Scorecard não existem em repositório privado no plano gratuito, esses três workflows abrem com um job que consulta a visibilidade e pulam a análise em vez de falhar. Toda Action é fixada por SHA, toda versão nova espera 7 dias, e cada job tem só a permissão de que precisa.

## Layout de módulos e componentes

```text
.gitattributes                    fim de linha LF em todo arquivo de texto
.gitignore
.python-version                   3.15, a versão do desenvolvimento local
.githooks/pre-commit              o portão, em modo de conferência
.github/
  dependabot.yml                  uv + github-actions
  workflows/
    ci.yml                        qualidade (matriz), seguranca (pip-audit), workflows (zizmor)
    codeql.yml                    visibilidade → analise (actions, python)
    dependency-review.yml         visibilidade → revisao
    pip-audit.yml                 auditoria semanal do lock
    scorecard.yml                 visibilidade → analise
  ISSUE_TEMPLATE/                 bug_report.yml, feature_request.yml, config.yml
  pull_request_template.md
pyproject.toml                    metadados, grupo dev e configuração das ferramentas
uv.lock
src/repoblindado/                 __init__.py, saudacao.py, py.typed
tests/                            test_saudacao.py, test_readmes.py, test_guarda_visibilidade.py
docs/stack.md
specs/
README.md, README.en.md, CLAUDE.md, CONTRIBUTING.md, CODE_OF_CONDUCT.md, SECURITY.md, LICENSE
```

Tudo nasce nesta spec; não há código anterior.

## Modelo de dados

O modelo não guarda dados. O único valor que passa entre peças é a saída do job `visibilidade`:

| Saída     | Tipo                    | Origem                                                   |
| --------- | ----------------------- | -------------------------------------------------------- |
| `publico` | `"true"` ou `"false"`   | `visibility` da API do repositório: `public` dá `"true"` |

## Componentes

### Pacote de exemplo

`src/repoblindado/saudacao.py` tem uma função, `saudar(nome: str) -> str`, que descarta os espaços das pontas e recusa o nome vazio com `ValueError`. O `__init__.py` expõe `__version__` lido dos metadados instalados, e o `py.typed` (PEP 561) marca o pacote como tipado. É o mínimo para cada verificação do portão ter o que conferir (RF-03).

### `pyproject.toml` e `uv.lock`

PEP 621 com Hatchling, sem dependência de runtime, e as ferramentas no grupo `dev` só com piso. Configura o ruff (regras `E F I UP B SIM C4 RUF D S`, 100 colunas, alvo `py312`), o mypy (`strict` mais quatro códigos de erro, contra a 3.12, em `src` e `tests`), a cobertura (com ramos) e o pytest (`strict`, `filterwarnings = ["error"]`, `--durations=15`). O `[tool.uv] exclude-newer = "7 days"` aplica a espera de versão nova no lock (RF-02, RNF-02, RNF-03).

### Hook de pre-commit

`.githooks/pre-commit` é Bash com `set -euo pipefail` e uma função `passo` que anuncia e roda cada verificação; o primeiro erro aborta o commit. Só confere, nunca altera arquivo, e é versionado com o bit de execução (`100755`), para valer depois do `git config core.hooksPath .githooks` (RF-01, ADR-8).

### `ci.yml`

Três jobs independentes: `qualidade`, com a matriz 3.12, 3.13, 3.14 e 3.15 (`fail-fast: false`) rodando a sequência do hook depois de `uv sync --locked`; `seguranca`, que exporta o lock com `uv export` e roda o `pip-audit` por `uvx`; e `workflows`, que roda o zizmor por `uvx` com o token do run. Gatilhos: pull request, push na `main` e manual (RF-04, RF-05, RF-06, ADR-2, ADR-6).

### `pip-audit.yml`

A mesma auditoria do job `seguranca`, agendada toda segunda-feira e disparável à mão, para pegar a vulnerabilidade publicada depois do último PR (RF-05).

### Guarda de visibilidade

Primeiro job de `codeql.yml`, `dependency-review.yml` e `scorecard.yml`. Consulta `gh api repos/$GITHUB_REPOSITORY --jq .visibility` e grava `publico=true` só para `public`. O job da análise declara `needs: visibilidade` e `if: needs.visibilidade.outputs.publico == 'true'`; quando o `if` é falso, o GitHub marca o job como pulado e o run não fica vermelho (RF-10, ADR-4).

### `codeql.yml`

CodeQL como workflow, com um job de análise por linguagem (`actions` e `python`), `build-mode: none` e categoria própria. Gatilhos: PR para a `main`, push na `main`, domingo e manual (RF-07, ADR-9).

### `dependency-review.yml`

Em PR para a `main`, a `dependency-review-action` falha com severidade alta ou crítica. Fica fora dos checks obrigatórios (RF-08, ADR-10).

### `scorecard.yml`

A action do Scorecard com `publish_results: true`, em push na `main`, em mudança de regra de proteção, toda segunda-feira e à mão. A publicação impõe que o job da análise não tenha passo `run`, por isso a consulta de visibilidade fica no job anterior (RF-09, ADR-7).

### `dependabot.yml`

Dois blocos, `uv` e `github-actions`, ambos na raiz: semanais (domingo, 09:00 de São Paulo), com `cooldown` de 7 dias, minor e patch agrupados, limite de 5 PRs abertos, rótulos e prefixo de commit na convenção (RF-11, RNF-02).

### Configuração do repositório do modelo

Aplicada pela API, fora dos arquivos: ruleset `proteger-main` (pull request obrigatório, histórico linear, sem push forçado nem exclusão, e os checks da matriz), relato privado de vulnerabilidade, alertas e correções do Dependabot, secret scanning com push protection, `sha_pinning_required` e o token do Actions só de leitura, sem aprovar PR. Os checks obrigatórios entram depois do primeiro CI, com os nomes lidos dos check-runs do PR (RF-12).

### Comunidade e documentação

`SECURITY.md` com o escopo de repositório-modelo, Código de Conduta (Contributor Covenant 3.0, com o canal pelo relato privado), `CONTRIBUTING.md` com a seção "Mudando um workflow", formulários de issue sem issue em branco e template de PR; README nos dois idiomas, `docs/stack.md` e `CLAUDE.md` (RF-13, RF-14, RF-15).

## Interfaces

- **Nomes dos checks:** `Qualidade (Python 3.12)` a `Qualidade (Python 3.15)`, `Segurança (pip-audit)`, `Workflows (zizmor)`. Os de 3.12 e 3.15 são contrato com o ruleset: mudar o `name:` do job ou a matriz exige mudar o ruleset no mesmo passo.
- **Saída de job:** `needs.visibilidade.outputs.publico`, gravada em `$GITHUB_OUTPUT`.
- **API do GitHub, só leitura no CI:** `GET /repos/{owner}/{repo}` (campo `visibility`), com o `GITHUB_TOKEN`.
- **Comandos de quem usa:** `uv sync`, `git config core.hooksPath .githooks` e os quatro do portão, listados no README e no `CLAUDE.md`.

## ADRs

### ADR-1 — `ruff format` no lugar do black

**Decisão.** A formatação é do `ruff format`; o black não entra.
**Alternativas.** (a) black, o formatador mais conhecido; (b) os dois, black formatando e ruff só no lint.
**Porquê.** O `ruff format` produz praticamente a mesma saída do black, vem na mesma ferramenta do lint e na mesma configuração, e roda muito mais rápido. Uma ferramenta a menos no modelo é uma a menos para cada cópia manter.
**Trade-off.** Diferenças pequenas de saída em relação ao black; quem vem de um projeto com black pode ver um diff de formatação na primeira passada.

### ADR-2 — `pip-audit` para auditar o lock

**Decisão.** A auditoria de vulnerabilidades usa o `pip-audit`, sobre um requirements exportado do `uv.lock` com `uv export`, rodado por `uvx` com `--no-deps --disable-pip`.
**Alternativas.** (a) `uv audit`; (b) `safety`; (c) só os alertas do Dependabot.
**Porquê.** O `uv audit` está em preview, e o modelo só usa ferramenta estável. O `pip-audit` é mantido pela PyPA e consulta o banco de vulnerabilidades de pacotes Python. Os alertas do Dependabot não deixam um run vermelho no PR nem na agenda.
**Trade-off.** Dois passos (exportar e auditar) em vez de um, e um requirements temporário no runner.

### ADR-3 — Scripts do modelo em Python, só com a biblioteca-padrão

**Decisão.** Todo script que o modelo trouxer (os das specs 002 e 003) é Python só com a biblioteca-padrão, rodado por `uv run`.
**Alternativas.** (a) Bash; (b) PowerShell; (c) Python com dependências (por exemplo, uma biblioteca de cliente do GitHub).
**Porquê.** Python já é pré-requisito de quem usa o modelo e roda igual em Linux, macOS e Windows; Bash e PowerShell deixam um dos lados de fora. Sem dependência, o script não pesa no lock nem amplia a superfície da cadeia de suprimentos.
**Trade-off.** Chamadas à API e manipulação de texto mais verbosas do que com uma biblioteca dedicada.

### ADR-4 — Guarda de visibilidade por consulta à API

**Decisão.** CodeQL, revisão de dependências e Scorecard abrem com um job que consulta a visibilidade pela API e só deixam a análise rodar quando o repositório é público.
**Alternativas.** (a) `if: github.event.repository.private == false` direto no job; (b) nenhuma guarda, deixando o run falhar em privado; (c) documentar que o dono apague os workflows em repositório privado.
**Porquê.** O payload do evento `schedule` não traz `github.event.repository`, então a condição direta não vale em todos os gatilhos; a API responde em qualquer um. Um run vermelho permanente em privado ensina a ignorar o vermelho.
**Trade-off.** Um job a mais por workflow (alguns segundos de runner). Um repositório privado com GitHub Code Security pago também pula a análise; quem tem a licença ajusta o `if`.

### ADR-5 — A versão do modelo segue as tags

**Decisão.** O `pyproject.toml` nasce em `1.0.0.dev0`; tags e Releases começam na `1.0.0`, e antes dela o histórico se marca por marcos `v0.N` nas specs. Zerar a versão na cópia é da spec 003.
**Alternativas.** (a) começar em `0.1.0` e publicar versões `0.x`; (b) não versionar o modelo.
**Porquê.** Quem copia precisa saber de que versão do modelo partiu para aplicar uma correção depois, e o `CHANGELOG` precisa de âncora. O primeiro lançamento só sai quando a trilha estiver completa (fundação, configuração e partida).
**Trade-off.** Nenhuma versão estável até a `1.0.0`; quem copiar antes parte de um commit, não de uma tag.

### ADR-6 — zizmor por `uvx` no CI, com o token do run

**Decisão.** O job `workflows` roda `uvx --exclude-newer "7 days" zizmor .github/workflows` com `GH_TOKEN` igual ao token do run.
**Alternativas.** (a) a Action do zizmor; (b) zizmor só local, fora do CI; (c) zizmor no modo offline.
**Porquê.** Por `uvx`, a ferramenta segue a mesma espera de 7 dias das outras e não acrescenta Action para fixar. Com o token, as auditorias online (por exemplo, a que confere se o SHA corresponde a uma tag conhecida) também rodam.
**Trade-off.** O job depende da API do GitHub e de baixar o zizmor a cada run.

### ADR-7 — Scorecard publicado, com a guarda num job à parte

**Decisão.** O Scorecard roda com `publish_results: true`, e a consulta de visibilidade fica num job anterior, ligado por `needs:`.
**Alternativas.** (a) sem publicação, só o SARIF na aba de segurança; (b) sem Scorecard.
**Porquê.** A nota pública em scorecard.dev é uma medida externa e comparável que quem avalia o modelo pode conferir. Com a publicação ligada, o job da análise não pode ter passo `run`, por isso a guarda mora fora dele.
**Trade-off.** Branch-Protection e Code-Review pontuam a revisão humana obrigatória, que um projeto de um só mantenedor não exige sem travar os próprios PRs: a nota fica abaixo do máximo nesses dois itens.

### ADR-8 — Hook de pre-commit em Bash versionado, sem o framework `pre-commit`

**Decisão.** O portão local é um script Bash em `.githooks/`, ligado por `core.hooksPath`.
**Alternativas.** (a) o framework `pre-commit`, com `.pre-commit-config.yaml`; (b) nenhum hook, só o CI.
**Porquê.** O `uv run` já é o ponto de entrada de todas as ferramentas, com as versões do lock; o framework instalaria cópias próprias, com versões fora do lock, e seria mais uma ferramenta para manter. Um script curto mostra exatamente o que roda.
**Trade-off.** O hook precisa ser ligado uma vez por clone, e quem passa `--no-verify` o pula; a barreira de verdade é o CI.

### ADR-9 — CodeQL como workflow, não como "default setup"

**Decisão.** O CodeQL roda de um workflow versionado.
**Alternativas.** (a) o "default setup" do GitHub, ligado nas configurações.
**Porquê.** O default setup não vem na cópia do template, roda num rótulo de runner que o repositório não controla, e os runs dele não podem ser reexecutados. Como workflow, o rótulo é fixo, a guarda de visibilidade vale e a análise dos próprios workflows (`actions`) vem junto.
**Trade-off.** Mais um workflow para manter, e o default setup precisa ficar desligado (os dois juntos conflitam).

### ADR-10 — Revisão de dependências fora dos checks obrigatórios

**Decisão.** O `dependency-review` roda em todo PR, mas não entra no ruleset.
**Alternativas.** (a) obrigatório, como os checks de qualidade.
**Porquê.** Uma vulnerabilidade publicada depois de o PR abrir faria o check falhar em PRs que não têm nada com ela, inclusive no PR que a corrige.
**Trade-off.** Um PR pode ser mergeado com esse check vermelho; quem revisa precisa olhá-lo.

### ADR-11 — Guarda de visibilidade testada com um `gh` falso

**Decisão.** Um teste extrai o passo "Consulta a visibilidade pela API" dos três workflows, confere que o trecho é o mesmo nos três e o executa em Bash com um `gh` falso no `PATH`, que responde `public`, `private` ou `internal`, lendo o `$GITHUB_OUTPUT` produzido.
**Alternativas.** (a) criar um repositório privado de teste e rodar os workflows de verdade; (b) só conferir o texto do `if:`; (c) mover a consulta para um script versionado chamado pelos três workflows.
**Porquê.** Exercita o caminho privado (RF-17) sem rede, sem repositório extra e em toda rodada da suíte. Conferir só o `if:` não prova o que o shell grava. Um script à parte exigiria checkout no job da guarda, e o trecho inline de seis linhas fica visível onde é usado.
**Trade-off.** O teste lê o YAML como texto (sem biblioteca de YAML), então depende do nome do passo e da indentação; e precisa de Bash, que existe no runner Linux e no Git for Windows. Não prova o comportamento da API real, só o tratamento da resposta.

## Impacto no código existente

Repositório novo: não há código anterior nem migração. O ruleset nasceu sem checks obrigatórios e ganha os dois da matriz depois do primeiro CI; até lá, a `main` exige PR, mas não CI verde.

## Estratégia de testes

Tudo offline, com `pytest`, e cada teste visto falhando uma vez:

- **`test_saudacao.py`** (RF-03): a saudação, o descarte dos espaços e a recusa do nome vazio, parametrizada. Visto falhando com três sabotagens de `saudar` (sem o `strip`, outro texto de saudação, sem a recusa).
- **`test_readmes.py`** (RF-14, RF-16): títulos na mesma ordem, tabelas do mesmo tamanho, link de troca nas primeiras linhas e links relativos que apontam para arquivos existentes. Os testes de tabela e de link têm controle positivo (há tabelas, há links relativos), para "nenhuma diferença" não ser a comparação de duas listas vazias. Vistos falhando ao tirar um título, uma linha de tabela e o link de troca do `README.en.md`, e com o `docs/stack.md` ausente.
- **`test_guarda_visibilidade.py`** (RF-10, RF-17, ADR-11): o trecho é idêntico nos três workflows; com o `gh` falso respondendo `public`, a saída é `publico=true`; com `private` e com `internal`, `publico=false`. O caso negativo tem o público como controle positivo, e o `gh` falso grava os argumentos recebidos, para o teste conferir que a consulta rodou e foi a `repos/<dono>/<repo>`. Visto falhando ao trocar `public` por outro valor na comparação de um dos workflows e ao fazer um deles divergir dos outros. Pulado quando não há Bash.
- **Os próprios workflows** (RF-06, RNF-01): conferidos pelo job do zizmor no CI.
- **Conferência pela API, à mão, depois do merge** (RF-12): o ruleset com os checks, o relato privado, o secret scanning, o `sha_pinning_required` e as permissões do Actions, por `gh api` só de leitura; e o primeiro run de cada workflow na `main`.

## Notas de implementação

- **Suíte:** 19 testes em cerca de 1,5 s (4 do pacote de exemplo, 5 dos READMEs, 10 da guarda); cobertura de ramos de `src/` em 86%.
- **`test_guarda_visibilidade.py`:** o trecho roda nos três workflows, não só no de referência, com as respostas `public`, `private` e `internal` (9 execuções, cerca de 0,15 s cada no Windows). O Bash é chamado com `--noprofile --norc -eo pipefail`, as opções que o GitHub usa num passo `run:`. Os caminhos passados ao Bash vão com barras normais, para servirem ao Bash do Linux e ao do Git for Windows; o `subprocess.run` leva um `noqa: S603` com o motivo no comentário.
- **Sabotagens que derrubaram a guarda:** `public` trocado por outro valor na comparação do `scorecard.yml` (falharam a igualdade e o caso público dele); uma linha de `echo` diferente só no `dependency-review.yml` (falhou a igualdade); o `else` do `codeql.yml` gravando `publico=true` (falharam a igualdade e os casos privado e interno dele); a consulta a um repositório fixo (falhou a conferência dos argumentos); o passo renomeado (falhou a extração).
- **Portões das etapas 0 e 1:** conferidos de novo sobre o estado de cada etapa: 4 testes, ruff, formatação e mypy verdes. O zizmor `--persona pedantic` passou sem achado nos workflows de hoje, que não mudaram desde a etapa 1.
- **Antes do primeiro push:** gitleaks 8.30.1 (binário oficial, conferido pelo checksum da release) sem achado no histórico local (6 commits, todas as refs) nem na árvore de trabalho.
- **Depois do merge (RF-04, RF-05, RF-07, RF-09, RF-13):** o primeiro run na `main` de CI, CodeQL e Scorecard passou, e o `pip-audit.yml` disparado à mão também; o Scorecard publicou os resultados com a guarda num job à parte (ADR-7). No seletor de issues, o `blank_issues_enabled: false` tira a issue em branco de quem chega para relatar; quem tem escrita no repositório ainda a vê, com o selo "Maintainers only", por comportamento da plataforma.
- **Configuração do repositório (RF-12):** conferida por `gh api`, só leitura: ruleset `proteger-main` ativo com exclusão, push forçado, histórico linear e pull request; relato privado ligado; secret scanning e push protection ligados; alertas e correções do Dependabot ligados; `sha_pinning_required` ligado; token do Actions só de leitura e sem aprovar pull request. Os dois checks da matriz entraram no ruleset depois do primeiro CI, com os nomes lidos dos check-runs do PR.
- **Adendo (2026-11-29):** a guarda de visibilidade passou a falhar com um valor que não seja `public`, `private` nem `internal`, em vez de pular a análise (ADR-4, ADR-11); o setup-uv instala o uv mais novo que a Action fixada conhece (`version: latest-known`), dentro da espera de 7 dias; a revisão de dependências barra nos três escopos do grafo; e fora de pull request nenhum run é cancelado por outro em `ci.yml`, `codeql.yml` e `partida.yml`. `tests/test_workflows.py` confere os três últimos.
