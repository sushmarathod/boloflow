# Contributing to BoloFlow

## Branches

Name your branch after yourself and the task ID from your task file:

- `pavan/<task-id>-<short-name>`, e.g. `pavan/P2-tools`
- `sathvika/<task-id>-<short-name>`, e.g. `sathvika/S4-field-sales-endpoints`
- `sushma/<task-id>-<short-name>`, e.g. `sushma/manager-agent`

## Pull requests

- Keep pull requests **small**: one task, or part of one. Open them into `main`.
- Fill in the pull request template (task IDs, what changed, how you tested it, whether the contract changed).
- **Sushma reviews and merges.** Don't push straight to `main`.

## Progress tracking

- Tick the checkboxes in your task file (`docs/Tasks_<name>.md`) as you finish items, and push it with your work. The repo is the progress tracker.

## Contract changes

- The shared backend API contract is in [docs/BoloFlow_Implementation_Plan.md](docs/BoloFlow_Implementation_Plan.md), **section 6**.
- Any change to a path, field name or status value **goes through Sushma first**. Update the plan's section 6, tell the other person, and only then change the code.

## Secrets

- **Never commit secrets:** `.env` files, API keys, or service-account JSON keys.
- Put your values in `.env` (git-ignored). Copy `.env.example` to start.
- Run `git status` before every commit and check that no secret files are staged.
- Synthetic data only. Never use real customer or employee data.
