# renovate-config

Shared Renovate baseline preset for all kepler repositories
(orgs: `fits-ki`, `Sternwarte-Hof`, `Feigel-IT-Services`, `Schachfreunde-Bad-Steben`).

## Usage

Every repository keeps a minimal `renovate.json` that extends this preset and only
carries project-specific settings (groups, ignorePaths, constraints, dedicated
approval rules, deliberate overrides):

```json
{
  "$schema": "https://docs.renovatebot.com/renovate-schema.json",
  "extends": ["github>fits-ki/renovate-config"],
  "ignorePaths": ["..."],
  "packageRules": ["..."]
}
```

Renovate resolves `github>fits-ki/renovate-config` to `default.json` on this repo's
default branch (`main`). Changes to the preset therefore go through
`develop` -> release PR -> `main`, like any release. A merged preset change affects
all consuming repositories on their next Renovate run.

## Baseline contract

- All dependency PRs target `develop` only (`baseBranchPatterns`).
- Routine updates run Mondays 00:00-08:00 Europe/Berlin; `updateNotScheduled: false`
  blocks routine branch updates outside the window.
- `automerge: false` at top level, with `platformAutomerge: true`,
  `automergeType: "pr"`, and `automergeStrategy: "squash"`:
  non-`0.x` `patch` and `minor` updates on `develop` (excluding
  `vulnerabilityAlerts`, `dockerfile`/`docker-compose`, and Sperrliste packages)
  opt out of `dependencyDashboardApproval`, batch into `"non-major dependencies"`,
  and auto-merge once all checks (`minimumReleaseAge: 3 days`, CI) are green.
- `ignoreTests: false` keeps CI signal on dependency updates.
- `minimumReleaseAge: 3 days` and `internalChecksFilter: strict` hold back
  freshly published releases (supply-chain margin; with the weekly cadence the
  extra delay is negligible).
- `ignoreUnstable: true` (explicit), `ignoreScripts`
  and `ignorePlugins` (no install-time scripts/plugins during updates),
  `semanticCommits` for conventional-commit PR titles, `pinDigests: true`
  globally (Docker images and GitHub Actions pinned to digests),
  `postUpdateOptions: pnpmDedupe` for pnpm lockfile hygiene.
- Extended presets: `:separateMultipleMajorReleases` (one PR per major version)
  and `group:react` (react/react-dom batched where present).
- Rate limits: `prHourlyLimit: 1`, `prConcurrentLimit: 2`, `branchConcurrentLimit: 2`
  (throttles parallel Renovate bursts to protect the 10-slot `vps-dev-runner` pool).
- `dependencyDashboard: true` — the dashboard issue is the control surface for
  pending and approval-gated updates.
- **Approval-gated by default, auto-merge for safe non-majors:**
  `dependencyDashboardApproval: true` at top level, inside `lockFileMaintenance`,
  and inside `vulnerabilityAlerts`. Only non-`0.x` `patch`/`minor` updates on
  `develop` (outside Sperrliste, Docker, and security alerts) create batched PRs
  automatically and squash-merge when green. Majors, `0.x` updates, pins,
  lockfile maintenance, security alerts, Docker updates, and Sperrliste packages
  remain in "Pending Approval" until ticked in the Dependency Dashboard.
- `configMigration: false` — no automatic config-migration PRs.
- `osvVulnerabilityAlerts: true` adds the OSV feed next to GitHub's advisory data.
- `pinDigests: true` pins actions and Docker references to digests; keep
  `# vX.Y.Z` version comments on pinned GitHub Actions.
- Lockfile maintenance runs weekly on Tuesdays 00:00-07:00 Europe/Berlin
  (`* 0-6 * * 2`), decoupled from the Monday routine update window.
- PR labels: `dependencies` on all PRs, `dependencies` + `security` on
  vulnerability PRs.

### Package rules in the preset

1. **Non-major auto-merge (`develop`)**: non-`0.x` `patch` and `minor` updates
   (excluding security alerts) batch into `non-major dependencies` with
   `dependencyDashboardApproval: false` and `automerge: true`.
2. **CI and infrastructure batch**: compatible (non-major) updates from
   `github-actions`, `dockerfile` and `docker-compose` managers are
   grouped into `CI and infrastructure` when not approval-gated.
3. **Sperrliste & Docker guards**: `dockerfile`/`docker-compose` and blocked
   packages (`typescript`, `vite`, `symfony/yaml`, `bnomei/kirby-mcp`,
   `concurrently`, `php`, `shivammathur/setup-php`, `spatie/laravel-activitylog`,
   `bezhanSalleh/filament-logger`, `openapi-typescript`) require dashboard
   approval and keep `automerge: false`.
4. **Major updates** (last): require manual approval in the Dependency Dashboard
   and keep `automerge: false`.

## Vulnerability updates — approval required, otherwise ungated

Renovate's built-in `vulnerabilityAlerts` default sets
`dependencyDashboardApproval: false`; the preset overrides it with `true`, so
security fixes also wait for a tick in the Dependency Dashboard. Once approved
they run at any time, with no minimum release age, no grouping and no PR/branch
limits — and still no automerge. Check the dashboard (and Dependabot alerts)
regularly so security fixes are not left pending. **After a critical security PR lands on `develop`, ship it
to `main` through the hotfix/release path instead of waiting for the next regular
release.**

## What stays in each repository

- `ignorePaths` (project layout differs).
- Project-specific `packageRules`: dependency batches
  (`Application dependencies`, `Website dependencies`, ...), tool families
  (Laravel, Electron, Tailwind, Astro, ...), dedicated approval rules
  (runtime upgrades, pinned provenance artifacts, tool constraints) and their
  JSONata guards.
- `constraints`, `customManagers`, `customDatasources`, `rangeStrategy` and other
  manager-level settings.
- Deliberate baseline overrides (e.g. a longer `minimumReleaseAge`, tighter
  concurrent limits).

## Changing the preset

1. Branch from `develop`, open a PR against `develop`.
2. Release to `main` like any release.
3. The next Renovate run in every consuming repo picks the new baseline up;
   verify against one repo's dry run / dependency dashboard before assuming a
   fleet-wide effect.

### Validation

CI runs the Python baseline tests plus the actual repository-preset validator:

```sh
python3 -m unittest discover -s tests -v
npx --yes --ignore-scripts --package=renovate@44.176.2 --call '
  set -eu
  RENOVATE_VALIDATOR="$(command -v renovate-config-validator)"
  export RENOVATE_VALIDATOR
  node --test tests/validation.test.mjs
  node scripts/validate-preset.mjs "$RENOVATE_VALIDATOR" default.json
'
```

The helper first runs `--strict --no-global` so global-only options are
rejected. It then uses the **same pinned Renovate installation** to recursively
resolve `extends`, validate the resulting repository configuration and reject
inherited automerge activation. An unresolved preset is a failure, not a
warning to ignore. The Node regression tests exercise this actual helper with
valid and invalid temporary configurations; the real baseline remains unchanged.

A plain `renovate-config-validator --strict default.json` is insufficient:
explicit filenames default to global-config validation, and the CLI does not
resolve top-level `extends`. The helper uses Renovate's internal resolver API;
tool upgrades must pass the same regression tests before merging.
