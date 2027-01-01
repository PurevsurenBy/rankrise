# Rankrise plan

This is the source of truth for Rankrise. If code, docs or a prompt disagree with
it, this document wins until it is changed. Change it in the same PR as the
decision. When an architectural decision changes, update its entry in
[Decisions](#8-decisions): what was chosen, what was rejected and why.

## 1. Product

Rankrise is an invite-only chat bot that turns daily habits into an RPG.

- Each player has a **Daily Quest** of four habit tasks that the System assigns.
- Completing tasks earns **XP**, which raises the player's **level**. Tasks also
  raise **stats**.
- Levels promote the player through the ranks **E, D, C, B, A, S**. A higher rank
  earns more XP and raises the targets.
- Missing a Daily Quest issues a **Penalty Quest** for the next day. Failing that one
  too takes XP, and can cost the player their level and rank.
- **Streaks** and **safety rails** (rest shields, sick mode) shape
  long-term behaviour without punishing real life.
- The bot speaks as **the System**: terse, neutral, slightly ceremonial. All
  wording is original to Rankrise and borrows nothing from any existing series.

Telegram is the first platform. Discord comes later. One person can link both
platforms to one player.

Access is invite-only. The admin (`ADMIN_TELEGRAM_USER_ID`) opens
Invite, under Settings or with `/invite`, in a private chat and issues a personal link
for one player, which expires after 7 days, or a group link for the first 30 players,
which expires after 90 days. Anyone else gets no reply.

## 2. Architecture

### 2.1 Shape

A **modular monolith**: one Python package (`rankrise`) and one container image
that runs as different processes:

| Command | Process |
|---|---|
| `rankrise bot` | Telegram bot, aiogram 3 long polling |
| `rankrise worker` | Procrastinate worker: scheduled and background jobs |
| `rankrise migrate` | Alembic upgrade to head, including Procrastinate's schema |
| `rankrise reapply-deletions` | After restoring a backup, erases deleted players again |
| `rankrise healthcheck` | Exits 0 only if the database answers |
| `rankrise dev advance-day` | Moves the fake clock forward one day; `ENV=dev` only |

Hard rules:

- **No public HTTP endpoint.** No FastAPI, no webhooks. Telegram uses long
  polling; Discord will use the Gateway.
- **PostgreSQL is the only stateful service.** Jobs, schedules and locks live in
  it through Procrastinate. There is no Redis or broker.

### 2.2 Bounded contexts

| Context | Owns |
|---|---|
| `identity` | Users, platform identities, invites, deletion and tombstones |
| `game` | XP, levels, ranks, stats, streaks |
| `quests` | Quest catalog, Daily Quests, Penalty Quests, progress, scaling |
| `chat` | Platform adapters (Telegram, later Discord), the System voice, conversation flows |
| `platform` | Shared infrastructure: config, logging, database, clock, job app, version |

Each context is a package with:

```
<context>/
  api.py          # the only module other contexts may import
  domain/         # entities, value objects, rules; pure Python
  application/    # use cases; depends on domain and on ports
  adapters/       # SQLAlchemy repositories, platform clients, job handlers
```

`chat` keeps its platform adapters under `chat/adapters/telegram/` and
`chat/adapters/discord/`.

Import rules, enforced by import-linter in CI:

1. A context imports another context only through `rankrise.<context>.api`.
2. `domain/` never imports aiogram, discord.py, SQLAlchemy or `rankrise.platform.db`.
3. `platform` imports no context.
4. Only the composition root (`rankrise.cli` and `rankrise.bootstrap`) may wire
   adapters from several contexts together.

### 2.3 Data model

- `users` (M1b): one row per player (`id`, `display_name`, `timezone`, `created_at`).
  `timezone_confirmed` (M2c) is false until the player picks a timezone.
- `identities` (M1b): links a user to a platform account (`user_id`, `provider`,
  `external_id`, `created_at`), unique on `(provider, external_id)`.
- `dev_clock` (M1c): a single-row table holding the fake clock's offset, used only
  when `ENV=dev` so that the bot and the worker see the same time.
- `invites` (M2a): codes for one player or a group (`code`, `created_at`, `expires_at`,
  `max_players`, `players`). `players` counts the registrations; who they were is not
  recorded. A new group code ends the one before.
- `deletion_tombstones` (M2b): `identity_hash` and `deleted_at` of deleted accounts.
  Rows are removed after 120 days, once every backup with the account is gone.
  `/delete` removes the `users` row, so every table with player data must cascade
  from it; a test checks this.
- `task_exclusions` (M2c): the catalog tasks each player cannot do (`user_id`,
  `task_keys`), one row per player. The catalog is a file, `quests/tasks.toml`.
- `player_equipment` (M5b): what each player has at home (`user_id`, `equipment_keys`).
  Tasks that need equipment only go to players who have it. No row means the player was
  not asked yet, and counts as having nothing.
- `player_fitness` (M5b): how fit each player says they are (`user_id`, `strength`,
  `endurance`, each low, medium or high). It makes their exercises easier or harder. No row
  means the player was not asked yet, and gets the usual targets.
- `daily_tasks` (M5b): what each player's day began with (`user_id`, `day`, `targets`,
  `yesterday`): the tasks it can be made of, with the player's targets at the lowest rank,
  and the tasks of the day before, which are not repeated. Saved when the day is first
  needed, so a change of the catalog, the equipment or the fitness waits for the next day.
  The four assigned tasks and their targets, which grow with the rank, are calculated from it.
- `task_progress` (M3a): each player's total per task and local day (`user_id`, `day`,
  `task_key`, `done`). A "+5" button carries the total it was shown with and
  the one it leads to, and does nothing once the total has changed, so a double tap
  counts once.
- `xp_awards` (M3b): XP and stat points per player, local day and source (a task or the
  full clear). A day's rows are replaced whenever its progress changes, so repeating is
  safe and corrections count. Total XP, level, rank, stats and the streak are
  calculated from them. A day has the XP bonus and the targets of the rank it
  started with, so a promotion never changes a quest already begun.
- `rest_days` (M4a): each local day covered by a rest shield or sick mode (`user_id`,
  `day`, `cover`). Sick mode stores its days in advance and ending it removes those left.
- `penalty_quests` (M4b): the Penalty Quest due on a local day (`user_id`, `day`,
  `task_key`, `target`, `done`). XP lost by failing one is a negative row in `xp_awards`.
- `closed_days` (M4b): the last local day (`through`) the end-of-day job closed for each
  player. The job runs a minute after every quarter of an hour, because every timezone's
  midnight falls on one. Every step can be repeated, and after downtime it closes the
  days it missed. `missed_in_a_row` counts the last days without any progress: a player
  who is away gets no more Penalty Quests until they record something again.
- `sent_reminders` (M4b): the local days on which a player was told in the morning that a
  Penalty Quest is due (`user_id`, `day`). The worker sends these messages itself; only
  the bot process polls.
- `processed_updates` (M2d): the Telegram updates already taken on (`bot_id`,
  `update_id`, `processed_at`). An update is recorded before it is handled, so a
  crash can lose one but never handle it twice. Rows are removed after 7 days.
- Procrastinate's own tables, installed by the first Alembic migration.

### 2.4 Time

All domain code reads time through a `Clock` port. Production uses the system
clock. Dev and tests use a fake clock that can be advanced, either directly in
tests or with `rankrise dev advance-day`. A player's day runs from local midnight
to local midnight in their timezone (`DEFAULT_TIMEZONE` until they set one).
Players pick a region and city from buttons, after `/start`, under Settings or
with `/timezone`. Every new player must do this first: until then, every other screen
except Invite and data deletion shows the region menu instead. Chat platforms
do not share a player's timezone, and asking for their location would give us their
exact position.

## 3. Product and game design

Game rules, numbers and the System voice live in the private design repo,
`rankrise-design/game-design.md`, cloned next to this repo. It is the source of
truth for game design.

## 4. Configuration

Settings come from environment variables, read by pydantic-settings. In local
development they live in `backend/.env`, which is gitignored; only
`backend/.env.example` is committed.

| Variable | Needed from | Purpose |
|---|---|---|
| `ENV` | M1a | `dev`, `staging` or `prod`. `dev` enables the fake clock and dev commands |
| `LOG_LEVEL` | M1a | Default `INFO` |
| `TELEGRAM_BOT_TOKEN` | M1a | From @BotFather |
| `ADMIN_TELEGRAM_USER_ID` | M1a | Numeric Telegram user ID let in without an invite |
| `APP_VERSION`, `GIT_COMMIT` | M1a | Baked into the image at build time; logged and shown by `/start` |
| `DATABASE_URL` | M1b | `postgresql+psycopg://...` |
| `DEFAULT_TIMEZONE` | M1b | IANA timezone for new players. Default `UTC` |
| `HC_PING_HEARTBEAT` | M1c | healthchecks.io URL pinged by the worker heartbeat; optional |
| `DELETION_HASH_SALT` | M2b | Salt for hashing platform IDs in `deletion_tombstones`, 16 characters or more. Never change it. Without it `/delete` is unavailable |
| `DISCORD_BOT_TOKEN` | M6 | Discord Gateway bot |
| `HC_PING_BACKUP` | Ops | healthchecks.io URL pinged after a successful backup; optional |
| `R2_ACCOUNT_ID`, `R2_ACCESS_KEY_ID`, `R2_SECRET_ACCESS_KEY`, `R2_BUCKET` | Ops | Backup target; optional, but set all four or none |

## 5. Operations

- **Images**: multi-arch (amd64 and arm64), built natively per architecture in CI
  and published to `ghcr.io/<owner>/rankrise:sha-<commit>`.
- **Staging and production**: a Raspberry Pi running Docker Compose with
  Postgres, a one-shot migrate, the bot and the worker. Today it runs all four, from
  [`deploy/compose.yaml`](../deploy/compose.yaml); setup is in
  [`pi-setup.md`](pi-setup.md). The Pi is shared with other apps, so each
  service has memory and CPU limits.
- **Deploying**: each release goes to the Pi automatically. A systemd timer runs
  [`deploy/deploy.sh`](../deploy/deploy.sh) every 30 minutes; when a newer
  release tag exists, it sets `RANKRISE_TAG` (the image, `sha-<full commit>`) in
  the Pi's `.env`, downloads that release's `compose.yaml` and runs
  `docker compose up -d`, so migrate runs before the bot starts. If `up` fails,
  it restores the previous version. A release that adds a required setting
  needs it in the Pi's `.env` before the release PR is merged. To roll back,
  pause automatic deploys and set the previous tag, as long as that version
  works with the current schema (migrations are not undone).
- **Monitoring**: healthchecks.io. The worker pings `HC_PING_HEARTBEAT` every
  5 minutes; backups ping `HC_PING_BACKUP`.
- **Backups**: the worker uploads a `pg_dump` to Cloudflare R2 every night at
  03:00 UTC, with two retries; `rankrise backup` does it on demand. Without the
  `R2_*` settings backups are skipped. An R2 lifecycle rule deletes objects
  after 90 days. Setup and restore steps are in [`pi-setup.md`](pi-setup.md).
- **Retention**: see [`data-retention.md`](data-retention.md).

## 6. Engineering conventions

- Python 3.14, managed with uv; every dependency locked in `backend/uv.lock`.
- ruff (lint and format), mypy `--strict`, import-linter, pytest with at least
  80% coverage, Testcontainers for database tests.
- Conventional Commits for commits and PR titles; release-please cuts releases
  for the single `backend/` component.
- Renovate keeps dependencies current, weekly and grouped; GitHub Actions are
  pinned by commit SHA.

## 7. Milestones

The roadmap lives in the private design repo, `rankrise-design/roadmap.md`.
Each step of M1 ends with the bot deployed to the Pi.

## 8. Decisions

Each entry gives the choice, the main alternatives rejected and the reason.

- **Modular monolith.** One package and one image, with the contexts in section
  2.2. Rejected microservices and an unstructured single package: one person
  runs this on one Pi, so it needs one deployable unit with clear internal
  boundaries. Cost: boundaries rely on import-linter, not the network.
- **Ports and adapters per context, enforced by import-linter.** Rejected
  convention-only layering and separate packages per context: contracts run in
  CI and fail the build, and pure domain code gives fast tests. Cost: some
  boilerplate (ports, mappers) even for small features.
- **Python 3.14 with uv.** Rejected Python 3.15 (aiogram requires below 3.15)
  and Poetry or pip-tools: uv handles the interpreter, virtualenv, lockfile and
  Docker builds with one tool. Move to 3.15 once aiogram supports it.
- **Long polling, no public HTTP.** aiogram 3 long polling now, the Discord
  Gateway later. Rejected webhooks behind FastAPI or through a tunnel: both
  options here are outbound connections, so the Pi needs no inbound ports, TLS
  or DNS. Cost: one polling process per bot token.
- **Invite-only access, with personal and group links.** A group link can be posted
  where many people see it, and its limit of players and days bounds who gets in.
  Rejected only single-use links, because the admin had to send one to each player, and
  open registration: it would mean holding the data of any number of strangers and
  handling spam from anyone who finds the bot. Opening up later is easy; closing is not.
  Cost: whoever has a group link can pass it on, until it is full or replaced.
- **Platform-neutral identity.** `users` plus `identities`, unique on
  `(provider, external_id)`. Rejected the Telegram user ID as the primary key
  and per-platform user tables: game state hangs off `users.id`, registration is
  idempotent, and linking Discord later is a new row, not a migration. Cost: one
  identity lookup per chat event.
- **Message texts are HTML limited to `<b>`, `<i>` and `<blockquote>`.** The System
  voice (`chat/domain/voice.py`) writes these tags itself and escapes every value;
  the Discord adapter will translate them. Rejected a platform-neutral markup layer:
  it would add code before a second platform needs it. Cost: domain code knows three
  HTML tags.
- **One menu tree of inline buttons, without stored state.** `/start` opens the Main
  Menu, and each screen replaces the one before in the same message. Every screen has
  one parent (`chat/application/navigation.py`), and buttons carry everything they
  need. A message has at most four rows of three buttons; longer lists have pages. The
  other commands open their screen directly. Rejected commands as the main interface,
  and remembering each player's position: buttons need no typing, and old ones survive
  a restart. Cost: values in buttons already sent must keep their meaning.
- **Tasks in a TOML file, shipped with the code.** `quests/tasks.toml` explains its
  fields, is read with the standard library and is checked at startup and by tests.
  Rejected tasks as code, a file only on the Pi, and a table with an admin screen: the
  file is easy to edit, and every change is still reviewed, tested and versioned. Cost:
  changing a task needs a release. Released tasks are retired, never deleted, because
  history and buttons refer to them.
- **No AI.** Rejected letting a language model write texts or choose tasks and targets:
  fixed rules can do this from buttons and recorded progress, and they are predictable,
  testable and private. A model would add an outside service, checks on every answer and
  a fallback, for little gain. Reconsider if players need to write in their own words.
- **PostgreSQL 18, SQLAlchemy 2 async, psycopg 3.** Rejected SQLite and asyncpg:
  psycopg 3 is the one driver both SQLAlchemy and Procrastinate use, so there is
  a single driver and connection string. Cost: integration tests need a real
  Postgres (Testcontainers).
- **Procrastinate on the same Postgres; Alembic owns all schema.** Rejected
  Celery or arq with Redis, and in-process APScheduler: jobs live in the same
  database, are transactional with app data and survive restarts, and one
  `rankrise migrate` sets up everything. Cost: Procrastinate upgrades that change
  its schema need a matching Alembic migration.
- **Injectable `Clock` port.** Rejected patching `datetime` and freezegun-style
  libraries: time is an explicit dependency, and the fake clock's offset lives in
  `dev_clock` so the bot and worker share it (honoured only when `ENV=dev`).
  Cost: code must never call `datetime.now()` directly.
- **pydantic-settings, structlog JSON logs, healthchecks.io pings.** Rejected
  plain env reads with stdlib logging, and self-hosted Prometheus and Grafana:
  bad config fails fast, every log line carries version and commit, and a missed
  heartbeat alerts without any inbound endpoint. Cost: alerting depends on an
  external service.
- **Multi-arch images on GHCR, Compose on the Pi, backups to R2.** Rejected
  QEMU cross-builds and local-only backups: native arm64 runners avoid slow
  emulation (free on public repos), images are tagged `sha-<commit>`, and an R2
  lifecycle rule deletes backups after 90 days. Rejected keeping them for a year:
  old backups are rarely useful, and deleted players' data would live on in them.
  Cost: a restore must reapply deletions (`rankrise reapply-deletions`), and
  nothing older than 90 days can be restored.
- **The Pi pulls releases on a timer.** A systemd timer runs `deploy.sh` every
  30 minutes, and only releases are deployed. Rejected a GitHub Actions job that
  connects to the Pi over SSH through Tailscale, and a self-hosted runner on the
  Pi: the timer needs no inbound access, no secrets in GitHub and no extra
  service, and GitHub advises against self-hosted runners on public repos.
  Deploying releases only, not every merge, keeps shipping a deliberate step.
  Cost: up to 30 minutes of delay (`sudo systemctl start rankrise-deploy` skips
  it), and the script is checked by shellcheck and tried by hand, not by pytest.
- **R2 uploads with the standard library.** `platform/object_storage.py` signs a
  single `PUT` itself. Rejected boto3: a large, untyped dependency for one
  request. Cost: about 40 lines of signing code, tested against AWS's published
  example. Reconsider if we need listing, multipart uploads or downloads.
- **Conventional Commits, release-please, Renovate.** Rejected manual tags with
  Dependabot, and no release process: squash-merged PR titles become the
  changelog, release-please bumps the version, and Renovate batches updates
  weekly with GitHub Actions pinned by commit SHA. Cost: PR titles must be
  written carefully; CI checks the format.
- **Docs in this repo, game design and roadmap private.** Rejected ADR files
  (they duplicated this section) and keeping everything public: architecture
  reasoning stays next to the code it explains, while game rules and the
  roadmap live in the private `rankrise-design` repo.
