---
feature: Script de partida da cópia do modelo
status: concluído
date: 2026-11-29
related:
  - 001-fundacao/requirements.md
  - 002-configuracao-pela-api/requirements.md
origin: conception
---

# 003 — Script de partida da cópia do modelo — Requisitos

## Contexto e problema

Um repositório criado pelo botão "Use this template" nasce com todos os arquivos do modelo, inclusive os que só fazem sentido no próprio RepoBlindado. Hoje o README pede que quem copiou renomeie `src/repoblindado/` e troque `repoblindado` no `pyproject.toml`, no `__init__.py` e nos imports dos testes, à mão, e rode `uv lock` depois ([001](../001-fundacao/requirements.md), Não objetivos).

A troca manual deixa sobras em lugares que não aparecem no passo a passo:

- **O nome do pacote** também está no `[tool.hatch.build.targets.wheel]`, no `known-first-party` do ruff, no `source` da cobertura e no `uv.lock`. Uma sobra no `source` da cobertura não quebra nada, mas a cobertura passa a medir uma pasta que não existe.
- **O dono e o nome do repositório** estão fixos em URLs: os badges do README, as `[project.urls]` do `pyproject.toml`, os formulários de issue, o template de PR e o link do formulário de relato privado do `SECURITY.md`. Um link esquecido manda o relato de vulnerabilidade da cópia para o modelo.
- **O que é só do modelo** continua na cópia: as specs, o `CHANGELOG.md` do modelo, o `CLAUDE.md` que descreve o modelo, o README que apresenta o modelo e compara com outros modelos, a política de segurança cujo escopo é o modelo e o README em inglês, que um teste do modelo mantém em paridade com o português.
- **A versão** continua `1.0.0.dev0`, a do modelo, em vez de a cópia começar a própria ([001](../001-fundacao/design.md), ADR-5).

O resultado comum é uma cópia que passa no portão e ainda se apresenta como o RepoBlindado, ou que perdeu sem perceber a informação de qual versão do modelo veio, e é justamente essa informação que diz se uma correção de segurança publicada depois vale para ela ([SECURITY.md](../../SECURITY.md), "O que recebe correção").

## Objetivos

- Um comando, rodado uma vez no clone da cópia, deixa o repositório com o nome, o dono e o autor da cópia, sem o que é só do modelo, e com a versão inicial dela.
- Um modo de simulação mostra tudo o que mudaria, sem gravar nada.
- A cópia resultante passa no portão de qualidade e no `uv sync --locked` sem nenhum ajuste à mão.
- A cópia guarda de que versão do modelo partiu.
- Nada é gravado se uma entrada for inválida, e o que o script mudou fica todo visível no `git diff`.
- Funciona em Linux, macOS e Windows, sem rede.

## Não objetivos

- **Configurar o repositório no GitHub:** é o `scripts/configurar.py` ([002](../002-configuracao-pela-api/requirements.md)), que continua na cópia.
- Commitar, dar push ou abrir pull request: a pessoa revisa o `git diff` e commita.
- Trazer para uma cópia já iniciada as mudanças que o modelo receber depois (atualização a partir do modelo).
- Traduzir a documentação da cópia ou escolher outro idioma para ela.
- Trocar a licença por outra, mudar a matriz de Python, os workflows ou as ferramentas.
- Escrever o código do projeto da cópia: o pacote de exemplo continua, com o nome novo, como ponto de partida.

## Personas

- **Quem acabou de copiar o modelo:** como dono de um repositório novo, quero trocar o nome e tirar o que é do modelo com um comando, para começar meu código sem caçar `repoblindado` em dez arquivos e sem herdar uma política de segurança que não é minha.
- **Quem desconfia do script:** como dono cuidadoso, quero ver antes tudo o que ele vai mudar e poder desfazer com o Git, para rodar um script que reescreve meu repositório sem medo.
- **Quem contribui com o modelo:** como contribuidor, quero que uma mudança no modelo que deixe o script para trás quebre o CI, para não entregar às cópias um script que esquece um arquivo novo.

## Requisitos funcionais

### Entradas e pré-condições

### RF-01 — Descobrir o nome e o dono da cópia

- **Given** um clone cujo remoto `origin` aponta para um repositório do GitHub
  **When** a pessoa roda o script sem indicar o repositório
  **Then** ele usa o `dono/nome` desse remoto e o mostra antes de qualquer mudança.
- **Given** a opção `--repo dono/nome`
  **When** o script roda
  **Then** ele usa esse repositório, e não o do remoto.
- **Given** o nome do repositório
  **When** o script deriva o nome do pacote
  **Then** o nome de distribuição é o nome do repositório normalizado pela PEP 503 (minúsculas, separadores viram `-`) e o nome de import é o mesmo com `_` no lugar de `-`, a menos que a opção `--pacote` dê outro nome de import.

### RF-02 — Descobrir o autor

- **Given** um `git config user.name` definido
  **When** o script roda sem a opção `--autor`
  **Then** esse nome vira o autor no `pyproject.toml` e o titular do aviso de copyright.
- **Given** a opção `--autor "Nome"`
  **When** o script roda
  **Then** esse nome é usado no lugar do `git config`.

### RF-03 — Validar tudo antes de gravar

- **Given** um nome de import que não é identificador Python válido, que é palavra reservada, que coincide com um módulo da biblioteca-padrão ou que é `repoblindado`
  **When** o script roda, em qualquer modo
  **Then** ele para antes de gravar qualquer arquivo, diz o que está errado e sugere a opção `--pacote`.
- **Given** um remoto que não é do GitHub e nenhuma opção `--repo`, ou um autor que não vem nem do `git config` nem de `--autor`
  **When** o script roda
  **Then** ele para antes de gravar, dizendo qual entrada falta e como informá-la.
- **Given** uma árvore com mudanças não commitadas (arquivo modificado, apagado ou não rastreado fora do `.gitignore`)
  **When** o script roda no modo que grava
  **Then** ele para antes de gravar, explicando que precisa da árvore limpa para que o `git diff` mostre só o que ele mudou.
- **Given** um clone do próprio modelo (o remoto é o repositório do RepoBlindado)
  **When** o script roda no modo que grava, sem `--repo`
  **Then** ele recusa, explicando que a partida é para a cópia.
- **Given** qualquer uma dessas pré-condições falhando
  **When** o script para
  **Then** a saída tem o código de pré-condição, o mesmo do `scripts/configurar.py`.

### RF-04 — Simular sem gravar

- **Given** a opção `--simular`
  **When** o script roda
  **Then** ele faz todas as validações do RF-03 que não dependem da árvore limpa, lista cada arquivo que seria alterado, renomeado, criado ou apagado, e não grava nem apaga nada.
- **Given** uma simulação seguida do modo que grava, com as mesmas entradas
  **When** as duas terminam
  **Then** a lista da simulação é a mesma do que foi feito.

### RF-05 — Rodar uma vez só

- **Given** uma cópia em que a partida já rodou
  **When** a pessoa roda o script de novo, em qualquer modo
  **Then** ele não muda nada e diz que a partida já foi feita.

### O que muda na cópia

### RF-06 — Trocar o nome do pacote

- **Given** a cópia recém-criada
  **When** o script grava
  **Then** `src/repoblindado/` vira `src/<pacote>/`, e o nome de import e o de distribuição são trocados em todo lugar que os cita: o `[project]`, o alvo do wheel, o `known-first-party` do ruff, o `source` da cobertura, o `__init__.py`, os imports dos testes e o `uv.lock`.
- **Given** a cópia depois da partida
  **When** a pessoa roda `uv sync --locked` e o portão de qualidade
  **Then** os dois passam sem nenhum ajuste à mão.

### RF-07 — Trocar o dono, o nome do repositório e o autor

- **Given** a cópia recém-criada
  **When** o script grava
  **Then** toda URL que aponta para o repositório do modelo (badges, `[project.urls]`, formulários de issue, template de PR) passa a apontar para o `dono/nome` da cópia, e o autor do `pyproject.toml` e o titular do copyright do `LICENSE` passam a ser o autor do RF-02, com o ano corrente.
- **Given** os arquivos que ficam na cópia
  **When** a partida termina
  **Then** nenhum deles se apresenta como o RepoBlindado nem como repositório-modelo; o nome do modelo aparece só na linha de origem do RF-10 e onde a cópia credita o modelo de que herdou a stack.

### RF-08 — Zerar a versão

- **Given** a cópia recém-criada
  **When** o script grava
  **Then** a versão do `pyproject.toml` passa a ser `0.1.0`, e o `__version__` do pacote a acompanha pelo metadado instalado.

### RF-09 — Tirar o que é só do modelo

- **Given** a cópia recém-criada
  **When** o script grava
  **Then** são apagados o `CLAUDE.md`, a pasta `specs/`, o `CHANGELOG.md`, o `README.en.md`, a pasta `docs/images/`, o `docs/stability.md`, o `tests/test_readmes.py`, o próprio script de partida e a suíte dele, e cada workflow ou configuração que citava um arquivo apagado deixa de citá-lo.
- **Given** a cópia depois da partida
  **When** o CI roda nela
  **Then** nenhum job procura um arquivo que a partida apagou.

### RF-10 — Escrever o README e a política de segurança da cópia

- **Given** a cópia recém-criada
  **When** o script grava
  **Then** o `README.md` passa a apresentar a cópia: o nome dela, a descrição dada por `--descricao` (ou um aviso, listado no relatório final, de que falta escrevê-la), como preparar o ambiente, o portão de qualidade, como ligar a configuração do GitHub com o `scripts/configurar.py` e uma linha de origem com a versão do modelo de que a cópia partiu e o link para o `CHANGELOG.md` do modelo.
- **Given** a cópia recém-criada
  **When** o script grava
  **Then** o `SECURITY.md` passa a ser uma política da cópia: o que recebe correção, como relatar em privado (com o link do formulário de relato privado da própria cópia) e o prazo de resposta, sem o escopo de repositório-modelo.

### RF-11 — Relatar o que foi feito e o que falta

- **Given** uma partida que terminou
  **When** o script sai
  **Then** ele lista o que mudou, com saída zero, e os próximos passos: revisar o `git diff`, rodar o portão, commitar e rodar o `scripts/configurar.py`.
- **Given** um erro de gravação no meio da partida (permissão, disco)
  **When** o script para
  **Then** a saída é diferente de zero e a mensagem diz como voltar ao estado anterior com o Git.

### Documentação

### RF-12 — Documentar a partida

- **Given** o README nos dois idiomas
  **When** alguém chega a "Como usar"
  **Then** o passo de troca manual do nome dá lugar ao comando da partida, com a simulação antes e as opções `--repo`, `--pacote`, `--autor` e `--descricao`.
- **Given** o `SECURITY.md` e o `CLAUDE.md` do modelo
  **When** alguém procura o escopo ou a arquitetura
  **Then** o script de partida aparece no escopo do `SECURITY.md` e na árvore do `CLAUDE.md`.

### Testes

### RF-13 — Cobrir o script com uma suíte offline

- **Given** a suíte de testes do modelo
  **When** ela roda
  **Then** o script roda sobre uma cópia da árvore do modelo numa pasta temporária, sem rede e sem o Git do repositório real, e estão cobertos: cada pré-condição do RF-03; a simulação sem gravação (com o controle positivo de que a lista não veio vazia); a igualdade entre a simulação e o que foi feito; a segunda execução sem mudança; e a árvore resultante sem `repoblindado` nem URL do modelo fora da linha de origem.
- **Given** um arquivo versionado novo no modelo que cita `repoblindado` ou a URL do modelo
  **When** a suíte roda e o script não o trata
  **Then** um teste falha, apontando o arquivo.

### RF-14 — Conferir a cópia resultante no CI do modelo

- **Given** um pull request no modelo
  **When** o CI roda
  **Then** um job faz a partida sobre um checkout do modelo e roda, na árvore resultante, o `uv sync --locked` e o portão de qualidade inteiro; o job falha se qualquer um falhar.
- **Given** a suíte do script de partida
  **When** o CI roda
  **Then** ela roda também no Windows, no job `Partida (Windows)` do `partida.yml` (ADR-7).

## Requisitos não funcionais

### RNF-01 — Só a biblioteca-padrão, sem rede

O script é Python só com a biblioteca-padrão, rodado por `uv run` ([001](../001-fundacao/design.md), ADR-3). Ele não acessa a rede nem o `gh`: tudo o que precisa vem da árvore, do `git` e das opções.

### RNF-02 — Linux, macOS e Windows

O script roda nos três sistemas, com o Python do piso do projeto (3.12) em diante, e preserva a terminação de linha que o `.gitattributes` define para cada arquivo que reescreve.

### RNF-03 — Nada fora da árvore do repositório

O script só lê e grava dentro da raiz do repositório em que roda, nunca segue um link simbólico para fora dela e nunca apaga um arquivo que não esteja na lista do RF-09.

### RNF-04 — Mensagens em português

O relatório, as mensagens de erro e a ajuda (`--help`) são em português, como o resto do produto.

## Perguntas em aberto

Nenhuma.

## Decisões resolvidas

1. A partida apaga o `CLAUDE.md`, a pasta `specs/` e o `CHANGELOG.md` do modelo, e zera a versão para `0.1.0` (decisão de projeto da concepção, 2026-11-29).
2. O `scripts/configurar.py` fica na cópia ([002](../002-configuracao-pela-api/requirements.md), Decisão resolvida 5).
3. O script não pergunta nada durante a execução: as entradas vêm do Git e das opções, para que rode igual no terminal e no CI.
4. O script não commita: a árvore limpa antes e o `git diff` depois são a revisão e o desfazer.
5. A cópia mantém o `LICENSE` MIT-0, com o titular e o ano trocados (RF-07); o relatório final diz qual é a licença e que escolher outra é da pessoa.
6. A cópia fica só com o `README.md` em português: o `README.en.md` e o `tests/test_readmes.py` saem na partida.
7. A cópia mantém o `tests/test_configurar.py` e o job `Scripts (Windows)`, porque o teste que amarra os checks obrigatórios à matriz do `ci.yml` continua valendo numa cópia que mude a matriz; dos testes dos scripts, só a suíte do script de partida sai. Isso estreita a decisão de projeto da concepção, que apagava também os testes dos scripts.
