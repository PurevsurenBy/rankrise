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
| Local Postgres | `just db` (Compose, port 5432 on localhost) |
| Migrations | `just migrate` (against the local Postgres) |
| Run the bot / worker locally | `just bot` / `just worker` (read `backend/.env`; need `just db` and `just migrate`) |
| Dev clock | `just advance-day 3` (`ENV=dev` only; the bot and worker pick it up) |
| Whole stack in Docker | `just up` / `just logs` / `just down` |
| All checks | `just lint && just test` |
| Lint and types | `just lint` (ruff check, ruff format --check, mypy --strict, lint-imports) |
| Format | `just fmt` |
| Tests | `just test` (pytest with coverage, fails below 80%; integration tests need Docker) |
| New migration | `cd backend && uv run alembic revision --autogenerate -m "..."` (needs `just db`) |

Add a recipe here when its feature lands, not before.

Configuration comes from environment variables (`backend/.env` locally; see
`backend/.env.example`). Never commit `.env` files or secrets.

## Module and import rules

- Five bounded contexts, `identity`, `game`, `quests`, `ai` and `chat`, plus
  `platform`, all under `backend/src/rankrise/`. Create a context when its first
  feature needs it; today `identity`, `game`, `quests`, `chat` and
  `platform` exist.
- Each context has `domain/`, `application/`, `adapters/` and `api.py`.
- Other contexts import a context **only** through its `api.py`.
- `domain/` never imports aiogram, discord.py, SQLAlchemy or `rankrise.platform.db`.
- `platform` imports no context. Only `rankrise.cli` and `rankrise.bootstrap`
  (the composition root) wire adapters from several contexts together.
- Platform adapters live in `chat/adapters/telegram/` and `chat/adapters/discord/`.
- No FastAPI, webhooks or any public HTTP endpoint. Telegram uses aiogram long polling.
- Read time through the `Clock` port, never `datetime.now()` in domain or
  application code.

import-linter enforces the import rules (`lint-imports`); add each new context to
every contract in `backend/pyproject.toml`. Do not weaken a contract to make a
change pass; fix the dependency instead.

## Testing conventions

- `tests/unit/`: pure and fast, no Docker, no network.
- `tests/integration/`: real Postgres through Testcontainers. Everything there is
  marked `integration` automatically; `just test -m "not integration"` skips them.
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

## Telegram UI Standards
- Always prefer `InlineKeyboardMarkup` over asking users to type commands.
- Edit existing messages (`edit_message_text`) for menu navigation; never send new messages for sub-menus.
- Keep inline button rows to max 2-3 buttons, and max 4 rows per message.
- Every sub-menu must include a `« Back` button in the bottom row.
- Always answer callback queries immediately (`await query.answer()`).
- Use HTML parse mode with `<b>`, `<i>`, and `<blockquote>` for clean hierarchy.
