#!/usr/bin/env python3
"""Plan, apply and verify the Repository Factory branch policy using authenticated gh."""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import time
from urllib.parse import quote

NAME = "repository-factory-default-branch"
DEFAULT_CHECK = "required-ci"


def gh_api(path, *, method="GET", body=None, paginate=False):
    args = ["gh", "api", "--method", method, path]
    if paginate:
        args += ["--paginate", "--slurp"]
    if body is not None:
        args += ["--input", "-"]
    result = subprocess.run(args, input=None if body is None else json.dumps(body),
                            capture_output=True, text=True, encoding="utf-8",
                            timeout=60, check=False)
    if result.returncode:
        raise RuntimeError(f"gh API {method} {path} failed: {result.stderr.strip()}")
    return json.loads(result.stdout) if result.stdout.strip() else None


def desired_policy(checks):
    return {
        "name": NAME,
        "target": "branch",
        "enforcement": "active",
        "bypass_actors": [],
        "conditions": {"ref_name": {"include": ["~DEFAULT_BRANCH"], "exclude": []}},
        "rules": [
            {"type": "deletion"},
            {"type": "non_fast_forward"},
            {"type": "pull_request", "parameters": {
                "required_approving_review_count": 0,
                "dismiss_stale_reviews_on_push": False,
                "require_code_owner_review": False,
                "require_last_push_approval": False,
                "require_extra_approval_for_unattributed_changes": False,
                "required_review_thread_resolution": True,
                "allowed_merge_methods": ["squash"],
            }},
            {"type": "required_status_checks", "parameters": {
                "strict_required_status_checks_policy": True,
                "do_not_enforce_on_create": False,
                "required_status_checks": sorted(checks, key=lambda item: item["context"]),
            }},
        ],
    }


def check_identities(runs, contexts):
    """Resolve exact successful GitHub Actions check names, binding the app ID."""
    checks = []
    for context in sorted(set(contexts)):
        matches = [r for r in runs if r.get("name") == context]
        # Ambiguous contexts from multiple apps or duplicate jobs are unsafe.
        if len(matches) != 1:
            raise ValueError(f"Expected one current check named {context!r}; found {len(matches)}")
        run = matches[0]
        app = run.get("app") or {}
        if (run.get("status") != "completed" or run.get("conclusion") != "success"
                or app.get("slug") != "github-actions" or not isinstance(app.get("id"), int)):
            raise ValueError(f"Check {context!r} is not a successful GitHub Actions check on the default-branch HEAD")
        checks.append({"context": context, "integration_id": app["id"]})
    return checks


def _canonical_rules(rules):
    result = {}
    for rule in rules:
        kind = rule["type"]
        params = dict(rule.get("parameters") or {})
        if kind == "required_status_checks":
            params.setdefault("do_not_enforce_on_create", False)
            params["required_status_checks"] = sorted(
                params.get("required_status_checks", []), key=lambda p: p["context"])
        # GitHub may return extra default-valued fields; retain them only if meaningful.
        if kind == "pull_request":
            params.setdefault("require_extra_approval_for_unattributed_changes", False)
            if not params.get("required_reviewers"):
                params.pop("required_reviewers", None)
        result[kind] = params
    return result


def matches_policy(current, desired):
    if not current:
        return False
    if any(current.get(key) != desired[key]
           for key in ("name", "target", "enforcement", "bypass_actors", "conditions")):
        return False
    return _canonical_rules(current.get("rules", [])) == _canonical_rules(desired["rules"])


def effective_findings(rules, required_contexts=None):
    """Public read-only branch evidence; never infer invisible bypass permissions."""
    kinds = {}
    for rule in rules:
        kinds.setdefault(rule.get("type"), []).append(rule.get("parameters") or {})
    prs = kinds.get("pull_request", [])
    checks = kinds.get("required_status_checks", [])
    contexts = sorted({check.get("context") for params in checks
                       for check in params.get("required_status_checks", [])
                       if check.get("context")})
    strict = any(params.get("strict_required_status_checks_policy") is True for params in checks)
    required = set(required_contexts or [])
    output = {
        "repo.ruleset-pr": (bool(prs), "Active pull-request requirement"),
        "repo.ruleset-no-human-approval": (
            bool(prs) and all(p.get("required_approving_review_count") == 0
                              and p.get("require_code_owner_review") is False
                              and p.get("require_last_push_approval") is False
                              and not p.get("required_reviewers") for p in prs),
            "Zero required reviews; no code-owner or last-push approval"),
        "repo.ruleset-force-push": ("non_fast_forward" in kinds, "Active no-force-push rule"),
        "repo.ruleset-deletion": ("deletion" in kinds, "Active no-deletion rule"),
        "repo.ruleset-ci": (strict and bool(contexts) and required <= set(contexts),
                            f"Strict required checks: {', '.join(contexts) or 'none'}"),
        "repo.ruleset-squash": (bool(prs) and all(p.get("allowed_merge_methods") == ["squash"] for p in prs),
                               "Squash-only pull-request merging"),
    }
    return output


def reconcile(repo, contexts, *, apply=False, verify=False, wait_seconds=0):
    base = "repos/" + repo
    meta = gh_api(base)
    branch = meta.get("default_branch")
    if not branch or meta.get("archived"):
        raise ValueError("Repository needs an initialized, nonarchived default branch")
    if not meta.get("permissions", {}).get("admin"):
        raise ValueError("Repository administration permission is required")
    sha = gh_api(f"{base}/branches/{quote(branch, safe='')}")["commit"]["sha"]
    deadline = time.monotonic() + wait_seconds
    while True:
        pages = gh_api(f"{base}/commits/{sha}/check-runs?per_page=100&filter=latest",
                       paginate=True)
        runs = [run for page in pages for run in page.get("check_runs", [])]
        try:
            checks = check_identities(runs, contexts)
            break
        except ValueError:
            terminal = any(r.get("name") in contexts and r.get("status") == "completed"
                           and r.get("conclusion") not in (None, "success") for r in runs)
            if terminal or time.monotonic() >= deadline:
                raise
            time.sleep(min(10, max(0, deadline - time.monotonic())))
    desired = desired_policy(checks)
    rulesets = [rule for page in gh_api(f"{base}/rulesets?includes_parents=false&per_page=100",
                                      paginate=True) for rule in page]
    existing = [rule for rule in rulesets if rule.get("name") == NAME]
    if len(existing) > 1:
        raise ValueError("Multiple managed rulesets found; refusing to change")
    rule_id = existing[0]["id"] if existing else None
    current = gh_api(f"{base}/rulesets/{rule_id}") if rule_id is not None else None
    change = not matches_policy(current, desired)
    merge_change = meta.get("allow_auto_merge") is not True or meta.get("allow_squash_merge") is not True
    print(json.dumps({"repository": repo, "branch": branch, "head": sha,
                      "ruleset": "create" if not current else "update" if change else "unchanged",
                      "enable_merge_settings": merge_change, "policy": desired}, indent=2))
    if verify:
        if change or merge_change:
            return 1
        effective = gh_api(f"{base}/rules/branches/{quote(branch, safe='')}")
        own = [r for r in effective if r.get("ruleset_id") == rule_id]
        ok = (all(v[0] for v in effective_findings(own, contexts).values())
              and all(v[0] for v in effective_findings(effective, contexts).values()))
        print("Effective branch policy verified." if ok else "Effective branch policy mismatch.")
        return int(not ok)
    if not apply:
        return 0
    # A new HEAD deserves new check evidence; do not apply a stale plan.
    if (gh_api(base).get("default_branch") != branch
            or gh_api(f"{base}/branches/{quote(branch, safe='')}")["commit"]["sha"] != sha):
        raise RuntimeError("Default branch changed; rerun after the new CI succeeds")
    if change:
        response = gh_api(f"{base}/rulesets/{rule_id}" if current else f"{base}/rulesets",
                          method="PUT" if current else "POST", body=desired)
        rule_id = response["id"]
    if merge_change:
        gh_api(base, method="PATCH", body={"allow_auto_merge": True, "allow_squash_merge": True})
    # Require readback of managed state AND active branch rules.
    for attempt in range(4):
        current = gh_api(f"{base}/rulesets/{rule_id}")
        meta = gh_api(base)
        effective = gh_api(f"{base}/rules/branches/{quote(branch, safe='')}")
        own = [r for r in effective if r.get("ruleset_id") == rule_id]
        findings = effective_findings(own, contexts)
        all_effective = effective_findings(effective, contexts)
        if (matches_policy(current, desired) and meta.get("allow_auto_merge") is True
                and meta.get("allow_squash_merge") is True
                and all(v[0] for v in findings.values())
                and all(v[0] for v in all_effective.values())):
            print(f"Verified active ruleset {rule_id}; auto-merge and squash enabled.")
            return 0
        if attempt < 3:
            time.sleep(2)
    raise RuntimeError("Ruleset or effective branch settings did not verify; inspect existing protections")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", help="OWNER/REPOSITORY")
    parser.add_argument("--check", action="append", help="Exact always-run CI check name; repeatable (default: required-ci)")
    parser.add_argument("--wait-seconds", type=int, default=0, help="Wait for bootstrap CI (0..1800 seconds)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--apply", action="store_true", help="Apply only the named managed ruleset")
    mode.add_argument("--verify", action="store_true", help="Exit 1 for managed configuration drift")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", args.repo):
        parser.error("Expected OWNER/REPOSITORY")
    if not 0 <= args.wait_seconds <= 1800:
        parser.error("--wait-seconds must be 0..1800")
    try:
        return reconcile(args.repo, args.check or [DEFAULT_CHECK], apply=args.apply, verify=args.verify,
                         wait_seconds=args.wait_seconds)
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
