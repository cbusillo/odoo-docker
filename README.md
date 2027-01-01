# odoo-docker

Base Odoo runtime image.

This repository owns the Community base runtime builds declared in
[image-variants.json](image-variants.json). It builds a
runtime from resolved upstream Odoo source, then layers in `uv`,
PostgreSQL 19 client tools, and compatibility paths used by downstream
deployment tooling. The 19 client dumps and restores today's PostgreSQL 17
servers and the PostgreSQL 19 servers products move to next. The runtime
also includes the Launchplane substrate needed by Launchplane-managed Odoo
lanes.

This repository provides a stable base runtime for downstream project images.

## Direction and Contributions

The Director's [overall DIRECTION.md](https://github.com/cbusillo/direction/blob/HEAD/DIRECTION.md)
sets priorities and stop boundaries. This repository has no separate
DIRECTION.md. [AGENTS.md](AGENTS.md) is the agent-instruction entry point;
[`.github/github.json`](.github/github.json) records validation commands and
repository workflow metadata.

Use the maintained [executing loop](https://github.com/cbusillo/codex-skills/blob/main/skills/references/executing-loop.md)
for issue-backed work. Image publishing follows the CI release model below;
tenant runtime deployment is owned by Launchplane.

## Images

- `runtime`: base Odoo runtime, PostgreSQL client, and uv tooling. The image
  contains the built Python environment, RTL CSS tooling, and required shared
  libraries. Native compilers and Linux headers stay in the build stages.
- `runtime-devtools`: `runtime` plus the native toolchain, development headers,
  npm, and Playwright-managed Chromium. Use this image to build Python packages
  that need a compiler.

Both images default to the `ubuntu` user for compatibility with existing
restore and SSH mount workflows.

Each series in `image-variants.json` owns its Python patch version.
CI builds and publishes Community 20 runtime and devtools images for
`linux/amd64`. Builds and runtime smoke checks read the same series selection.
Local builds select it from
`ODOO_SOURCE_REF`; `PYTHON_VERSION` can override it for an unpublished trial.

## Local Python Inspections

Run `qualityGate.inspection.command` from [`.github/github.json`](.github/github.json)
with [agent-catalog's `inspect-python`](https://github.com/cbusillo/agent-catalog/blob/main/docs/python-inspection.md)
from this checkout. Record the result. Exit 0 means clean, 1 means findings,
and 2 means UNKNOWN. Resolve the reported cause before counting an UNKNOWN
run as inspection evidence.

`uv sync --locked` installs the development dependencies for the Python
helpers. The preparation command also syncs the locked `inspection` group
for Python inspection. This environment does not determine
image dependencies. The Docker build excludes `.venv`, `pyproject.toml`, and
`uv.lock` from its context.

The inspector runs `qualityGate.inspection.prepare` in its private copy.
For interactive PyCharm setup, run that prepare command in the exact checkout.
Devkit resolves the current revision for the
Dockerfile's `ODOO_SOURCE_REF` and exports the source and community addon
stages with Docker Buildx. The sources live in the external Devkit cache and appear as
content roots alongside this checkout's runtime health addon and test
fixtures. The standalone readiness and valuation shell fixtures declare their
addon context in non-installable manifests. The catalog inspector selects its
profile when it opens the copy.

If this checkout has a local `odoo-ide-source.pth` from the previous setup,
remove it from the virtual environment so PyCharm sees only the build's Odoo
source.

## Devtools Addon Paths

- `runtime` stays runtime-first and does not write IDE-oriented Python path
  entries.
- `runtime-devtools` writes a minimal `odoo_paths.pth` for generic non-core
  source and addon roots used in local development tooling:
  - `/odoo`
  - `/opt/project/addons`
  - `/opt/extra_addons`
- `runtime-devtools` exposes Playwright-managed Chromium through `CHROME_BIN`
  at `/usr/local/bin/chromium-playwright`.

## Launchplane Runtime Substrate

The image-owned health addon uses Odoo's native short version format, which
the selected runtime prefixes with its major version. Its manifest can be
installed on both 19 and 20. This does not qualify every image or downstream
addon for 20; the versioned image and tenant ports retain their own gates.

The image reserves `/opt/launchplane/addons` for image-owned Odoo addons that
support Launchplane-managed runtime behavior. These addons are separate from
upstream Odoo source, downstream project addons in `/opt/project/addons`, and
shared business addons in `/opt/extra_addons`.

The 20.0 images also place MuK's LGPL-3 Community backend theme there:
`muk_web_theme` and its nine `muk_web_*` dependencies from
[muk-it/odoo-modules](https://github.com/muk-it/odoo-modules), pinned by
`MUK_MODULES_REV` in the [Dockerfile](Dockerfile). None of them installs by
itself. A product adopts the theme in its own change: it repins to an image
pair that carries it and installs `muk_web_theme`. Products should not bring a
second copy of these modules. `muk_web_enterprise_theme` is never shipped
because it needs Odoo Enterprise. The packaged MuK AppsBar patch adds one button beside the home-grid button
in the top bar that steps through Large, Small and Hidden, saved in each person's existing app bar
preference. Its inline arrow-to-bar icon shows what the next click does: collapse while the bar is Large or
Small, expand while it is Hidden. Odoo 20's icon set has none. A thin divider keeps it grouped with the grid button. When the footer still contains
Odoo's stock placeholder, the sidebar displays the active company's web logo. Custom footer images
and empty footers keep their configured behavior.

The 20.0 images also carry OCA's AGPL-3 `document_page` and its
`document_knowledge` dependency from [OCA/knowledge](https://github.com/OCA/knowledge),
pinned by `OCA_KNOWLEDGE_REV`. They do not install by themselves either; a
product gets them through the house-standard module in
`odoo-shared-addons`. The build refuses a module whose manifest does not carry
the expected license.

The 20.0 images also carry OCA's AGPL-3 `document_page_approval` from the
[unmerged 20.0 port](https://github.com/OCA/knowledge/pull/669), pinned separately
by `OCA_KNOWLEDGE_APPROVAL_REV`. Products opt in by installing the addon. On
installation it marks existing page history approved. The
[page approval patch](patches/20.0-document-page-own-approval.patch) adds a
shortcut for approvers to approve their own pending change from the page after
saving. Upgrade `document_page_approval` on existing databases to load the
updated form. When the port merges, move the addon into the merged Knowledge
module set, remove the separate pin, and retire or rebase the patch.

The 20.0 images also carry OCA's AGPL-3 `web_dark_mode` from
[OCA/web](https://github.com/OCA/web/tree/20.0/web_dark_mode), pinned by
`OCA_WEB_REV`. House Standard installs it to select Odoo's backend light or
dark bundle per user. MuK's Community theme supplies the dark palette.

The 20.0 images carry OCA's LGPL-3 `project_key` from
[OCA/project](https://github.com/OCA/project/tree/20.0/project_key), pinned by
`OCA_PROJECT_REV`. Installing it backfills project and task keys and creates a
number sequence per project. The
[archived-project patch](patches/20.0-project-key-archived-backfill.patch)
includes archived projects and tasks so task numbering works when they are
unarchived. The [Kanban patch](patches/20.0-project-key-kanban-nowrap.patch)
keeps task numbers on one line on the board. Upgrade `project_key` on
existing databases to load the updated view. Remove each patch when the OCA
pin contains its fix.

Sites can also explicitly install AGPL-3 `project_timeline` from the
[unmerged 20.0 port](https://github.com/OCA/project/pull/1887), pinned separately
by `OCA_PROJECT_TIMELINE_REV`. It installs AGPL-3 `web_timeline` from the existing
`OCA_WEB_REV` pin as a dependency. The bundled
vis-timeline 7.7.3 declares MIT or Apache-2.0. The image dependency scan does
not inventory the vendored JavaScript bundle.

The 20.0 images also carry OCA's opt-in AGPL-3 `repair_timesheet` from
[OCA/repair 19.0](https://github.com/OCA/repair/tree/7449852e19ef6e328aaa2a82c74c208960e0e19a/repair_timesheet),
pinned by `OCA_REPAIR_TIMESHEET_REV`. The
[20.0 port](patches/20.0-repair-timesheet.patch) keeps the upstream module
and adapts it to Community 20. Remove the local port and move the pin to the
20.0 source when OCA publishes the module there.

The 20.0 images carry OCA Product Sequence from the
[unmerged 20.0 port](https://github.com/OCA/product-attribute/pull/2445) pinned
by `OCA_PRODUCT_ATTRIBUTE_REV`. Installation is opt-in. The image omits the
upstream pre-install hook so existing internal references and barcodes survive
adoption. By default, an omitted reference on create or an explicit `/` on
variant create or write requests a number. An addon can override
`product.product._is_product_sequence_placeholder(code)` to pass an explicit
reference through to the native create or write, including template inverse writes.

The 20.0 images also carry OCA Audit Log (`auditlog`, AGPL-3) from the
[20.0 migration PR](https://github.com/OCA/server-tools/pull/3771), pinned by
`OCA_SERVER_TOOLS_REV`. Each product can explicitly install the module and
subscribe audit rules for the models it chooses. Default database initialization
leaves Audit Log uninstalled. The image applies the pending ORM writes before
full audit snapshots using the [OCA correction](https://github.com/OCA/server-tools/pull/3718).
It also restores Audit Log wrappers when an automation rule change rolls back
and Odoo rebuilds the worker's model methods.

The 20.0 images also carry OCA Improved Name Search
(`base_name_search_improved`, AGPL-3) from the
[20.0 migration PR](https://github.com/OCA/server-tools/pull/3854), pinned by
`OCA_SERVER_TOOLS_NAME_SEARCH_REV`. It matches every typed word, in any order,
across a model's name and the fields a product adds. Installing it changes no
search until a product enables a model and lists that model's fields in its own data.

The 20.0 images carry OCA Helpdesk (`helpdesk_mgmt`, AGPL-3) from
[OCA/helpdesk](https://github.com/OCA/helpdesk/tree/20.0/helpdesk_mgmt), pinned
by `OCA_HELPDESK_REV`. The module includes the customer ticket portal, and each
product can install it explicitly.

`launchplane_runtime_health` is loaded as a server-wide module by default. It
exposes `GET /launchplane/health` with `auth="none"` and `save_session=False`
so Launchplane can verify the exact runtime serving a public lane without
depending on tenant database or Website state. The endpoint returns JSON shaped
like:

```json
{"runtime_identity":null,"status":"pass"}
```

When `LAUNCHPLANE_RUNTIME_IDENTITY_JSON` is present and valid, the parsed object
is returned as `runtime_identity`. If the variable is present but malformed, the
endpoint returns a failing response instead of echoing raw environment text.

### Release commit in Odoo's version

Odoo offers open pages a **Refresh** button when its version text changes. The
image adds the release's commit to that text, such as `20.0-8160c491f742`, so
products do nothing for it. `version_info` and the series stay Odoo's own.

The commit is `ODOO_RELEASE_COMMIT`, or else `source_git_ref` from
`LAUNCHPLANE_RUNTIME_IDENTITY_JSON`. Only 40 hexadecimal characters count, and an
invalid `ODOO_RELEASE_COMMIT` does not fall back. An empty one counts as unset.
`odoo.release.deployed_commit` holds the result.

Without a commit the version stays plain. If `PLATFORM_INSTANCE` is also set to
anything but `local`, `dev` or `development`, Odoo still starts, logs an error,
and `/launchplane/health` returns 500 with `release_commit_error`.

Downstream runtime overrides must preserve `/opt/launchplane/addons` in the
effective addons path and `base,web,launchplane_runtime_health` in the effective
server-wide modules. `/odoo/odoo-bin` normalizes server-mode invocations to keep
those image-owned defaults present.

### Private database readiness

`POST /launchplane/readiness` is distinct from liveness. It accepts only direct
loopback probes inside the candidate; forwarded requests and peers in separate
network namespaces receive 403. A proxy sharing the candidate's network namespace
must exclude this route from public ingress or preserve forwarded headers; a
loopback peer alone cannot identify an unmarked local relay. Run the image-owned
`launchplane-readiness` helper through the
candidate's existing private execution channel. No new credential is needed.
Responses contain only `status` and a fixed failure reason, use `no-store`, and
never enumerate databases, configurations or credentials.

The versioned contract and validation are owned by
[`controllers/readiness.py`](launchplane/addons/launchplane_runtime_health/controllers/readiness.py).
[`scripts/fixtures/readiness/setup.py`](scripts/fixtures/readiness/setup.py)
provides a complete isolated example. Launchplane supplies the intended Host,
database and UUID, Website, expected installed/loaded modules, immutable runtime
identity (artifact, image digest, source commit, slot and release), exact update
receipt, and representative homepage/login/public paths with content assertions.
There are no tenant route or content defaults. The request sends both the real
Host and `X-Odoo-Database`; database filtering and Website selection must agree,
with no Website fallback or session cookie. Odoo 19's strict resolver and
Odoo 20's core resolver must bind the configured domain to the requested Host;
an unknown Host or a Website without a domain fails readiness. All pending install/update/removal
states and Odoo's [partially-updated marker](https://github.com/odoo/odoo/blob/e55c653b4dbafba45de5434c8da96db5952b42cb/odoo/modules/loading.py#L604)
fail readiness. Odoo writes that marker when module actions remain pending after
an update, and [registry startup](https://github.com/odoo/odoo/blob/e55c653b4dbafba45de5434c8da96db5952b42cb/odoo/orm/registry.py#L174)
consumes it to force another update.

The probe sends compact JSON without dropping asset evidence. The endpoint's
finite request bound accommodates complete contract and observation receipts,
including theme and gallery assets. Larger receipts fail closed and the CLI
identifies that size failure. Each tenant must qualify its own complete receipt. The
native smoke includes a published image gallery and checks every image hash,
plus rejection immediately beyond the runtime's request bound.
Known validation failures report their existing reason code without logging
the contract's private values.

The maintenance producer records `launchplane.readiness.release` in
`ir.config_parameter` **after** successful exact-release updates and the committed
credential boundary. Its receipt binds the full expected runtime identity and
resolved update list, and attests the mail/integration fences and committed
credential sanitizing. An empty update list is valid for a compatible release,
but still needs a fresh release receipt. This endpoint never strips keys, updates
modules, loads a registry deliberately, or changes a fence. Odoo startup/request
dispatch can load the registry before any controller runs: the candidate must
start only after the existing pre-registry credential boundary is committed.
Launchplane owns proving those fences and starting the candidate with crons
disabled (`--max-cron-threads=0`), isolated outbound networking and one writer
owner. A receipt is an attestation by that trusted coordinator, not independent
proof of host networking or arbitrary addon side effects.

Preparation and readiness are separate commands:

```bash
# Controlled preparation: can render and generate bundles/attachments.
launchplane-readiness prepare --contract /private/contract.json \
  --evidence /private/browser.json > /private/observations.json
# Observational readiness: no page fetches, warming or database writes.
launchplane-readiness check --contract /private/contract.json \
  --evidence /private/observations.json
```

Launchplane's controlled browser smoke provides the browser receipt, bound to
the contract hash and every configured path, after successful navigation,
expected content, script and response checks. The fixture's
[`browser.py`](scripts/fixtures/readiness/browser.py) demonstrates the receipt
with Chromium. Preparation first checks the candidate's database/release/fence
state through readiness; only its missing-observation response permits warming.
It then renders the configured pages, asserts content, and
fetches referenced CSS, JS and media, including CSS resources. Redirects,
missing/empty resources and unexpected asset content types fail preparation.
Cross-origin assets require explicit HTTPS `asset_origins` from runtime records
or scoped input. There are no origin defaults. Their requests carry no candidate
Host/database headers, cookies or credentials; redirects and ambient proxy
settings remain disabled. The coordinator must permit only the required public
asset destinations through its outbound fence. The isolated fixture uses local
system fonts and an internal Docker network; it never contacts a public CDN.
Readiness requires successful render/asset/browser evidence no older than 30
seconds, bound to the exact contract. Re-run preparation immediately before a
switch. These are observations at their recorded times, not a promise that a
later request will succeed. Launchplane coordinates the final switch and public
post-switch verification; HTTP 200 from liveness or `/web/health` is insufficient.

## Staff translations

The 20.0 image ships temporary [staff translation deltas](i18n-deltas/README.md)
for selected screens in Hindi, Urdu and Latin American Spanish. Each catalog
lives in the owning module's `i18n_extra/` directory in the image.

## CLI Contract

- `/odoo/odoo-bin` is a compatibility wrapper over upstream
  `/usr/local/bin/odoo-source-bin`.
- The wrapper must preserve Odoo subcommands (`server`, `shell`, `db`, etc.).
- The wrapper defaults OpenBLAS to one thread to keep NumPy imports within
  Odoo's address-space limit on high-core hosts. Nonempty OpenBLAS thread
  settings, including its legacy and OpenMP fallbacks, take precedence.
- Runtime defaults (`--db_host`, `--addons-path`, etc.) are injected only for
  server-style invocations so non-server commands keep upstream argument
  parsing semantics.
- Server-style invocations always include `/opt/launchplane/addons` in the
  effective addons path and `launchplane_runtime_health` in the server-wide
  module list while preserving `base,web`.
- A nonempty `ODOO_DB_PASSWORD` is forwarded as `PGPASSWORD` for every
  subcommand, overriding an inherited `PGPASSWORD`. Odoo reads it ahead of
  config-file passwords; the wrapper never
  generates a password argument. When it is empty or absent, an existing
  `PGPASSWORD` or config-file password keeps upstream behavior. Downstream
  callers should use these environment/config paths instead of password flags.

## Downstream Build Contract

The image ships Odoo, its image-owned addons and its Python packages compiled,
without their test files, so a new container doesn't compile them as it starts.
Addons copied in later aren't covered; compile those in the build that adds them.

- Downstream images inherit a single shared Python environment at `/venv`.
- `/venv` is not configurable; downstream images must extend it additively and
  must not recreate it.
- `/opt/launchplane/base-python-constraints.txt` is the base-owned Python
  package catalog: sorted canonical `name==version` lines for every distribution
  installed in `/venv` when the base is built. The image digest and target
  platform identify this catalog. Runtime, devtools and enterprise images
  inherit it unchanged; downstream images must not replace it. It is generated
  by the existing Python sync helper's `export-base-constraints` command before
  downstream installation. That command reports the current interpreter's
  environment; consumers read the baked file instead of regenerating it after
  extending `/venv`.
- Consumers read the catalog from the exact image digest and target platform
  used to build. The catalog does not authorize inherited-package replacement;
  the installer retains its independent checks against the live environment.
  Consumer adoption is tracked in
  [devkit #246](https://github.com/cbusillo/odoo-devkit/issues/246) and
  [OPW #258](https://github.com/cbusillo/odoo-tenant-opw/issues/258).
- The image reserves these downstream layout paths:
  - `/opt/runtime`
  - `/opt/project`
  - `/opt/project/addons`
  - `/opt/extra_addons`
- The image reserves `/opt/launchplane/addons` for image-owned Launchplane
  runtime addons. Downstream images must not replace this directory.
- Layout 2 is selected by `/opt/runtime/.odoo-python-sync-layout` containing
  `2`. Each populated dependency root must contain both `pyproject.toml` and
  `uv.lock`, plus `.odoo-python-source.json` with an `owner/repository`
  identity, exact lowercase 40-character source commit, and optional
  repository-relative `lock_path`. Legacy two-field markers default the lock
  path to `uv.lock`.
- `/opt/runtime` owns the support/runtime lock. `/opt/project` owns the tenant
  uv workspace lock. Both root pyprojects are static dependency catalogs with
  `tool.uv.package = false` and no build system. The helper checks and exports
  the support lock first and the tenant lock second with frozen semantics, then
  installs both exports in one dependency-free operation that cannot replace
  packages inherited from the base image.
- Layout 2 tenant workspace members must exactly match owned addon projects
  under `/opt/project/addons`. Owned projects use static package metadata,
  `tool.uv.package = false`, exact build-tool versions supplied by a lock, and
  code and package-metadata installation with `--no-deps` and no build
  isolation. A nested `.odoo-python-source.json` applies to projects beneath
  that directory, so staged shared-addon projects retain their own repository
  and commit attribution instead of inheriting the tenant root marker. Owned
  `requirements*.txt`, mutable VCS references, and local or archive dependency
  paths fail closed.
- Support-only and tenant-only layout 2 roots are accepted for staging and
  tests but emit non-publishable evidence. Support-only layouts may still carry
  ordinary addon code when it has no Python dependency metadata. Publishable
  artifacts require both lock scopes.
- `ODOO_PYTHON_SYNC_SKIP_ADDONS` remains a legacy-layout compatibility option.
  Layout 2 rejects it because skipping installation while exporting the full
  workspace lock would produce misleading dependency evidence.
- Without the layout marker, `odoo-python-sync.sh <prod|dev>` preserves the
  bounded legacy single-root behavior and writes non-publishable evidence. The
  legacy path remains available only while downstream producers migrate.
- `odoo-fetch-addons.sh` fetches external addon repositories declared in
  `ODOO_ADDON_REPOSITORIES` into `/opt/extra_addons`. Every entry must use
  `owner/repository@<exact-commit>`; branch and tag refs fail closed. The helper
  verifies the fetched Git commit before removing repository metadata and stores
  authoritative source sidecars beside checkouts rather than trusting marker
  files committed inside external repositories.
- Layout 2 treats external dependency files as an explicit compatibility lane.
  Their repository commit, repo-relative path, format, and SHA-256 are recorded;
  they may add compatible packages but cannot replace base- or lock-owned
  package identities.
- In layout 2, external Odoo addons with only Whool's `build-system` metadata
  and an `__manifest__.py` are loaded directly from their verified source tree. Their
  repository must provide `requirements.txt`; layout 2 installs that file under
  the same compatibility constraints and records it alongside each addon's
  packaging metadata. Development sync also includes repository-level
  `requirements-dev.txt` when present. Whool is not installed or executed for
  this source-only addon path. Other external Python projects still require
  static package names and exact build-tool requirements.
- Every layout 2 sync finishes with `uv pip check` and writes deterministic
  platform-specific package evidence to
  `/opt/launchplane/evidence/dependency-provenance.json`. The producer combines
  one sidecar per target platform before publishing artifact provenance.
- Layout 2 preserves inherited package versions, sources, and payloads even
  when a locked install marks an inherited package as directly requested.
  The identity comparison excludes installer bookkeeping rows from RECORD
  and checks direct URL provenance separately. The installed-file and
  ownership checks still validate the complete RECORD.
- VCS package evidence uses `owner/repository` identities for GitHub sources
  and sanitized HTTPS or SSH URLs for other hosts, with any terminal `.git`
  suffix removed. `packages_sha256` hashes the exact canonical package array
  embedded in the evidence.
- Neither helper bakes in project-specific policy; downstream images choose
  which external repositories to fetch and whether to sync `prod` or `dev`
  dependencies.

## CI Release Model

- Each run resolves the exact Odoo revision and stable runtime digest for every
  declared series. The upgrade smoke uses that stable digest throughout the run.
  Both runtime targets get smoke tests that check the installed Odoo series.
  The runtime job runs valuation alongside the database and downstream helper
  checks, with a separate log for each check.
- Pull-request builds resolve one apt refresh date, exact PostgreSQL package set,
  Python/npm cutoff, scanner image, and Trivy databases for the comparison.
  Exact base and head commits use those same inputs. The merge gate blocks
  introduced or worsened high/critical findings without blaming a pull request
  for unchanged inherited findings. Causal comparison runs only when the base
  declares that same series, has native resolver support, and its workflow, scanner, and evaluator match
  the head. The comparison uses the base copies of that tooling. Otherwise,
  verification retains the stricter candidate absolute gate, using base scanner
  tooling and its pinned scanner image when available.
- Same-repository PRs build their test images locally with read-only workflow
  permissions. They retain both base-tooling comparison or fallback checks and
  candidate-tooling absolute health before merge. When the tooling differs, CI
  scans the same image with the separately bound candidate scanner profile.
- Main, scheduled, and dispatch runs build each target once. The publisher
  pushes an annotated OCI index under a run-scoped `candidate-*` tag. The
  read-only verification job runs the full smoke suite and the
  [shared publishing scan](https://github.com/cbusillo/.github/tree/main/actions/scan-image)
  on the exact amd64 child from that index. The shared scan uses the resolved
  Trivy vulnerability and Java databases and blocks fixable high or critical
  findings. Published evidence includes the raw report, normalized snapshot,
  and scan configuration. Promotion adds aliases to the checked indexes.
- `schedule` (weekly) promotes `nightly-*`, `sha-*`, and `build-*` tags.
- `push` to `main` promotes each series' stable, source and build tags.
- Manual `workflow_dispatch` runs on `main` promote `sha-*` and `build-*` tags,
  and also each series' stable tags unless `publish_stable` is turned off
  (it defaults on). Task-branch trials use `publish_stable=false`: only
  run-scoped candidate and build tags are published, with no shared source alias
  or registry-cache export. Task branches ignore `publish_stable=true` as well;
  stable publication requires `main`. Shared caches remain readable.
  Follow the [trial cleanup instructions](AGENTS.md#workflow-metadata).
  Candidate, nightly, source, build and cache names use the configured alias prefix;
  all stable tags use the series. Local verification tags, evidence and artifacts
  include the series to prevent cross-version collisions.
- For an urgent fix, dispatch `Build And Publish Images` on the fix branch with
  `publish_stable=false`. Use the run-scoped `build-*` image only after it passes
  the same scan and smoke test on the published digest. Move the product back
  to the landed image once the fix is published from `main`.
- Train candidates run full validation through their generated batch PR,
  reporting `image-verification` without publishing or a second train-push
  build. This repository uses merge commits without CODEOWNERS assignments;
  restore a candidate-push route before adopting a mode that omits the batch PR.
- Each series needs both targets' checked digest records before either target
  gets a stable, nightly, source `sha-*`, or validated `build-*` alias. Failed
  candidates can keep their `candidate-*` tags under normal retention. A failure
  in one series leaves other qualified pairs eligible. Promotion checks the
  run, series, and Odoo revision annotations and reads back the aliases. Tag
  updates can still be interrupted between targets.
- Base-image publication does not deploy tenants or accept a production release.
  Older series tags remain available for migration and rollback.
- `pull_request` runs verify-only (no image publishing) and reports one stable
  `image-verification` merge gate after lint, source resolution, override
  validation inside each selected series, all supported image builds, smoke tests,
  and dependency-health evaluation pass.
- Fork pull requests fail closed before using trusted self-hosted runners. A
  maintainer must recreate an accepted fork change on a branch in this
  repository before it can pass the image-verification merge gate.

This lets us keep a weekly canary stream while protecting stable tags behind the
same verification gate.

## CI Cache Policy

- Verify jobs run on the `chris-testing-build` self-hosted lane. Local PR
  builds reuse the persistent Buildx builder on the host. The
  tracked dependency refresh keeps the apt refresh key and language-package
  cutoff stable for PRs and branch trials. When layers rebuild, the builder
  keeps signed apt indexes and downloaded archives in its cache mounts.
  On amd64, builds use Princeton's signed Ubuntu archive and Canonical's
  dedicated security source. Each CI run checks Princeton once and, when it
  does not answer, builds from Ubuntu's own archive instead. On arm64, Ubuntu Ports serves the regular and
  security pockets.
- PR verification and non-main branch trials can reuse the Chromium and
  FFmpeg layer across Odoo revisions when the package inputs and Playwright
  pin match. The assembled devtools image checks Chromium against its system
  libraries. AMD64 verification runs the database-bound browser smoke.
- The two existing `chris-testing-publish-cache` slots can publish runtime
  and devtools in parallel. Each target queues behind other runs of that
  target, and a separate promotion job still requires both checked digests.
  Publishers share the host's persistent Buildx builder and use separate
  Docker registry logins. The GHCR registry cache is the portable fallback.
- After local verification builds and publishing builds, jobs prune builder cache older
  than 7 days while their builder holds more than 60 GB, so local BuildKit
  state stays warm without growing forever.

This keeps the publish builder warm on the self-hosted runner
while still giving us a recoverable remote cache when a builder is recreated.

The GHCR retention workflow keeps stable, nightly, and registry-cache tags,
preserves the newest 10 `sha-*`, validated `build-*`, and `candidate-*` tags per
series and image suffix, keeps every other pullable tagged version for at least
30 days so a digest pinned elsewhere outlives its weekly update, and prunes
unreferenced untagged versions older than 7 days.
Tag grammar comes from the same variant file; unreadable or invalid variant
configuration stops cleanup before any deletion.
Stable series tags and their referenced manifests remain protected even when
that series is removed from the active build list.
Platform manifests referenced by retained indexes are preserved regardless of
age. Cleanup stops before deleting anything when a retained index cannot be
inspected or a readable child cannot be reconciled with package inventory.
Children already missing from the registry are reported without preventing
protection of the remaining recoverable manifests.
A retained tagged index whose every child is already missing cannot be pulled,
so it is pruned instead of reported.

GHCR retention is repo-local package hygiene. This repo owns the package tags it
publishes, so the retention workflow may delete only this repo's old package
versions; it does not own Launchplane runtime state, tenant deployments,
provider targets, product profiles, managed secrets, or artifact evidence.

## Runner Health Checks

- A scheduled `Runner Health` workflow tracks root filesystem and Docker root
  usage on `chris-testing` daily.
- The health workflow runs on `chris-testing-publish-cache` so it does not
  consume the `chris-testing-build` verification lane.
- The check fails when usage crosses the configured thresholds so operators get
  a visible GitHub Actions alert before the runner reaches saturation.

Runner health is repo-local image-build lane telemetry. It tracks the
self-hosted cache lane used by this image build workflow and does not replace
Launchplane-owned runner-host hygiene, runtime inventory, or provider health
records.

## Source Pinning

The workflow resolves each declared `odoo/odoo` series' current commit and pins
that exact revision into its builds. This gives repeatable artifacts per run and makes
scheduled updates explicit.

The Dockerfile pins artifact-affecting base and build images by digest, uses an
exact uv-managed Python patch release, and accepts workflow-resolved apt
refresh, PostgreSQL package, and package-index cutoff inputs. PR verification
reads [dependency-refresh.txt](dependency-refresh.txt) from the PR merge ref,
so existing PRs pick up a pin refresh on their next build. Task-branch trials
read the pin from their branch. On main, each merge, scheduled build, and
dispatch refreshes apt against the current archive for verification and
publication. An Ubuntu fix can reach the first successful main build after
it appears in the archive. The Python and npm cutoff is 24 hours before the
tracked refresh date, rounded down to the hour.

Renovate can propose a refresh PR from midnight through 4:59 AM ET each day
when the repository's image workflow has no pending or running jobs. The PR
goes through normal verification and the checked Ready handoff to the merge
train. When a fixable high or critical issue blocks PR or main verification,
the Trivy evidence artifact names the tracked refresh date. If that
date is still pinned on main, Renovate can propose the first such
artifact's timestamp on its next lookup, outside the overnight window too.
The existing gates still block the finding, and Renovate's polling controls
when an urgent PR opens. A newer Ubuntu base digest can also carry a pin bump
in its normal PR.

CI resolves PostgreSQL versions and uses a fresh Trivy database for each run.
Trivy snapshots
record repository/source identity, producer and database revisions, scan scope,
configuration hash, and platform. Publication evidence additionally records the
exact manifest-list digest, platform child digests, and snapshot hashes.
Each published image contains its installed Debian package inventory at
`/opt/launchplane/ubuntu-packages.tsv` with package, architecture and exact
version columns. CI exports the file for each platform alongside its
digest-bound publication evidence. The checks and promotion use the same
candidate image even as the regular archive continues to update.

Published image indexes and manifests also carry the image repository and exact
producer commit in OCI source/revision annotations. Unlike config labels, these
do not misattribute downstream images through inheritance. These annotations complement
digest-bound evidence; source and run tags remain aliases rather than immutable identity.

`uv` is copied from Astral's official container image and pinned by tag+digest
in the Dockerfile. Renovate checks that image reference and the workflow
actions weekly, waits 7 days after a release, and groups minor and patch updates
into one pull request.

Renovate also checks the `20.0` branch tips for the Dockerfile addon pins
listed in `renovate.json` and groups their commit updates into a weekly pull
request. Pins from unmerged upstream pull requests stay outside that list.

## Build

```bash
docker build \
  -t ghcr.io/cbusillo/odoo-docker:20.0-runtime \
  --target runtime \
  .
docker build \
  -t ghcr.io/cbusillo/odoo-docker:20.0-devtools \
  --target runtime-devtools \
  .
```

For a pinned Community 20 build, set `ODOO_SOURCE_REV` to the full upstream
commit to qualify, then use:

```bash
docker build --target runtime \
  --build-arg ODOO_SOURCE_REF=20.0 \
  --build-arg ODOO_SOURCE_REV="${ODOO_SOURCE_REV:?Set an exact upstream commit}" \
  -t odoo-local:20.0-runtime .
```

Use `--target runtime-devtools` and a separate local tag for its browser layer.

## Validation Commands

- `bash scripts/test-published-promotion.sh` executes the real promotion shell
  with a disposable Docker adapter, proving an invalid pair causes no alias
  changes and valid records promote their exact checked manifests.

- `bash scripts/test-ghcr-retention.sh` executes registry cleanup against
  disposable API/manifest fixtures, including retained children and unavailable
  dependency evidence. It performs no registry writes.

- `bash scripts/test-check-requirements-overrides.sh` checks exact pins,
  explicitly allowed unpinned requirements, non-exact constraints, and removed
  requirements for the override freshness gate.
- `bash scripts/test-image-dependency-health.sh` checks the scanner's
  `--skip-files` arguments without a Docker daemon, deterministic Trivy
  normalization, fail-closed provenance matching, regression policy, target
  advisory handling, and amd64 artifact binding.
- `scripts/test-odoo-bin-wrapper.sh` checks wrapper argument handling without a
  container build.
- `scripts/smoke-runtime.sh <image-reference> [odoo-series]` checks the runtime
  image helper contract and Odoo CLI availability. Supply the selected series
  to also verify the installed Odoo identity, as CI does for each matrix row.
  On 20.0 runtime images it also verifies that the evented worker upgrades a
  WebSocket and finishes teardown after the client disconnects.
- `scripts/smoke-devtools.sh <image-reference> [odoo-series]` checks the runtime
  contract and selected series before checking the devtools image browser
  tooling and addon path setup.
- Database-backed smoke scripts use the same PostgreSQL 17 Debian 13 image
  digest as Launchplane's Odoo database renderer; update the digest together
  with the production and other shared-layer pins. These tests do not require
  PostGIS.
- `scripts/smoke-db-init.sh <image-reference>` checks database-backed Odoo
  initialization and the installed state of `base` and `launchplane_runtime_health`,
  authenticated shell and database dump commands, the release commit in Odoo's
  version and health, and that
  disposable Odoo process listings omit database password values and flags.
  It also requires a successful, nonempty run of upstream Odoo's
  image/attachment tests against the installed Pillow. The selection retains
  `base:TestImage` where available and exercises
  `base:TestIrAttachment.test_10_image_autoresize` on both Odoo 19 and 20.
  On Odoo 20, it runs web onchanges for language, timezone and phone as
  the user and as an administrator, and checks that session devices stay
  scoped to the user.
  On images carrying Product Sequence, the smoke installs it over active and
  archived goods and services and compares their stored references and barcodes.
  On images carrying Project Key, the smoke installs both Project addons over
  an archived project, then unarchives it and checks numbering for an existing
  task, a new task and a task moved into the project.
  When Audit Log is packaged, the smoke checks that it stays uninstalled on the
  default database and explicitly installs it on a second database, where an
  upstream test subscribes a rule and checks that a synthetic record is logged.
  A website layout edit checks that the assigned domain survives an asset refresh
  and that the view audit records the actor and both values. Further edits in
  the same worker verify committed audit entries after both a rolled-back and
  a committed automation rule change.
  When Helpdesk is packaged, the smoke also installs it and runs its upstream
  Python tests, including the customer portal tests. When Document Page Approval
  is packaged, the smoke checks that it stays uninstalled during initialization,
  then installs it alongside Document Page and runs its upstream tests.
- `scripts/smoke-db-upgrade.sh <baseline-image> <candidate-image>` installs
  Website, every image-owned addon and a base-only fixture addon with the
  baseline image, then upgrades the installed image-owned addons and the
  fixture, without `base`, with the candidate. The fixture adds a view in that
  upgrade, and the smoke checks that `visibility` is NOT NULL again afterwards.
  As Odoo's runbot does for upgrade builds, it fails when either update logs an
  ERROR or CRITICAL line or a traceback not at WARNING, or leaves a module in
  `to install`, `to upgrade` or `to remove`.
  CI uses the published stable runtime image of the series as the baseline, so
  a pin that breaks an existing database's release update fails before
  products pin it.
- `scripts/smoke-readiness.sh <runtime-image> [browser-image]` creates a fresh
  Website database on a private internal Docker network, exercises Chromium and
  real page/asset preparation, and proves readiness failures. On Odoo 20 it
  also checks Bottom and Side chatter on a populated synthetic contact after
  resize and reload. It also checks the top-bar AppsBar Large, Small and Hidden
  cycle with a drawn icon that matches the next click and sits with the grid button, the saved preference, focus, icon navigation, the responsive
  boundary, a refused save, and that Invisible stays hidden until clicked. All database keys
  and runtime identities in this fixture are inert, and no ports are published.
  Inputs cross through `docker cp`; fixture files, browser dependencies and
  filestore stay in disposable Docker volumes, avoiding retained host handles
  on Docker Desktop. Cleanup removes only this invocation's resources.
- `scripts/test-downstream-helpers.sh <image-reference>` checks downstream
  Python sync and external addon fetch behavior, including legacy compatibility,
  strict partial and layered locks, stale and incomplete lock failures, owned
  workspace enforcement, exact external source handling, conflict isolation,
  final environment checks, and deterministic evidence.

## Security Notes

- Do not add credentials or access tokens in this repo.
- APT verifies PostgreSQL's armored signing key directly. GnuPG key-management
  tools are omitted; `gpgv` remains available for signature verification.
- certifi is a transitive Requests dependency, resolved during the base build.
  Rebuild the base to pick up its patched release; enterprise images inherit
  `/venv` without reinstalling Python dependencies. See the
  [CI release model](#ci-release-model) for scan and downstream publish gates.
- Proprietary addons should be fetched by downstream builds using BuildKit
  secrets via `odoo-fetch-addons.sh`.
- `requirements-overrides.txt` carries reviewed secure or shared downstream
  compatibility pins when upstream Odoo requirements cannot yet resolve the
  required release. Keep those pins narrow and let
  `scripts/check-requirements-overrides.py` reject removed upstream
  requirements, unexpected unpinned or ranged requirements, and upstream exact
  pins that make an override removable.
  Python 3.14 applies these overrides during the first upstream install so
  libsass's fixed source builder is selected before the old builder can fail
  on arm64. Python 3.13 retains its existing upstream-then-overrides install.
  Override freshness checks evaluate markers for the selected Python version.
- Neither the runtime virtual environment nor its uv-managed base interpreter
  under `/opt/uv/python` ships `pip` or `ensurepip`. Image builds and downstream
  dependency synchronization use `uv`; restoring `pip` would add unused
  vendored packages and expand the runtime vulnerability and supply-chain
  surface. Standard-library virtual environment bootstrapping with bundled
  `pip` is intentionally unavailable; use `uv venv` instead.

Each candidate records the workflow run
number in an OCI `io.github.cbusillo.build-run-number` annotation. Promotion
reads each alias directly from the registry and compares each family
independently. A newer stable or nightly alias on either target protects the
whole pair; unrelated families do not suppress one another. Both eligible
mappings are planned before writes and verified afterward. A failed-jobs
retry can repair a partial pair using the already checked candidates from
successful jobs, including candidates from different attempts of the same run.
The source resolver fixes the nightly date and upgrade baseline for failed-job retries.
Local verification and registry evidence paths are isolated by run and attempt; artifact names remain stable so failed-job retries can reuse
successful jobs from earlier attempts of the same run.
Floating and dated nightly aliases have independent pairs. Equal run numbers are
repairs, not supersession. Unique build aliases are independent of shared source
aliases.

Existing images without that annotation are the legacy baseline (order zero).
Only an exact registry tag-not-found result means an absent alias. Present but
invalid annotations and other registry errors stop promotion. Before deploying
this workflow, allow older publishing executions to finish; rerunning workflows
from before this migration is not supported. Use the current workflow for
subsequent builds.

Run-number ordering belongs to this workflow identity. Keep `build.yml` in place
when reorganizing jobs; recreating it requires an ordering migration before
publication. Superseded families are visible as Actions notices.

## Native Community 20 valuation checkpoints

The Community 20 source build applies
[`20.0-valuation-checkpoints.patch`](patches/20.0-valuation-checkpoints.patch)
inside `stock_account` and its historical stock quantity reader. Odoo 19 source
is unchanged. The build fails if upstream source no longer accepts the patch; qualify the native tests before refreshing the patch.
The extension belongs to the runtime, so removing an importer cannot remove its
valuation semantics. It contains no tenant costing rules or replacement AVCO loop.

For average-cost products, a manual `product.value` can set `after_move_id` and its unit `value`. For example:

```python
env["product.value"].create({"after_move_id": completed_move.id, "value": unit_cost})
```

For positioned costs, `value` is the full unit-cost input and remains a
company-currency Monetary projection after storage. A dedicated Float retains
the unrounded positioned cost. Native `old_cost` and `new_cost` remain audit
facts, including when an ordinary row is attached to or detached from a move.
Ordinary manual costs and incoming move-total overrides retain their native
Monetary semantics.

Creation derives the product, company and exact date from the anchor. Edits and
detachment retain the stored company; cross-company reassignment requires an
explicit matching `company_id`. The checkpoint applies
after that move and before a greater-ID move at the same timestamp. It is separate
from `move_id`, which overrides an incoming move's total value. Native current valued quantities, with batched backout of moves after each
position, retain company, owner and lot filtering; `lot_id` selects a lot-specific
cost checkpoint. No dates, outgoing values or source chronology are rewritten.

Unanchored manual costs apply before equal-timestamp moves during correction.
Their opening quantity uses the same valued company stock scope as the replayed
moves, excluding consigned stock. Only anchored costs use after-move positioning.
On existing databases, the next native AVCO refresh updates current cost; past
outgoing values keep their stored amounts until a native correction runs.
At a shared timestamp, an anchored checkpoint wins the historical seed over
an ordinary manual cost, matching correction history's ordinary-before-moves
placement. Ordinary cost edits at positioned products refresh the same native
valuation. Multiple checkpoints at one position use their record IDs as the
final ordering.
Checkpoint edits/deletions and anchor date/state changes replay native valuation;
anchor dates remain synchronized. Clear a checkpoint before deleting its anchor.
Changing a product's cost method uses the existing native revaluation path;
the positioned AVCO behavior resumes if the product returns to average cost.
Assign an anchor only after it is completed. Changing an anchor's product
requires removing its checkpoint first. Assign new positions only to average-cost products, with a lot only when
lot valuation is enabled. Global positions on lot-valuated products refresh all
of their lots. Create multiple checkpoints in one batch when replaying products.
A native reset/revalidation moves the anchor and checkpoint to the new validation
time. Native move-line dates retain their existing separate behavior. Historical
replay follows the existing native accounting path; this is not a new closing
or authorization policy.
This interface does not qualify nonmonotonic source chronology or timezone folds.
The native AVCO audit report retains its existing calendar-date ordering.

The patch bumps the native `stock_account` manifest version. Existing 20 databases
must run the normal gated `stock_account` module update when adopting this runtime;
include it in the tenant's resolved update list before starting the candidate.
The update initializes the positioned-cost field from each existing anchor's
actually stored `value`, including zero, while preserving native audit fields.
It does not infer precision from an old NULL or stale cost field, or recover
digits already discarded. An image
replacement alone does not perform that migration or create the position field.
To roll back across this update, restore the pre-update database backup together
with the prior image. Fresh foundations install normally. Tenant owners keep their existing update, backup,
release and acceptance gates; this source PR performs no lane update.

`bash scripts/smoke-valuation.sh <runtime-image>` waits for PostgreSQL TCP readiness,
creates a synthetic database
with the patch reversed, then upgrades `stock_account` on the patched image and
proves existing unanchored costs/dates and legacy positioned values survive.
Fixtures and the patch are copied into each container without host bind mounts;
actual source hashes and resource mounts are recorded before native work.
It installs a disposable test
addon on a private internal network and runs native accounting tests, affected
stock classes, checkpoint tests, and the native PDF and signature test classes.
It removes its containers/network. Failed runs include a
bounded PostgreSQL log tail before cleanup. Odoo 19 skips this
20-specific extension. Supply an optional second argument of native test tags for
a focused local run, for example `/valuation_checkpoint_tests`. CI runs the full
script for each runtime image. The fixtures use synthetic stock and no host ports.
An optional third argument selects an immutable prior Community 20 runtime for
the setup phase, exercising upgrade from its existing positioned schema. Without
that argument, setup reverses the valuation patch to retain first-adoption coverage.


## Native Community 20 PDF media-box fallback

The Community 20 build applies
[`20.0-pdf-media-box.patch`](patches/20.0-pdf-media-box.patch) to preserve the
upstream US Letter fallback when a page has no `/MediaBox`. It checks for the
missing box before asking pypdf to read it. Present boxes retain pypdf's normal
validation, including rejection of malformed boxes. Community 19 is unchanged.
The upstream `test_base:TestPdf` and `test_base:TestSignature` tests cover PDF
handling and signature placement, including the missing-box fixture.

The Community 20 build also applies
[`20.0-pypdf-incremental-writer.patch`](patches/20.0-pypdf-incremental-writer.patch)
because pypdf 7 changed object serialization and trailer identifier storage.
The patch preserves the permanent identifier when Odoo rewrites a PDF and
adds identifiers when Odoo converts a PDF without them to PDF/A.
Remove the source hunks when `test_base:TestSignature` and the patched
`test_base:TestPdf` checks pass on upstream Odoo with pypdf 7. Keep the
test hunks until upstream covers the serialized identifiers.

## Website link labels

The Community 20 image keeps inline SVG icons and visually hidden text when the
website editor renames a link with one visible label. Links with those
decorations and no single label can still have their URL edited. The readiness
smoke runs the native Hoot regressions for renaming a decorated link and hiding
the URL input for a template link.
[Native patch](patches/20.0-link-label-decoration.patch)

## Upgrading databases that have Website

Website makes `ir_ui_view.visibility` required. An addon that loads before
Website can add a view during an upgrade, before Website's fields are in the
registry, and Odoo would insert it without `visibility`. The Community 20 image
relaxes that column's NOT NULL while such an addon loads its data, as Odoo does
for a model the addon extends, and restores it with the default once all
modules are loaded. The existing-database upgrade smoke covers it.
[Native patch](patches/20.0-upgrade-view-not-null.patch)

## Security reporting

Use the repository's [security policy](https://github.com/cbusillo/odoo-docker/security/policy) to report a vulnerability.

Include the image tag or digest. Omit database dumps.

### Supported versions

Only the latest images built from `main` are supported. Fixes ship in new
images built from `main`.

### Scope

Relevant reports include:

- vulnerable or tampered packages added by this image's build;
- unsafe image defaults, such as file permissions, users, or services;
- the bundled Launchplane runtime health addon exposing data it should not;
  and
- build, registry, or GitHub Actions supply-chain problems.

Problems in Odoo itself should go to Odoo S.A., and problems in the base
OS packages should go to their upstream projects.
