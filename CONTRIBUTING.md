# Contributing to coastline

*[Leer en español](CONTRIBUTING.es.md)*

Thanks for your interest! Bug reports, new study areas, sensors, indices, tests and documentation are all welcome. Issues and pull requests can be written in English or Spanish.

## Ways to contribute

- **Report a bug or propose an idea**: open an [issue](https://github.com/neogreco/coastline/issues/new/choose) using one of the templates.
- **Ask a question**: open an issue with the *question* label.
- **Send code or docs**: follow the workflow below.

For larger changes (a new stage, a new sensor, an API change), open an issue first so we can agree on the approach before you invest time.

## Workflow

1. **Fork** the repository and clone your fork:
   ```bash
   git clone --recurse-submodules https://github.com/<your-user>/coastline.git
   ```
2. Create a branch from `main` with a descriptive name: `feature/<topic>` or `fix/<topic>`.
3. Set up the environment (Python 3.12, see [docs/install.md](docs/install.md)):
   ```bash
   python -m venv .venv && source .venv/bin/activate
   pip install -r requirements.txt
   ```
4. Make your change, with tests where it makes sense.
5. Run the suite: `pytest`
6. Open a **pull request** against `main` and fill in the template. CI runs the tests automatically.
7. The maintainer reviews it; once approved, it is merged.

`main` is protected: every change, including the maintainer's, goes through a pull request.

## Conventions

- **Code in English**: module, function, variable and parameter names, docstrings and comments.
- One logical change per pull request; keep it small and focused.
- Commit messages in the style `type: short description` (`feat:`, `fix:`, `docs:`, `test:`, `refactor:`).
- New behaviour should come with a test under `tests/`.
- Don't commit raw imagery, credentials or Earth Engine project IDs. Use the `GEE_PROJECT` environment variable.
- Don't commit generated outputs, except those deliberately published under `data/full/`.

## Becoming a collaborator

Anyone can contribute through forks and pull requests; no special permission is needed. After your first merged pull request, the maintainer will invite you to become a **collaborator** of the repository. As a collaborator you can create branches directly in this repository and help review and triage issues. Changes to `main` still go through pull requests.

## Code of conduct

By participating you agree to follow the [Code of Conduct](CODE_OF_CONDUCT.md).

## License

By contributing, you agree that your contributions are licensed under the [MIT License](LICENSE).
