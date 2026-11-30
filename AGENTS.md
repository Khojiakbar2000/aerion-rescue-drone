# AERION repository workflow

## GitHub and branches

- AERION origin: https://github.com/Khojiakbar2000/aerion-rescue-drone.git
- Original SAGE-UAV source is retained as the `upstream` remote.
- Use `develop` for ongoing implementation work. `master` is the stable branch; do not use `main` for AERION releases.
- When publishing completed work, commit and push `develop` first, switch to `master`, merge `develop` into `master`, and push `master`.
- Begin subsequent implementation work by switching back to `develop`.
- Preserve existing repository history. Do not force-push or rewrite published history as part of this workflow.

## Project boundaries

- Preserve the original SAGE-UAV simulation unless the user explicitly requests changes.
- AERION's standalone app lives in `aerion/`. Follow the frontend's nested AGENTS.md when editing it.
- Do not commit local environments, node_modules, generated builds, secrets or evaluation datasets. The documented licensed example clip and its actual saved analysis records are intentional repository assets.
