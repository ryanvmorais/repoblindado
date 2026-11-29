---
feature: Configuração do repositório copiado pela API do GitHub
status: em andamento
date: 2026-11-29
related:
  - 001-fundacao/requirements.md
origin: conception
---

# 002 — Configuração do repositório copiado pela API do GitHub — Requisitos

## Contexto e problema

O template do GitHub copia só os **arquivos** do modelo. A configuração do repositório (alertas e correções do Dependabot, relato privado de vulnerabilidade, secret scanning com push protection, Actions só por SHA completo, token do Actions só de leitura, o modo de merge e o ruleset da branch principal) não vem junto. Hoje o README lista cada item e o caminho em **Settings**, e quem copia liga um por um, à mão.

São sete telas diferentes, com nomes que mudam de tempos em tempos, e nenhuma avisa quando um item ficou de fora. O caso mais comum é a cópia que fica com os workflows de segurança e sem a proteção da `main`, ou com o token do Actions com escrita, e o dono acredita estar protegido. O ruleset pede ainda os nomes exatos dos checks da matriz, que precisam bater com os jobs do `ci.yml`.

A API REST do GitHub cobre todos esses itens, e o `gh` (GitHub CLI) já autentica quem vai usá-la. Duas restrições da plataforma moldam a solução:

- Parte dos itens depende do plano e da visibilidade: em repositório privado no plano gratuito, a plataforma não oferece alguns deles (o ruleset, por exemplo, não é aplicado; [001](../001-fundacao/requirements.md), Contexto).
- Mudar a configuração do repositório pede permissão de administração nele.

## Objetivos

- Um comando, rodado no clone da cópia, deixa o repositório com a mesma configuração do modelo, menos o bypass do ruleset.
- Um segundo modo só confere: lê a configuração, mostra o que diverge e não grava nada.
- Rodar de novo é seguro: o que já está certo fica como está, e nada é duplicado.
- O que a plataforma não oferece no plano ou na visibilidade da cópia é relatado como indisponível, sem derrubar o resto.
- Funciona em Linux, macOS e Windows.

## Não objetivos

- **Trocar o nome do pacote e do dono na cópia:** é a spec 003.
- Criar o repositório: a cópia nasce pelo botão "Use this template".
- Configuração de organização, de conta ou de outros repositórios.
- Recursos pagos (GitHub Advanced Security em repositório privado) e o "default setup" do CodeQL: o modelo usa o CodeQL como workflow ([001](../001-fundacao/design.md), ADR-9).
- Ambientes, segredos, variáveis do Actions, webhooks, descrição, topics e imagem de prévia social.
- Desfazer a configuração ou enfraquecer um item que a pessoa endureceu além do modelo.

## Personas

- **Quem acabou de copiar o modelo:** como dono de um repositório novo, quero ligar toda a configuração de segurança com um comando, para não depender de achar sete telas e não esquecer nenhuma.
- **Quem mantém uma cópia:** como dono de uma cópia em uso, quero conferir se a configuração ainda está como o modelo prevê, sem risco de o script mudar algo, para descobrir um item que alguém desligou.
- **Quem contribui com o modelo:** como contribuidor, quero que o script e o `ci.yml` não possam divergir sem um teste falhar, para não entregar às cópias um ruleset que espera um check que não existe.

## Requisitos funcionais

### Execução

### RF-01 — Descobrir o repositório e conferir as pré-condições antes de gravar

- **Given** um clone cujo remoto aponta para a cópia no GitHub, com o `gh` instalado e autenticado
  **When** a pessoa roda o script sem indicar o repositório
  **Then** ele usa o repositório desse clone e mostra o `dono/nome` antes de qualquer mudança.
- **Given** a opção `--repo dono/nome`
  **When** o script roda
  **Then** ele usa esse repositório, e não o do clone.
- **Given** o `gh` ausente, sem login, um repositório que não existe ou uma conta sem permissão de administração nele
  **When** o script roda, em qualquer modo
  **Then** ele para antes de gravar qualquer item, com uma mensagem que diz o que falta, e sai com o código de pré-condição.

### RF-02 — Aplicar a configuração e relatar cada item

- **Given** um repositório que acabou de ser copiado do modelo
  **When** a pessoa roda o script no modo padrão
  **Then** cada item dos RF-04 a RF-08 é lido, aplicado se estiver diferente e relatado numa linha com um destes estados: `já estava`, `aplicado`, `indisponível` (com o motivo) ou `falhou` (com a mensagem da API).
- **Given** um item que falha no meio da execução
  **When** o script segue
  **Then** os demais itens ainda são tentados, o relatório mostra todos, e a saída é diferente de zero.
- **Given** todos os itens em `já estava`, `aplicado` ou `indisponível`
  **When** o script termina
  **Then** a saída é zero.

### RF-03 — Conferir sem gravar

- **Given** a opção `--conferir`
  **When** o script roda
  **Then** ele só faz leituras na API, relata cada item como `ok`, `diverge` (com o valor atual e o esperado) ou `indisponível`, e não grava nada.
- **Given** ao menos um item em `diverge`
  **When** a conferência termina
  **Then** a saída é diferente de zero; sem divergência, é zero.
- **Given** um repositório configurado pelo modo padrão
  **When** a pessoa roda `--conferir` logo depois
  **Then** nenhum item sai em `diverge`.

### O que é configurado

### RF-04 — Ligar os alertas e as correções de segurança do Dependabot

- **Given** um repositório com os alertas ou as correções automáticas de segurança do Dependabot desligados
  **When** o script aplica
  **Then** os dois ficam ligados.

### RF-05 — Ligar o relato privado de vulnerabilidade e o secret scanning

- **Given** um repositório público sem o relato privado de vulnerabilidade, o secret scanning ou o push protection
  **When** o script aplica
  **Then** os três ficam ligados.
- **Given** um repositório em que a plataforma não oferece um desses itens no plano ou na visibilidade dele
  **When** o script aplica ou confere
  **Then** o item sai como `indisponível`, com o motivo, e a saída não fica diferente de zero por causa dele.

### RF-06 — Endurecer o GitHub Actions do repositório

- **Given** um repositório que aceita Actions fixadas por tag, ou cujo token padrão do Actions tem escrita ou pode aprovar pull request
  **When** o script aplica
  **Then** passa a exigir Actions fixadas por SHA completo, o token padrão fica só de leitura e não aprova pull request.
- **Given** uma lista de Actions permitidas definida pela pessoa, ou o Actions desligado no repositório
  **When** o script aplica
  **Then** essas escolhas ficam como estavam; só a exigência de SHA muda.

### RF-07 — Deixar o merge só por squash

- **Given** um repositório que aceita merge commit ou rebase, ou que mantém a branch depois do merge
  **When** o script aplica
  **Then** o único modo de merge de pull request é o squash, e a branch do pull request é apagada depois do merge.

### RF-08 — Proteger a branch principal com um ruleset

- **Given** um repositório sem ruleset de nome `proteger-main`
  **When** o script aplica
  **Then** ele cria um ruleset ativo com esse nome, sobre a branch principal, que bloqueia a exclusão da branch e o push forçado, exige histórico linear, exige pull request (sem número mínimo de aprovações) e exige os checks `Qualidade (Python 3.12)` e `Qualidade (Python 3.15)`, sem ninguém com permissão de passar por cima das regras.
- **Given** um repositório que ainda não rodou o CI
  **When** o ruleset é criado
  **Then** os checks obrigatórios já entram com os nomes dos jobs da matriz, sem esperar o primeiro run.
- **Given** um ruleset `proteger-main` que já tem exatamente esse conteúdo
  **When** o script aplica de novo
  **Then** o item sai como `já estava`, e nenhum ruleset novo é criado.
- **Given** um ruleset `proteger-main` com conteúdo diferente do esperado
  **When** o script aplica
  **Then** ele não altera esse ruleset, relata o item como `diverge` com as diferenças, e a saída é diferente de zero.
- **Given** outros rulesets no repositório, com outros nomes
  **When** o script aplica
  **Then** eles não são lidos para decidir nada nem alterados.

### Documentação

### RF-09 — Documentar o uso do script

- **Given** o README nos dois idiomas
  **When** alguém chega à seção sobre o que o template não copia
  **Then** encontra o comando que aplica, o que confere, a pré-condição de permissão e o que fica `indisponível` em repositório privado, com a tabela de itens mantida para quem prefere ligar à mão.
- **Given** o `SECURITY.md` e o `CLAUDE.md`
  **When** alguém procura o escopo ou a arquitetura
  **Then** o script aparece no escopo do `SECURITY.md` e na árvore do `CLAUDE.md`.

### Testes

### RF-10 — Cobrir o script com uma suíte offline

- **Given** a suíte de testes
  **When** ela roda
  **Then** nenhum teste chama o GitHub de verdade nem o `gh` real, e estão cobertos: cada pré-condição do RF-01; a primeira aplicação, a segunda (tudo `já estava`) e a conferência logo depois; a falha de um item sem interromper os outros; o item `indisponível`; o ruleset existente igual e diferente; e o modo `--conferir` sem nenhuma gravação.
- **Given** os checks obrigatórios do RF-08
  **When** a suíte roda
  **Then** um teste confere que os nomes correspondem ao primeiro e ao último Python da matriz do `ci.yml`, com o nome do job lido do próprio workflow.
- **Given** um teste negativo ("o modo `--conferir` não grava")
  **When** ele roda
  **Then** tem um controle positivo que prova que as leituras aconteceram.

## Requisitos não funcionais

### RNF-01 — Só a biblioteca-padrão

O script é Python só com a biblioteca-padrão, rodado por `uv run`, e fala com a API exclusivamente pelo `gh` ([001](../001-fundacao/design.md), ADR-3). Ele não acrescenta dependência ao `pyproject.toml` nem ao `uv.lock`.

### RNF-02 — Linux, macOS e Windows

O script roda nos três sistemas, com o Python do piso do projeto (3.12) em diante. A suíte do script roda no CI do modelo em Linux e em Windows.

### RNF-03 — Nenhuma credencial exposta

O script nunca lê, recebe, imprime nem grava o token: a autenticação é a do `gh`. A saída e as mensagens de erro não reproduzem cabeçalhos de autenticação.

### RNF-04 — Nenhuma espera sem fim

Toda chamada ao `gh` tem tempo-limite; uma chamada que passa dele vira `falhou` naquele item (ou erro de pré-condição, se for numa delas), e o script não fica parado.

### RNF-05 — Mensagens em português

O relatório, as mensagens de erro e a ajuda (`--help`) são em português, como o resto do produto.

## Perguntas em aberto

Nenhuma.

## Decisões resolvidas

1. O script tem dois modos: o padrão aplica, e `--conferir` só lê.
2. A cópia recebe a mesma configuração do modelo, incluindo o merge só por squash e a branch apagada depois do merge.
3. O ruleset da cópia não tem bypass: ninguém mergeia com check vermelho. Quem administra o repositório ainda pode editar o ruleset numa emergência.
4. O script cria o ruleset `proteger-main` e nunca sobrescreve um que já existe com outro conteúdo: uma diferença pode ser um endurecimento feito pela pessoa (aprovações obrigatórias, mais checks), e sobrescrever o desfaria.
5. O script fica na cópia, para a conferência valer depois da primeira configuração; o que a spec 003 apaga é decidido nela.
