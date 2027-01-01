from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import repo_settings as m

REPO = "Ruchir/example"
BASE = {
    "full_name": REPO, "owner": {"login": "Ruchir"}, "private": False,
    "visibility": "public", "archived": False, "fork": False,
    "permissions": {"admin": True}, "has_pages": False,
    **dict.fromkeys(m.FLAGS, False),
}
GRAPH = {"id": "id", "hasSponsorshipsEnabled": False, "fundingLinks": []}
OK = BASE | dict.fromkeys(m.FLAGS, True) | {"has_pages": True}
SPONSOR = GRAPH | {"hasSponsorshipsEnabled": True}


class SettingsTests(unittest.TestCase):
    def test_owned_public_only(self):
        for changes in ({"private": True}, {"visibility": "private"}, {"fork": True},
                        {"archived": True}, {"permissions": {"admin": False}},
                        {"owner": {"login": "Elsewhere"}}):
            with self.subTest(changes=changes), patch.object(
                    m, "gh_api", side_effect=[BASE | changes, {"login": "Ruchir"}]):
                with self.assertRaises(ValueError):
                    m.ensure_target(REPO)

    def test_plan_and_verify_are_read_only(self):
        with patch.object(m, "state", return_value=(BASE, GRAPH, None)), patch.object(
                m, "gh_api") as api, patch.object(m.subprocess, "run") as run:
            self.assertEqual(m.reconcile(REPO), 0)
            self.assertEqual(m.reconcile(REPO, verify=True), 1)
            api.assert_not_called()
            run.assert_not_called()

    def test_apply_creates_only_missing_settings(self):
        with patch.dict(m.os.environ, {"GITHUB_ACTIONS": "false"}), patch.object(
                m, "state", side_effect=[(BASE, GRAPH, None), (OK, SPONSOR, {"build_type": "workflow"})]
                ), patch.object(m, "ensure_target", return_value=BASE), patch.object(
                    m, "graphql", return_value={"updateRepository": {"repository": SPONSOR}}
                ) as graphql, patch.object(m, "gh_api") as api, patch.object(m.subprocess, "run") as run:
            self.assertEqual(m.reconcile(REPO, apply=True), 0)
            run.assert_called_once_with(["gh", "repo", "edit", REPO, *m.FLAGS.values()],
                                        check=True, timeout=60)
            graphql.assert_called_once_with(m.MUTATION, id="id")
            api.assert_called_once_with(f"repos/{REPO}/pages", method="POST",
                                        body={"build_type": "workflow"})

    def test_idempotent(self):
        with patch.dict(m.os.environ, {"GITHUB_ACTIONS": "false"}), patch.object(
                m, "state", return_value=(OK, SPONSOR, {"build_type": "workflow"})
                ), patch.object(m, "gh_api") as api, patch.object(m.subprocess, "run") as run:
            self.assertEqual(m.reconcile(REPO, apply=True), 0)
            self.assertEqual(m.reconcile(REPO, verify=True), 0)
            api.assert_not_called()
            run.assert_not_called()

    def test_live_legacy_site_not_modified(self):
        with patch.dict(m.os.environ, {"GITHUB_ACTIONS": "false"}), patch.object(
                m, "state", return_value=(OK, SPONSOR, {"build_type": "legacy"})
                ), patch.object(m, "gh_api") as api, patch.object(m.subprocess, "run") as run:
            self.assertEqual(m.reconcile(REPO, apply=True), 1)
            api.assert_not_called()
            run.assert_not_called()

    def test_ci_apply_refused_before_api(self):
        with patch.dict(m.os.environ, {"GITHUB_ACTIONS": "true"}), patch.object(m, "gh_api") as api:
            with self.assertRaises(ValueError):
                m.reconcile(REPO, apply=True)
            api.assert_not_called()

    def test_readback_failure_not_success(self):
        with patch.dict(m.os.environ, {"GITHUB_ACTIONS": "false"}), patch.object(
                m, "state", return_value=(OK | {"has_discussions": False}, SPONSOR, {"build_type": "workflow"})
                ), patch.object(m, "ensure_target", return_value=OK), patch.object(m.subprocess, "run"):
            self.assertEqual(m.reconcile(REPO, apply=True), 1)


if __name__ == "__main__":
    unittest.main()
