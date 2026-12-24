# Data retention

How long Rankrise keeps each kind of data, and how deletion works. Rankrise
stores only what the game needs: a display name, a timezone, platform account IDs
and game history. It does not store message contents beyond what a command needs.

## Retention periods

| Data | Kept for | How it is removed |
|---|---|---|
| `processed_updates` (Telegram update IDs used to drop duplicates) | 7 days | Daily cleanup job |
| Container logs | 14 days | Docker log rotation on the host |
| `ai_usage` (token counts and cost per AI call) | 12 months | Monthly cleanup job |
| Invite codes | Indefinitely | Not removed; they hold no personal data |
| Quest and XP history | While the account exists | Removed by `/delete` |
| Backups | Age out within 12 months | Cloudflare R2 lifecycle rule (see `plan.md`, Operations) |

## Deleting an account

A player can send `/delete` at any time. After a confirmation step:

1. Every row belonging to the player is removed **immediately**: user, identities,
   quests, progress, XP, stats, titles and AI usage.
2. A **salted hash** of each of their platform IDs (for example
   `sha256(DELETION_HASH_SALT + "telegram:" + external_id)`) is stored in
   `deletion_tombstones`, with the deletion time. The raw ID is not kept.
3. The bot confirms the deletion in the System voice.

### Restores

Backups taken before the deletion still contain the player's data until they age
out. After restoring a backup, an operator **must** run:

```bash
rankrise reapply-deletions
```

It hashes every identity in the restored database, finds those that match a
tombstone and purges the matching players again.

A restore also replaces `deletion_tombstones` with the backup's older copy. So
the restore runbook first exports the live tombstones, then restores, re-imports
the exported tombstones and only then runs `reapply-deletions`. That way,
deletions made after the backup was taken are not lost.

## Status

`deletion_tombstones`, `/delete` and `rankrise reapply-deletions` are built in
**M2**. `processed_updates` arrives in M2 and `ai_usage` in M5. Backups run once
R2 is configured. This document describes the target behaviour so that each piece
is built to match it.
