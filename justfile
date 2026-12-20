# Developer recipes. Run `just` to list them.

set positional-arguments

export GIT_COMMIT := `git rev-parse HEAD 2>/dev/null || echo unknown`

default:
	@just --list

# Install dependencies into backend/.venv
sync:
	cd backend && uv sync

# Start only Postgres, for running the bot on your machine
db:
	docker compose up --detach --wait postgres

# Apply database migrations to the local Postgres
migrate:
	cd backend && uv run rankrise migrate

# Run the bot locally with backend/.env (needs `just db` and `just migrate`; Ctrl+C to stop)
bot:
	cd backend && uv run rankrise bot

# Build the image and run Postgres, migrations and the bot in Docker
up:
	docker compose up --build --detach

# Stop the stack (data in the postgres volume is kept)
down:
	docker compose down

# Follow the bot's logs in the Docker stack
logs:
	docker compose logs --follow bot

# ruff, mypy --strict and import-linter
lint:
	cd backend && uv run ruff check
	cd backend && uv run ruff format --check
	cd backend && uv run mypy
	cd backend && uv run lint-imports

# Format the code and apply safe lint fixes
fmt:
	cd backend && uv run ruff check --fix
	cd backend && uv run ruff format

# Tests with coverage (integration tests need Docker)
test *args:
	cd backend && uv run pytest "$@"
