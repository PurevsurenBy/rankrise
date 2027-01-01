# Rankrise

[![CI](https://github.com/PurevsurenBy/rankrise/actions/workflows/ci.yml/badge.svg?branch=master)](https://github.com/PurevsurenBy/rankrise/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/PurevsurenBy/rankrise)](https://github.com/PurevsurenBy/rankrise/releases/latest)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

**A Telegram bot that turns daily habits into an RPG.**

Every day the System hands you a Daily Quest of four habit tasks. Clear it to earn XP,
level up and climb the ranks from E to S. Miss it, and a Penalty Quest is waiting for you
in the morning.

![A Daily Quest in Telegram: four tasks to tick off, the level with its progress bar, and one button per task](docs/images/daily-quest.png)

## How it works

1. **Set up in a minute.** Pick your region, mark the equipment you have at home, answer
   two questions about your fitness and rule out the tasks you cannot do. It is all
   buttons, with nothing to type.
2. **Get your quest.** The System chooses four tasks, a mix of exercise and calmer habits.
   They stay the same all week, so habits can form, and change every Monday.
3. **Record progress** as you go, until midnight in your own timezone.
4. **Rise, or fall.** Full clears build your streak and your level. A higher rank earns more
   XP and sets higher targets. Fail a Penalty Quest and you lose XP, maybe even your rank.

## What is in it

- **Tasks you can measure.** Every task is a count or an amount of time, from push-ups and
  walking to reading, deep work and meditation.
- **Made for your home.** Dumbbells, a kettlebell, a pull-up bar, a resistance band, a jump
  rope or a bike unlock more tasks. You never get one that needs something you don't have.
- **Made for your level.** Exercises start easier or harder, depending on how fit you are.
- **Five stats:** Strength, Vitality, Intellect, Focus and Spirit.
- **Room for real life.** Rest shields and sick mode protect your streak, and a task that
  hurts can be ruled out at any time.
- **Your data stays yours.** The bot stores only what the game needs, and you can erase
  your account from Settings. See [data retention](docs/data-retention.md).

## Can I play?

Yes, while there are places left:
**[join Rankrise on Telegram](https://t.me/RankriseSystemBot?start=QQWC_lsTHesG)**.
This invite is for the first 30 players and ends on 1 April 2027. Rankrise is a hobby
project that is still changing, so expect a few rough edges.

The bot stores your Telegram name and ID, your timezone, your equipment, your fitness
answers, the tasks you cannot do, and your quest history with any rest or sick days. You can delete your data in
the bot at any time, under Settings. [Data retention](docs/data-retention.md) has the
details, including how long backups are kept.

Questions, problems or ideas? [Open an issue](https://github.com/PurevsurenBy/rankrise/issues/new).
Issues are public, so leave out anything personal.

Without an invite, the bot does not answer. But you can run your own, for yourself and your
friends. Try it [on your computer](#run-it-locally) first, or host it
[on a Raspberry Pi](docs/pi-setup.md).

## Under the hood

One Python package runs as two processes, a bot and a background worker. PostgreSQL holds
everything, including the job queue. The bot fetches its messages from Telegram, so the
server needs no open port, domain or webhook.

```mermaid
flowchart LR
    player([Player]) <--> telegram[Telegram]
    telegram <-->|long polling| bot[Bot]
    bot <--> db[(PostgreSQL)]
    db <--> worker[Worker]
    worker -->|morning messages| telegram
    worker -->|nightly backups, optional| r2[Cloudflare R2]
```

- **Built with** Python 3.14, aiogram, SQLAlchemy, Alembic, Procrastinate and Docker.
- **Structured as** a modular monolith. Import rules between its parts are checked in CI.
- **Tested** against a real PostgreSQL, with strict type checking.
- **Delivered** as a container image with every release, which the Raspberry Pi can install
  by itself.

[`docs/plan.md`](docs/plan.md) explains the architecture, and the reason for each decision.

## Run it locally

You need [uv](https://docs.astral.sh/uv/), [just](https://just.systems/) and
[Docker](https://docs.docker.com/get-docker/) with Compose, plus
a Telegram bot token for development from [@BotFather](https://t.me/BotFather).

```bash
git clone https://github.com/PurevsurenBy/rankrise.git
cd rankrise
cp backend/.env.example backend/.env   # then fill in the token and your Telegram user ID
just sync                              # install dependencies
just db                                # start Postgres in Docker
just migrate                           # create the tables
just bot                               # run the bot; Ctrl+C to stop
```

Send `/start` to your bot. Penalty Quests and morning messages come from the worker, so
run `just worker` in a second terminal for those.

| Command | What it does |
|---|---|
| `just up` | Run everything in Docker: Postgres, the bot and the worker |
| `just logs` / `just down` | Follow the logs / stop it |
| `just advance-day 3` | Jump three days ahead, to see what happens (development only) |
| `just lint` / `just test` | Run the checks and tests (the tests need Docker) |
| `just fmt` | Format the code |

To add or change a task, edit
[`tasks.toml`](backend/src/rankrise/quests/tasks.toml). It explains its own fields.

## Documentation

- [Plan](docs/plan.md): architecture, configuration, operations and decisions
- [Raspberry Pi setup](docs/pi-setup.md): hosting, automatic updates, backups and restoring
- [Data retention](docs/data-retention.md): what is stored, for how long, and how it is deleted

## License

[MIT](LICENSE)
