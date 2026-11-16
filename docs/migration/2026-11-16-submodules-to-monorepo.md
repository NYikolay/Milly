# Submodules to monorepo migration

Date: 2026-11-16

## Source repositories

| Component | Repository | Original HEAD |
|---|---|---|
| root | NYikolay/Milly | 98efb74a6e7f39693bb7c1d41f5abe26e2c017b4 |
| backend | NYikolay/Milly-backend | fc726e6814ff6e264ac98205e6c8e2f017a0aa1e |
| bot | NYikolay/Milly-bot | 2e48b900f954c6d70cd5a20efe53fa0c77473c9a |
| frontend | NYikolay/Milly-frontend | bea2575e53214794a713a1cb5cb198c9f0605a18 |

## Merge commits

```
a873c04 merge: import frontend history
424f5b2 merge: import bot history
504dc56 merge: import backend history
1bcf208 merge: bring /start onboarding into main
```

The first three are the migration imports; `1bcf208` is a merge already present in the imported bot history.

## Rewritten HEADs

| Component | Original HEAD | Rewritten HEAD |
|---|---|---|
| backend | `fc726e6` | `4dea92c` |
| bot | `2e48b90` | `59f5b23` |
| frontend | `bea2575` | `8c1802f` |
| frontend feature/reminder-widget-task-meta | `7a84917` | `2435373` |
| root | `98efb74` | `98efb74` (history preserved); monorepo main `b3f1815` |

## Branches

- feature/reminder-widget-task-meta preserved from Milly-frontend; 10 commits ahead of the imported frontend main (`8c1802f`) and 22 behind it. Relative to monorepo main it is 10 ahead and 263 behind.
- backend feature/user-topics was fully contained in main and removed.

## Post-import changes

The import merges are exact; the bot tree at `424f5b2:bot` equals the original bot tree (`4fc18fc`). `HEAD:bot` differs only because of the post-import commit:

- `b3f1815` — `bot/.pre-commit-config.yaml` adds top-level `files: ^bot/` and runs the pre-push pytest hook in `bot/`; `bot/AGENTS.md` corrects the repository statement for the monorepo.

## Verification

See docs/superpowers/plans/2026-11-16-monorepo-migration.md.
