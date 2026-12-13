# Developer recipes. Run `just` to list them.

export GIT_COMMIT := `git rev-parse HEAD 2>/dev/null || echo unknown`

default:
	@just --list

# Install dependencies into backend/.venv
sync:
	cd backend && uv sync

# Run the bot locally with backend/.env (Ctrl+C to stop)
bot:
	cd backend && uv run rankrise bot

# ruff and mypy --strict
lint:
	cd backend && uv run ruff check
	cd backend && uv run ruff format --check
	cd backend && uv run mypy

# Format the code and apply safe lint fixes
fmt:
	cd backend && uv run ruff check --fix
	cd backend && uv run ruff format

# Tests with coverage
test *args:
	cd backend && uv run pytest {{ args }}
