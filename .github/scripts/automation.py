"""Audit repository settings and observed notifications without requesting a token."""
from collections import defaultdict
import json
import re

from sync import CENTRAL, SOURCE_ERRORS, api, gh

DISPATCH = "T3_APP_CLIENT_ID"
UPDATE = "T3_UPDATER_CLIENT_ID"
PERMISSIONS = {DISPATCH: {"actions": "write"},
               UPDATE: {"contents": "write", "pull_requests": "write"}}
NOTIFY = "Notify the central repository without checking out application code"
ERRORS = SOURCE_ERRORS + (OSError,)


def pages(endpoint, key):
    data = json.loads(gh("api", "--paginate", "--slurp", endpoint + "?per_page=100"))
    return [item for page in data for item in page[key]]


def installation_status(installations, client, role):
    if not client:
        return "missing"
    if installations is None:
        return "unverified-installations"
    matches = [i for i in installations if i.get("client_id") == client]
    if len(matches) != 1:
        return "installation-not-found"
    app = matches[0]
    if app["account"]["login"] != "T3-project" or app["suspended_at"] is not None:
        return "wrong-account-or-suspended"
    if app["repository_selection"] != "selected":
        return "all-repositories"
    grants = {k: v for k, v in app["permissions"].items() if k != "metadata" or v != "read"}
    if grants != PERMISSIONS[role]:
        return "unexpected-permissions"
    return "configured"


def notification(repo, commit):
    if not re.fullmatch("[0-9a-f]{40}", commit):
        return "no-deployed-commit"
    runs = api(repo, "actions/workflows/notify-packages.yml/runs?event=workflow_run"
               f"&branch=main&head_sha={commit}")["workflow_runs"]
    run = next((r for r in runs if r["head_sha"] == commit and r["head_branch"] == "main"), None)
    if not run:
        return "no-matching-run"
    if run["conclusion"] != "success":
        return run["conclusion"] or "pending"
    jobs = api(repo, f"actions/runs/{run['id']}/attempts/{run['run_attempt']}/jobs")["jobs"]
    steps = [step for job in jobs if job["name"] == "notify"
             for step in job.get("steps", []) if step["name"] == NOTIFY]
    if len(steps) != 1:
        return "unverified-step"
    return "sent" if steps[0]["conclusion"] == "success" else steps[0]["conclusion"] or "pending"


def audit(sdk, apps, entries):
    active = {name: app for name, app in apps.items() if not app.get("paused")}
    roles = {CENTRAL: ["T3_PUBLISH"]}
    if any(app.get("tier") in {"balanced", "lightweight"} for app in active.values()):
        roles[sdk] = [DISPATCH]
    for app in active.values():
        roles[app["repository"]] = [DISPATCH, UPDATE] if app.get("tier") in {"balanced", "lightweight"} else [DISPATCH]
    try:
        installations = pages("orgs/T3-project/installations", "installations")
    except ERRORS:
        installations = None

    clients = defaultdict(list)
    for repo, keys in roles.items():
        try:
            variables = {v["name"]: v["value"] for v in pages(f"repos/{repo}/actions/variables", "variables")
                         if v["name"] in keys}
            for key in keys:
                value = variables.get(key, "")
                if key == "T3_PUBLISH":
                    state = "enabled" if value.lower() == "true" else "disabled"
                else:
                    state = installation_status(installations, value, key)
                    if value:
                        clients[value].append((repo, key))
                yield repo, key, state
        except ERRORS:
            yield repo, "variables", "unverified"

    for workflows in clients.values():
        if len(workflows) > 10:
            yield workflows[0][0], "OIDC", "policy-limit"
        if len({key for _, key in workflows}) > 1:
            yield workflows[0][0], "OIDC", "shared-roles"

    for name, app in sorted(active.items()):
        repo = app["repository"]
        try:
            state = notification(repo, entries.get(name, {}).get("arch", {}).get("commit", ""))
        except ERRORS:
            state = "unverified"
        yield repo, "notify-packages", state
