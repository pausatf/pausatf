# GitHub Actions workflows

This is the reference for the workflows in `.github/workflows/` and the composite actions in `.github/actions/`.
The YAML is the source of truth. This page records what each workflow does, what triggers it, and which secrets and
variables it reads, so you can tell what a run needs before you dispatch it. Secret and variable values are never
recorded here; only their names.

Two workflows have state that the YAML does not show:

- **`deploy-prod.yml` is disabled.** The workflow is set to `disabled_manually` in the repository's Actions settings,
  so its `push` to `main` trigger and its manual dispatch do not run. The file still declares both triggers. Enabling it
  again makes every push to `main` queue a production deployment, including docs-only pushes. Do not enable it without
  a deliberate production decision.
- **Terraform apply is manual.** No workflow applies Terraform. `infra-staging.yml` and `terraform-plan.yml` only plan. Applies are run from an
  operator's terminal against the HCP Terraform workspace, after a reviewed plan (see
  [Deployment](../runbooks/deployment.md) and [terraform/README.md](../../terraform/README.md)).

## Workflows

### Validation

| Workflow | Triggers | What it does |
| --- | --- | --- |
| `ci.yml` (CI) | Pull request; push to `main` | Runs the jobs listed under [CI jobs](#ci-jobs). Superseded runs are cancelled on pull requests only, so every commit on `main` keeps a complete result. Jobs run on every pull request, including dependency updates. |
| `codeql.yml` (CodeQL) | Push to `main`; pull request; Mondays 06:00 UTC; manual | CodeQL analysis for the `actions` and `javascript` languages. Needs `security-events: write`. |
| `molecule.yml` (Molecule Tests) | Pull request or push to `main` that touches `ansible/roles/**` or this workflow | Runs `molecule test` for each role in the job matrix, from `ansible/roles/<role>`. |
| `php-quality.yml` (PHP Quality) | Pull request or push to `main` that touches maintained PHP paths, `phpcs.xml.dist` or the changed-lines checker | PHP syntax lint, WordPress Coding Standards through `scripts/check_phpcs_changed_lines.py`, and actionlint over the workflows. |

No validation workflow reads a secret or variable.

### CI jobs

| Job | Check |
| --- | --- |
| Maintenance Safety Tests | `python3 -m unittest discover -s scripts -p 'test_*.py'` with PHP 8.3 available for the PHP-backed tests |
| Offline Archive Tests | Runs the archive build, package restore and tracker checks under Python 3.13 in Docker. Chrome checks the published reports at 320 and 1200 pixels and tests keyboard scrolling at 320 pixels. Both containers run offline. Only the builder sees the read-only checkout. |
| Ansible Lint | `ansible-lint --offline --strict` in `ansible/` (ansible-lint 25.12.2) |
| YAML Lint | `yamllint` |
| Ansible Syntax Check | `ansible-playbook --syntax-check` on the playbooks and `site.yml`, plus a check that inventory host variables render |
| ShellCheck, Bash Syntax Check | ShellCheck 2.0.0 action and `bash -n` over shell scripts |
| Markdown Lint | markdownlint with `.markdownlint.json` |
| Markdown Link Check | markdown-link-check with `.markdown-link-check.json` |
| Terraform Format | `terraform fmt -check -recursive` |
| Terraform Validate | `terraform validate` for each of `production`, `staging`, `github`, `dev` and `cloudflare` |
| TFSec | tfsec, with SARIF uploaded to code scanning |
| TFLint | TFLint v0.66.0, `--recursive`, failing on errors |

Terraform checks use Terraform 1.10.3. The `hcp` root is not in the validate matrix.

### Deployment and migration

| Workflow | Triggers | Target | Notes |
| --- | --- | --- | --- |
| `deploy.yml` (reusable) | `workflow_call` only | Set by the caller | Installs Ansible through the `setup-ansible` action, decrypts the vault, runs `ansible-playbook site.yml -l <limit>` with the runner's public IP as `ansible_controller_cidr`, and optionally health-checks over SSH. Declared inputs: `environment`, `ansible_limit`, `host_env_name`, `healthcheck_host`. |
| `deploy-dev.yml` | Push to `dev`; manual | `pausatf-dev`, environment `development` | Calls `deploy.yml`, then checks origin HTTPS through the same inventory user. |
| `deploy-staging.yml` | Push to `staging`; manual | `pausatf-stage`, environment `staging` | Calls `deploy.yml`, then checks origin HTTPS through the same inventory user. |
| `deploy-prod.yml` | Push to `main`; manual. **Disabled in repository settings.** | `pausatf-prod`, environment `production` | A `staging-validate` job runs the playbook against staging, then `deploy` calls `deploy.yml`. The `healthcheck_host` it passes is a placeholder address, so the post-deploy health check would not reach a real host. |
| `infra-staging.yml` | Manual | `terraform/environments/staging` | Plan only: `terraform init` and `terraform plan -input=false -out=tfplan`. It never applies. Runs in environment `terraform-plan`. |
| `terraform-plan.yml` | Push to `main` touching `terraform/**`; Mondays 14:00 UTC; manual | Production firewall, `cloudflare`, `staging` and `dev` | The production job uses a read-only SSH report and fails on firewall or monitor drift. Other jobs are plan only, with `-lock=false -detailed-exitcode`; the job summary says whether each workspace has drift. Runs in environment `terraform-plan`, whose branch policy allows only `main`, so it cannot run on pull requests. |

All deploy workflows serialize on a concurrency group and do not cancel an in-progress run. The `deploy.yml` job
removes the vault file, vault password and SSH key at the end, even on failure.

These playbook runs configure the host web stack. The Docker stack that runs on the three current droplets is owned by
[pausatf-deployment](https://github.com/pausatf/pausatf-deployment); see the
[deployment runbook](../runbooks/deployment.md) before pointing any of these at a droplet.

### Operations and scheduled maintenance

| Workflow | Triggers | What it does |
| --- | --- | --- |
| `do-snapshot-health.yml` | Daily 13:23 UTC and manual on main | Fails if either weekly snapshot is missing after the Sunday 13:00 UTC deadline. |
| `do-restore-drill.yml` | Drill or backup changes on PRs and main, manual dispatch | Rehearses encrypted restores locally. Only an approved manual dispatch on main can create a Droplet. |
| `do-nightly-snapshot.yml` | Sundays 10:00 UTC; manual | Snapshots the production droplet with `doctl` and keeps the four newest. |
| `do-weekly-stage-snapshot.yml` | Sundays 11:00 UTC; manual | Snapshots the staging droplet and keeps the two newest. |
| `sync-jetpack-ips.yml` | Mondays 07:00 UTC; manual | Fetches Jetpack's published IPv4 ranges, rewrites the `jetpack_ip_ranges` list when it changed, and opens a pull request. Uses the built-in `GITHUB_TOKEN` with `contents`, `pull-requests` and `issues` write access. |
| `sync-provider-addresses.yml` | Daily 06:20 UTC; manual | Resolves the hostnames listed in `scripts/sync_provider_addresses.py` and fetches Cloudflare's published ranges. Opens or updates a pull request when `firewall-egress.json` or the Cloudflare lists in `ansible/group_vars/all.yml` are outdated. It adds verified firewall addresses, never removes one, and does not change the live firewall. Close and reopen its pull request to start the required checks. The job may rebuild that branch, so do not add commits to it. Uses the built-in `GITHUB_TOKEN` with `contents`, `pull-requests` and `issues` write access. |
| `wordpress-update-check.yml` | Daily 09:17 UTC; manual | Reads installed WordPress core and plugin versions from production and compares them with wordpress.org on the runner. Opens, refreshes or closes one tracking issue labelled `wordpress`, `dependencies` and `ops`. It applies no updates. |
| `integration-tests.yml` | Mondays 07:00 UTC; manual (input `environment`) | Runs the HTTP and DNS classes of `docs/tests/integration/test_infrastructure.py` against `www.pausatf.org`. It needs no secrets and has no SSH access. |

`wordpress-update-check` and the production firewall plan use restricted reports from production. Each connects through the Cloudflare Access
SSH application with a service token, pins the host key from `PROD_SSH_KNOWN_HOSTS`, and logs in with a key the server
restricts to two read-only reports. The server side is in [`ops/ci-readonly`](../../ops/ci-readonly/README.md). For other
production diagnostics or an inventory capture, run the playbooks from an operator machine.

### Recovery checks

Enable GitHub Actions failure notifications for the scheduled snapshot check. After a missed Sunday
backup the job stays red until a matching snapshot exists for each current Droplet. A manual image
with an unrelated name, a volume snapshot or a snapshot of a retired host does not count.

Set `DO_DRILL_CLEANUP=enabled` only after configuring the isolated team token.
Hourly reconciliation checks the completed main workflow attempt and waits an hour.
It checks the Droplet tag or key comment and confirms ownership again before deletion.
An ambiguous resource requires manual inspection. Local drills use their own cleanup only.

For a billable recovery rehearsal, dispatch the drill on main with the cost confirmation or run
`bash scripts/do-restore-drill.sh --create-disposable` with an authenticated doctl context.
It creates one temporary key and one blank Ubuntu Droplet, with a maximum listed hourly rate of
$0.05. It generates a disposable age identity, verifies encrypted database and legacy archives,
checks a restored file and rejects a truncated archive. It restores the database into a new MySQL
volume, checks both tables and compares restored values. The script checks removal of the SSH key
and Droplet. On interruption, use the printed name and IDs to confirm deletion in DigitalOcean.
A forced runner stop can bypass cleanup.
The [local Docker drill](../../scripts/backup/README.md#encrypted-recovery-drill) uses the same synthetic fixtures.

This synthetic drill never boots a copy of an origin. It does not satisfy the production
[backup and restore requirements](../runbooks/deployment.md).

### Composite actions

The two snapshot workflows call `.github/actions/snapshot`. Each caller selects an environment.
Rotation and monitoring read the same `config/digitalocean.json` policy. The action verifies the target before taking a snapshot and runs the retention
script only after the snapshot finishes.

The `codeql` action reads the calling repository's CodeQL configuration. The `php-syntax` action
checks tracked files with the caller's PHP version. The `sbom-php` and `sbom-npm` actions generate
artifacts in read-only jobs. Each repository keeps its own release job and write permissions.
Pin cross-repository calls to a full commit SHA and update the pins together.

`.github/actions/setup-ansible` installs Python and `ansible-core`, installs the collections in
`ansible/requirements.yml` with up to three attempts, and by default writes a dummy `ansible/.vault_pass.sh` for lint
and syntax jobs. It is the only place that pins `ansible-core` (2.17.5, Python 3.12). Inputs: `python-version`,
`ansible-core-version`, `extra-packages` and `ci-vault-stub`. Deploy jobs set `ci-vault-stub: 'false'` because they
decrypt the real vault.

## Secrets and variables by workflow

Names only. Where the value lives is noted under [Where values are stored](#where-values-are-stored).

| Workflow | Secrets | Variables |
| --- | --- | --- |
| `deploy-dev.yml` | `DEV_SSH_PRIVATE_KEY`, `DEV_SERVER_IP`, `ANSIBLE_VAULT_PASSWORD`, `ANSIBLE_VAULT_FILE` | none |
| `deploy-staging.yml` | `STAGING_SSH_PRIVATE_KEY`, `STAGE_SERVER_IP`, `ANSIBLE_VAULT_PASSWORD`, `ANSIBLE_VAULT_FILE` | none |
| `deploy-prod.yml` | `PROD_SSH_PRIVATE_KEY`, `PROD_SERVER_IP`, `STAGING_SSH_PRIVATE_KEY`, `STAGE_SERVER_IP`, `ANSIBLE_VAULT_PASSWORD`, `ANSIBLE_VAULT_FILE` | none |
| `deploy.yml` | Receives `SSH_PRIVATE_KEY`, `TARGET_SERVER_IP`, `ANSIBLE_VAULT_PASSWORD`, `ANSIBLE_VAULT_FILE` from the caller | none |
| `infra-staging.yml`, `terraform-plan.yml` | `HCP_TERRAFORM_API_TOKEN`, `DO_PLAN_TOKEN` or `DO_TOKEN`, `CLOUDFLARE_API_TOKEN`, `TF_VAR_SSH_ALLOWED_IPS` | none |
| `terraform-plan.yml` production job also uses | `PROD_CI_SSH_KEY`, `CF_ACCESS_CLIENT_ID`, `CF_ACCESS_CLIENT_SECRET` | `PROD_HOST`, `PROD_SSH_KNOWN_HOSTS`, `PROD_TF_SSH_PUBLIC_KEY` |
| `do-snapshot-health.yml` | `DO_MONITOR_TOKEN` or `DO_TOKEN` | none |
| `do-restore-drill.yml` | `DO_DRILL_TOKEN` | none |
| `do-nightly-snapshot.yml` | `DO_SNAPSHOT_TOKEN` or `DO_TOKEN`; `DO_PROD_DROPLET_ID` optional | none |
| `do-weekly-stage-snapshot.yml` | `DO_SNAPSHOT_TOKEN` or `DO_TOKEN`; `DO_STAGE_DROPLET_ID` optional | none |
| `sync-jetpack-ips.yml` | built-in `GITHUB_TOKEN` | none |
| `sync-provider-addresses.yml` | built-in `GITHUB_TOKEN` | none |
| `wordpress-update-check.yml` | `PROD_CI_SSH_KEY`, `CF_ACCESS_CLIENT_ID`, `CF_ACCESS_CLIENT_SECRET` | `PROD_HOST`, `PROD_SSH_KNOWN_HOSTS` |
| `integration-tests.yml`, `ci.yml`, `codeql.yml`, `molecule.yml`, `php-quality.yml` | none | none |

When a value is missing: `deploy.yml` fails fast on a missing `TARGET_SERVER_IP`, vault password or vault file. `wordpress-update-check`
fails when its key, token, host or known_hosts value is missing.

### Where values are stored

- **Repository level.** When this was written, `gh secret list` and `gh variable list` showed `ANSIBLE_VAULT_FILE`,
  `ANSIBLE_VAULT_PASSWORD`, `DEV_SSH_PRIVATE_KEY`, `DO_PROD_DROPLET_ID`, `DO_TOKEN`, `PROD_SSH_PRIVATE_KEY`,
  `STAGING_SSH_PRIVATE_KEY`, `PROD_CI_SSH_KEY`, `CF_ACCESS_CLIENT_ID` and `CF_ACCESS_CLIENT_SECRET` as secrets, and
  `PROD_HOST` and `PROD_SSH_KNOWN_HOSTS` as variables. `PROD_CI_SSH_KEY` and the two `CF_ACCESS_*` secrets are read only
  by `wordpress-update-check` and the production firewall plan.
- **Environment level.** Environment `production` holds `ANSIBLE_VAULT_FILE` and `PROD_SSH_PRIVATE_KEY` and has required
  reviewers. Environment `terraform-plan` holds `CLOUDFLARE_API_TOKEN`, `HCP_TERRAFORM_API_TOKEN` and
  `TF_VAR_SSH_ALLOWED_IPS`. Environments `development` and `staging` have a branch policy. Environments `production_new`
  and `copilot` hold nothing.
- **Not found.** The `*_SERVER_IP` secrets and `DO_STAGE_DROPLET_ID` do not appear at repository or environment level.
  An organization-level secret would not show up in that listing, so a deploy may still work; check before relying on
  either result.

[SECRETS.md](SECRETS.md) covers handling, rotation and the vault file.

## Workflow conventions

Every workflow follows the hardening in the merged Actions hardening change and the later CI change (#293):

- Third-party actions are pinned to a commit SHA with the version in a trailing comment. Dependabot proposes the bumps.
- `permissions: contents: read` at the top level; a job asks for more only where it needs it (CodeQL, issue and pull
  request writers).
- `actions/checkout` runs with `persist-credentials: false`, except in `sync-jetpack-ips` and `sync-provider-addresses`, which push a branch.
- Jobs set `timeout-minutes` and run on `ubuntu-24.04`, not `ubuntu-latest`.
- User-controlled input reaches shell steps through `env:`, not through `${{ }}` interpolation in `run:`.

## Registered workflow without a file

The repository's Actions list still contains `ansible-lint.yml`, whose file is no longer in `main`. It is a stale
registration and does not run; Ansible lint now runs inside `ci.yml`.

## Dependabot

`.github/dependabot.yml` runs weekly on Mondays with a seven-day cooldown for each ecosystem:

| Ecosystem | Directories | Grouping |
| --- | --- | --- |
| `github-actions` | `/` and `/.github/actions/*` | CodeQL actions in one group; `actions/*` and `hashicorp/*` in another |
| `terraform` | `/terraform/environments/*`, `/terraform/modules/**`, `/terraform/stacks/*` | One group |
| `pip` | `/docs` | Minor and patch |
| `composer` | `/wordpress/plugins/pausatf-membership` | Minor and patch |
| `docker-compose` | `/scripts/docker` | Minor and patch |
| `docker` | `/scripts/docker/nginx`, `/scripts/docker/wordpress` | Minor and patch |

No workflow merges Dependabot pull requests automatically. They go through the same required CI checks as any other
change and are merged by a maintainer with a squash merge.

## Private-repository billing

This repository is public, so its Actions run. The organization's private repositories (pausatf-site,
pausatf-deployment, pausatf-generatepress-child, pausatf-archive-tooling) have had Actions blocked by the
organization's billing state. Their checks are run locally until that is resolved.

## Operations dashboard

| Check | Latest run on main |
| --- | --- |
| Snapshot freshness | [![Snapshot freshness](https://github.com/pausatf/pausatf/actions/workflows/do-snapshot-health.yml/badge.svg?branch=main)](https://github.com/pausatf/pausatf/actions/workflows/do-snapshot-health.yml) |
| Production snapshot | [![Production snapshot](https://github.com/pausatf/pausatf/actions/workflows/do-nightly-snapshot.yml/badge.svg?branch=main)](https://github.com/pausatf/pausatf/actions/workflows/do-nightly-snapshot.yml) |
| Staging snapshot | [![Staging snapshot](https://github.com/pausatf/pausatf/actions/workflows/do-weekly-stage-snapshot.yml/badge.svg?branch=main)](https://github.com/pausatf/pausatf/actions/workflows/do-weekly-stage-snapshot.yml) |
| Terraform plans | [![Terraform plans](https://github.com/pausatf/pausatf/actions/workflows/terraform-plan.yml/badge.svg?branch=main)](https://github.com/pausatf/pausatf/actions/workflows/terraform-plan.yml) |
| WordPress updates | [![WordPress updates](https://github.com/pausatf/pausatf/actions/workflows/wordpress-update-check.yml/badge.svg?branch=main)](https://github.com/pausatf/pausatf/actions/workflows/wordpress-update-check.yml) |
| Recovery drill | [![Recovery drill](https://github.com/pausatf/pausatf/actions/workflows/do-restore-drill.yml/badge.svg?branch=main)](https://github.com/pausatf/pausatf/actions/workflows/do-restore-drill.yml) |

The private release history in `pausatf-deployment → Actions → WordPress Docker maintenance`
requires deployment repository access. A build or check alone does not prove deployment.

Run `python3 scripts/do_report.py` locally for estimated monthly managed compute.
The report requires only Droplet read access. Never publish account billing data here.

For a private preflight, download the five exact artifacts in a trusted production manifest
into a protected folder alongside `manifest.json`. Name each file after its artifact key,
including `database` and `legacy`. Run `python3.12 scripts/check_recovery_set.py FOLDER`.
Verify the image archives and restore the recorded upload versions in isolation before
accepting a recovery rehearsal. Keep real backup data and decryption keys out of CI.
