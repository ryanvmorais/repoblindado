---
feature: Configuração do repositório copiado pela API do GitHub
status: concluído
date: 2026-11-29
related:
  - 002-configuracao-pela-api/requirements.md
  - 001-fundacao/design.md
origin: conception
---

# 002 — Configuração do repositório copiado pela API do GitHub — Design

## Visão geral da abordagem

Um script só, `scripts/configurar.py`, em Python com a biblioteca-padrão, rodado por `uv run`. Ele não fala HTTP: cada leitura e cada gravação é um `gh api` chamado por `subprocess`, e a autenticação fica inteira com o `gh` (RNF-01, RNF-03). A configuração é uma lista ordenada de **itens**; cada item sabe ler o estado atual, compará-lo ao esperado e, no modo padrão, gravar o que falta. O script percorre a lista uma vez, guarda um resultado por item e imprime o relatório no fim.

Antes da lista, uma fase de **pré-condições** resolve o repositório e confirma o `gh`, o login e a permissão de administração; qualquer falha ali encerra com o código 2, antes da primeira gravação (RF-01). Os itens que dependem do plano ou da visibilidade são marcados como tal, e só eles podem sair `indisponível`, e só num repositório que não é público (ADR-2). O ruleset é criado quando falta e nunca sobrescrito (ADR-3). A suíte troca o `gh` por um GitHub falso em memória, injetado no ponto único de chamada (ADR-5).

## Layout de módulos e componentes

```text
scripts/configurar.py          novo: o script (CLI, pré-condições, itens, relatório)
tests/test_configurar.py       novo: a suíte do script, com o GitHub falso
pyproject.toml                 muda: mypy, cobertura e pytest passam a ver scripts/
.github/workflows/ci.yml       muda: job `scripts` no Windows (ADR-6)
README.md, README.en.md        mudam: seção "O que o template não copia" (RF-09)
SECURITY.md                    muda: o script entra no escopo (RF-09)
CLAUDE.md                      muda: comandos, árvore e "Não regredir" (RF-09)
docs/stack.md                  muda: o `gh` como pré-requisito do script
```

## Modelo de dados

O script não guarda nada em disco. Os tipos internos:

| Tipo         | Campos                                                                         | Uso                                                     |
| ------------ | ------------------------------------------------------------------------------ | ------------------------------------------------------- |
| `Resposta`   | `status: int`, `dados: object` (JSON decodificado ou `None`)                   | o que o `gh api` devolveu, com o código HTTP            |
| `Estado`     | enum: `JA_ESTAVA`, `APLICADO`, `OK`, `DIVERGE`, `INDISPONIVEL`, `FALHOU`       | o rótulo de cada linha do relatório                     |
| `Resultado`  | `item: str`, `estado: Estado`, `detalhe: str`                                  | uma linha do relatório                                  |
| `Item`       | `nome: str`, `depende_do_plano: bool`, `ler`, `diferencas`, `aplicar`          | uma peça da configuração                                |
| `Contexto`   | `repo: str` (`dono/nome`), `publico: bool`, `gh: Gh`                           | o que as pré-condições descobriram, passado a cada item |

`diferencas(atual) -> list[str]` devolve uma frase por divergência (`"allow_merge_commit: true, esperado false"`); lista vazia é "já está certo".

## Componentes

### CLI

`argparse` com `--repo DONO/NOME`, `--conferir` e a ajuda em português (RNF-05). Códigos de saída: `0` sem falha nem divergência; `1` com ao menos um item `FALHOU` ou `DIVERGE`; `2` para pré-condição ou argumento inválido (o mesmo código que o `argparse` já usa para erro de uso). O `sys.stdout` é reconfigurado com `errors="replace"`, para um console que não represente um acento não derrubar o relatório no Windows (RNF-02).

### `Gh`, o ponto único de chamada

`Gh.chamar(metodo, caminho, corpo=None) -> Resposta` monta `gh api --include --method <M> <caminho>` e, com corpo, `--input -` com o JSON no stdin. Roda com `subprocess.run(lista, capture_output=True, encoding="utf-8", timeout=30)`, sem shell. A saída do `--include` começa pela linha de status (`HTTP/2.0 204 No Content`), seguida dos cabeçalhos e de uma linha em branco; uma função pura, `interpretar(saida) -> Resposta`, separa o código e decodifica o corpo, quando houver. O `gh` sai com código diferente de zero em HTTP 4xx e 5xx, mas a linha de status continua na saída, e é ela que vale. Os cabeçalhos são descartados: nunca entram no relatório (RNF-03). `TimeoutExpired` vira `FALHOU` no item, ou erro de pré-condição se acontecer numa delas (RNF-04). O executável vem de `shutil.which("gh")`, que no Windows acha o `gh.exe`.

`Gh` recebe no construtor a função que executa o processo (`subprocess.run` por padrão); a suíte passa outra (ADR-5).

### Pré-condições

Em ordem, cada uma com a mensagem do que falta (RF-01):

1. `shutil.which("gh")`: sem ele, "instale o GitHub CLI".
2. `gh auth status`: código diferente de zero, "rode `gh auth login`".
3. O repositório: o `--repo`, validado como `dono/nome`, ou `gh repo view --json nameWithOwner --jq .nameWithOwner` no diretório atual.
4. `GET /repos/{repo}`: 404 é "repositório não encontrado"; `permissions.admin` falso é "sua conta não administra este repositório". Daqui saem `publico` (`visibility == "public"`) e o estado atual dos campos do próprio repositório, reaproveitado pelos itens que leem `security_and_analysis` e os campos de merge.

O script imprime `Repositório: dono/nome (público|privado)` e o modo antes do primeiro item.

### Itens, na ordem em que rodam

A ordem atende às dependências da plataforma: as correções do Dependabot pedem os alertas ligados, e o push protection pede o secret scanning.

| #   | Item                              | Lê                                                                       | Grava (modo padrão)                                                      | Plano |
| --- | --------------------------------- | ------------------------------------------------------------------------ | ------------------------------------------------------------------------ | ----- |
| 1   | Alertas do Dependabot             | `GET vulnerability-alerts`: 204 ligado, 404 desligado                    | `PUT vulnerability-alerts`                                               | não   |
| 2   | Correções de segurança            | `GET automated-security-fixes`: `enabled`; 404 conta como desligado      | `PUT automated-security-fixes`                                           | não   |
| 3   | Relato privado de vulnerabilidade | `GET private-vulnerability-reporting`: `enabled`                         | `PUT private-vulnerability-reporting`                                    | sim   |
| 4   | Secret scanning                   | `security_and_analysis.secret_scanning.status` do repositório            | `PATCH` do repositório com `secret_scanning: enabled`                    | sim   |
| 5   | Push protection                   | `security_and_analysis.secret_scanning_push_protection.status`           | `PATCH` com `secret_scanning_push_protection: enabled`                   | sim   |
| 6   | Actions só por SHA completo       | `GET actions/permissions`                                                | `PUT` com `sha_pinning_required: true`, repetindo `enabled` e `allowed_actions` lidos | não   |
| 7   | Token do Actions                  | `GET actions/permissions/workflow`                                       | `PUT` com `read` e `can_approve_pull_request_reviews: false`             | não   |
| 8   | Merge só por squash               | `allow_squash_merge`, `allow_merge_commit`, `allow_rebase_merge`, `delete_branch_on_merge` | `PATCH` com `true`, `false`, `false`, `true`                             | não   |
| 9   | Ruleset `proteger-main`           | `GET rulesets?includes_parents=false`, depois `GET rulesets/{id}`        | `POST rulesets`, só quando não existe                                    | sim   |

Os caminhos são relativos a `repos/{repo}/`. No item 6, quando o Actions está desligado (`enabled: false`), o `PUT` leva só `enabled` e `sha_pinning_required`, porque `allowed_actions` não existe nesse caso (RF-06). Depois de gravar, o item lê de novo e só sai `APLICADO` se a releitura bater com o esperado; senão, `FALHOU` com a diferença (a API às vezes aceita o pedido e não aplica tudo).

No modo `--conferir`, só os `ler` rodam; cada item sai `OK` ou `DIVERGE` com as frases de `diferencas`. A suíte confere que nenhum método além de `GET` foi chamado (RF-03).

### Ruleset esperado

Montado por uma função, `ruleset_esperado()`, e enviado assim no `POST`:

```json
{
  "name": "proteger-main",
  "target": "branch",
  "enforcement": "active",
  "bypass_actors": [],
  "conditions": { "ref_name": { "include": ["~DEFAULT_BRANCH"], "exclude": [] } },
  "rules": [
    { "type": "deletion" },
    { "type": "non_fast_forward" },
    { "type": "required_linear_history" },
    {
      "type": "pull_request",
      "parameters": {
        "required_approving_review_count": 0,
        "dismiss_stale_reviews_on_push": false,
        "require_code_owner_review": false,
        "require_last_push_approval": false,
        "required_review_thread_resolution": false,
        "allowed_merge_methods": ["squash"]
      }
    },
    {
      "type": "required_status_checks",
      "parameters": {
        "strict_required_status_checks_policy": false,
        "do_not_enforce_on_create": false,
        "required_status_checks": [
          { "context": "Qualidade (Python 3.12)", "integration_id": 15368 },
          { "context": "Qualidade (Python 3.15)", "integration_id": 15368 }
        ]
      }
    }
  ]
}
```

O `allowed_merge_methods: ["squash"]` acompanha o item 8 (RF-07). O `integration_id` 15368 é o do GitHub Actions (ADR-7). Os dois `context` vêm da constante `CHECKS_OBRIGATORIOS`, amarrada ao `ci.yml` por teste (ADR-4).

### Relatório

Uma linha por item, `[estado]` alinhado em coluna, o nome do item e o detalhe (o motivo de `INDISPONIVEL`, a mensagem da API de `FALHOU`, as diferenças de `DIVERGE`). No fim, uma linha de totais por estado. Com `FALHOU`, a última linha lembra que rodar de novo é seguro (RF-02).

## Interfaces

- **Linha de comando:** `uv run scripts/configurar.py [--repo DONO/NOME] [--conferir]`; saída `0`, `1` ou `2`, como em [CLI](#cli).
- **API REST do GitHub**, sempre pelo `gh api`: os endpoints da tabela de itens e `GET /repos/{repo}`. Sem cabeçalho de versão explícito: vale a versão padrão que o `gh` envia.
- **Contrato com o `ci.yml`:** os nomes `Qualidade (Python 3.12)` e `Qualidade (Python 3.15)` saem do `name:` do job `qualidade` e do primeiro e do último item da matriz. Mudar um dos dois sem mudar `CHECKS_OBRIGATORIOS` faz um teste falhar.

## ADRs

### ADR-1 — A API pelo `gh api --include`, não por HTTP direto

**Decisão.** Toda chamada passa pelo `gh api --include`, com o código HTTP lido da linha de status da saída.
**Alternativas.** (a) `urllib` com um token lido de variável de ambiente; (b) uma biblioteca cliente (PyGithub, ghapi); (c) `gh api` sem `--include`, tirando o código da mensagem de erro do `gh` no stderr.
**Porquê.** Com o `gh`, o script nunca toca no token (RNF-03), e quem já usa o GitHub CLI não configura nada. A biblioteca acrescentaria dependência (RNF-01). A mensagem de erro do `gh` é texto para gente e pode mudar; a linha de status é HTTP e não muda, e ainda distingue 204 de 404 numa leitura que dá certo nos dois casos.
**Trade-off.** O `gh` vira pré-requisito, e o script depende do formato do `--include`. Um teste fixa esse formato com saídas de exemplo, e a conferência à mão (estratégia de testes) o confirma contra a API real.

### ADR-2 — `indisponível` só para item de plano, em repositório não público

**Decisão.** Um item sai `INDISPONIVEL` só quando é marcado como dependente do plano (itens 3, 4, 5 e 9) **e** o repositório não é público. No modo padrão, isso exige ainda que a gravação ou a leitura tenha sido recusada (403, 404 ou 422) ou que o campo não exista na resposta; o detalhe traz a mensagem da API. No modo `--conferir`, um item de plano desligado num repositório não público sai `INDISPONIVEL` com o motivo "repositório privado: depende do plano; o modo padrão tenta ligar", sem tentar gravar.
**Alternativas.** (a) consultar o plano da conta; (b) tratar toda recusa como `INDISPONIVEL`; (c) no `--conferir`, relatar o item desligado como `DIVERGE` também em repositório privado.
**Porquê.** O plano de quem é dono não sai de forma confiável da API do repositório, e a documentação não dá um código de erro próprio para "não disponível no plano" (o 422 é genérico). Limitar a categoria aos itens que de fato variam por plano e ao repositório não público impede que uma falha real (permissão, erro da API) se esconda como `INDISPONIVEL`. Sem a regra do `--conferir`, a conferência logo depois da aplicação acusaria `DIVERGE` num repositório privado do plano gratuito, contra o RF-03.
**Trade-off.** Num repositório privado de plano pago com um desses itens desligado, o `--conferir` diz `INDISPONIVEL` em vez de `DIVERGE`; o modo padrão liga o item e mostra a verdade.

### ADR-3 — O ruleset é comparado pelo que o script define e nunca sobrescrito

**Decisão.** O ruleset `proteger-main` de origem `Repository` é criado quando falta. Quando existe, é lido e comparado: `target`, `enforcement`, `conditions` e `bypass_actors` por igualdade; o conjunto de `type` das regras por igualdade; e, em cada regra, só as chaves de `parameters` que `ruleset_esperado()` define. Qualquer diferença é `DIVERGE`, nos dois modos, e o script não grava.
**Alternativas.** (a) sobrescrever com `PUT`; (b) comparar o JSON inteiro; (c) aceitar regra a mais como compatível.
**Porquê.** Sobrescrever desfaria um endurecimento da pessoa (decisão resolvida 4 dos requisitos). Comparar o JSON inteiro quebraria a cada campo novo que o GitHub acrescenta com valor padrão (o `require_extra_approval_for_unattributed_changes` apareceu assim). Uma regra a mais também é diferença: o relatório a mostra, e a pessoa decide.
**Trade-off.** Uma cópia que endureceu o ruleset fica com o item em `DIVERGE` e saída `1` para sempre; o detalhe diz exatamente o que difere, e quem quiser o estado limpo apaga o ruleset e roda de novo.

### ADR-4 — Os checks obrigatórios são constantes amarradas ao `ci.yml` por teste

**Decisão.** `CHECKS_OBRIGATORIOS` é uma tupla no script. Um teste lê o `ci.yml` como texto, monta os nomes a partir do `name:` do job `qualidade` e do primeiro e do último item de `python-version`, e compara.
**Alternativas.** (a) o script lê o `ci.yml` e deriva os nomes na hora; (b) ler os nomes dos check-runs do último commit pela API.
**Porquê.** Ler YAML sem biblioteca, em produção, quebra com qualquer mudança de formato e vira um erro em tempo de uso, longe de quem mudou o workflow. O teste falha no pull request que mudou a matriz, onde a correção é óbvia. Os check-runs não existem num repositório que ainda não rodou o CI (RF-08).
**Trade-off.** Quem estende a matriz numa cópia (3.16, por exemplo) precisa ajustar a constante; o teste avisa enquanto ele existir na cópia.

### ADR-5 — A suíte injeta um GitHub falso no lugar do processo

**Decisão.** O construtor de `Gh` recebe a função que executa o processo. A suíte passa um `GitHubFalso` em memória, que guarda o estado de um repositório, responde a cada `gh api` no formato do `--include`, aplica `PUT`, `PATCH` e `POST` ao próprio estado e registra cada chamada.
**Alternativas.** (a) um `gh` falso no `PATH`, como o da guarda de visibilidade ([001](../001-fundacao/design.md), ADR-11); (b) `unittest.mock` em cada chamada.
**Porquê.** O `gh` falso no `PATH` pede um executável e um `.cmd` diferentes por sistema, e o script, ao contrário do passo do workflow, é Python, testável por dentro. Um falso com estado testa o ciclo inteiro (aplicar, reaplicar, conferir) com o mesmo objeto, e o registro de chamadas sustenta os testes negativos. Mocks soltos testariam a ordem das chamadas, não o resultado.
**Trade-off.** O falso pode divergir da API real; a função `interpretar` é testada com saídas reais de exemplo, e a conferência à mão fecha a lacuna antes do merge.

### ADR-6 — Um job de Windows que roda a suíte do script

**Decisão.** O `ci.yml` ganha o job `scripts`, de nome `Scripts (Windows)`, em `windows-2025`, que roda `uv sync --locked` e `uv run pytest tests/test_configurar.py`. Ele não é check obrigatório.
**Alternativas.** (a) a suíte inteira numa matriz Linux × Windows; (b) não testar no Windows e confiar na biblioteca-padrão.
**Porquê.** O RNF-02 promete Windows, e o que costuma quebrar lá (achar o `gh.exe`, codificação do console, caminhos) só aparece rodando. O pacote de exemplo continua só em Linux ([001](../001-fundacao/requirements.md), não objetivos), então a matriz inteira no Windows testaria o que o modelo não promete. O rótulo fixo segue a regra do `ubuntu-26.04` pelo mesmo motivo: o `windows-latest` muda de imagem sozinho. Fora dos obrigatórios, uma instabilidade do runner de Windows não trava pull request.
**Trade-off.** O macOS fica sem execução no CI; o script não usa nada específico de sistema além do que o Windows já exercita.

### ADR-7 — Os checks obrigatórios presos ao app do GitHub Actions

**Decisão.** Cada check obrigatório leva `integration_id: 15368`, o id do app GitHub Actions no github.com.
**Alternativas.** (a) sem `integration_id`, aceitando o status de qualquer origem.
**Porquê.** Sem a origem fixada, qualquer integração com permissão de status pode publicar um `Qualidade (Python 3.12)` verde e liberar o merge. O id não consta da documentação da API; é o valor que o próprio ruleset do modelo carrega, lido pela API, e que o GitHub atribui ao escolher o check pela interface.
**Trade-off.** Em GitHub Enterprise Server o id é outro; o modelo atende o github.com.

## Impacto no código existente

- **`pyproject.toml`:** `scripts` entra no `files` do mypy e no `source` da cobertura; o pytest ganha `pythonpath = ["scripts"]`, para a suíte importar `configurar` sem transformar a pasta em pacote. O ruff já cobre a raiz.
- **`ci.yml`:** o job novo é a primeira exceção ao `ubuntu-26.04` do "Não regredir" do `CLAUDE.md`, que passa a dizer isso. O job de qualidade continua rodando a suíte inteira no Linux, inclusive o `test_configurar.py`.
- **README:** a tabela de itens fica, como caminho manual; o comando entra antes dela. A frase "Os nomes dos checks só passam a valer depois que o CI rodou uma vez" muda: pelo script, os checks entram desde a criação; à mão, a interface só sugere o nome depois do primeiro run. O `test_readmes.py` segue conferindo a paridade.
- **Spec 003:** o job `scripts` roda `tests/test_configurar.py`; a spec que decidir o que a cópia perde precisa tratar os dois juntos. A 003 os tratou: a cópia mantém os dois (decisão 7 do `requirements.md` dela).
- Nenhuma mudança no pacote de exemplo nem nos outros workflows.

## Estratégia de testes

Tudo offline, sem o `gh` real e sem espera; cada teste visto falhando uma vez.

- **`interpretar`** (ADR-1): saídas de exemplo do `--include` com 200 e corpo, 204 sem corpo e 404 com a mensagem de erro. Visto falhando ao ler o código da segunda linha em vez da primeira.
- **Pré-condições** (RF-01): sem `gh`, sem login, `--repo` malformado, 404 no repositório e `admin: false`; em cada caso, saída `2`, a mensagem esperada e **nenhuma** gravação no registro do falso. Controle positivo: o caso feliz chega ao primeiro item, e no caso do `admin: false` o registro mostra que o `GET /repos/{repo}` rodou. Visto falhando ao trocar a ordem (gravação antes da checagem de admin).
- **Ciclo completo** (RF-02, RF-03, RF-04 a RF-08): repositório recém-copiado → primeira aplicação com todos os itens `APLICADO` e o estado final do falso igual ao esperado; segunda aplicação com tudo `JA_ESTAVA` e nenhuma gravação; `--conferir` com tudo `OK`. Cada item visto falhando ao sabotar o valor que ele grava (por exemplo, `default_workflow_permissions: "write"`).
- **`--conferir` não grava** (RF-03): repositório desconfigurado, saída `1`, cada item `DIVERGE` com a diferença, e o registro só com `GET`. Controle positivo: o registro tem a leitura de cada item, para "nenhuma gravação" não vir de um laço que não rodou. Visto falhando ao deixar o modo de conferência chamar `aplicar`.
- **Falha no meio** (RF-02): o falso responde 500 ao item 4; os itens 5 a 9 ainda rodam, a saída é `1`. Visto falhando ao trocar o laço por um que para no primeiro erro.
- **`indisponível`** (RF-05, ADR-2): repositório privado em que o falso recusa os itens de plano com 422; eles saem `INDISPONIVEL`, os outros `APLICADO`, saída `0`; o `--conferir` logo depois sai `0`. Controle: o mesmo 422 num repositório público sai `FALHOU`, e um item que não é de plano recusado num privado também. Visto falhando ao tirar a condição de visibilidade.
- **Actions** (RF-06): `allowed_actions: "selected"` e o Actions desligado ficam como estavam depois da aplicação.
- **Ruleset** (RF-08, ADR-3): ausente → criado com o corpo esperado; igual → `JA_ESTAVA` sem `POST`; com `required_approving_review_count: 1` → `DIVERGE`, saída `1` e nenhum `PUT`; com campo extra desconhecido em `parameters` → `JA_ESTAVA`; outro ruleset de outro nome → intocado. Visto falhando ao comparar o JSON inteiro e ao trocar o `POST` por um `PUT` no existente.
- **Contrato com o `ci.yml`** (RF-10, ADR-4): os nomes montados do workflow são iguais a `CHECKS_OBRIGATORIOS`. Controle positivo: a matriz lida tem ao menos dois itens. Visto falhando ao acrescentar `"3.16"` à matriz.
- **Tempo-limite** (RNF-04): a função de processo levanta `TimeoutExpired` num item; ele sai `FALHOU` e o resto segue. Sem espera real: a exceção é levantada na hora.
- **Token** (RNF-03): o falso devolve cabeçalhos com um valor marcado; o relatório e as mensagens não o contêm. Controle positivo: o mesmo valor está na saída bruta que o falso devolveu.
- **Conferência à mão, antes do merge:** num repositório de teste descartável, criado pelo botão "Use this template", rodar `--conferir`, a aplicação, a reaplicação e o `--conferir` de novo, com os resultados anotados nas notas de implementação. O repositório é apagado depois.

## Desvios

1. **Estratégia de testes, conferência à mão:** os repositórios de teste foram criados vazios pela API, um público e um privado, e não pelo botão "Use this template": o modelo ainda não estava marcado como template, e o script não depende dos arquivos do repositório. O privado exercitou de verdade o caminho do `indisponível`.
2. **ADR-2:** um item de plano que a API aceita (código de sucesso) sem ligar, num repositório não público, sai `INDISPONIVEL` com o motivo "a API aceitou o pedido sem ligar o recurso: depende do plano", em vez de `FALHOU`. É a mesma recusa, só que silenciosa; fora disso, a regra do ADR-2 vale como escrita.
3. **Componente "Pré-condições":** o cabeçalho do relatório diz `(público)` ou `(não público)`, e não `(privado)`, porque a mesma regra vale para `private` e `internal`.
4. **Estratégia de testes, falha no meio:** a falha injetada é um 500 no item 3 (relato privado), não no 4; os itens 4 a 9 seguem e são conferidos.
5. **Modelo de dados:** o `Item` grava pelo método `gravar`, e não `aplicar`, para não confundir com o modo de aplicar do script; ganhou também `desligado`, `ausente` e `bloqueia`, que a avaliação usa para decidir entre `DIVERGE`, `INDISPONIVEL` e a gravação.
6. **Interfaces:** o motivo de um `INDISPONIVEL` por recusa abre com "o plano ou a visibilidade não oferece o recurso" e traz a mensagem da API entre parênteses: na rodada real, "HTTP 404: Not Found" sozinho não dizia nada.

## Notas de implementação

- **Suíte:** 58 testes em cerca de 1,6 s, 39 deles do `test_configurar.py`; cobertura de ramos do `scripts/configurar.py` em 94%. O que fica de fora é o `executar_processo` (o processo real, exercitado na conferência à mão) e ramos defensivos de corpo inesperado.
- **Além da estratégia:** testes para o ruleset com bypass e sem uma regra, para o item de plano aceito sem efeito (desvio 2), para a leitura recusada de item de plano em privado e para o tempo-limite numa pré-condição.
- **Sabotagens que derrubaram a suíte** (cada uma aplicada sozinha e desfeita): `interpretar` lendo a última linha do cabeçalho (28 testes); os cabeçalhos mantidos no corpo (28, entre eles o do token); sem a checagem de admin (os 2 de admin); o token gravado com `write`, o merge gravando merge commit (7 e 8, entre eles o da primeira aplicação); o Actions perdendo `allowed_actions` e religando o desligado (1 cada); o `--conferir` gravando (1); o laço parando no primeiro erro (3); o `indisponível` sem olhar a visibilidade (2); o ruleset comparado por inteiro (12); o ruleset existente regravado (1); o filtro por nome tirado (1); o `bypass_actors` fora da comparação (1); a regra faltando ignorada (1); os checks sem `integration_id` (1); o aceito sem efeito em privado virando falha (1); o tempo-limite não tratado na chamada (3) e na pré-condição (1); o `--repo` ignorado (1); o login e o `gh` ausente não conferidos (1 cada); o corpo fora do stdin (22); e a matriz do `ci.yml` com `"3.16"` (o teste do contrato).
- **Windows:** a suíte e o script rodaram no Windows 11 da máquina de desenvolvimento, com o Python 3.15; no pull request, o job `Scripts (Windows)` passou com os 39 testes em `windows-2025`, com o Python 3.12.10.
- **API real, repositório público** (criado vazio): o `--conferir` inicial saiu `1`, com 6 itens já ligados pelos padrões da conta e 3 divergentes (Actions por SHA, merge, ruleset); a aplicação saiu `0`; a reaplicação, `0`, com tudo `já estava`; o `--conferir`, `0`. Com os seis itens desligados à mão pela API, a aplicação os ligou todos (`aplicado`, saída `0`), e uma leitura independente por `gh api` confirmou cada valor, inclusive o ruleset com os dois checks presos ao app 15368 e sem bypass.
- **API real, ruleset endurecido:** com uma aprovação obrigatória posta à mão, a aplicação saiu `1`, com `pull_request.required_approving_review_count: 1, esperado 0`; o `updated_at` do ruleset não mudou, e continuou havendo um ruleset só.
- **API real, repositório privado** (plano gratuito): o relato privado responde 404 já na leitura, o `security_and_analysis` não traz o secret scanning nem o push protection, e a lista de rulesets responde 403 ("Upgrade to GitHub Pro or make this repository public"). Os quatro saíram `indisponível`; Actions por SHA e merge saíram `aplicado`; aplicação e `--conferir` seguinte com saída `0`.
- **O modelo contra o próprio script** (`--conferir`, só leitura): 8 itens `ok` e o ruleset `diverge` pelo bypass do papel de admin e pelos três modos de merge. O ruleset do modelo foi então alinhado ao das cópias (sem bypass, só squash), com um `PUT` que mudou só esses dois campos, e o `--conferir` passou a dar 9 `ok`, saída `0`.
- **Adendo (2026-11-29):** o `gh` passou a ser procurado só nas pastas absolutas do `PATH` (`localizar_executavel`), no lugar do `shutil.which` direto; as correções de segurança só contam como ligadas com `paused` falso; o `dono/nome` é conferido com `fullmatch`; um `gh` que não pode ser executado, um corpo que o leitor de JSON não consegue ler ou a comparação não consegue percorrer e uma lista de rulesets que não é lista viram falha do item (ou da pré-condição), sem interromper os outros. A lista ilegível não leva mais à criação de um ruleset.
