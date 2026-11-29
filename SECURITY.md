# Política de segurança

## O que recebe correção

Até a primeira versão, só a branch `main` recebe correção de segurança. A partir da `1.0.0`, só a versão mais recente.

| O quê                         | Suportado |
| ----------------------------- | --------- |
| a `main` e a versão mais nova | sim       |
| versões anteriores e forks    | não       |

O GitHub copia os arquivos do modelo uma vez, no momento em que o repositório novo é criado. Uma correção feita aqui depois disso não chega sozinha às cópias: quem criou um repositório a partir do RepoBlindado aplica a mudança à mão, seguindo o aviso de segurança e o `CHANGELOG.md`.

## Como relatar uma vulnerabilidade

Relate problemas de segurança no próprio RepoBlindado **em privado**, pelos avisos de segurança do GitHub: abra a aba **Security and quality** do repositório e escolha **Report a vulnerability**, ou vá direto ao [formulário de relato privado](https://github.com/ryanvmorais/repoblindado/security/advisories/new). Não abra issue nem pull request público para isso.

Inclua o necessário para reproduzir: o commit, o arquivo e a linha, o que esperava e o que aconteceu, e o impacto que você enxerga. Se precisar demonstrar o problema, use um repositório seu, criado para o teste.

Nós nos comprometemos a **confirmar o recebimento em até 7 dias** e a enviar uma primeira avaliação em até 14.

## Política de divulgação

Seguimos a divulgação coordenada. A correção é preparada em privado, publicada, e só então o aviso é divulgado; o prazo máximo é de **90 dias** a partir do relato, menos quando a correção ficar pronta antes. Damos o crédito ao relator no aviso, a menos que ele peça para não aparecer.

## Escopo

O RepoBlindado é um repositório-modelo: o que ele entrega são arquivos de configuração (workflows do GitHub Actions, Dependabot, hook de pre-commit, `pyproject.toml`) que passam a valer em cada repositório criado a partir dele, o script `scripts/configurar.py`, que liga pela API a configuração que o template não copia, e o `scripts/partida.py`, que prepara a cópia recém-criada. Uma falha aqui se repete em todas as cópias.

**Relate aqui** (vulnerabilidade no próprio RepoBlindado): qualquer coisa que deixe um repositório criado a partir dele mais exposto do que a documentação promete. Por exemplo:

- um workflow que dê a um pull request vindo de fork acesso a segredo ou a uma permissão de escrita;
- um `permissions` mais largo do que o job precisa;
- uma Action que não esteja fixada por SHA completo;
- um texto controlado por terceiros (título de PR, nome de branch, corpo de issue) que chegue a um passo `run:` sem passar por variável de ambiente;
- uma condição que desligue uma análise (CodeQL, revisão de dependências, Scorecard) num repositório público em que ela deveria rodar;
- uma dependência do `uv.lock` com vulnerabilidade conhecida que a verificação do CI deixe passar;
- o `scripts/configurar.py` relatar um item como ligado ou conferido quando ele não está, deixar mais fraca uma configuração que já estava mais forte, ou expor o token do `gh` na saída;
- o `scripts/partida.py` ler, gravar ou apagar fora da raiz do repositório em que roda, apagar o que não está na lista do que é só do modelo, ou mostrar na saída um token que esteja na URL do remoto.

**Não é vulnerabilidade no RepoBlindado:**

- uma falha numa das ferramentas que ele usa (ruff, mypy, pytest, pip-audit, uv, CodeQL, Dependabot, o próprio GitHub Actions): relate ao projeto da ferramenta;
- uma falha num repositório criado a partir do modelo, no código ou numa configuração que o dono dele mudou: relate a quem mantém aquele repositório;
- o que as análises encontram no seu código: isso é o modelo funcionando;
- um limite documentado da plataforma, como as análises que o GitHub só oferece em repositório público no plano gratuito.
