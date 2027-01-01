"""Configure five public repository defaults from a local authenticated gh session."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess

from repo_ruleset import gh_api

FLAGS = {
    "delete_branch_on_merge": "--delete-branch-on-merge",
    "allow_update_branch": "--allow-update-branch",
    "has_discussions": "--enable-discussions",
}
QUERY = """query($owner: String!, $name: String!) {
  repository(owner: $owner, name: $name) {
    id hasSponsorshipsEnabled fundingLinks { platform url }
  }
}"""
MUTATION = """mutation($id: ID!) {
  updateRepository(input: {repositoryId: $id, hasSponsorshipsEnabled: true}) {
    repository { hasSponsorshipsEnabled }
  }
}"""


def graphql(query, **variables):
    result = gh_api("graphql", method="POST", body={"query": query, "variables": variables})
    if not isinstance(result, dict) or result.get("errors") or not result.get("data"):
        raise RuntimeError("GitHub GraphQL operation failed; no success assumed")
    return result["data"]


def ensure_target(repo):
    meta = gh_api("repos/" + repo)
    current_user = gh_api("user")["login"]
    if not (meta.get("full_name", "").lower() == repo.lower()
            and meta.get("owner", {}).get("login", "").lower() == current_user.lower()
            and meta.get("visibility") == "public"
            and meta.get("private") is False
            and meta.get("archived") is False and meta.get("fork") is False
            and meta.get("permissions", {}).get("admin") is True):
        raise ValueError("Refusing: target must be an owned, public, nonarchived, nonfork repository with admin access")
    return meta


def state(repo):
    meta = ensure_target(repo)
    owner, name = repo.split("/")
    graph = graphql(QUERY, owner=owner, name=name).get("repository")
    if not graph or not graph.get("id") or not isinstance(graph.get("hasSponsorshipsEnabled"), bool):
        raise RuntimeError("Sponsorship setting unavailable")
    if not all(isinstance(meta.get(key), bool) for key in (*FLAGS, "has_pages")):
        raise RuntimeError("One or more repository settings unavailable")
    pages = gh_api(f"repos/{repo}/pages") if meta["has_pages"] else None
    if meta["has_pages"] and (not isinstance(pages, dict) or pages.get("build_type") not in ("workflow", "legacy")):
        raise RuntimeError("Existing Pages publishing source unavailable")
    return meta, graph, pages


def plan(meta, graph, pages):
    return {
        "settings": [key for key in FLAGS if meta[key] is not True],
        "sponsorships": not graph["hasSponsorshipsEnabled"],
        "pages": "create-workflow" if pages is None else
                 "unchanged" if pages["build_type"] == "workflow" else "legacy-review-required",
        "funding_links": len(graph.get("fundingLinks") or []),
    }


def reconcile(repo, *, apply=False, verify=False):
    if apply and os.environ.get("GITHUB_ACTIONS", "").lower() == "true":
        raise ValueError("Apply is local-only; never provision repository settings inside GitHub Actions")
    meta, graph, pages = state(repo)
    desired = plan(meta, graph, pages)
    print(json.dumps({"repository": repo, **desired}, indent=2))
    if not apply:
        return int(bool(verify and (desired["settings"] or desired["sponsorships"]
                                    or desired["pages"] != "unchanged")))
    if desired["settings"]:
        ensure_target(repo)
        subprocess.run(["gh", "repo", "edit", repo, *(FLAGS[key] for key in desired["settings"])],
                       check=True, timeout=60)
    if desired["sponsorships"]:
        ensure_target(repo)
        result = graphql(MUTATION, id=graph["id"])
        if result.get("updateRepository", {}).get("repository", {}).get("hasSponsorshipsEnabled") is not True:
            raise RuntimeError("Sponsorship setting not confirmed")
    if desired["pages"] == "create-workflow":
        # Recheck before creating; a concurrently created site must not be switched.
        if not ensure_target(repo)["has_pages"]:
            gh_api(f"repos/{repo}/pages", method="POST", body={"build_type": "workflow"})
    meta, graph, pages = state(repo)
    remaining = plan(meta, graph, pages)
    print(json.dumps({"repository": repo, "readback": remaining}, indent=2))
    if remaining["pages"] == "legacy-review-required":
        print("Existing branch-based Pages site left untouched. Review and verify the Actions deployment before migration.")
    if remaining["funding_links"] == 0:
        print("Sponsorships enabled is a feature flag; add an approved funding link separately to receive contributions.")
    return int(bool(remaining["settings"] or remaining["sponsorships"] or remaining["pages"] != "unchanged"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", help="Explicit OWNER/REPOSITORY")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--apply", action="store_true", help="Local-only, configure and verify")
    modes.add_argument("--verify", action="store_true", help="Read-only; exit nonzero on drift")
    args = parser.parse_args()
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9_.-]+", args.repo):
        parser.error("Expected OWNER/REPOSITORY")
    try:
        return reconcile(args.repo, apply=args.apply, verify=args.verify)
    except (RuntimeError, ValueError, OSError, subprocess.SubprocessError) as exc:
        parser.exit(1, f"error: {exc}\n")


if __name__ == "__main__":
    raise SystemExit(main())
