# CLAUDE.md

Read [`docs/plan.md`](docs/plan.md) first. It is the source of truth for
architecture, configuration and operations. Game rules and the roadmap live in
the private design repo at `../rankrise-design/` (`game-design.md`,
`roadmap.md`). If a request conflicts with any of them, stop and ask.

Never copy private design content (rules, numbers, roadmap) into this public
repo's docs, issues or PR descriptions. Code that implements a rule is fine.

## Setup and commands

The Python project lives in `backend/` (uv, src layout, package `rankrise`).
Run these from the repo root:

| Task | Command |
|---|---|
| Install deps | `just sync` |
| Run the bot locally | `just bot` (reads `backend/.env`) |
| All checks | `just lint && just test` |
| Lint and types | `just lint` (ruff check, ruff format --check, mypy --strict) |
| Format | `just fmt` |
| Tests | `just test` (pytest with coverage, fails below 80%) |

Add a recipe here when its feature lands (Compose, migrations, the worker, the
dev clock), not before.

Configuration comes from environment variables (`backend/.env` locally; see
`backend/.env.example`). Never commit `.env` files or secrets.

## Module and import rules

- Five bounded contexts, `identity`, `game`, `quests`, `ai` and `chat`, plus
  `platform`, all under `backend/src/rankrise/`. Create a context when its first
  feature needs it; today only `chat` and `platform` exist.
- Each context has `domain/`, `application/`, `adapters/` and `api.py`.
- Other contexts import a context **only** through its `api.py`.
- `domain/` never imports aiogram, discord.py, SQLAlchemy or `rankrise.platform.db`.
- `platform` imports no context. Only `rankrise.cli` and `rankrise.bootstrap`
  (the composition root) wire adapters from several contexts together.
- Platform adapters live in `chat/adapters/telegram/` and `chat/adapters/discord/`.
- No FastAPI, webhooks or any public HTTP endpoint. Telegram uses aiogram long polling.
- Read time through the `Clock` port, never `datetime.now()` in domain or
  application code.

import-linter will enforce the import rules (`lint-imports`) once there is a
second context. Do not weaken a contract to make a change pass; fix the
dependency instead.

## Testing conventions

- `tests/unit/`: pure and fast, no Docker, no network.
- `tests/integration/`: real Postgres through Testcontainers; mark them with
  `@pytest.mark.integration`.
- Chat handlers are tested against fake aiogram updates with outbound Telegram
  calls mocked. Never call the real Telegram API in tests.
- Use the fake clock for anything time-dependent.
- Coverage must stay at or above 80%.

## Commits and PRs

- Conventional Commits: `type(scope): summary`, e.g. `feat(game): award clear bonus`.
  Types: feat, fix, docs, refactor, test, build, ci, chore, perf. Scope is a
  context or area (`identity`, `game`, `quests`, `ai`, `chat`, `platform`,
  `ci`, `docs`).
- PR titles follow the same format; CI enforces it, and release-please builds the
  changelog from them.
- Branch names: `<type>/<short-description>`, with the same types, lowercase
  kebab-case, two to four words, e.g. `feat/chat-start-command`,
  `docs/pi-setup`. One branch per PR, branched from `master` and deleted
  after a squash merge.
- Do not add a dependency that `docs/plan.md` does not name without asking first.

## Definition of done

- All checks green: `just lint` and `just test` (coverage at or above 80%).
- Tests added or updated for the change.
- `docs/plan.md` updated when an architectural decision changes, including its
  entry under Decisions (choice, rejected alternatives, reason).
- `../rankrise-design/game-design.md` updated when a game rule or number changes.
- New settings added to `backend/.env.example` and to the plan's config table.
