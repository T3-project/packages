import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / ".github/scripts"))
import automation as a

SDK = "T3-project/pleiadesUIKit"
REPO = "T3-project/example"
SHA = "a" * 40
APPS = {"example": {"repository": REPO, "tier": "balanced"}}
LIVE = {"example": {"arch": {"commit": SHA}}}
APP = dict(client_id="dispatch-id", repository_selection="selected", suspended_at=None,
           account=dict(login="T3-project"), permissions=dict(actions="write", metadata="read"))
UPDATER = dict(APP, client_id="update-id", permissions=dict(contents="write", pull_requests="write"))


def configured(url, key):
    if key == "installations":
        return [APP, UPDATER]
    return [dict(name="T3_PUBLISH", value="true"), dict(name=a.DISPATCH, value="dispatch-id"),
            dict(name=a.UPDATE, value="update-id"), dict(name="IGNORED", value="unrelated")]


class Automation(unittest.TestCase):
    def test_skipped_step_in_successful_run_is_not_sent(self):
        run = dict(id=42, run_attempt=2, head_sha=SHA, head_branch="main", conclusion="success")
        for outcome, expected in [("skipped", "skipped"), ("success", "sent"), ("failure", "failure")]:
            jobs = [dict(name="notify", steps=[dict(name=a.NOTIFY, conclusion=outcome)])]
            with patch.object(a, "api", side_effect=[dict(workflow_runs=[run]), dict(jobs=jobs)]) as api:
                self.assertEqual(a.notification(REPO, SHA), expected)
                self.assertIn("head_sha=" + SHA, api.call_args_list[0].args[1])
                api.assert_called_with(REPO, "actions/runs/42/attempts/2/jobs")

    def test_wrong_commit_or_missing_step_is_not_proof(self):
        run = dict(id=1, run_attempt=1, head_sha=SHA, head_branch="main", conclusion="success")
        with patch.object(a, "api", return_value=dict(workflow_runs=[run])):
            self.assertEqual(a.notification(REPO, "b"*40), "no-matching-run")
        with patch.object(a, "api", side_effect=[dict(workflow_runs=[run]), dict(jobs=[])]):
            self.assertEqual(a.notification(REPO, SHA), "unverified-step")

    def test_missing_variables_and_inaccessible_installations(self):
        self.assertEqual(a.installation_status(None, "dispatch-id", a.DISPATCH), "unverified-installations")
        with patch.object(a, "pages", return_value=[]), patch.object(a, "notification", return_value="skipped"):
            rows = list(a.audit(SDK, APPS, LIVE))
            self.assertIn((a.CENTRAL, "T3_PUBLISH", "disabled"), rows)
            self.assertIn((SDK, a.DISPATCH, "missing"), rows)
            self.assertIn((REPO, a.UPDATE, "missing"), rows)
            self.assertIn((REPO, "notify-packages", "skipped"), rows)

    def test_restricted_installations_only(self):
        for overrides in ({"suspended_at": "today"}, {"repository_selection": "all"},
                          {"account": {"login": "different"}}, {"client_id": "other"},
                          {"permissions": {"actions": "write", "contents": "write"}}):
            self.assertNotEqual(a.installation_status([dict(APP, **overrides)], "dispatch-id", a.DISPATCH),
                                "configured")

    def test_configured_does_not_print_ids_and_ignores_paused_apps(self):
        apps = dict(APPS, inactive=dict(repository="T3-project/inactive", paused=True))
        with patch.object(a, "pages", side_effect=configured), patch.object(a, "notification", return_value="sent"):
            rows = list(a.audit(SDK, apps, LIVE))
        self.assertEqual(rows, [(a.CENTRAL, "T3_PUBLISH", "enabled"), (SDK, a.DISPATCH, "configured"),
                                (REPO, a.DISPATCH, "configured"), (REPO, a.UPDATE, "configured"),
                                (REPO, "notify-packages", "sent")])

    def test_api_failure_does_not_discard_remaining_results(self):
        with patch.object(a, "pages", side_effect=[OSError(), OSError(), [], []]), \
                patch.object(a, "notification", side_effect=OSError()):
            rows = list(a.audit(SDK, APPS, LIVE))
        self.assertIn((a.CENTRAL, "variables", "unverified"), rows)
        self.assertIn((REPO, a.DISPATCH, "missing"), rows)
        self.assertIn((REPO, "notify-packages", "unverified"), rows)

    def test_paginated_installations(self):
        with patch.object(a, "gh", return_value=json.dumps([{"items": [1]}, {"items": [2]}])):
            self.assertEqual(a.pages("orgs/T3-project/installations", "items"), [1, 2])

    def test_shared_dispatch_exceeds_ten_policies_including_sdk(self):
        apps = {str(i): dict(repository=f"T3-project/example-{i}", tier="balanced") for i in range(10)}
        with patch.object(a, "pages", side_effect=configured):
            rows = list(a.audit(SDK, apps, {}))
        self.assertEqual([r for r in rows if r[1] == "OIDC"], [(SDK, "OIDC", "policy-limit")])

    def test_same_client_cannot_be_used_for_both_roles(self):
        variables = [dict(name=a.DISPATCH, value="dispatch-id"), dict(name=a.UPDATE, value="dispatch-id")]
        with patch.object(a, "pages", side_effect=[[APP], [], variables, variables]):
            rows = list(a.audit(SDK, APPS, {}))
        self.assertIn((SDK, "OIDC", "shared-roles"), rows)
