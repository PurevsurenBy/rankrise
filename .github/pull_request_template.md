## What and why

<!-- One or two sentences. Link the issue or milestone (M0, M1, ...). -->

## How it was tested

<!-- Commands run, tests added, manual checks (e.g. /start against the dev bot). -->

## Checklist

- [ ] PR title follows Conventional Commits (`feat: ...`, `fix(game): ...`)
- [ ] `just lint` and `just test` pass (ruff, mypy, import-linter, pytest)
- [ ] Tests added or updated for the change
- [ ] ADR added or updated under `docs/adr/` if a decision changed
- [ ] `docs/game-design.md` updated if a game rule or number changed
- [ ] No secrets committed; new settings added to `backend/.env.example`
