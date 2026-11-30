---
feature: Script de partida da cópia do modelo
status: concluído
date: 2026-11-29
related:
  - 003-script-de-partida/requirements.md
  - 001-fundacao/design.md
  - 002-configuracao-pela-api/design.md
origin: conception
---

# 003 — Script de partida da cópia do modelo — Design

## Visão geral da abordagem

Um script, `scripts/partida.py`, em Python só com a biblioteca-padrão, rodado por `uv run` (RNF-01). Ele trabalha em duas fases. A primeira **monta um plano** em memória: descobre e valida as entradas, lê cada arquivo que vai mudar, calcula o conteúdo novo e a lista de renomeações e exclusões, e procura no resultado as menções ao modelo que sobraram. Nada é gravado nessa fase, e qualquer erro encerra com o código `2` (RF-03). A segunda **executa o plano**, na ordem: grava os arquivos, renomeia o pacote, apaga o que é só do modelo e põe tudo no índice do Git com `git add -A`. O `--simular` para depois da primeira fase e imprime o mesmo plano que a segunda executaria (RF-04, ADR-1).

O que muda na cópia segue duas formas, conforme o arquivo (ADR-2). Os arquivos cujo propósito é outro na cópia (o README, a política de segurança, o guia de contribuição e os formulários de issue e de PR) são **reescritos inteiros** a partir de modelos guardados em `scripts/arquivos-da-copia/`. Os arquivos que servem igual às duas (o `pyproject.toml`, o pacote, os testes, o `uv.lock`, o `LICENSE` e o `docs/stack.md`) recebem **trocas pontuais**, cada uma com o texto exato e o número de ocorrências esperado; se o modelo mudou e uma troca não acha o que esperava, o plano falha antes de gravar (ADR-3). Tudo o que é só da partida (o script, os modelos, a suíte e o workflow dela) mora em lugares que a própria partida apaga (ADR-7).

## Layout de módulos e componentes

```text
scripts/partida.py                       novo: o script (CLI, entradas, plano, execução, relatório)
scripts/arquivos-da-copia/               novo: os arquivos que a cópia recebe inteiros (ADR-2)
  README.md
  SECURITY.md
  CONTRIBUTING.md
  .github/pull_request_template.md
  .github/ISSUE_TEMPLATE/bug_report.yml
  .github/ISSUE_TEMPLATE/feature_request.yml
tests/test_partida.py                    novo: a suíte do script, sobre uma cópia da árvore (ADR-9)
.github/workflows/partida.yml            novo: partida de ponta a ponta e a suíte no Windows (ADR-7)
pyproject.toml                           muda: `partida` no known-first-party
README.md, README.en.md                  mudam: "Como usar" com o comando da partida (RF-12)
SECURITY.md                              muda: o script de partida entra no escopo (RF-12)
CLAUDE.md                                muda: comandos, árvore e "Não regredir" (RF-12)
CONTRIBUTING.md                          muda: arquivo novo que cita o modelo precisa da partida
docs/stack.md                            muda: duas frases neutras e as peças da partida
CHANGELOG.md                             muda: a partida em [Unreleased]
```

## Modelo de dados

O script não guarda nada fora da árvore. Os tipos internos:

| Tipo        | Campos                                                                                                       | Uso                                                        |
| ----------- | ------------------------------------------------------------------------------------------------------------ | ---------------------------------------------------------- |
| `Entradas`  | `dono`, `nome`, `distribuicao`, `pacote`, `autor`, `descricao: str \| None`, `ano: int`, `versao_modelo`     | o que a cópia vai ser; validado antes de montar o plano    |
| `Troca`     | `arquivo: str`, `antes: str \| re.Pattern[str]`, `depois: str`, `vezes: int \| None`                         | uma troca pontual; `vezes=None` aceita uma ou mais         |
| `Acao`      | enum: `REESCREVER`, `ALTERAR`, `RENOMEAR`, `APAGAR`                                                          | o verbo de cada linha do plano                             |
| `Operacao`  | `acao: Acao`, `caminho: str`, `destino: str \| None`, `conteudo: str \| None`                                | um passo do plano; `conteudo` só em `REESCREVER`/`ALTERAR` |
| `Sobra`     | `arquivo: str`, `linha: int`, `trecho: str`                                                                  | menção ao modelo que a partida não tratou (ADR-4)          |
| `Plano`     | `entradas: Entradas`, `operacoes: list[Operacao]`, `sobras: list[Sobra]`, `pendencias: list[str]`             | o resultado da primeira fase; o `--simular` o imprime      |

Os caminhos são sempre relativos à raiz, com `/`, e só viram `Path` na execução (RNF-02, RNF-03).

## Componentes

### CLI

`argparse` com `--simular`, `--repo DONO/NOME`, `--pacote NOME`, `--autor NOME` e `--descricao TEXTO`, e a ajuda em português (RNF-04). Códigos de saída, os mesmos do `scripts/configurar.py` no que coincidem: `0` partida feita, simulada ou já feita antes; `1` erro de gravação na segunda fase; `2` entrada inválida, pré-condição ou troca que não bateu, sempre sem nada gravado. O `sys.stdout` é reconfigurado com `errors="replace"`, como no `configurar.py` (RNF-02). A raiz é `Path(__file__).resolve().parents[1]`, conferida contra `git rev-parse --show-toplevel`.

### `Git`, o ponto único de chamada

`Git.rodar(*argumentos) -> str` chama `git -C <raiz> ...` por `subprocess.run` (lista, sem shell, `encoding="utf-8"`, `timeout=30`). `TimeoutExpired` ou `git` ausente viram erro de pré-condição. Como o `Gh` da 002, recebe no construtor a função que executa o processo, para a suíte simular o tempo-limite (ADR-9). Os usos: `remote get-url origin`, `config user.name`, `status --porcelain`, `rev-parse --show-toplevel` e, na execução, `add -A`.

### Entradas

Em ordem, cada uma com a mensagem do que falta (RF-01 a RF-03):

1. **Partida já feita** (RF-05): se o `name` do `[project]` não é `repoblindado` e `src/repoblindado/` não existe, o script diz que a partida já foi feita e sai `0`, sem montar plano. Se só uma das duas coisas mudou, sai `2`: a partida ficou pela metade, e a mensagem mostra como voltar com o Git.
2. **Repositório:** o `--repo`, ou o remoto `origin`, aceito nas formas `https://github.com/dono/nome[.git]`, `git@github.com:dono/nome[.git]` e `ssh://git@github.com/dono/nome[.git]`. O dono aceita `[A-Za-z0-9-]`, e o nome `[A-Za-z0-9._-]`.
3. **Nomes:** `distribuicao` é o nome normalizado pela PEP 503 (`re.sub(r"[-_.]+", "-", nome).lower()`); `pacote` é o `--pacote` ou a `distribuicao` com `_`. O pacote precisa casar `[a-z_][a-z0-9_]*` e não pode ser palavra reservada (`keyword`), módulo da biblioteca-padrão (`sys.stdlib_module_names`), `repoblindado`, `configurar` nem `tests` (os dois últimos colidiriam com os imports da suíte). Um pacote `repoblindado` derivado do remoto ganha a mensagem própria do RF-03: este é o modelo ou um fork dele (ADR-8).
4. **Autor:** o `--autor` ou o `git config user.name`; texto de uma linha, sem caractere de controle. A `descricao`, quando vem, segue a mesma regra.
5. **Árvore limpa:** `git status --porcelain` vazio; só no modo que grava.
6. **Versão do modelo:** lida do `version` do `[project]` com `tomllib`, antes de qualquer troca; vai para a linha de origem do README.

`ano` vem de `datetime.date.today().year`, injetável na suíte.

### Plano

A função `montar_plano(raiz, entradas) -> Plano` não grava nada e faz, nesta ordem:

1. **Arquivos da cópia:** cada arquivo de `scripts/arquivos-da-copia/`, lido e preenchido, vira `REESCREVER` no mesmo caminho relativo na raiz. O preenchimento troca `{{chave}}` pelo valor das entradas (`nome`, `dono`, `url`, `distribuicao`, `pacote`, `autor`, `descricao`, `versao_modelo`, `ano`); uma chave desconhecida, ou um `{{` que sobra, é erro `2`.
2. **Trocas pontuais:** a tabela `TROCAS` (próxima seção) é aplicada em memória, arquivo por arquivo; cada arquivo alterado vira um `ALTERAR`. Uma troca que acha um número de ocorrências diferente do esperado é erro `2`, com o arquivo e o texto procurado (ADR-3).
3. **Renomeação:** `src/repoblindado/` → `src/<pacote>/`, um `RENOMEAR`.
4. **Exclusões:** a lista fixa `APAGAR` vira um `APAGAR` por item: `CLAUDE.md`, `specs/`, `CHANGELOG.md`, `README.en.md`, `docs/images/`, `docs/stability.md`, `tests/test_readmes.py`, `tests/test_partida.py`, `.github/workflows/partida.yml`, `scripts/arquivos-da-copia/` e `scripts/partida.py`, nesta ordem, o script por último (RF-09).
5. **Sobras:** varre o conteúdo final de cada arquivo de texto rastreado pelo Git que fica na cópia, procurando o nome do modelo, o dono dele no GitHub e `repositório-modelo`, sem diferenciar maiúsculas. Ficam de fora os arquivos reescritos no passo 1 e as linhas que uma troca do passo 2 escreveu: são o crédito que a própria partida põe (RF-07). O resto vira `Sobra` (ADR-4).
6. **Pendências:** a descrição que faltou, a licença MIT-0 (escolher outra é da pessoa), os prazos do `SECURITY.md` a revisar e cada sobra.

Antes de devolver, confere o RNF-03: todo caminho do plano resolve dentro da raiz, e nenhum deles, nem um diretório no caminho, é link simbólico; senão, erro `2`.

### Trocas pontuais

A tabela `TROCAS` é a lista explícita do que muda nos arquivos que ficam. Por arquivo:

| Arquivo                        | O que muda                                                                                                                                                                                                            |
| ------------------------------ | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `pyproject.toml`               | `name` → `distribuicao`; `version` → `0.1.0` (RF-08); `description` → a descrição ou `""`; `authors` → o autor; as três URLs do modelo → `https://github.com/<dono>/<nome>`; o alvo do wheel, o `source` da cobertura e o `known-first-party` (que perde o `partida`) → `pacote` |
| `uv.lock`                      | o bloco `[[package]]` com `source = { editable = "." }`: nome e versão trocados, e o bloco reposicionado na ordem alfabética dos pacotes (ADR-5)                                                                       |
| `src/repoblindado/__init__.py` | o nome na docstring e o `version("repoblindado")` → `distribuicao`                                                                                                                                                    |
| `tests/test_saudacao.py`       | `from repoblindado.` → `from <pacote>.`                                                                                                                                                                               |
| `LICENSE`                      | a linha `Copyright <ano> <titular>` → o ano corrente e o autor (RF-07)                                                                                                                                                |
| `docs/stack.md`                | os três parágrafos de abertura → uma abertura que credita o modelo e a versão; `(ADR-N)` → `(ADR-N do modelo)`, com o link para o design da 001 na abertura; saem as linhas da partida, do `test_readmes.py` e do item "PyPI e Docker" |

Os textos em TOML passam por um escape de `\` e `"`. As trocas valem sobre o conteúdo do arquivo no caminho de origem, antes da renomeação; o `ALTERAR` do `__init__.py` usa o caminho novo.

### Execução

`executar(plano)` grava na ordem do plano. `REESCREVER` e `ALTERAR` gravam com `encoding="utf-8"` e `newline="\n"`, o LF que o `.gitattributes` fixa para todo texto (RNF-02). `RENOMEAR` usa `Path.rename`. `APAGAR` usa `unlink` ou `shutil.rmtree`, só para os itens da lista fixa (RNF-03). No fim, `git add -A` põe no índice tudo o que mudou (ADR-6). Um `OSError` em qualquer passo para a execução, imprime o passo que falhou e as duas linhas que devolvem a árvore ao commit anterior (`git reset --hard` e `git clean -fd`), e sai `1` (RF-11).

### Relatório

O cabeçalho mostra `Repositório: dono/nome`, a distribuição, o pacote, o autor, a versão do modelo e o modo (`simulação` ou `partida`). Depois, uma linha por operação, com o verbo alinhado em coluna (`reescrever`, `alterar`, `renomear`, `apagar`) e o caminho. A simulação e a partida imprimem a mesma lista, gerada pela mesma função (RF-04). Em seguida, as pendências e, só depois da partida, os próximos passos (RF-11): revisar com `git diff --staged`, `uv sync`, o portão de qualidade, o commit e o `uv run scripts/configurar.py`.

### Os arquivos da cópia

- **`README.md`:** o nome como título; os badges de Python, CI (com o `dono/nome` da cópia) e licença; a descrição, ou um comentário HTML que pede para escrevê-la; a linha de origem, `Criado a partir do [RepoBlindado](<url do modelo>) <versão>; as correções do modelo saem no [CHANGELOG](<url do CHANGELOG do modelo>).`; e as seções "Como começar" (`uv sync`, o hook, `uv run pytest`), "Configuração do GitHub" (os dois comandos do `configurar.py` e os estados que ele relata), "Desenvolvimento" (o portão), "Segurança" e "Licença" (RF-10).
- **`SECURITY.md`:** o que recebe correção (a `main` e a versão mais recente), o relato em privado pela aba de segurança e pelo link `https://github.com/<dono>/<nome>/security/advisories/new`, o que incluir no relato e os prazos de confirmação e de primeira avaliação (RF-10).
- **`CONTRIBUTING.md`:** o do modelo sem o que é dele: sem specs, sem o `README.en.md` e sem a frase de que o workflow pesa em todas as cópias; as regras de workflow ficam, porque continuam valendo.
- **Formulários de issue e template de PR:** os do modelo, com os links absolutos para a cópia e os exemplos falando do projeto, sem "modelo", sem o `CHANGELOG.md` e sem a linha dos dois READMEs.

## Interfaces

- **Linha de comando:** `uv run scripts/partida.py [--simular] [--repo DONO/NOME] [--pacote NOME] [--autor NOME] [--descricao TEXTO]`; saída `0`, `1` ou `2`, como em [CLI](#cli).
- **Marcação dos modelos:** `{{chave}}`, com as chaves da seção [Plano](#plano). Os modelos não usam `{{` para outra coisa.
- **Contrato com o modelo:** todo arquivo versionado que cita o nome do modelo, o dono dele no GitHub ou `repositório-modelo` é tratado pela partida (reescrito, trocado ou apagado); a suíte falha se sobrar algum (ADR-4).
- **Saída para o Git:** a partida termina com tudo no índice e nada commitado.

## ADRs

### ADR-1 — O plano inteiro em memória antes da primeira gravação

**Decisão.** A primeira fase lê, valida, calcula o conteúdo novo de cada arquivo e confere os caminhos; só a segunda grava. O `--simular` imprime o plano da primeira fase.
**Alternativas.** (a) gravar arquivo por arquivo, validando no caminho; (b) gravar numa cópia temporária da árvore e trocar no fim.
**Porquê.** Validar tudo antes atende o RF-03 sem desfazer nada: uma troca que não bate no último arquivo não deixa os primeiros já gravados. E a simulação sai igual à partida por construção, porque as duas imprimem o mesmo objeto (RF-04). A árvore temporária pediria copiar e trocar diretórios, o que no Windows falha com arquivo aberto pelo editor.
**Trade-off.** Os arquivos alterados ficam em memória ao mesmo tempo; são poucos e pequenos (o maior é o `uv.lock`, com dezenas de KB).

### ADR-2 — Reescrever o que muda de propósito; trocar pontos no que serve igual

**Decisão.** README, `SECURITY.md`, `CONTRIBUTING.md`, formulários de issue e template de PR vêm inteiros de `scripts/arquivos-da-copia/`, no mesmo caminho relativo. Os demais arquivos recebem trocas pontuais.
**Alternativas.** (a) tudo por trocas pontuais; (b) marcadores nos próprios arquivos do modelo (`<!-- partida: remover -->`), que o script interpreta; (c) uma ferramenta de geração (cookiecutter, copier).
**Porquê.** O README do modelo apresenta o modelo e o compara com outros; o da cópia apresenta o projeto. São documentos diferentes, e transformar um no outro por trocas viraria uma lista frágil maior que o próprio arquivo. Marcadores espalhariam pelo modelo comentários que só a partida entende. Uma ferramenta de geração foi descartada na concepção ([001](../001-fundacao/design.md), ADR-3). A pasta espelha os caminhos de destino, então ler um modelo é ler o arquivo que a cópia vai ter, e o GitHub só lê `.github/` na raiz, então os formulários de dentro da pasta não valem para o modelo.
**Trade-off.** O `CONTRIBUTING.md` e os formulários existem em duas versões, e uma regra nova no do modelo pode não chegar ao da cópia. Uma menção ao modelo esquecida é pega pelas sobras (ADR-4); uma regra esquecida, não, e o `CONTRIBUTING.md` do modelo lembra isso.

### ADR-3 — Trocas com o texto exato e a contagem conferida

**Decisão.** Cada troca diz o texto (ou a expressão) e quantas vezes ele aparece; contagem diferente é erro `2` antes de gravar.
**Alternativas.** (a) trocar `repoblindado` por toda a árvore com uma substituição global; (b) trocar sem conferir a contagem.
**Porquê.** O nome aparece em três papéis: nome de distribuição (`version("repoblindado")`), nome de import (`from repoblindado.`) e parte da URL do modelo, que no README da cópia precisa ficar, como crédito. Uma substituição global erra os três. Sem a contagem, um texto que mudou no modelo faz a troca não acontecer em silêncio, e a cópia sai com o resto do nome antigo.
**Trade-off.** Mudar uma frase do `pyproject.toml` ou do `docs/stack.md` que uma troca procura exige ajustar a tabela no mesmo pull request; a suíte falha até isso.

### ADR-4 — As sobras são relatadas, não barram a partida

**Decisão.** Depois de calcular o resultado, o plano procura menções ao modelo que nenhuma troca escreveu e as relata como pendência, com arquivo e linha. A partida segue. A suíte do modelo exige zero sobras na árvore real.
**Alternativas.** (a) barrar a partida com sobra; (b) não procurar.
**Porquê.** A pessoa pode ter escrito, antes da partida, um arquivo próprio que cita o RepoBlindado de propósito; barrar a deixaria sem saída. No modelo, a mesma varredura vira o teste do RF-13: um arquivo novo que cita o modelo sem tratamento derruba a suíte, apontando o arquivo.
**Trade-off.** Uma cópia feita de um modelo com defeito sai com a sobra, mas avisada; o CI do modelo existe para isso não chegar a ela.

### ADR-5 — O `uv.lock` editado como texto, sem rodar o uv

**Decisão.** A partida troca o nome e a versão no bloco do próprio projeto (o `[[package]]` com `source = { editable = "." }`) e reposiciona o bloco na ordem alfabética dos pacotes, que é a que o uv grava.
**Alternativas.** (a) rodar `uv lock --offline` no fim; (b) apagar o lock e deixar a pessoa rodar `uv lock`.
**Porquê.** O bloco do projeto não tem hash nem dependência de terceiros que mude com o nome; o resto do lock fica idêntico, sem nova resolução. Rodar o uv tornaria a partida dependente do cache local e da versão do uv instalada, e a suíte offline não poderia exercitá-la por inteiro. Apagar o lock tiraria da cópia o grafo conferido.
**Trade-off.** A partida depende do formato do lock. O job de ponta a ponta (ADR-7) roda `uv sync --locked` na árvore resultante e falha se o uv não aceitar o lock editado.

### ADR-6 — Tudo no índice no fim, nada commitado

**Decisão.** A execução termina com `git add -A`, e os próximos passos mandam revisar com `git diff --staged`.
**Alternativas.** (a) deixar as mudanças fora do índice; (b) commitar.
**Porquê.** Com a árvore limpa como pré-condição, o índice fica só com o que a partida fez, e o Git mostra a renomeação do pacote como renomeação, não como dezenas de arquivos apagados e outros tantos novos não rastreados. Desfazer é um `git reset --hard`. Commitar tiraria da pessoa a revisão (decisão resolvida 4).
**Trade-off.** Quem costuma revisar com `git diff` sem `--staged` não vê nada; o relatório diz o comando.

### ADR-7 — A partida tem um workflow próprio, apagado na cópia

**Decisão.** O `.github/workflows/partida.yml` tem dois jobs: `Partida (cópia de ponta a ponta)`, em `ubuntu-26.04`, que roda a partida num checkout do modelo com `--repo exemplo/projeto-exemplo --autor "Pessoa Exemplo"` e, na árvore resultante, `uv sync --locked` e o portão inteiro; e `Partida (Windows)`, em `windows-2025`, que roda `tests/test_partida.py` com o Python 3.12. Nenhum dos dois é check obrigatório. A partida apaga o arquivo.
**Alternativas.** (a) os dois jobs no `ci.yml`, com uma troca que os tira na cópia; (b) o teste no Windows dentro do job `Scripts (Windows)`, com um passo condicional à existência do arquivo.
**Porquê.** Um arquivo só, apagado inteiro, é mais seguro que recortar um bloco de YAML por troca de texto, e deixa o `ci.yml` da cópia idêntico ao do modelo. O de ponta a ponta é o único teste que prova o RF-06 com o uv de verdade e com o portão completo, coisa que a suíte offline não faz (ADR-5). O rótulo `windows-2025` segue a mesma regra do job `Scripts (Windows)` da 002 (ADR-6 dela).
**Trade-off.** O "Não regredir" do `CLAUDE.md` ganha uma segunda exceção ao `ubuntu-26.04`, e o modelo tem um workflow a mais para o Dependabot e o zizmor acompanharem.

### ADR-8 — O modelo e os forks são barrados pelo nome do pacote

**Decisão.** Um pacote `repoblindado`, derivado do remoto ou dado pelo `--pacote`, é sempre recusado, e, quando vem do remoto, a mensagem diz que aquele clone é o modelo ou um fork dele.
**Alternativas.** (a) recusar quando o remoto for exatamente o repositório do modelo; (b) não barrar.
**Porquê.** Um fork, feito para contribuir com o modelo, tem o remoto `outra-pessoa/repoblindado` e seria desmontado pela partida tanto quanto o original. O nome cobre os dois casos sem guardar o dono do modelo no código. O CI do modelo passa `--repo exemplo/projeto-exemplo`, e o pacote derivado deixa de ser `repoblindado`.
**Trade-off.** Uma cópia que queira se chamar `repoblindado` precisa de outro nome de import, pelo `--pacote`.

### ADR-9 — A suíte usa o Git de verdade, numa cópia isolada da árvore

**Decisão.** Cada teste monta, em `tmp_path`, uma cópia dos arquivos rastreados do modelo (lista vinda de `git ls-files`, só leitura no repositório real), cria ali um repositório com configuração global vazia (`GIT_CONFIG_GLOBAL` para um arquivo vazio, `GIT_CONFIG_NOSYSTEM=1`), commita e roda a partida pela função `principal`. Só o tempo-limite usa a função de processo injetada.
**Alternativas.** (a) um Git falso em memória, como o GitHub falso da 002; (b) uma árvore mínima escrita à mão no teste.
**Porquê.** O Git é local, rápido e sem rede, e o que a partida faz com ele (ler o remoto e o `status`, pôr no índice) é exatamente o que precisa ser testado. Rodar sobre a árvore real é o que pega um arquivo novo do modelo sem tratamento (ADR-4); uma árvore à mão envelheceria. A configuração global vazia impede que o hook, a assinatura de commit ou o `user.name` de quem roda a suíte mudem o resultado.
**Trade-off.** A suíte precisa do `git` instalado e fica mais lenta que uma suíte só em memória (alguns segundos); o CI já tem os dois.

## Impacto no código existente

- **`pyproject.toml`:** `partida` entra no `known-first-party`, ao lado de `configurar`. O `pythonpath = ["scripts"]` do pytest já permite à suíte importar o script. A pasta `scripts/arquivos-da-copia/` não tem `.py` e tem hífen no nome, então não vira pacote nem confunde o import.
- **`docs/stack.md`:** duas frases do modelo passam a valer para as duas árvores, para não precisar de troca: o item "mkdocs e Sphinx" diz "um projeto deste tamanho", e o item do Windows diz "as suítes dos scripts". A tabela de peças menores ganha `tests/test_partida.py` e o `partida.yml`, que a partida tira na cópia.
- **`CONTRIBUTING.md` do modelo:** uma regra nova: um arquivo versionado que cita o modelo precisa de tratamento na partida, e uma mudança no `CONTRIBUTING.md` ou nos formulários vale conferir também na versão de `scripts/arquivos-da-copia/`.
- **README:** o passo 3 de "Como usar" passa a ser o comando da partida, com a simulação antes; a frase da comparação "o nome do pacote se troca depois" passa a citar o script. O `test_readmes.py` segue conferindo a paridade.
- **`CLAUDE.md`:** o comando, a árvore e duas linhas no "Não regredir": a exceção do `windows-2025` passa a cobrir o job da partida, e um arquivo que cita o modelo precisa de tratamento na partida.
- **Spec 002:** nenhuma mudança; o `scripts/configurar.py`, o `tests/test_configurar.py` e o job `Scripts (Windows)` ficam na cópia (decisões resolvidas 2 e 7 dos requisitos).
- Nenhuma mudança no `ci.yml`, nos outros workflows, no pacote de exemplo nem no hook.

## Estratégia de testes

Tudo offline, sem o Git do repositório real além da leitura de `git ls-files`, sem espera; cada teste visto falhando uma vez. "Árvore intocada" é conferida pelo hash de todos os arquivos antes e depois.

- **Nomes** (RF-01): remotos nas três formas de URL e nomes como `Meu.Projeto_X`, que vira `meu-projeto-x` e `meu_projeto_x`; o `--pacote` vence o derivado; o `--repo` vence o remoto. Visto falhando ao tirar o `.lower()` da normalização.
- **Pré-condições** (RF-02, RF-03, ADR-8): pacote inválido, reservado, da biblioteca-padrão, `configurar` e `repoblindado`; remoto que não é do GitHub; autor ausente (a configuração isolada não tem `user.name`); árvore com arquivo modificado e com arquivo não rastreado; clone com o remoto do modelo e de um fork. Em cada caso, saída `2`, a mensagem esperada e a árvore intocada. Controle positivo: a mesma árvore com a entrada corrigida faz a partida e muda a árvore, o que prova que a intocada não vem de um teste que não rodou nada. Visto falhando ao checar a árvore limpa depois da primeira gravação.
- **Troca que não bate** (ADR-3): a cópia da árvore com uma frase do `pyproject.toml` mudada; saída `2`, a mensagem com o arquivo e o texto, árvore intocada. Visto falhando ao trocar a conferência da contagem por um `replace` simples.
- **Simulação** (RF-04): saída `0`, árvore intocada, e a lista impressa tem a renomeação do pacote e a exclusão de `specs/` (controle positivo de que o plano não veio vazio). Visto falhando ao deixar o `--simular` chamar `executar`.
- **Simulação igual à partida** (RF-04): as linhas de operação das duas saídas, com as mesmas entradas, são iguais.
- **Partida completa** (RF-06 a RF-10): na árvore resultante, o `pyproject.toml` lido com `tomllib` tem o nome, a versão `0.1.0`, o autor, as URLs e o pacote em cada chave; `src/<pacote>/__init__.py` existe e `src/repoblindado/` não; cada item da lista de exclusão sumiu, e `scripts/configurar.py`, `tests/test_configurar.py` e o `ci.yml` ficaram; nenhum arquivo tem `{{`; o `LICENSE` tem o ano injetado e o autor; o `uv.lock` não cita `repoblindado` e tem o bloco do projeto na posição alfabética; o `SECURITY.md` aponta o formulário da cópia; nenhum arquivo gravado tem `\r`; e o `git status --porcelain` mostra tudo no índice. Cada troca vista falhando ao ser comentada na tabela, uma de cada vez por amostragem (o `known-first-party`, a URL dos formulários, o `LICENSE`).
- **Sobras** (RF-07, RF-13, ADR-4): a partida sobre a árvore real não relata sobra nenhuma. Controle positivo: a cópia com um arquivo novo citando o RepoBlindado relata exatamente esse arquivo e essa linha. Visto falhando ao tirar uma troca do `docs/stack.md`.
- **Segunda execução** (RF-05): depois da partida e de um commit, rodar de novo sai `0`, diz que já foi feita e deixa a árvore intocada; com só o `pyproject.toml` revertido, sai `2`.
- **Erro de gravação** (RF-11): a execução recebe um plano com um caminho que falha ao gravar; saída `1`, e a mensagem tem `git reset --hard`. A falha é provocada por um diretório no lugar do arquivo, sem depender de permissão de sistema.
- **Fora da raiz** (RNF-03): um link simbólico no caminho de um arquivo que a partida reescreve faz o plano falhar com `2`. Pulado onde o sistema não deixa criar link simbólico sem privilégio (Windows sem modo de desenvolvedor), com o motivo.
- **Tempo-limite** (`Git`): a função de processo injetada levanta `TimeoutExpired`; a saída é `2`, com mensagem, sem espera real.
- **De ponta a ponta, no CI** (RF-14, ADR-7): o job `Partida (cópia de ponta a ponta)` do `partida.yml`. Antes do merge, a mesma sequência roda à mão num clone descartável do modelo, com o resultado anotado nas notas de implementação.

## Desvios

1. **CLI, ADR-9:** a função de entrada é `main`, como no `scripts/configurar.py`, e não `principal`; a suíte roda a partida por ela, com a raiz, o executor do git, o `localizar` e o ano injetáveis.
2. **Plano, passo 1:** os arquivos da cópia ganham a chave `url_modelo`, para a linha de origem e o link do `CHANGELOG.md` do modelo. O endereço do modelo é a constante `URL_DO_MODELO` do script, de onde sai também o dono que a busca de sobras procura.
3. **Plano, ordem das operações:** a renomeação do pacote vem antes das alterações (`reescrever`, `renomear`, `alterar`, `apagar`), porque o `ALTERAR` do `__init__.py` já grava no caminho novo. A ordem de construção do plano segue os seis passos.
4. **Plano, passo 4:** um item da lista fixa que não existe na árvore fica fora do plano, sem erro (uma cópia que já tirou o `README.en.md`, ou o modelo antes de o `partida.yml` existir).
5. **Plano:** `montar_plano` recebe também o `Git`, para a lista de arquivos rastreados da busca de sobras; e recusa com `2` quando `src/<pacote>/` já existe.
6. **Entradas:** além do design, são recusados o nome de distribuição que não começa e termina por letra ou dígito (PEP 508), as palavras reservadas brandas (`match`, `case`, `type`, `_`) como pacote e, no autor e na descrição, os caracteres invisíveis de formatação (categoria `Cf`, como os de direção do texto), junto dos de controle. A URL do remoto nunca aparece numa mensagem, porque pode trazer um token.
7. **Trocas:** o `depois` entra sempre literal, sem interpretar `\1` nem `\\`, para o escape de TOML sobreviver; a troca das referências aos ADRs usa um *lookbehind* (`ADR-N)` → `ADR-N do modelo)`), que pega também o `, ADR-4)` do meio de uma frase.
8. **`docs/stack.md`:** uma terceira frase passou a valer para as duas árvores: a do GitHub Actions diz que "só as suítes dos scripts rodam também em `windows-2025`", porque o modelo passa a ter dois jobs no Windows.
9. **Arquivos da cópia:** o `CONTRIBUTING.md` da cópia diz "uma expressão do Actions" no lugar de `${{ }}`, que colide com a marcação `{{chave}}`.
10. **Estratégia de testes, ADR-9:** a lista de arquivos vem do `git ls-files --cached --others --exclude-standard`, que inclui os arquivos novos ainda não commitados, para a suíte valer antes do commit. O repositório da cópia é montado uma vez por sessão e copiado para cada teste. No Windows, uma junção de pasta, que não pede privilégio, faz o papel do link simbólico.
11. **Execução:** `executar` recebe também a raiz e o `Git` (para o `git add -A`) e, antes da primeira gravação, recusa com `2` um `APAGAR` fora da lista fixa, a guarda do RNF-03 no próprio ponto que apaga. Uma falha do `git add -A` é erro de gravação (`1`), porque tudo já foi gravado.
12. **Relatório:** no modo que grava, o plano é executado antes de ser impresso; com uma falha, sai só a mensagem do passo que falhou e as duas linhas do Git, sem a lista de operações.
13. **`docs/stack.md`:** a linha do runner `windows-2025` passou a valer para as duas árvores ("os jobs das suítes dos scripts"), como as frases do desvio 8; a do `partida.yml` entra na tabela de peças menores e na lista do que a partida tira da cópia.
14. **`partida.yml`:** o job de ponta a ponta usa o Python do `.python-version` (o de desenvolvimento) e roda a partida com `uv run --locked`; a matriz inteira já é o `ci.yml` da cópia que confere.

## Notas de implementação

- **Etapas 0 e 1:** ao fim delas, o modo que grava monta e imprime o plano e sai `1` sem gravar nada, com a mensagem de que só a simulação está disponível.
- **`docs/stack.md`:** a linha do `partida.yml` na tabela de peças menores entra com o workflow, na etapa 3, e não na etapa 1: a tabela não cita arquivo que ainda não existe.
- **Suíte:** 63 testes no `tests/test_partida.py`, cerca de 30 s no Windows (o git e a cópia da árvore em cada teste); a suíte inteira, 120 verdes e 1 pulado. Cobertura de ramos do `scripts/partida.py` em 92%.
- **Sabotagens que derrubaram a suíte** (cada uma aplicada sozinha e desfeita, 32 no total): a normalização sem `.lower()`; a árvore limpa não conferida; cada recusa de pacote tirada (inválido, reservado brando, biblioteca-padrão, módulos da suíte, modelo ou fork); a distribuição inválida aceita; o `Cf` aceito no autor; a URL do remoto ecoada na mensagem; a contagem das trocas não conferida; o `depois` interpretado como modelo de `re.sub`; a simulação sem parar; o bloco do lock sem reposicionar; a partida já feita como erro e a pela metade aceita; o `{{` solto aceito; a raiz sem conferência; o git ausente aceito; o tempo-limite sem tratamento; o texto das trocas sem desconto nas sobras; a abertura do `docs/stack.md` sem troca; a busca de sobras desligada; a junção aceita; o `git config user.name`, o `--repo` e o `--pacote` ignorados; a descrição fora do README; a renomeação depois das alterações; a forma `ssh://` do remoto recusada e a URL com credencial aceita; a versão do modelo fixa.
- **Link simbólico:** o Windows sem modo de desenvolvedor não deixa criar link sem privilégio, e o teste pula com o motivo. O mesmo cenário rodou no Linux (WSL, Python 3.14, só a biblioteca-padrão): a partida sai `2` com a mensagem do link; com a guarda do link tirada, a conferência do `resolve()` fora da raiz ainda barra, com outra mensagem, e a asserção do teste, que espera a do link, falha.
- **Etapa 2:** 7 testes novos no `tests/test_partida.py` (partida completa, simulação igual à partida, segunda execução nos dois modos, partida feita com o `pyproject.toml` revertido, erro de gravação pela `main`, falha depois da renomeação, `APAGAR` fora da lista e `git add -A` que falha) e o controle positivo das pré-condições passando a ser a partida inteira; a suíte inteira, 128 verdes e 1 pulado.
- **Sabotagens da etapa 2** (cada uma sozinha e desfeita, 14 no total): sem o `git add -A`; a gravação sem `newline="\n"` (pega no Windows, onde o padrão grava CRLF); a troca do `known-first-party` e a do `LICENSE` desligadas; um formulário da cópia com a URL do modelo; o relatório da partida diferente do da simulação; a partida já feita como erro; a pela metade aceita; o `OSError` sem tratamento (derruba os dois testes de erro de gravação); a mensagem sem o `git clean -fd`; o passo sem o verbo; a guarda da lista fixa tirada; o modo que grava sem executar; a falha do `git add -A` sem virar erro de gravação.
- **Etapa 4, à mão (Windows, Python 3.15.2):** num clone descartável da branch, fora do repositório, a simulação saiu `0` com a árvore limpa e 22 operações (6 reescritas, 1 renomeação, 6 alterações, 9 exclusões) e 3 pendências; a partida saiu `0` com o mesmo plano e os próximos passos; `git diff --staged --stat` mostrou 37 arquivos, tudo no índice e nada fora dele, com o `uv.lock` mudando só pelo bloco do pacote que troca de nome e de lugar na ordem. Na árvore resultante, `uv sync --locked` sem divergência e o portão inteiro verde (ruff check, ruff format, mypy e 53 testes); nenhum `\r`; os únicos `{{` são as expressões dos workflows; o nome do modelo aparece só no crédito do `README.md` e do `docs/stack.md`. O clone foi apagado depois.
- **Adendo (2026-11-29):** o `git` passou a ser procurado só nas pastas absolutas do `PATH` (`localizar_executavel`); a árvore limpa é conferida com `--untracked-files=normal` e `--ignore-submodules=none`, que valem sobre a configuração de quem roda; as entradas são conferidas com `fullmatch`, e o autor e a descrição recusam também o substituto avulso e os separadores de linha e de parágrafo (categorias `Cs`, `Zl` e `Zp`); um `pyproject.toml` que não se decodifica ou não se lê sai com `2`, e um texto que não se grava em UTF-8, com `1`; a conferência de caminho vale também para o `pyproject.toml`, antes da leitura, e para cada pasta da busca de sobras.
