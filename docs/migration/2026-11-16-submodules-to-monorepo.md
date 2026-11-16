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

## Branches

- feature/reminder-widget-task-meta preserved from Milly-frontend; 10 commits ahead of main, 22 commits behind.
- backend feature/user-topics was fully contained in main and removed.

## Verification

See docs/superpowers/plans/2026-11-16-monorepo-migration.md.
