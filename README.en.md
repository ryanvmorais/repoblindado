# <img align="absmiddle" alt="RepoBlindado logo: a closed helmet" src="docs/images/repoblindado-python-uv-template-icon.svg" width="30"> RepoBlindado

[Português (Brasil)](README.md) · **English**

![Python](https://img.shields.io/badge/Python-3.12+-3776AB?logo=python&logoColor=white)
[![CI](https://img.shields.io/github/actions/workflow/status/ryanvmorais/repoblindado/ci.yml?label=CI&logo=githubactions&logoColor=white)](https://github.com/ryanvmorais/repoblindado/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/ryanvmorais/repoblindado?logo=github&logoColor=white)](https://github.com/ryanvmorais/repoblindado/releases)
![license](https://img.shields.io/badge/license-MIT--0-green?logo=opensourceinitiative&logoColor=white)

**RepoBlindado is a Python template with `uv` that delivers an already protected repository: tests, types, dependency auditing, security analysis and a `main` closed to direct pushes. You create your copy, run two quick scripts and start coding right away in a secure Python repository.**

**Use it now:** [create your copy](https://github.com/new?template_name=repoblindado&template_owner=ryanvmorais), free and with no sign-up beyond GitHub. The [four steps](#quick-start) are right below.

![Terminal with the setup simulation, which lists what would be rewritten, renamed, changed and deleted, and with configurar.py applying the GitHub settings (output in Portuguese)](docs/images/repoblindado-python-uv-template-terminal-demo.svg)

*Real output of the two scripts, in Portuguese: the setup simulation, which shows every file before changing anything, and the settings applied to a test repository on GitHub. Only the pace of the recording is composed.*

In a new project, security tends to be left for later. Later is an Action tied to a tag someone moved, a token that writes where it did not need to, a dependency with a known vulnerability nobody saw. Closing each of those doors takes a different tool, workflow and settings page. In RepoBlindado, part of it arrives closed, and a script closes the rest.

It is made for anyone starting a Python project, alone or in a team, who wants to code on day one instead of setting up CI. You do not need to know the tools: [docs/stack.md](docs/stack.md) explains each one. The documentation is in Portuguese; this file is its English translation.

> **Status:** stable since `1.0.0`. The commands, options and exit codes of the two scripts are a contract that only changes in a major version: [docs/stability.md](docs/stability.md) (in Portuguese).

## What it checks

On every change, RepoBlindado answers one question: **what can go wrong here?** The gate runs on your computer, before the commit, and again in CI. The security analyses run on the pull request and every week, because a vulnerability can show up in a dependency you did not change.

| What can go wrong                                              | How it catches it                                                                 | When                                                                                |
| -------------------------------------------------------------- | --------------------------------------------------------------------------------- | ----------------------------------------------------------------------------------- |
| One of your dependencies gets a known vulnerability            | pip-audit checks the whole `uv.lock`                                              | Pull request, push to `main` and every week                                         |
| A pull request brings in a vulnerable dependency               | Dependency review fails on a high or critical vulnerability                       | Pull request                                                                        |
| Your code opens a hole                                         | CodeQL analyzes the Python code and the workflows; ruff applies the bandit rules  | Pull request, push to `main` and every week (CodeQL); also before the commit (ruff) |
| A workflow accepts outside commands or has too much permission | zizmor audits the workflows                                                       | Pull request and push to `main`                                                     |
| A type error goes unnoticed                                    | mypy in strict mode, on `src/` and `tests/`                                       | Before the commit, pull request and push to `main`                                  |
| The code breaks on another Python version                      | pytest from 3.12 to 3.15 in CI, with line and branch coverage                     | Pull request and push to `main`; on your version, before the commit                 |
| A file drifts from the standard                                | ruff checks lint and formatting                                                   | Before the commit, pull request and push to `main`                                  |
| The dependencies get old                                       | Dependabot opens weekly pull requests, with minor and patch grouped               | Every week                                                                          |
| Security practices get worse and nobody notices                | OpenSSF Scorecard gives a public score, on [scorecard.dev](https://scorecard.dev) | Push to `main` and every week                                                       |

### What you can rely on

- **The same gate in both places.** The pre-commit hook runs ruff, mypy and pytest in the CI order and does not change any file.
- **Actions that do not change by themselves.** Each one is pinned by its full SHA, and Dependabot proposes the updates.
- **Least privilege.** The token starts read-only, and each job declares what it uses. No workflow asks for any other secret.
- **A seven-day wait.** A new version only comes in after a week, time in which a hijacked release is usually pulled.
- **You see it before it changes.** `--simular` and `--conferir` show everything without writing. The setup makes no commit, and the configuration never overwrites a `proteger-main` ruleset that already exists.

## Quick start

You need [uv](https://docs.astral.sh/uv/) and the [GitHub CLI](https://cli.github.com/), with `gh auth login` done.

1. **Create your copy** with [GitHub's button](https://github.com/new?template_name=repoblindado&template_owner=ryanvmorais) or this command:

   ```bash
   gh repo create my-project --template ryanvmorais/repoblindado --public --clone
   ```

2. **Set up the environment**, inside the copy:

   ```bash
   # Create the environment, with the versions pinned in uv.lock (the lock file)
   uv sync

   # Turn on the pre-commit hook, once per clone
   git config core.hooksPath .githooks
   ```

3. **Make it your project.** The setup script swaps the package name, the owner and the author, rewrites the README and deletes what belongs only to the template:

   ```bash
   # See what would change, writing nothing
   uv run scripts/partida.py --simular

   # Run the setup
   uv run scripts/partida.py

   # Review, commit and push
   git diff --staged
   git commit -m "chore: ponto de partida do projeto"
   git push
   ```

4. **Protect the repository on GitHub:** alerts, secret scanning, Actions only by SHA, squash merge and a `main` that changes only through a pull request with a green CI.

   ```bash
   # See what is missing, writing nothing
   uv run scripts/configurar.py --conferir

   # Apply
   uv run scripts/configurar.py
   ```

<picture>
  <source media="(prefers-reduced-motion: reduce)" srcset="docs/images/repoblindado-python-uv-template-github-still-en.png">
  <img alt="Four steps: the copy created from the template, the setup commit, configurar.py turning on the GitHub settings and the green checks of the first pull request" src="docs/images/repoblindado-python-uv-template-github-demo-en.gif">
</picture>

*Real pages of a test repository created from the template; step 3 is the terminal output. Its first pull request went through 13 checks.*

## The two scripts

Both use only Python's standard library, and their messages are in Portuguese. The setup script calls `git`; the configuration script, `gh`.

**`scripts/partida.py`** sets up the copy, once. It writes only to a clean tree (no uncommitted changes) and stages everything in Git, for you to review. To undo before committing: `git reset --hard` and `git clean -fd`.

| Option               | What it does                                               |
| -------------------- | ---------------------------------------------------------- |
| `--simular`          | Shows the plan, writing nothing                            |
| `--repo owner/name`  | Uses this repository instead of the `origin` remote        |
| `--pacote name`      | Uses this import name instead of the repository name       |
| `--autor "Name"`     | Uses this author instead of `git config user.name`         |
| `--descricao "Text"` | Puts the description in the README and in `pyproject.toml` |

**`scripts/configurar.py`** turns on in GitHub what the template does not copy: only the files come along in the copy, the repository settings do not. It needs an account that administers the repository, and running it again is safe.

| Option              | What it does                                                    |
| ------------------- | --------------------------------------------------------------- |
| `--conferir`        | Only reads, and shows `ok` or `diverge` (differs) for each item |
| `--repo owner/name` | Uses this repository instead of the current clone               |

Each item gets one line: `já estava` (already set), `aplicado` (applied), `indisponível` (the repository's plan or visibility does not offer the item) or `falhou` (failed). The exit codes are there for a script:

| Code | `partida.py`                                   | `configurar.py`                                |
| ---- | ---------------------------------------------- | ---------------------------------------------- |
| `0`  | It worked                                      | Nothing pending                                |
| `1`  | Writing stopped halfway                        | An item failed or differs                      |
| `2`  | A condition is missing, such as the clean tree | `gh`, the login or admin permission is missing |

<details>
<summary>Prefer to turn them on by hand, in <strong>Settings</strong>?</summary>

| What                                                        | Where                                                                                                          |
| ----------------------------------------------------------- | -------------------------------------------------------------------------------------------------------------- |
| Dependabot alerts and security updates                      | Advanced Security → Dependabot alerts and Dependabot security updates                                          |
| Private vulnerability reporting                             | Advanced Security → Private vulnerability reporting                                                            |
| Secret scanning and push protection                         | Advanced Security → Secret Protection                                                                          |
| Actions only by full SHA                                    | Actions → General → Require actions to be pinned to a full-length commit SHA                                   |
| Read-only Actions token                                     | Actions → General → Workflow permissions → Read repository contents                                            |
| Squash-only merge                                           | General → Pull Requests: only "Allow squash merging", and "Automatically delete head branches"                 |
| `main` protection (ruleset, the set of rules of the branch) | Rules → Rulesets: required pull request and the `Qualidade (Python 3.12)` and `Qualidade (Python 3.15)` checks |

By hand, the interface only suggests the check names after CI has run once in the copy.

</details>

## RepoBlindado and other templates

|                                    | RepoBlindado        | [cookiecutter-uv](https://github.com/osprey-oss/cookiecutter-uv) | [python-blueprint](https://github.com/johnthagen/python-blueprint) | [copier-uv](https://github.com/pawamoy/copier-uv) |
| ---------------------------------- | ------------------- | ---------------------------------------------------------------- | ------------------------------------------------------------------ | ------------------------------------------------- |
| How it is used                     | GitHub template     | cookiecutter                                                     | Copy of the repository                                             | copier                                            |
| Dependency auditing                | pip-audit           | No                                                               | No                                                                 | `uv audit`                                        |
| CodeQL                             | Yes                 | No                                                               | No                                                                 | No                                                |
| Dependency review in pull requests | Yes                 | No                                                               | No                                                                 | No                                                |
| Workflow auditing                  | zizmor              | No                                                               | No                                                                 | zizmor                                            |
| Actions pinned by SHA              | Yes                 | No                                                               | No                                                                 | Yes                                               |
| Dependabot                         | Yes                 | No                                                               | No                                                                 | No                                                |
| OpenSSF Scorecard                  | Yes                 | No                                                               | No                                                                 | No                                                |
| Python in CI                       | 3.12 to 3.15, Linux | 3.10 to 3.14                                                     | 3.11 to 3.15                                                       | 3.11 to 3.15, Linux, macOS and Windows            |
| Documentation in Portuguese        | Yes                 | No                                                               | No                                                                 | No                                                |

_Comparison checked against the files of each repository in November 2026._

Use copier-uv if your package needs macOS and Windows in CI from the start, and cookiecutter-uv if you want to choose the name and the options at generation time. Use RepoBlindado if you want security switched on without choosing anything.

## Scope and limitations

RepoBlindado is a starting point. For each limit, what to do.

- **A private repository on the free plan has less protection.** CodeQL, dependency review, Scorecard, private reporting, secret scanning, push protection and the ruleset are not available. The workflows skip the analysis instead of failing, and lint, types, tests, pip-audit, zizmor and Dependabot run the same. *Instead:* make the repository public or use a plan that offers those items.
- **Not every check blocks the merge.** The required ones are the tests on the floor and on the top of the matrix, `Qualidade (Python 3.12)` and `Qualidade (Python 3.15)`; the others warn on the pull request. *Instead:* add the ones you want to the ruleset, in **Settings**.
- **The copy does not receive later versions.** GitHub copies `main` once, and it may be ahead of the latest version. *Instead:* follow the [CHANGELOG](CHANGELOG.md) (in Portuguese) and bring over the change you want.
- **The example package is tested only on Linux.** On Windows, CI tests the two scripts. *Instead:* add the system to the matrix in `ci.yml`.
- **GitHub disables a scheduled workflow after 60 days without activity** in a public repository. *Instead:* merge Dependabot's pull requests, which count as activity.

## Development

Python 3.12 is the floor (CI tests from 3.12 to 3.15). The quality gate runs before each commit through a versioned hook:

```bash
# Turn on the pre-commit hook once per clone
git config core.hooksPath .githooks

# Lint (the hook and CI run the same four steps, in this order)
uv run ruff check .

# Check the formatting
uv run ruff format --check .

# Check the types (strict mode)
uv run mypy

# Run the tests with coverage
uv run pytest --cov
```

Each technology in the stack, and the reason for choosing it, is in [docs/stack.md](docs/stack.md) (in Portuguese). Every new feature is specified in [specs/](specs/) before it is built.

Contributions are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md) (in Portuguese). To report a vulnerability in RepoBlindado itself, use the private channel described in [SECURITY.md](SECURITY.md), never a public issue.

## License

[MIT-0](LICENSE): use, copy and adapt, even in a commercial project, without having to keep the copyright notice.
