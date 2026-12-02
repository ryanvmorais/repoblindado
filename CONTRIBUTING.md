# Contribuindo com o RepoBlindado

Obrigado pelo interesse em melhorar o RepoBlindado. Ao participar, você concorda em seguir o [Código de Conduta](CODE_OF_CONDUCT.md).

Contribuições são bem-vindas: correções, um aviso falso de alguma ferramenta, um texto que pode ficar mais claro e ideias novas. Se for algo grande, abra uma issue antes de escrever código, para combinarmos o caminho. Dúvida de uso também pode ir numa issue, pelo formulário de ideia.

## Desenvolvimento

O projeto usa o [uv](https://docs.astral.sh/uv/). Num clone novo:

```bash
uv sync
git config core.hooksPath .githooks
```

O primeiro comando cria o ambiente a partir do `uv.lock`; o segundo liga o hook de pre-commit, uma vez por clone. Os comandos do portão de qualidade estão na seção [Desenvolvimento](README.md#desenvolvimento) do README.

## Antes de abrir um pull request

1. Faça um fork e crie uma branch a partir da `main`.
2. Rode o portão de qualidade inteiro e confira que ele está verde. O hook de pre-commit e o CI rodam a mesma sequência, e o pull request só entra com o CI verde.
3. Todo teste novo ou mudado precisa ter sido **visto falhando uma vez**: quebre de propósito a linha que ele protege, veja o teste falhar, desfaça. Diga no pull request o que você quebrou.
4. Abra o pull request descrevendo o que muda e por quê; o template já traz o checklist.

## Convenções

- **Idioma:** código, comentários, mensagens de commit e documentação são em português. O `README.en.md` é a tradução fiel do `README.md` e muda no mesmo pull request.
- **Commits:** [Conventional Commits](https://www.conventionalcommits.org/pt-br/) (`feat:`, `fix:`, `docs:`, `refactor:`, `test:`, `ci:`, `chore:`). Os pull requests são integrados com squash.
- **Issues e PRs:** um bug ou uma ideia começa como issue (os formulários estão em `.github/ISSUE_TEMPLATE/`); o PR que a resolve diz `Closes #N`, para a issue fechar no merge. Uma correção trivial pode ir direto para um PR.
- **Mudanças de design:** funcionalidade nova é desenhada como spec em [specs/](specs/) antes da implementação (requirements, design, tasks).
- **Arquivos que citam o modelo:** um arquivo versionado que cite o RepoBlindado, o dono dele no GitHub ou "repositório-modelo" precisa de tratamento no `scripts/partida.py` (reescrito, trocado ou apagado na cópia); a suíte do script falha apontando o arquivo. Uma mudança neste guia ou nos formulários de `.github/` vale conferir também na versão de `scripts/arquivos-da-copia/`, que é a que a cópia recebe.
- **Testes:** nenhum teste fala com a rede real, e nenhum espera de verdade (sleep, backoff, timeout).

## Mudando um workflow

O que o modelo entrega são os workflows de `.github/workflows/` e a configuração ao redor deles, então uma mudança ali pesa em todo repositório criado a partir dele. Um workflow novo ou alterado segue estas regras:

- toda Action fixada por **SHA completo**, com a versão num comentário (`# v7.0.1`), numa versão publicada há pelo menos 7 dias;
- `permissions:` no topo vazio ou só de leitura, e cada job declara só o que usa;
- `timeout-minutes:` em todo job e `concurrency:` no workflow; o que roda em pull request e na `main` só cancela run do mesmo pull request;
- texto que vem de fora (título de PR, nome de branch, corpo de issue) chega ao `run:` por variável de ambiente, nunca por `${{ }}` direto no comando;
- runner com versão fixa (`ubuntu-26.04`), nunca `ubuntu-latest`;
- todo `setup-uv` com `version: latest-known`, para o uv ser uma versão que a Action fixada já conhece, e não a mais nova do dia; `tests/test_workflows.py` confere;
- o job do [zizmor](https://docs.zizmor.sh/) no CI passa sem achado;
- o passo "Consulta a visibilidade pela API" continua com esse nome e igual em `codeql.yml`, `dependency-review.yml` e `scorecard.yml`: `tests/test_guarda_visibilidade.py` o lê pelo nome e executa o trecho com um `gh` falso, e confere no texto do workflow a ligação dele à análise (o `id`, a saída do job, o `needs` e o `if`).

O Dependabot já acompanha todas as Actions dos workflows: uma Action nova passa a receber atualização sem mudar o `.github/dependabot.yml`.

## Relatando problemas de segurança

Não abra issue pública para vulnerabilidade no próprio RepoBlindado: veja o [SECURITY.md](SECURITY.md).
