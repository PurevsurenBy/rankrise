# Data retention

How long Rankrise keeps each kind of data, and how deletion works. Rankrise
stores only what the game needs: a display name, a timezone, platform account IDs,
the tasks a player cannot do, their equipment at home, how fit they say they are and
game history. It does not store message contents beyond what a command needs.

## Retention periods

| Data | Kept for | How it is removed |
|---|---|---|
| `processed_updates` (Telegram update IDs used to drop duplicates) | 7 days | Daily cleanup job |
| Container logs | 14 days | Docker log rotation on the host |
| Invite codes | Indefinitely | Not removed; they hold no personal data |
| Equipment at home, fitness answers and the tasks a player cannot do | While the account exists | Removed by `/delete` |
| Quest, penalty and XP history, and the days covered by rest shields or sick mode | While the account exists | Removed by `/delete` |
| Deletion tombstones (salted hashes) | 120 days | Daily cleanup job; they must outlive the backups |
| Backups | 90 days | Cloudflare R2 lifecycle rule (see `plan.md`, Operations) |

## Deleting an account

A player can send `/delete` at any time. After a confirmation step:

1. Every row belonging to the player is removed **immediately**: user, identities,
   equipment, fitness, limits, quests, penalties, progress, XP, stats, rest and sick days.
2. A **salted hash** of each of their platform IDs (for example
   `sha256(DELETION_HASH_SALT + "telegram:" + external_id)`) is stored in
   `deletion_tombstones`, with the deletion time. The raw ID is not kept.
3. The bot confirms the deletion in the System voice.

### Restores

Never restore a backup older than 90 days: the tombstones it needs may be gone.
Backups taken before the deletion still contain the player's data until they age
out. After restoring a backup, and before the bot starts, an operator **must** run:

```bash
rankrise reapply-deletions --newer-database <replaced database>
```

It copies the tombstones of the database being replaced, because the backup does
not know about later deletions. Then it hashes every identity in the restored
database and purges the players that match a tombstone. An account registered
again after its deletion is a new player and is kept.

If the replaced database is lost, run it without the option. Deletions made after
the backup was taken are then lost too. [`pi-setup.md`](pi-setup.md) section 6 has
the full steps.

## Status

Backups run once R2 is configured. This document
describes the target behaviour so that each piece is built to match it.
