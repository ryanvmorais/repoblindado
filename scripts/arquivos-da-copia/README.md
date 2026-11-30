# {{nome}}

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![CI](https://img.shields.io/github/actions/workflow/status/{{dono}}/{{nome}}/ci.yml?label=CI&logo=githubactions&logoColor=white)]({{url}}/actions/workflows/ci.yml)
[![license](https://img.shields.io/badge/license-MIT--0-green?logo=opensourceinitiative&logoColor=white)](LICENSE)

{{descricao}}

Criado a partir do [RepoBlindado]({{url_modelo}}) {{versao_modelo}}; as correções do modelo saem no [CHANGELOG]({{url_modelo}}/blob/main/CHANGELOG.md).

## Como começar

Precisa do [uv](https://docs.astral.sh/uv/). Num clone novo:

```bash
# Crie o ambiente, com as versões travadas no uv.lock
uv sync

# Ative o hook de pre-commit, uma vez por clone
git config core.hooksPath .githooks

# Confira que está tudo de pé
uv run pytest
```

O código fica em `src/{{pacote}}/`, e os testes, em `tests/`.

## Configuração do GitHub

O GitHub não copia a configuração do repositório junto com os arquivos: os alertas e as correções do Dependabot, o relato privado de vulnerabilidade, o secret scanning, as Actions só por SHA completo, o token do Actions só de leitura, o merge só por squash e o ruleset que protege a `main`. O script `scripts/configurar.py` liga tudo pela API; ele precisa do [GitHub CLI](https://cli.github.com/) autenticado (`gh auth login`) numa conta que administre o repositório:

```bash
# Veja o que diverge, sem gravar nada
uv run scripts/configurar.py --conferir

# Aplique no repositório deste clone
uv run scripts/configurar.py
```

Cada item sai numa linha: `já estava`, `aplicado`, `indisponível` (o plano ou a visibilidade do repositório não oferece o item) ou `falhou`; no `--conferir`, `ok` ou `diverge`. Rodar de novo é seguro: o que já está certo fica como está.

## Desenvolvimento

O portão de qualidade, na mesma ordem do hook e do CI:

```bash
# Lint
uv run ruff check .

# Confira a formatação
uv run ruff format --check .

# Confira os tipos (modo estrito)
uv run mypy

# Rode os testes com cobertura
uv run pytest --cov
```

Para propor uma mudança, veja o [CONTRIBUTING.md](CONTRIBUTING.md). O que cada ferramenta faz e por que está aqui está em [docs/stack.md](docs/stack.md).

## Segurança

Vulnerabilidade neste projeto vai em privado, pelo relato do GitHub: veja o [SECURITY.md](SECURITY.md).

## Licença

[MIT-0](LICENSE): use, copie e adapte sem precisar manter o aviso de autoria.
