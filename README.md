# <img align="absmiddle" alt="Logotipo do RepoBlindado: uma chapa com quatro rebites e um visor" src="docs/images/repoblindado-python-uv-template-plate-logo.svg" width="35"> RepoBlindado

**Português (Brasil)** · [English](README.en.md)

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
[![CI](https://img.shields.io/github/actions/workflow/status/ryanvmorais/repoblindado/ci.yml?label=CI&logo=githubactions&logoColor=white)](https://github.com/ryanvmorais/repoblindado/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ryanvmorais/repoblindado?logo=github&logoColor=white)](https://github.com/ryanvmorais/repoblindado/releases)
![license](https://img.shields.io/badge/license-MIT--0-green?logo=opensourceinitiative&logoColor=white)

**O RepoBlindado é um template Python com `uv` que entrega um repositório já protegido: testes, tipos, auditoria de dependências, análise de segurança e a `main` fechada contra push direto. Você cria a sua cópia, roda dois scripts rápidos e já começa a programar em um repositório Python seguro.**

**Use agora:** [crie a sua cópia](https://github.com/new?template_name=repoblindado&template_owner=ryanvmorais), grátis e sem cadastro além do GitHub. Os [quatro passos](#início-rápido) estão logo abaixo.

![Terminal com a simulação da partida, que lista o que seria reescrito, renomeado, alterado e apagado, e com o configurar.py aplicando a configuração do GitHub](docs/images/repoblindado-python-uv-template-terminal-demo.svg)

_Saída real dos dois scripts: a simulação da partida, que mostra cada arquivo antes de mudar qualquer coisa, e a configuração aplicada num repositório de teste do GitHub._

Em projeto novo, a segurança costuma ficar para depois. Depois é uma Action presa a uma tag que alguém moveu, um token que escreve onde não precisava, uma dependência com falha conhecida que ninguém viu. Fechar cada uma dessas portas pede uma ferramenta, um workflow e uma tela de configuração diferente. No RepoBlindado, parte já chega fechada, e um script fecha o resto.

Ele é feito para quem começa um projeto Python, sozinho ou em equipe, e quer programar no primeiro dia em vez de montar CI. Você não precisa conhecer as ferramentas: [docs/stack.md](docs/stack.md) explica cada uma. A documentação é em português.

> **Status:** estável, desde a `1.0.0`. Os comandos, as opções e os códigos de saída dos dois scripts são um contrato que só muda numa versão major: [docs/stability.md](docs/stability.md).

## O que ele verifica

A cada mudança, o RepoBlindado responde a uma pergunta: **o que pode dar errado aqui?** O portão roda no seu computador, antes do commit, e de novo no CI. As análises de segurança rodam no pull request e toda semana, porque uma falha pode aparecer numa dependência que você não mudou.

| O que pode dar errado                                      | Como ele pega                                                                    | Quando                                                                             |
| ---------------------------------------------------------- | -------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------- |
| Uma dependência sua ganha uma falha conhecida              | pip-audit confere o `uv.lock`; reprova se alta, crítica ou desconhecida          | Pull request, push na `main` e toda semana                                         |
| Um pull request traz uma dependência vulnerável            | Revisão de dependências reprova falha alta ou crítica                            | Pull request                                                                       |
| O seu código abre uma brecha                               | CodeQL analisa o Python e os workflows; o ruff aplica as regras do bandit        | Pull request, push na `main` e toda semana (CodeQL); também antes do commit (ruff) |
| Um workflow aceita comando de fora ou tem permissão demais | zizmor audita os workflows                                                       | Pull request e push na `main`                                                      |
| Um erro de tipo passa despercebido                         | mypy no modo estrito, em `src/` e `tests/`                                       | Antes do commit, pull request e push na `main`                                     |
| O código quebra em outra versão do Python                  | pytest da 3.12 à 3.15 no CI, com cobertura de linhas e ramos                     | Pull request e push na `main`; na sua versão, antes do commit                      |
| Um arquivo sai do padrão                                   | ruff confere lint e formatação                                                   | Antes do commit, pull request e push na `main`                                     |
| As dependências envelhecem                                 | Dependabot abre pull requests semanais, com minor e patch agrupados              | Toda semana                                                                        |
| As práticas de segurança pioram sem ninguém notar          | OpenSSF Scorecard dá uma nota pública, em [scorecard.dev](https://scorecard.dev) | Push na `main` e toda semana                                                       |

### O que ele garante

- **O mesmo portão nos dois lugares.** O hook de pre-commit roda ruff, mypy e pytest na ordem do CI e não altera nenhum arquivo.
- **Actions que não mudam sozinhas.** Cada uma é fixada pelo SHA completo, e o Dependabot propõe as atualizações.
- **Permissões mínimas.** O token começa só com leitura, e cada job declara o que usa. Nenhum workflow pede outro segredo.
- **Sete dias de espera.** Uma versão nova só entra depois de uma semana, tempo em que uma versão sequestrada costuma ser retirada.
- **Você vê antes de mudar.** O `--simular` e o `--conferir` mostram tudo sem gravar nada. A partida não faz commit, e a configuração nunca sobrescreve um ruleset `proteger-main` que já exista.

## Início rápido

Você precisa do [uv](https://docs.astral.sh/uv/) e do [GitHub CLI](https://cli.github.com/), com `gh auth login` feito.

1. **Crie a sua cópia** pelo [botão do GitHub](https://github.com/new?template_name=repoblindado&template_owner=ryanvmorais) ou por este comando:

   ```bash
   gh repo create meu-projeto --template ryanvmorais/repoblindado --public --clone
   ```

2. **Prepare o ambiente**, dentro da cópia:

   ```bash
   # Crie o ambiente, com as versões travadas no uv.lock (o arquivo de lock)
   uv sync

   # Ative o hook de pre-commit, uma vez por clone
   git config core.hooksPath .githooks
   ```

3. **Deixe com a cara do seu projeto.** A partida troca o nome do pacote, o dono e o autor, reescreve o README e apaga o que é só do modelo:

   ```bash
   # Veja o que mudaria, sem gravar nada
   uv run scripts/partida.py --simular

   # Faça a partida
   uv run scripts/partida.py

   # Revise, faça o commit e envie
   git diff --staged
   git commit -m "chore: ponto de partida do projeto"
   git push
   ```

4. **Proteja o repositório no GitHub:** alertas, secret scanning, Actions só por SHA, merge por squash e a `main` só por pull request com o CI verde.

   ```bash
   # Veja o que falta, sem gravar nada
   uv run scripts/configurar.py --conferir

   # Aplique
   uv run scripts/configurar.py
   ```

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/repoblindado-python-uv-template-github-flow-still.png">
  <img alt="Quatro passos: a cópia criada a partir do modelo, o commit da partida, o configurar.py ligando a configuração do GitHub e os checks verdes do primeiro pull request" src="docs/images/repoblindado-python-uv-template-github-flow-demo.gif">
</picture>

_Páginas reais de um repositório de teste criado a partir do modelo; o passo 3 é a saída do terminal. O primeiro pull request dele passou por 13 checks._

## Os dois scripts

Os dois usam só a biblioteca padrão do Python. A partida chama o `git`; a configuração, o `gh`.

**`scripts/partida.py`** prepara a cópia, uma vez. Só grava com a árvore limpa (nenhuma mudança sem commit) e põe tudo no índice do Git, para você revisar. Para desfazer antes do commit: `git reset --hard` e `git clean -fd`.

| Opção                 | O que faz                                             |
| --------------------- | ----------------------------------------------------- |
| `--simular`           | Mostra o plano, sem gravar nada                       |
| `--repo dono/nome`    | Usa este repositório em vez do remoto `origin`        |
| `--pacote nome`       | Usa este nome de import em vez do nome do repositório |
| `--autor "Nome"`      | Usa este autor em vez do `git config user.name`       |
| `--descricao "Texto"` | Põe a descrição no README e no `pyproject.toml`       |

**`scripts/configurar.py`** liga no GitHub o que o template não copia: só os arquivos vêm na cópia, a configuração do repositório não. Pede uma conta que administre o repositório, e rodar de novo é seguro.

| Opção              | O que faz                                     |
| ------------------ | --------------------------------------------- |
| `--conferir`       | Só lê e mostra `ok` ou `diverge` em cada item |
| `--repo dono/nome` | Usa este repositório em vez do clone atual    |

Cada item sai numa linha: `já estava`, `aplicado`, `indisponível` (o plano ou a visibilidade do repositório não oferece o item) ou `falhou`. Os códigos de saída servem a um script:

| Código | `partida.py`                            | `configurar.py`                                       |
| ------ | --------------------------------------- | ----------------------------------------------------- |
| `0`    | Deu certo                               | Sem pendência                                         |
| `1`    | A gravação parou no meio                | Um item falhou ou diverge                             |
| `2`    | Falta uma condição, como a árvore limpa | Falta o `gh`, o login ou a permissão de administração |

<details>
<summary>Prefere ligar à mão, em <strong>Settings</strong>?</summary>

| O quê                                                        | Onde                                                                                                         |
| ------------------------------------------------------------ | ------------------------------------------------------------------------------------------------------------ |
| Alertas e correções de segurança do Dependabot               | Advanced Security → Dependabot alerts e Dependabot security updates                                          |
| Relato privado de vulnerabilidade                            | Advanced Security → Private vulnerability reporting                                                          |
| Secret scanning e push protection                            | Advanced Security → Secret Protection                                                                        |
| Actions só por SHA completo                                  | Actions → General → Require actions to be pinned to a full-length commit SHA                                 |
| Token do Actions só de leitura                               | Actions → General → Workflow permissions → Read repository contents                                          |
| Merge só por squash                                          | General → Pull Requests: só "Allow squash merging", e "Automatically delete head branches"                   |
| Proteção da `main` (ruleset, o conjunto de regras da branch) | Rules → Rulesets: pull request obrigatório e os checks `Qualidade (Python 3.12)` e `Qualidade (Python 3.15)` |

À mão, a interface só sugere os nomes dos checks depois que o CI rodou uma vez na cópia.

</details>

## RepoBlindado e outros modelos

|                                         | RepoBlindado       | [cookiecutter-uv](https://github.com/osprey-oss/cookiecutter-uv) | [python-blueprint](https://github.com/johnthagen/python-blueprint) | [copier-uv](https://github.com/pawamoy/copier-uv) |
| --------------------------------------- | ------------------ | ---------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------- |
| Como se usa                             | Template do GitHub | cookiecutter                                                     | Cópia do repositório                                               | copier                                            |
| Auditoria de dependências               | pip-audit          | Não                                                              | Não                                                                | `uv audit`                                        |
| CodeQL                                  | Sim                | Não                                                              | Não                                                                | Não                                               |
| Revisão de dependências no pull request | Sim                | Não                                                              | Não                                                                | Não                                               |
| Auditoria dos workflows                 | zizmor             | Não                                                              | Não                                                                | zizmor                                            |
| Actions fixadas por SHA                 | Sim                | Não                                                              | Não                                                                | Sim                                               |
| Dependabot                              | Sim                | Não                                                              | Não                                                                | Não                                               |
| OpenSSF Scorecard                       | Sim                | Não                                                              | Não                                                                | Não                                               |
| Python no CI                            | 3.12 a 3.15, Linux | 3.10 a 3.14                                                      | 3.11 a 3.15                                                        | 3.11 a 3.15, Linux, macOS e Windows               |
| Documentação em português               | Sim                | Não                                                              | Não                                                                | Não                                               |

_Comparação conferida nos arquivos de cada repositório em novembro de 2026._

Use o copier-uv se o seu pacote precisa de macOS e Windows no CI desde o início, e o cookiecutter-uv se você quer escolher nome e opções na hora de gerar. Use o RepoBlindado se quer a segurança ligada sem escolher nada.

## Escopo e limitações

O RepoBlindado é um ponto de partida. Para cada limite, o que fazer.

- **Repositório privado no plano gratuito tem menos proteção.** CodeQL, revisão de dependências, Scorecard, relato privado, secret scanning, push protection e o ruleset não estão disponíveis. Os workflows pulam a análise em vez de falhar, e lint, tipos, testes, pip-audit, zizmor e Dependabot rodam igual. *No lugar:* torne o repositório público ou use um plano que ofereça esses itens.
- **Nem todo check impede o merge.** Os obrigatórios são os testes no piso e no topo da matriz, `Qualidade (Python 3.12)` e `Qualidade (Python 3.15)`; os outros avisam no pull request. *No lugar:* acrescente os que quiser ao ruleset, em **Settings**.
- **A cópia não recebe as versões seguintes.** O GitHub copia a `main` uma vez, e ela pode estar à frente da última versão. *No lugar:* acompanhe o [CHANGELOG](CHANGELOG.md) e traga a mudança que interessar.
- **O pacote de exemplo é testado só em Linux.** No Windows, o CI testa os dois scripts. *No lugar:* acrescente o sistema à matriz do `ci.yml`.
- **O GitHub desliga workflow agendado depois de 60 dias sem atividade** num repositório público. *No lugar:* mergeie os pull requests do Dependabot, que contam como atividade.

## Desenvolvimento

O Python 3.12 é o piso (o CI testa da 3.12 à 3.15). O portão de qualidade roda antes de cada commit por um hook versionado:

```bash
# Ative o hook de pre-commit uma vez por clone
git config core.hooksPath .githooks

# Lint (o hook e o CI rodam os mesmos quatro passos, nesta ordem)
uv run ruff check .

# Confira a formatação
uv run ruff format --check .

# Confira os tipos (modo estrito)
uv run mypy

# Rode os testes com cobertura
uv run pytest --cov
```

Cada tecnologia da stack, e o motivo da escolha, está em [docs/stack.md](docs/stack.md). Toda funcionalidade nova é especificada em [specs/](specs/) antes de ser construída.

Contribuições são bem-vindas: veja o [CONTRIBUTING.md](CONTRIBUTING.md). Para relatar uma vulnerabilidade no próprio RepoBlindado, use o canal privado descrito no [SECURITY.md](SECURITY.md), nunca uma issue pública.

## Licença

[MIT-0](LICENSE): use, copie e adapte, até em projeto comercial, sem precisar manter o aviso de autoria.
