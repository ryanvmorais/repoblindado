# Changelog

As mudanças relevantes do RepoBlindado ficam registradas aqui. O formato segue o
[Keep a Changelog](https://keepachangelog.com/en/2.0.0/), e as versões seguem o
[Versionamento Semântico](https://semver.org/lang/pt-BR/).

Os marcos `v0.N` são as etapas em que o modelo é construído, cada uma desenhada como uma spec em
[`specs/`](specs/). Nenhum deles é lançado sozinho: a `1.0.0` será o primeiro lançamento e trará os
marcos que vierem antes dela.

## [Unreleased]

### Adicionado

**Portão de qualidade**

- Um pacote de exemplo tipado em `src/`, com testes, para a trilha ter o que conferir desde o
  primeiro commit.
- Ruff (lint e formatação), mypy strict e pytest com cobertura de ramos, configurados no
  `pyproject.toml`, e um hook de pre-commit versionado que roda a mesma sequência do CI.
- Um `uv.lock` que só aceita versões publicadas há mais de 7 dias, contra versão sequestrada logo
  depois de sair.

**CI e trilha de segurança**

- CI com matriz do Python 3.12 ao 3.15, auditoria do lock com pip-audit em todo pull request e
  toda semana, e auditoria dos próprios workflows com o zizmor.
- CodeQL das Actions e do Python, revisão das dependências que um pull request acrescenta e o
  OpenSSF Scorecard; em repositório privado sem GitHub Code Security, as três análises são puladas
  em vez de falhar.
- Dependabot semanal para o `uv` e as Actions, com a mesma espera de 7 dias.
- Toda Action fixada por SHA completo, `permissions:` mínimo, `timeout-minutes:` e `concurrency:`
  em todo workflow.

**Comunidade e documentação**

- Política de segurança com relato privado, código de conduta, guia de contribuição, formulários
  de issue e modelo de pull request.
- README em português e em inglês, com o que o template do GitHub não copia (ruleset, alertas,
  relato privado) e onde ligar cada item nas configurações do repositório novo.
- `docs/stack.md`, com o que cada ferramenta faz e por que está aqui.
