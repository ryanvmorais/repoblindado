# Changelog

As mudanças relevantes do RepoBlindado ficam registradas aqui. O formato segue o
[Keep a Changelog](https://keepachangelog.com/en/2.0.0/), e as versões seguem o
[Versionamento Semântico](https://semver.org/lang/pt-BR/).

Os marcos `v0.N` são as etapas em que o modelo é construído, cada uma desenhada como uma spec em
[`specs/`](specs/). Nenhum deles foi lançado sozinho: `v0.1`, `v0.2` e `v0.3` vieram com a `1.0.0`,
o primeiro lançamento.

## [Unreleased]

### Alterado

- A auditoria do lock (CI e semanal) só reprova com severidade alta, crítica ou desconhecida: o
  `scripts/auditoria_severidade.py` busca a severidade de cada aviso na API do OSV. Baixa e
  moderada saem no log e esperam a atualização normal, em vez de deixar o CI vermelho.
- Os READMEs, reescritos a partir do que pode dar errado num repositório, com a demonstração do
  terminal e do fluxo no GitHub, as opções e os códigos de saída dos dois scripts em tabela e os
  limites de cada camada.
- O contrato de versões saiu do README para o `docs/stability.md`.
- O `scripts/partida.py` apaga da cópia a pasta `docs/images/` e o `docs/stability.md`, que são só
  do modelo.
- O projeto tem marca nova, uma chapa com rebites e visor em verde-oliva, no título dos
  READMEs, na faixa de legenda do GIF e na imagem social.
- As animações dos READMEs ficam na tela o tempo de ler cada passo: o terminal pausa mais antes do
  `configurar.py` e no resumo final, e o GIF do fluxo tem a legenda embaixo, maior e legível no
  celular.

## [1.0.0] - 2026-11-29

Primeiro lançamento.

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
  em todo workflow; fora de pull request, nenhum run da `main` é cancelado por outro no CI e no
  CodeQL.
- O uv do CI é uma versão que a Action fixada já conhece, com checksum, dentro da mesma espera de
  7 dias.
- A revisão de dependências barra a vulnerabilidade em qualquer escopo do grafo, e a guarda de
  visibilidade falha, em vez de pular a análise, quando não reconhece a resposta.

**Configuração do repositório**

- `scripts/configurar.py`, que liga pela API do GitHub o que o template não copia: alertas e
  correções do Dependabot, relato privado, secret scanning e push protection, Actions só por SHA,
  token do Actions só de leitura, merge só por squash e o ruleset da `main` com os checks da
  matriz. Com `--conferir`, só lê e mostra o que diverge; rodar de novo é seguro, e um ruleset que
  já existe nunca é sobrescrito. As correções do Dependabot pausadas pelo GitHub contam como
  desligadas.
- A suíte do script roda também no Windows, num job à parte do CI.

**Partida da cópia**

- `scripts/partida.py`, que prepara num comando o repositório recém-criado: renomeia o pacote de
  exemplo, troca o dono, o nome e o autor, zera a versão, reescreve o README, a política de
  segurança, o guia de contribuição e os formulários para o projeto novo e apaga o que é só do
  modelo. Com `--simular`, só mostra o plano; para gravar, exige a árvore limpa, qualquer que seja
  a configuração do Git de quem roda, e termina com tudo no índice do Git, sem commitar.
- Os dois scripts procuram o `gh` e o `git` só nas pastas absolutas do `PATH`, e uma entrada, um
  arquivo ou uma resposta que não conseguem ler vira uma mensagem de erro, sem traceback.
- Um workflow que faz a partida num checkout do modelo e roda o portão inteiro na cópia
  resultante, e a suíte do script no Windows.

**Comunidade e documentação**

- Política de segurança com relato privado, código de conduta, guia de contribuição, formulários
  de issue e modelo de pull request.
- README em português e em inglês, com o que o template do GitHub não copia (ruleset, alertas,
  relato privado) e onde ligar cada item nas configurações do repositório novo.
- `docs/stack.md`, com o que cada ferramenta faz e por que está aqui.

[Unreleased]: https://github.com/ryanvmorais/repoblindado/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/ryanvmorais/repoblindado/releases/tag/v1.0.0
