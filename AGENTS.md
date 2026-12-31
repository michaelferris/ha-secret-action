# AGENTS.md: ha-secret-action

A small custom integration for Home Assistant. It can disarm an alarm, so safety comes before features.

## Rules

- **The value never leaves.** It is not in an error, a log, a trace, a state or an answer. An error of the inner action gives only its type, because its text can repeat the value.
- **A call with a user is refused.** Never add a way around this.
- **Each value works only for the actions and entities in its settings.** Nothing in `data` can change the target.
- **Keep it small.** A new option needs a decision record and a test that shows it cannot send the value to a new place.
- Use invented names and codes in examples and tests. Never put a detail of a real home in this repository.
- `main` changes only through a pull request with green checks.

## Facts

- Home Assistant gives all that the integration needs, so it has no requirements.
- The version of `homeassistant` in `pyproject.toml` is exact. Dependabot offers each new one, and the tests then show if the integration still works.
- The tests in `tests/test_secret_action.py` use one running Home Assistant, so their order matters.
- Test: `uv run pytest --cov`. Lint and types: `uv run ruff check . && uv run ruff format --check . && uv run pyright`.
