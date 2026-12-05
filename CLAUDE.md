# CLAUDE.md

Orientação para o Claude Code (claude.ai/code) ao trabalhar neste repositório.

## Visão geral

O RepoBlindado é um **repositório-modelo** (template do GitHub) para projetos Python com `uv`. O produto não é o pacote `repoblindado`: é a configuração ao redor dele, que passa a valer em cada repositório criado a partir do modelo. Portão local (ruff, mypy strict, pytest), CI com matriz de Python, auditoria de dependências, CodeQL, revisão de dependências, Scorecard, Dependabot e a proteção da `main`.

O pacote em `src/repoblindado/` é só um exemplo, com uma função e os testes dela, para a trilha ter o que conferir. Uma mudança ali raramente é o objetivo; uma mudança num workflow pesa em toda cópia.

O GitHub copia os **arquivos** do modelo uma vez, na criação. Configuração do repositório (ruleset, alertas, relato privado, permissões do Actions) não vem junto.

## Comandos

```bash
# Cria ou atualiza o ambiente a partir do pyproject.toml + uv.lock (inclui o grupo dev)
uv sync

# Liga o hook de pre-commit versionado (uma vez por clone)
git config core.hooksPath .githooks

# O portão de qualidade, na mesma ordem do hook e do CI
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --cov

# Formata o que você mudou (o portão só confere)
uv run ruff format .

# Um arquivo de teste, depois um teste só
uv run pytest tests/test_saudacao.py
uv run pytest tests/test_saudacao.py::test_saudar_descarta_espacos_nas_pontas

# Auditoria dos workflows, como o job `workflows` do CI (pins, permissões, injeção de expressão)
uvx --exclude-newer "7 days" zizmor .github/workflows

# Configura pela API o que o template não copia (gh autenticado, conta com admin no repositório)
uv run scripts/configurar.py --conferir   # só lê e mostra o que diverge
uv run scripts/configurar.py              # aplica; rodar de novo é seguro

# A partida de uma cópia: no modelo, só a simulação, com um repositório de exemplo (o nome do
# pacote barra a partida no próprio modelo e nos forks)
uv run scripts/partida.py --simular --repo exemplo/projeto-exemplo --autor "Pessoa Exemplo"

# Sobe um pacote no lock (o cooldown de 7 dias do [tool.uv] vale aqui também)
uv lock --upgrade-package <pacote>
```

Não há variável de ambiente: o projeto não lê nenhuma.

## Arquitetura

```text
.githooks/pre-commit          portão local: a mesma sequência do job `qualidade` do CI
.github/
  dependabot.yml              uv + github-actions, semanal, cooldown de 7 dias
  workflows/
    ci.yml                    qualidade (matriz 3.12 a 3.15), scripts (Windows), seguranca (pip-audit),
                              workflows (zizmor)
    codeql.yml                CodeQL de actions e python, com guarda de visibilidade
    dependency-review.yml     barra dependência vulnerável que o PR acrescenta, com guarda
    pip-audit.yml             auditoria semanal do lock inteiro
    scorecard.yml             OpenSSF Scorecard, com guarda
    partida.yml               a partida de ponta a ponta (portão na árvore resultante) e a suíte
                              dela no Windows; a própria partida o apaga
  ISSUE_TEMPLATE/             formulários de bug e de ideia; issue em branco desligada
  pull_request_template.md
scripts/configurar.py         liga pela API (gh) a configuração que o template não copia; só stdlib
scripts/partida.py            prepara a cópia: renomeia o pacote, troca dono e autor, apaga o que é
                              só do modelo; só stdlib e git
scripts/auditoria_severidade.py
                              reprova a auditoria do lock só em severidade alta, crítica ou
                              desconhecida (o pip-audit não filtra); só stdlib
scripts/arquivos-da-copia/    os arquivos que a cópia recebe inteiros (README, SECURITY.md etc.)
src/repoblindado/             pacote de exemplo (py.typed: tipado para quem importa)
tests/                        pacote de exemplo, paridade dos READMEs, guarda de visibilidade, o que
                              os workflows prometem (test_workflows.py), os scripts
                              (test_configurar.py, com um GitHub falso em memória; test_partida.py,
                              com o git de verdade numa cópia da árvore) e a impessoalidade
                              (test_impessoalidade.py: nome do mantenedor, skill pessoal, caminho
                              da máquina e nota da memória; só do modelo, a partida o apaga)
specs/                        specs do próprio modelo (requirements, design, tasks)
docs/stack.md                 o que cada ferramenta faz e por que está aqui
docs/stability.md             o contrato de versões; a partida o apaga
docs/images/                  logo, ícone do título, imagem social, SVG do terminal e GIF dos
                              READMEs (saída e páginas reais); a partida apaga a pasta
```

**Guarda de visibilidade:** CodeQL, revisão de dependências e Scorecard não estão disponíveis em repositório privado no plano gratuito. Cada um desses workflows abre com um job `visibilidade` que consulta a API do repositório e pula a análise quando ela não roda; o evento `schedule` não traz `github.event.repository`, por isso a consulta.

### Vai mexer em… leia antes

| Vai mexer em…                    | Leia antes                                                           |
| -------------------------------- | -------------------------------------------------------------------- |
| um workflow                      | a seção "Mudando um workflow" do [CONTRIBUTING.md](CONTRIBUTING.md)  |
| uma ferramenta ou uma versão     | [docs/stack.md](docs/stack.md) e o `design.md` da spec que a decidiu |
| o que o modelo promete ou recusa | [SECURITY.md](SECURITY.md) (escopo)                                  |

### Não regredir

- ⚠️ Toda Action fixada por **SHA completo** com `# vX.Y.Z`: o repositório exige (`sha_pinning_required`), e um `uses:` por tag faz o workflow falhar.
- ⚠️ Runner sempre `ubuntu-26.04`, nunca `ubuntu-latest`: a guarda de visibilidade conta com o `gh` que vem nele. Únicas exceções: o job `scripts` do `ci.yml` e o `windows` do `partida.yml`, em `windows-2025` (rótulo fixo, nunca `windows-latest`).
- ⚠️ `permissions:` vazio ou de leitura no topo; cada job declara só o que usa.
- ⚠️ Todo `setup-uv` com `version: latest-known`: sem ele, a Action instala o uv mais novo do dia, fora da espera de 7 dias.
- ⚠️ O passo "Consulta a visibilidade pela API" tem o mesmo nome e o mesmo shell nos três workflows com guarda: `tests/test_guarda_visibilidade.py` o acha pelo nome e o executa com um `gh` falso, e confere a ligação dele à análise (`id`, saída do job, `needs` e `if`).
- ⚠️ Os nomes dos jobs da matriz (`Qualidade (Python 3.12)`, `Qualidade (Python 3.15)`) são checks obrigatórios do ruleset: renomear um job trava todo PR até o ruleset acompanhar. O `CHECKS_OBRIGATORIOS` do `scripts/configurar.py` segue o piso e o topo da matriz, e o `test_configurar.py` falha se divergirem.
- ⚠️ O `scripts/configurar.py` só fala com a API pelo `gh` e nunca sobrescreve um ruleset `proteger-main` existente: o relatório mostra a diferença, e a pessoa decide.
- ⚠️ Os dois scripts acham o `gh` e o `git` por `localizar_executavel` (só as pastas absolutas do `PATH`), nunca por `shutil.which` direto, que no Windows olha também o diretório atual.
- ⚠️ O `dependency-review` **não** é check obrigatório, de propósito: uma CVE publicada depois de o PR abrir não pode travar o PR que a corrige.
- ⚠️ Todo arquivo versionado que cita o modelo (o nome, o dono no GitHub ou `repositório-modelo`) é tratado pelo `scripts/partida.py`: reescrito de `scripts/arquivos-da-copia/`, trocado pela tabela `TROCAS` ou apagado pela lista `APAGAR`. O `test_partida.py` falha com a sobra, apontando arquivo e linha.
- ⚠️ Mudar um texto que uma troca do `scripts/partida.py` procura (no `pyproject.toml`, no `docs/stack.md`, no pacote) exige ajustar a tabela no mesmo PR: a contagem não bate e a partida sai com `2`.
- ⚠️ O `[tool.uv] exclude-newer = "7 days"` e o `--exclude-newer "7 days"` dos `uvx` são o cooldown contra versão sequestrada; não os tire para "pegar a versão de hoje" (correção de segurança entra por `exclude-newer-package`).

## Convenções

- **Idioma:** código, identificadores, comentários, docstrings, commits, branches e documentação em **português**. Exceções: keywords, nomes impostos por ferramenta (`test_` do pytest, dunders) e termos técnicos sem tradução natural (API, CI, SHA, lock). As seções das docstrings ficam no padrão Google em inglês (`Args:`, `Returns:`, `Raises:`), que o ruff confere.
- **README bilíngue:** `README.md` em português e `README.en.md`, a tradução fiel, mudam no mesmo commit.
- **Formatação:** `ruff format` (sem black), 100 colunas. O hook e o CI só conferem.
- **Docstrings:** estilo Google, resumo na linha seguinte ao `"""` (D213).
- **Tipos:** mypy strict em `src/` e `tests/`; um `# type: ignore` só com o código do erro.
- **Commits:** Conventional Commits; os PRs entram por squash.
- **Versões:** SemVer pelo contrato do [docs/stability.md](docs/stability.md); mudar opção ou código de saída dos scripts é major. Toda mudança visível entra no `[Unreleased]` do `CHANGELOG.md` no mesmo PR.
- **Python:** `.python-version` fixa a 3.15 para o desenvolvimento local; o piso é a 3.12 (`requires-python`, `target-version` do ruff e `python_version` do mypy conferem contra ele).
- **Pacote testado só em Linux:** por isso os classifiers não trazem `Operating System :: OS Independent`. No Windows rodam só as suítes dos scripts: a do `scripts/configurar.py` no job `scripts` do `ci.yml`, a do `scripts/partida.py` no job `windows` do `partida.yml`.

## Testes

- Todo teste novo ou mudado é **visto falhando uma vez** antes do commit: quebre a linha que ele protege, rode, desfaça. O PR diz o que foi quebrado.
- Teste negativo ("não acontece X") vem com o controle positivo e confere que o caminho rodou.
- Nenhum teste fala com a rede real, e nenhum espera de verdade (sleep, backoff, timeout).
- `filterwarnings = ["error"]`: um aviso vira falha; uma exceção pontual vem com o motivo.
- Cobertura é medida (com ramos), sem meta numérica: ela diz o que executou, não o que foi verificado.

## Specs

Funcionalidade nova nasce como spec em [specs/](specs/) (requirements → design → tasks) antes do código; o roadmap e o estado de cada uma estão em [specs/README.md](specs/README.md). As decisões de ferramenta (ruff no lugar do black, pip-audit no lugar do `uv audit`, a guarda de visibilidade) estão registradas como ADRs no `design.md` da spec 001.

**Issue, PR ou spec, conforme o tamanho da mudança:**

- **Simples** (escopo evidente pelo diff, sem decisão a discutir: texto, docs, dependência, CI,
  correção pontual): direto num PR.
- **Complexa** (pede contexto, tem mais de uma solução, muda comportamento visível ou cabe em mais
  de um PR): uma issue antes, e o PR a fecha com `Closes #N`.
- **Grande** (funcionalidade nova, arquitetura, contrato público, migração): uma spec em `specs/`
  (requirements → design → tasks, cada fase aprovada antes da seguinte), acompanhada por uma issue.

Na dúvida, o nível de cima.

## Dependências

- Nenhuma dependência de runtime: o pacote de exemplo não precisa de nada.
- As ferramentas ficam em `[dependency-groups] dev` só com piso (`>=`); o `uv.lock` trava o grafo.
- O Dependabot abre PRs semanais (`uv` e `github-actions`), agrupados por minor e patch, com 7 dias de cooldown.
- As ferramentas de linha de comando do CI (pip-audit, zizmor) rodam por `uvx`, fora do lock, com o mesmo cooldown.
