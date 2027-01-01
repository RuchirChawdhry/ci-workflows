import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location("repo_ruleset", Path(__file__).resolve().parents[1] / "scripts/repo_ruleset.py")
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)


class RulesetTests(unittest.TestCase):
    def run_record(self, **overrides):
        return dict(name="required-ci", status="completed", conclusion="success",
                    app={"id": 15368, "slug": "github-actions"}) | overrides

    def test_exact_successful_check(self):
        self.assertEqual(m.check_identities([self.run_record()], ["required-ci"]),
                         [{"context": "required-ci", "integration_id": 15368}])

    def test_refuses_missing_failed_ambiguous_or_foreign(self):
        for runs in ([], [self.run_record(conclusion="failure")],
                     [self.run_record(status="queued")],
                     [self.run_record(), self.run_record()],
                     [self.run_record(app={"id": 33, "slug": "other-app"})]):
            with self.subTest(runs=runs), self.assertRaises(ValueError):
                m.check_identities(runs, ["required-ci"])

    def test_policy_target_and_all_rules(self):
        p = m.desired_policy(m.check_identities([self.run_record()], ["required-ci"]))
        self.assertEqual(p["conditions"]["ref_name"]["include"], ["~DEFAULT_BRANCH"])
        self.assertEqual(p["bypass_actors"], [])
        self.assertTrue(m.matches_policy(p, p))
        self.assertTrue(all(ok for ok, _ in m.effective_findings(p["rules"], ["required-ci"]).values()))

    def test_missing_rules_fail_independently(self):
        p = m.desired_policy([{"context": "required-ci", "integration_id": 15368}])
        self.assertFalse(m.effective_findings([], ["required-ci"])["repo.ruleset-ci"][0])
        self.assertFalse(m.effective_findings(p["rules"], ["wrong-check"])["repo.ruleset-ci"][0])
        p["rules"][2]["parameters"]["required_approving_review_count"] = 1
        self.assertFalse(m.effective_findings(p["rules"])["repo.ruleset-no-human-approval"][0])

    def test_drift_and_api_defaults(self):
        import copy
        desired = m.desired_policy([{"context": "required-ci", "integration_id": 15368}])
        current = copy.deepcopy(desired)
        current["rules"][2]["parameters"]["require_extra_approval_for_unattributed_changes"] = False
        current["rules"][2]["parameters"]["required_reviewers"] = []
        self.assertTrue(m.matches_policy(current, desired))
        current["bypass_actors"] = [{"actor_id": 5}]
        self.assertFalse(m.matches_policy(current, desired))


if __name__ == "__main__":
    unittest.main()
