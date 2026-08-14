# Contributing

Thanks for taking a look. Bug reports, fixes, and small, well-tested features are welcome.

## Development setup

You need Python 3.10+, Docker, and a checkout of this repo.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
make up          # Postgres 17 on localhost:54317
make test
make lint
```

The test suite talks to PostgreSQL. `tests/settings.py` reads the usual `POSTGRES_*` environment variables and defaults to `127.0.0.1:54317`.

## Pull requests

- Keep the change scoped. Match the surrounding Django/`contrib.postgres` style.
- Add or update tests for the behavior you change.
- Run `make test` and `make lint` before opening the PR.
- Update `CHANGELOG.md` under an `Unreleased` heading if the change is user-visible.

## Releasing

Maintainers only:

1. Bump `__version__` in `django_postgres_multirange/__init__.py`.
2. Move changelog notes into a dated version heading.
3. Commit and push, then create a GitHub Release with a new `vX.Y.Z` tag:

   ```bash
   gh release create vX.Y.Z --title vX.Y.Z --generate-notes
   ```

4. Publishing the release triggers the [publish](.github/workflows/publish.yml) workflow, which builds the package and uploads it to PyPI via trusted publishing. (Pushing a tag alone does not publish; the workflow runs when a GitHub Release is published.)

To publish locally instead:

```bash
pip install -e ".[release]"
python -m build
twine check dist/*
twine upload dist/*
```
