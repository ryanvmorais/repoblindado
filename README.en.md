# <img align="bottom" alt="RepoBlindado logo: a closed helmet" src="docs/images/repoblindado-python-uv-template-logo.svg" width="27"> RepoBlindado

[Português (Brasil)](README.md) · **English**

[![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)](pyproject.toml)
[![CI](https://img.shields.io/github/actions/workflow/status/ryanvmorais/repoblindado/ci.yml?label=CI&logo=githubactions&logoColor=white)](https://github.com/ryanvmorais/repoblindado/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ryanvmorais/repoblindado?logo=github&logoColor=white)](https://github.com/ryanvmorais/repoblindado/releases)
[![license](https://img.shields.io/badge/license-MIT--0-green?logo=opensourceinitiative&logoColor=white)](LICENSE)

Python template with `uv` (GitHub template repository) that starts with the quality and security checks switched on: ruff, mypy strict, pytest, pip-audit, CodeQL, dependency review, OpenSSF Scorecard, zizmor and Dependabot, with Actions pinned by SHA and the same gate in the pre-commit hook and in CI.

It is for anyone starting a Python project who does not want to build CI, dependency auditing and `main` protection from scratch. In four steps, from GitHub's button to `main` protection, the first pull request already goes through every check. The documentation is in Portuguese; this file is its English translation.

![Terminal with the setup simulation, which lists what would be rewritten, renamed, changed and deleted, and with configurar.py applying the GitHub settings (output in Portuguese)](docs/images/repoblindado-python-uv-template-terminal-demo.svg)

## How to use

1. [Create your copy](https://github.com/new?template_name=repoblindado&template_owner=ryanvmorais), with the **Use this template** → **Create a new repository** button, and clone it. With the [GitHub CLI](https://cli.github.com/), one command does both (use `--private` if you prefer, and see [Private repository](#private-repository)):

   ```bash
   gh repo create my-project --template ryanvmorais/repoblindado --public --clone
   ```

2. Inside the copy, set up the environment (requires [uv](https://docs.astral.sh/uv/)):

   ```bash
   # Create the environment, with the versions pinned in uv.lock (the lock file)
   uv sync

   # Turn on the pre-commit hook, once per clone
   git config core.hooksPath .githooks

   # Check that everything is in place
   uv run pytest
   ```

3. Run the setup script on the copy. It renames the example package, swaps the owner and the author, resets the version, rewrites the README and the security policy for the copy and deletes what belongs only to the template. It writes only to a clean tree (no uncommitted changes), stages everything in Git without committing and ends with the next steps:

   ```bash
   # See what would change, writing nothing
   uv run scripts/partida.py --simular

   # Run the setup
   uv run scripts/partida.py

   # Review before committing
   git diff --staged
   ```

   The repository comes from the `origin` remote, and the author from `git config user.name`. `--repo owner/name`, `--pacote name` and `--autor "Name"` override what the script infers, and `--descricao "..."` puts the project description in the README and in `pyproject.toml`. The exit code is `0` on success, `1` when writing stopped halfway and `2` when a condition is missing, such as the clean tree. To undo before committing: `git reset --hard` and `git clean -fd`. The script's messages are in Portuguese.

4. Turn on in GitHub what the template does not copy, with `uv run scripts/configurar.py` (next section).

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/repoblindado-python-uv-template-github-still-en.png">
  <img alt="Four steps: the copy created from the template, the setup commit, configurar.py turning on the GitHub settings and the green checks of the first pull request" src="docs/images/repoblindado-python-uv-template-github-demo-en.gif">
</picture>

*Real pages of a test repository created from the template; step 3 is the terminal output.*

## What it checks

| Layer                            | What it finds                                                                                  | When it runs                              |
| -------------------------------- | ---------------------------------------------------------------------------------------------- | ----------------------------------------- |
| Lint (ruff)                      | common mistakes, unsorted imports, outdated syntax and insecure code (bandit rules)            | pre-commit, pull request and push to main |
| Formatting (ruff format)         | files out of format                                                                            | pre-commit, pull request and push to main |
| Types (mypy strict)              | type errors in `src/` and `tests/`, checked against the floor, 3.12                            | pre-commit, pull request and push to main |
| Tests (pytest)                   | failing tests and warnings turned into errors, from 3.12 to 3.15; line and branch coverage     | pre-commit, pull request and push to main |
| Dependencies (pip-audit)         | known vulnerabilities in any package of `uv.lock`                                              | pull request, push to main and weekly     |
| New dependency in a pull request | pull requests that add or bump a dependency with a high or critical vulnerability              | pull request                              |
| Code (CodeQL)                    | security flaws in the Python code and in the workflows themselves                              | pull request, push to main and weekly     |
| Workflows (zizmor)               | unpinned Actions, overly broad permissions, expression injection in `run:`                     | pull request and push to main             |
| Practices (Scorecard)            | public score of the repository's security practices, on [scorecard.dev](https://scorecard.dev) | push to main and weekly                   |
| Updates (Dependabot)             | weekly pull requests for `uv.lock` packages and for Actions                                    | weekly                                    |

What you can rely on:

- **The same gate on your machine and in CI.** The pre-commit hook runs ruff, mypy and pytest in the CI order, only checking, without changing any file.
- **Actions pinned by full SHA**, with the version in a comment, and Dependabot keeps them up to date.
- **Least privilege.** The default token is read-only at the top of every workflow, and each job declares only what it uses. No workflow uses any secret beyond the token GitHub gives each run.
- **A seven-day wait for new versions**, in `uv lock`, in the CI tools and in Dependabot: a hijacked release is usually pulled before it reaches the project.

## What the template does not copy

GitHub copies the template's **files** once, when the repository is created. The repository settings do not come along. The `scripts/configurar.py` script turns everything on through the GitHub API; it needs the [GitHub CLI](https://cli.github.com/) authenticated (`gh auth login`) with an account that administers the repository:

```bash
# See what differs, writing nothing
uv run scripts/configurar.py --conferir

# Apply to this clone's repository
uv run scripts/configurar.py

# Apply to another repository
uv run scripts/configurar.py --repo owner/name
```

Each item gets one line, in Portuguese like the rest of the project: `já estava` (already set), `aplicado` (applied), `indisponível` (the repository's plan or visibility does not offer the item) or `falhou` (failed); with `--conferir`, `ok` or `diverge` (differs).

Running it again is safe: what is already right stays as it is, and a `proteger-main` ruleset (a set of rules that protects the branch) that already exists with different content is reported, never overwritten.

The exit code is `0` with nothing pending, `1` when an item failed or differs, and `2` when `gh`, the login or admin permission is missing.

To turn them on by hand, in **Settings**:

| What                                   | Where                                                                                                          |
| -------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Dependabot alerts and security updates | Advanced Security → Dependabot alerts and Dependabot security updates                                          |
| Private vulnerability reporting        | Advanced Security → Private vulnerability reporting                                                            |
| Secret scanning and push protection    | Advanced Security → Secret Protection                                                                          |
| Actions only by full SHA               | Actions → General → Require actions to be pinned to a full-length commit SHA                                   |
| Read-only Actions token                | Actions → General → Workflow permissions → Read repository contents                                            |
| Squash-only merge                      | General → Pull Requests: only "Allow squash merging", and "Automatically delete head branches"                 |
| `main` protection (ruleset)            | Rules → Rulesets: required pull request and the `Qualidade (Python 3.12)` and `Qualidade (Python 3.15)` checks |

Through the script, the required checks enter the ruleset from the start. By hand, the interface only suggests the names after CI has run once in the copy.

## Private repository

On GitHub's free plan, CodeQL, dependency review and Scorecard are not available in private repositories, and the ruleset is not enforced. The three workflows start with a job that checks the visibility and skip the analysis instead of failing.

Lint, types, tests, pip-audit, zizmor and Dependabot run the same. `scripts/configurar.py` reports what the plan does not offer as `indisponível` (unavailable), without failing: private vulnerability reporting, secret scanning, push protection and the ruleset.

In a public repository, GitHub disables a scheduled workflow after 60 days without repository activity; merging Dependabot's pull requests counts as activity.

## Comparison with other templates

What each template delivers to the project created from it:

|                                    | RepoBlindado        | [cookiecutter-uv](https://github.com/osprey-oss/cookiecutter-uv) | [python-blueprint](https://github.com/johnthagen/python-blueprint) | [copier-uv](https://github.com/pawamoy/copier-uv) |
| ---------------------------------- | ------------------- | ---------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------- |
| How it is used                     | GitHub template     | cookiecutter                                                     | copy of the repository                                             | copier                                            |
| Python in CI                       | 3.12 to 3.15, Linux | 3.10 to 3.14                                                     | 3.11 to 3.15                                                       | 3.11 to 3.15, Linux, macOS and Windows            |
| Dependency auditing                | pip-audit           | no                                                               | no                                                                 | `uv audit`                                        |
| CodeQL                             | yes                 | no                                                               | no                                                                 | no                                                |
| Dependabot                         | yes                 | no                                                               | no                                                                 | no                                                |
| Dependency review in pull requests | yes                 | no                                                               | no                                                                 | no                                                |
| OpenSSF Scorecard                  | yes                 | no                                                               | no                                                                 | no                                                |
| Workflow auditing                  | zizmor              | no                                                               | no                                                                 | zizmor                                            |
| Actions pinned by SHA              | yes                 | no                                                               | no                                                                 | yes                                               |
| Documentation in Portuguese        | yes                 | no                                                               | no                                                                 | no                                                |

Checked on 2026-11-29 against each repository's files. cookiecutter-uv and copier-uv generate a project with a name and options chosen at generation time; RepoBlindado is a direct copy, and the package name is changed afterwards, in a single command (`scripts/partida.py`).

## Versions

Versions follow [Semantic Versioning](https://semver.org/): each one has a tag and a Release, and the [CHANGELOG](CHANGELOG.md) (in Portuguese) lists what changed. GitHub's button copies `main`, which may be ahead of the latest version, and an existing copy does not receive later ones.

- **Major:** removes or breaks a command, an option or an exit code of `scripts/configurar.py` or `scripts/partida.py`, a layer of the "What it checks" table, or support for a Python that still receives security fixes.
- **Minor:** adds a layer, a command or an option, or changes the CI matrix and, with it, the names of the required checks.
- **Patch:** fixes, without changing any of the above.

Outside the contract are the text the scripts print, their internal functions, the exact tool versions and the example package.

A fix for a security issue or for something that prevents use is released as soon as it is ready; everything else is released together, within four weeks. A change only to development tools, to the template's own CI or to documentation waits for the next version.

## Development

The quality gate, in the same order as the hook and CI:

```bash
# Lint
uv run ruff check .

# Check the formatting
uv run ruff format --check .

# Check the types (strict mode)
uv run mypy

# Run the tests with coverage
uv run pytest --cov
```

To propose a change, see [CONTRIBUTING.md](CONTRIBUTING.md) (in Portuguese); changing a workflow has its own rules, in the "Mudando um workflow" section. What each tool does and why it is here is in [docs/stack.md](docs/stack.md).

## Security

A vulnerability in RepoBlindado itself is reported privately, through GitHub's reporting: see [SECURITY.md](SECURITY.md).

## License

[MIT-0](LICENSE): use, copy and adapt without having to keep the copyright notice.
