# Contributing to `ha-meteoswiss`

Contributions are welcome! This integration targets **Home Assistant Core Platinum Integration Quality Scale** standards (all 54 Bronze, Silver, Gold, and Platinum rules).

## Development Setup

Requires Python 3.14+ and [`uv`](https://docs.astral.sh/uv/) (or standard `venv` + `pip`).

```bash
uv venv --python 3.14
uv pip install --python .venv/bin/python \
  pytest-homeassistant-custom-component syrupy pytest-cov mypy ruff \
  "meteoswiss-async==1.0.0"
```

## Quality Gates

Every pull request must pass all local and CI checks:

```bash
# Lint & format
.venv/bin/ruff check custom_components/meteoswiss tests/ scripts/
.venv/bin/ruff format --check custom_components/meteoswiss tests/ scripts/

# Strict static typing
.venv/bin/mypy --strict custom_components/meteoswiss

# 4-language translation sync & parity (en, de, fr, it)
.venv/bin/python scripts/sync_translations.py --check

# Full test suite with branch coverage & syrupy snapshots
.venv/bin/pytest tests/ --cov=custom_components/meteoswiss --cov-report=term-missing --cov-fail-under=95
.venv/bin/pytest tests/test_config_flow.py --cov=custom_components.meteoswiss.config_flow --cov-report=term-missing --cov-fail-under=100
```

## Translations

1. Edit `custom_components/meteoswiss/strings.json` and the matching keys in `translations/{de,fr,it}.json`.
2. Regenerate `translations/en.json` and verify 100% key and placeholder parity:
   ```bash
   .venv/bin/python scripts/sync_translations.py
   .venv/bin/python scripts/sync_translations.py --check
   ```

## Commit Style

Follow [Conventional Commits](https://www.conventionalcommits.org/) (`feat:`, `fix:`, `docs:`, `test:`, `chore:`).
