---
feature: Fundação do repositório-modelo
status: em andamento
date: 2026-11-29
related: []
origin: conception
---

# 001 — Fundação do repositório-modelo — Requisitos

## Contexto e problema

Começar um projeto Python público com a trilha de segurança ligada pede uma dúzia de peças que quase ninguém monta no primeiro dia: o portão local de lint, tipos e testes, o CI com matriz de Python, a auditoria das dependências, a análise de código, a revisão de dependências em pull request, a auditoria dos próprios workflows, as Actions fixadas por SHA, o Dependabot e a proteção da branch principal. Sem um ponto de partida, cada projeto monta uma parte, em momentos diferentes, e o que fica de fora costuma ser justamente a segurança.

Os modelos de projeto Python com `uv` mais usados (cookiecutter-uv, python-blueprint, copier-uv) entregam o empacotamento e o CI de qualidade, mas pouco ou nada da trilha de segurança: em 2026-11-29, nenhum deles trazia CodeQL, Dependabot, revisão de dependências nem Scorecard no projeto gerado, e nenhum tinha documentação em português.

Três fatos da plataforma moldam a solução:

- O template do GitHub copia só **arquivos**, uma vez. Ruleset, alertas do Dependabot, relato privado de vulnerabilidade, `sha_pinning_required` e as permissões do Actions não vêm na cópia.
- Em repositório **privado** no plano gratuito, CodeQL, revisão de dependências e Scorecard não estão disponíveis, e o ruleset não é aplicado.
- Em repositório **público**, o GitHub desliga um workflow agendado depois de 60 dias sem atividade no repositório.

## Objetivos

- Um repositório-modelo que, copiado pelo botão "Use this template", já tem o portão local e o CI com a mesma sequência.
- A trilha de segurança completa nos workflows, funcionando em repositório público e sem quebrar em privado.
- Configuração de cadeia de suprimentos endurecida desde o primeiro commit: pins por SHA, permissões mínimas e espera de 7 dias para versão nova.
- Arquivos de comunidade e documentação em português, com o README também em inglês.
- O próprio repositório do modelo protegido como se espera das cópias.

## Não objetivos

- **Configurar pela API o repositório copiado:** é a spec 002. Aqui a documentação diz onde ligar cada item.
- **Trocar o nome do pacote e do dono na cópia:** é a spec 003. Aqui a troca é manual e documentada.
- Gerador de projeto (cookiecutter, copier) e perguntas na criação.
- Publicação no PyPI e imagem Docker.
- CI em Windows e macOS para o pacote de exemplo.
- Framework `pre-commit`, nox, tox, mkdocs e Sphinx.
- Varredura de segredos no CI (gitleaks): o secret scanning e o push protection do GitHub cobrem o push.

## Personas

- **Quem começa um projeto:** como dev Python, quero criar um repositório já com qualidade e segurança no CI, para não montar cada peça à mão nem descobrir depois o que faltou.
- **Quem mantém uma cópia:** como dono de um repositório criado a partir do modelo, quero saber o que veio, o que não veio e como ligar o que falta, para não achar que estou protegido quando não estou.
- **Quem contribui com o modelo:** como contribuidor, quero regras claras para mudar um workflow, para que uma mudança no modelo não enfraqueça todas as cópias.

## Requisitos funcionais

### RF-01 — Rodar o portão de qualidade antes de cada commit

- **Given** um clone com o hook ligado (`git config core.hooksPath .githooks`)
  **When** a pessoa faz um commit
  **Then** rodam, nesta ordem, `ruff check`, `ruff format --check`, `mypy` e `pytest --cov`, e o primeiro passo que falhar aborta o commit.
- **Given** um arquivo fora da formatação
  **When** o hook roda
  **Then** ele aponta o arquivo e não o altera.

### RF-02 — Reproduzir o ambiente a partir do lock

- **Given** um clone novo com o `uv` instalado
  **When** a pessoa roda `uv sync`
  **Then** o ambiente sai do `uv.lock`, com as ferramentas do grupo `dev`.
- **Given** um `uv.lock` que não bate com o `pyproject.toml`
  **When** o CI instala com `uv sync --locked`
  **Then** o job falha antes de rodar qualquer verificação.
- **Given** uma versão publicada há menos de 7 dias
  **When** alguém roda `uv lock`
  **Then** essa versão não entra no lock.

### RF-03 — Trazer um pacote de exemplo que exercite a trilha

- **Given** o modelo recém-copiado
  **When** o portão roda
  **Then** há código tipado, com docstring e um erro explícito para entrada inválida, coberto por testes, para cada verificação ter o que conferir.

### RF-04 — Rodar o portão no CI em todo Python suportado

- **Given** um pull request, um push na `main` ou um disparo manual
  **When** o workflow de CI roda
  **Then** o job de qualidade executa a mesma sequência do RF-01 em cada Python da 3.12 à 3.15, e cada versão é um check separado.

### RF-05 — Auditar as dependências travadas

- **Given** um pull request, um push na `main` ou a execução semanal
  **When** a auditoria roda
  **Then** o `uv.lock` inteiro (runtime e grupos de desenvolvimento) é conferido contra as vulnerabilidades conhecidas, e uma vulnerabilidade encontrada deixa o run vermelho.

### RF-06 — Auditar os próprios workflows

- **Given** um pull request ou um push na `main`
  **When** o CI roda
  **Then** o zizmor confere `.github/workflows/` (pins, permissões, injeção de expressão), e um achado deixa o job vermelho.

### RF-07 — Analisar o código com CodeQL

- **Given** um pull request para a `main`, um push na `main` ou a execução semanal, num repositório onde o code scanning está disponível
  **When** o CodeQL roda
  **Then** o código Python e os workflows são analisados, cada um na própria categoria, e os alertas vão para a aba de segurança.

### RF-08 — Revisar as dependências que o pull request acrescenta

- **Given** um pull request que acrescenta ou sobe uma dependência com vulnerabilidade alta ou crítica
  **When** a revisão de dependências roda
  **Then** o check falha.
- **Given** uma vulnerabilidade publicada depois de o pull request abrir
  **When** o pull request que a corrige é aberto
  **Then** ele não fica travado por esse check, que não é obrigatório na `main`.

### RF-09 — Medir as práticas com o OpenSSF Scorecard

- **Given** um push na `main`, uma mudança de regra de proteção ou a execução semanal, num repositório público
  **When** o Scorecard roda
  **Then** o resultado é publicado em scorecard.dev e os achados vão para a aba de segurança.

### RF-10 — Pular, sem falhar, a análise que a plataforma não oferece

- **Given** um repositório privado sem GitHub Code Security
  **When** o CodeQL, a revisão de dependências ou o Scorecard dispara
  **Then** um job inicial descobre a visibilidade, a análise é pulada e o run não fica vermelho.
- **Given** um repositório público
  **When** os mesmos workflows disparam, inclusive pelo agendamento
  **Then** a análise roda.

### RF-11 — Manter dependências e Actions em dia

- **Given** o Dependabot ligado
  **When** chega a execução semanal
  **Then** ele abre pull requests para os pacotes do `uv.lock` e para as Actions, com minor e patch agrupados e sem versão publicada há menos de 7 dias, e as Actions sobem de SHA com o comentário de versão junto.

### RF-12 — Proteger a `main` do próprio modelo

- **Given** o repositório público do modelo
  **When** alguém tenta mudar a `main`
  **Then** só entra por pull request com histórico linear, com os checks `Qualidade (Python 3.12)` e `Qualidade (Python 3.15)` verdes, sem push forçado nem exclusão da branch.
- **Given** o mesmo repositório
  **When** se confere a configuração
  **Then** estão ligados o relato privado de vulnerabilidade, os alertas e correções do Dependabot, o secret scanning com push protection, a exigência de Actions por SHA completo e o token do Actions só de leitura, sem aprovar pull request.

### RF-13 — Oferecer os arquivos de comunidade

- **Given** uma pessoa que quer relatar, propor ou contribuir
  **When** ela abre o repositório
  **Then** encontra o `SECURITY.md` (versões suportadas, relato privado, prazo de resposta, divulgação e escopo), o Código de Conduta, o `CONTRIBUTING.md` (com as regras para mudar um workflow), os formulários de bug e de ideia, sem issue em branco, e o template de pull request.

### RF-14 — Documentar o uso nos dois idiomas

- **Given** o README em português
  **When** alguém o lê
  **Then** encontra como usar o modelo, o que cada camada confere e quando roda, o que o template não copia (com onde ligar cada item), o limite em repositório privado, a comparação com outros modelos com a data da conferência e o portão de desenvolvimento.
- **Given** o `README.en.md`
  **When** comparado ao `README.md`
  **Then** tem os mesmos títulos na mesma ordem, as mesmas tabelas do mesmo tamanho e o link de troca de idioma.

### RF-15 — Explicar a stack e orientar quem edita

- **Given** quem chega ao código
  **When** procura o porquê de uma ferramenta ou as regras do repositório
  **Then** encontra o `docs/stack.md` (o que cada peça faz, por que foi escolhida, o que ficou de fora) e o `CLAUDE.md` (comandos, arquitetura e o que não pode regredir).

### RF-16 — Manter uma suíte offline que guarde a fundação

- **Given** a suíte de testes
  **When** ela roda
  **Then** nenhum teste fala com a rede nem espera de verdade, um aviso vira falha, e estão cobertos o pacote de exemplo e a paridade dos READMEs (títulos, tabelas, link de troca e links relativos que apontam para arquivos existentes).
- **Given** um teste novo ou mudado
  **When** ele entra no repositório
  **Then** ele foi visto falhando uma vez, com a linha que protege sabotada, e o pull request diz o que foi sabotado.

### RF-17 — Exercitar o caminho privado da guarda de visibilidade

- **Given** a guarda do RF-10
  **When** a fundação é concluída
  **Then** o caminho de repositório privado (análise pulada) foi exercitado ao menos uma vez, e não só o caminho público.

## Requisitos não funcionais

### RNF-01 — Cadeia de suprimentos dos workflows

Todo `uses:` é fixado por SHA completo com a versão num comentário; o `permissions:` do topo de cada workflow é vazio ou só de leitura, e cada job declara só o que usa; todo job tem `timeout-minutes:` e todo workflow tem `concurrency:`; o runner é `ubuntu-26.04`, nunca `ubuntu-latest`; nenhum workflow usa segredo além do token que o GitHub dá a cada run; texto controlado por terceiros chega aos passos `run:` só por variável de ambiente. O zizmor do RF-06 passa sem achado.

### RNF-02 — Espera de 7 dias para versão nova

Uma versão publicada há menos de 7 dias não entra pelo `uv lock` (`[tool.uv] exclude-newer`), pelas ferramentas que o CI roda com `uvx` (`--exclude-newer`) nem pelo Dependabot (`cooldown`). Correção de segurança entra pelos alertas do Dependabot ou por exceção explícita por pacote.

### RNF-03 — Piso de Python

O modelo suporta da 3.12 à 3.15. O `requires-python`, o `target-version` do ruff e o `python_version` do mypy apontam para o piso, 3.12, e os classifiers listam cada versão testada.

### RNF-04 — Custo zero em repositório público

Tudo o que a trilha usa é gratuito em repositório público: GitHub Actions, CodeQL, revisão de dependências, Dependabot, Scorecard e as ferramentas de código aberto.

### RNF-05 — Arquivos genéricos

Nenhum arquivo versionado traz instrução que só o mantenedor do modelo consiga executar, nem dado pessoal além dos metadados de autoria e dos endereços do repositório. O que é específico do modelo e precisa mudar na cópia (nome do pacote, dono, URLs) fica concentrado em poucos arquivos, listados no README.

### RNF-06 — Licença permissiva sem atribuição

O modelo é licenciado como MIT-0, com identificador SPDX no `pyproject.toml`: quem copia não precisa manter o aviso de autoria.

## Perguntas em aberto

Nenhuma.

## Decisões resolvidas

1. O modelo é um template do GitHub, copiado pelo botão "Use this template", sem gerador de projeto.
2. Licença MIT-0.
3. `README.md` em português e `README.en.md` como tradução fiel; o resto da documentação em português.
4. Matriz de Python da 3.12, o piso, à 3.15, a estável mais nova; CI só em Linux.
5. O primeiro lançamento é a `1.0.0`; antes dele, o histórico se marca por marcos `v0.N`, e esta spec é o `v0.1`.
6. A configuração do repositório copiado (spec 002) e a troca de nome (spec 003) ficam fora desta spec, cada uma com a própria.
