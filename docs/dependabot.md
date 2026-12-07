# Central Dependabot maintenance

The source profiles in `dependabot/` are synchronized as reviewed PRs to the repositories in `.github/dependabot-sync.yml`. Native Dependabot still runs in each target; it cannot import central YAML. The profiles preserve the single-dependency and one-open-version-update-PR per configuration policy, daily cron including weekends, and a seven-day cooldown for routine updates. Security updates have separate limits and are not delayed by cooldowns. Peer/lockfile changes may necessarily accompany the targeted update.

The initial inventory covers eight inspected Copier repositories. Only ordinary operational manifests are monitored: the website npm manifest and test requirements in npm-module and vscode-extension, and root Actions in the remaining repositories. Jinja manifests and embedded generated-project workflows are not updated by these profiles. The WinUI repo had no matching manifest/workflow in the inspected tree and is not enrolled. Add new repositories explicitly after inspecting their paths. Standalone npm, uv, and Gradle profiles are available for projects with real root manifests; do not apply them to Copier source trees without confirming paths.

## One-time setup

1. Create a dedicated GitHub App owned by your account and install it on the eight listed repositories (and any future opted-in targets). Disable webhook delivery if not needed. Do not give it ruleset bypass or administration access. Repository permissions: Contents write, Pull requests write, Issues write, Checks read, Commit statuses read, Actions read; Metadata read is automatic. No workflow-file write permission is needed because synchronization only changes .github/dependabot.yml.
2. In ci-workflows Settings > Secrets and variables > Actions, set variable DEPENDABOT_APP_CLIENT_ID to the App client ID and secret DEPENDABOT_APP_PRIVATE_KEY to its generated PEM key. Keep credentials in this central repository only. Set DEPENDABOT_AGENT_HANDOFF=true only when your label-based agent dispatcher is ready. The dispatcher must accept PR labels, not just issue labels; this workflow itself does not invoke an AI.
3. In each target, enable Allow auto-merge and Allow squash merging; optionally enable automatic head-branch deletion. On the default branch create an active ruleset with Require a pull request, no mandatory human approvals for unattended operation, and Require status checks to pass with Require branches to be up to date. Select actual successful CI job contexts and their expected GitHub Actions source. For copier-npm-module, inspect the Template validation and Website build checks and require both. Other projects require their own actual validation job names. Do not add the App to bypass actors. The reconciler intentionally refuses repositories without an active strict status-check ruleset, including legacy branch-protection-only configurations. Private repository ruleset availability depends on plan.
4. Manually dispatch Sync Dependabot profiles with dry-run enabled. Review the log, then dispatch with dry-run disabled. Review and merge the synchronization PRs. No direct default-branch writes. Each target's Dependabot config must land on its default branch.
5. Dispatch Dependabot maintenance with dry-run enabled and inspect decisions. With credentials configured, scheduled maintenance runs live hourly. Disable the workflows or remove the client-ID variable to pause. Use the native GitHub PR UI to investigate failures.

## Operation

- Sync on main changes to the profiles, daily at 00:23 UTC, or manual dispatch. The pinned upstream Raven action opens/updates a sync PR, skips unchanged files, and does not delete orphaned files. Reserve the sync branch for automation. No new sync code.
- Dependabot checks daily at 00:00 UTC; routine releases wait seven days. The limit is per update configuration, not global. No broad grouping, no dependency changes forced by an AI.
- Maintenance is a reusable workflow called centrally every hour at minute 17. It lists same-repository open Dependabot-authored PRs targeting the default branch and ignores drafts. It checks active rulesets and native required checks, requires SUCCESS evidence for each required context and the exact head SHA, then calls gh pr merge --auto --squash --match-head-commit. Native GitHub rules still apply; no admin bypass. No checkout, no PR code execution, no publication.
- Failed required checks remain open. With agent-handoff enabled, add agent-ready to the PR; the downstream dispatcher is separate. Pending, missing, skipped, neutral or cancelled checks are not successful and do not merge. The App token allows downstream push/Pages workflows to trigger, unlike routine GITHUB_TOKEN writes. If a repository is blocked or auto-merge is off, inspect the log; do not weaken checks.
- This is polling reconciliation, not a privileged pull_request_target workflow in each repository. No token needs to be copied into the target repositories.

## Sources

- https://docs.github.com/en/code-security/reference/supply-chain-security/dependabot-options-reference
- https://github.com/raven-actions/repo-files-sync
- https://docs.github.com/en/rest/repos/rules#get-rules-for-a-branch
- https://cli.github.com/manual/gh_pr_checks
- https://cli.github.com/manual/gh_pr_merge
- https://docs.github.com/en/actions/how-tos/write-workflows/choose-when-workflows-run/trigger-a-workflow
