# Repository Factory branch ruleset

Use an authenticated GitHub CLI with repository administration permission. Run from this checkout:

```powershell
# Plan only (default).
python scripts/repo_ruleset.py RuchirChawdhry/devstamp
# Create or reconcile only the managed ruleset and merge settings.
python scripts/repo_ruleset.py RuchirChawdhry/devstamp --apply
# Second apply should report unchanged.
python scripts/repo_ruleset.py RuchirChawdhry/devstamp --verify
```

Use the stable, unique GitHub Actions job name `required-ci` in an always-run PR/default-branch workflow. Make it depend on all quality jobs and explicitly fail if any dependency failed, was skipped, or cancelled. For other profiles specify `--check EXACT_NAME` repeatedly. Before any change the script verifies each name belongs to a unique successful GitHub Actions check run on the current default-branch HEAD, then rechecks the HEAD before applying. It never creates a missing or speculative CI context.

The ruleset follows the default branch; blocks deletion, force pushes and direct updates without PRs; requires zero human approvals, conversation resolution, strict required checks pinned to the GitHub Actions app, and squash-only PR merges. No bypass actors. Enables repository auto-merge and squash merging, preserving unrelated settings and other rulesets. A conflicting existing ruleset is reported; the script never removes protections from another policy. Classic branch protections may still apply independently; review them on existing repositories rather than removing them automatically. Actual PR auto-merge is armed separately (e.g. `gh pr merge --auto --squash`).

No token is stored. Use plan, apply, verify after a successful bootstrap CI during new-repo provisioning. The daily private-ci audit reads effective branch rules, not just the branch's generic protected flag. GitHub Free supports branch rulesets for public repos; private repositories require eligible plans. See [GitHub's rulesets API](https://docs.github.com/en/rest/repos/rules).


## New repository provisioning

For an initialized local project with a committed CI workflow, the companion PowerShell wrapper performs the approved remote creation, waits for successful bootstrap CI, applies the policy and verifies it. Visibility is mandatory. Existing repositories are reconciled only if visibility, default branch and HEAD match the local checkout; it never changes visibility or overwrites a remote branch.

```powershell
./scripts/provision_repository.ps1 -Repository RuchirChawdhry/example -Visibility Public -Path C:/path/to/project
```

Use `-WhatIf` to preview creation and reconciliation. For eligible private repositories explicitly select Private. If the plan does not support rulesets, the wrapper reports the setup blocker, not success. New-Project remains local-only; invoke this wrapper at the authorized GitHub publication step.


## Public repository defaults (local execution only)

The provisioning wrapper additionally enables automatic deletion of merged head
branches, branch-update suggestions, Discussions, and Sponsorships, and creates
a Pages site with its publishing source set to GitHub Actions. It reads the
settings back and fails if they do not match. A new Pages site still requires a
working deployment workflow; a configured source is not proof of a working site.
An existing branch-based Pages site is **never** switched automatically; review
and verify the replacement deployment before migrating. Sponsorships enables
the feature only; maintain an approved FUNDING.yml or inherited funding links
separately. Existing long-lived or stacked PR branches need care before opting in.

```powershell
# Read-only plan, no writes
python scripts/repo_settings.py RuchirChawdhry/example
# Explicitly target an owned public repository
python scripts/repo_settings.py RuchirChawdhry/example --apply
python scripts/repo_settings.py RuchirChawdhry/example --verify
```

The public repository contains source code, not credentials. Run provisioning
locally with authenticated gh; apply refuses GitHub Actions. The daily private-ci
audit reads public settings and reports drift/unknowns without modifying repos.
The default local-only New-Project scaffold remains separate from explicit
publication. Never execute a moving remote script with admin credentials.
