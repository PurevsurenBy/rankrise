## What and why

<!-- One or two sentences. Link the issue or milestone (M0, M1, ...). -->

## How it was tested

<!-- Commands run, tests added, manual checks (e.g. /start against the dev bot). -->

## Checklist

- [ ] PR title follows Conventional Commits (`feat: ...`, `fix(game): ...`)
- [ ] `just lint` and `just test` pass (ruff, mypy, import-linter, pytest)
- [ ] Tests added or updated for the change
- [ ] `docs/plan.md` Decisions updated if an architectural decision changed
- [ ] Private design docs updated if a game rule or number changed
- [ ] No secrets committed; new settings added to `backend/.env.example`
