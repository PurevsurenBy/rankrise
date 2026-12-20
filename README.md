# Rankrise

Rankrise is an invite-only Telegram bot that turns daily habits into an RPG.
Every day the System hands you a Daily Quest of four habit tasks. Clearing it
earns XP, levels, stats, titles and, eventually, promotion through the ranks
from E to S. Skipping it earns you a Penalty Quest.

It is a single Python service: a Telegram bot using long polling and a background
worker, both backed by PostgreSQL. There is no public HTTP endpoint.

- Architecture and operations: [`docs/plan.md`](docs/plan.md)
- Data retention: [`docs/data-retention.md`](docs/data-retention.md)
- Running on a Raspberry Pi: [`docs/pi-setup.md`](docs/pi-setup.md)

## Run it locally

You need [uv](https://docs.astral.sh/uv/), [just](https://just.systems/) and
[Docker](https://docs.docker.com/get-docker/) with Compose, plus
a Telegram bot token for development from [@BotFather](https://t.me/BotFather).

```bash
cp backend/.env.example backend/.env   # then fill in the token and your Telegram user ID
just sync                              # install dependencies
just db                                # start Postgres in Docker
just migrate                           # create the tables
just bot                               # run the bot; Ctrl+C to stop
```

Send `/start` to your dev bot. Other recipes: `just lint`, `just test`, `just fmt`,
and `just up` to run the whole stack in Docker.

## License

[MIT](LICENSE)
