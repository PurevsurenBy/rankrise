# Rankrise

Rankrise is an invite-only Telegram bot that turns daily habits into an RPG.
Every day the System hands you a Daily Quest of four habit tasks. Clearing it
earns XP, levels, stats, titles and, eventually, promotion through the ranks
from E to S. Skipping it earns you a Penalty Quest.

It is a single Python service: a Telegram bot using long polling and a background
worker, both backed by PostgreSQL. There is no public HTTP endpoint.

- Architecture and operations: [`docs/plan.md`](docs/plan.md)
- Data retention: [`docs/data-retention.md`](docs/data-retention.md)

## License

[MIT](LICENSE)
