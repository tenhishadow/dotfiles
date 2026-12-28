"""Exercise CI result gates, lint ownership, and PR-title injection handling."""

import json
import os

import pytest


@pytest.fixture(name="workflow", scope="module")
def fixture_workflow(github_yaml):
    """Load the validation workflow's real job graph."""
    return github_yaml("workflows/ansible.yml")


def test_required_gate_covers_all_validation_jobs(workflow):
    jobs = workflow["jobs"]
    gate = jobs["ci"]
    assert set(gate["needs"]) == set(jobs) - {"ci", "copilot_review"}
    assert gate["if"] == "always()"
    for name, job in jobs.items():
        if name in {"ci", "static", "copilot_review"}:
            continue
        prerequisites = job["needs"]
        if isinstance(prerequisites, str):
            prerequisites = [prerequisites]
        expected = (
            {"static"} if name == "super_linter" else {"static", "super_linter"}
        )
        assert set(prerequisites) == expected, name
        assert "always()" not in job.get("if", ""), name
        assert "continue-on-error" not in job, name
        if name != "super_linter":
            # The gate looks a decision up by job name; both must read one plan.
            assert job["if"] == f"needs.static.outputs.{name} == 'true'"
            # Without a classifier result the job must run, not vanish. Only
            # the schedule may add another condition.
            decision = jobs["static"]["outputs"][name].replace(
                "github.event_name != 'schedule' && ", ""
            )
            assert (
                decision
                == f"${{{{ steps.changes.outputs.{name} != 'false' }}}}"
            )
    # Workflow-wide filters leave required checks permanently pending.
    for event in ("pull_request", "push"):
        assert "paths" not in (workflow["on"][event] or {})
        assert "paths-ignore" not in (workflow["on"][event] or {})


@pytest.fixture(name="run_gate")
def fixture_run_gate(run_command, tmp_path, workflow):
    """Run the real gate script with one job changed in a successful run."""

    def run(job, decision, result):
        gate = workflow["jobs"]["ci"]
        needs = {name: {"result": "success"} for name in gate["needs"]}
        needs[job]["result"] = result
        needs["static"]["outputs"] = {} if decision is None else {job: decision}
        summary = tmp_path / "summary.md"
        completed = run_command(
            ["bash", "-euo", "pipefail", "-c", gate["steps"][0]["run"]],
            env={
                "PATH": os.environ["PATH"],
                "RESULTS": json.dumps(needs),
                "SKIP_REASON": "no affected paths",
                "GITHUB_STEP_SUMMARY": str(summary),
            },
        )
        return completed.returncode, summary.read_text(encoding="utf-8")

    return run


@pytest.mark.parametrize(
    ("decision", "result", "reason"),
    [
        ("true", "success", "required"),
        ("false", "skipped", "no affected paths"),
    ],
)
def test_gate_accepts_and_explains_results_that_match_the_plan(
    run_gate, decision, result, reason
):
    returncode, summary = run_gate("nvim", decision, result)
    assert returncode == 0
    assert f"| nvim | {result} | {reason} |" in summary


@pytest.mark.parametrize(
    ("job", "decision", "result"),
    [("nvim", "true", result) for result in ("skipped", "failure", "cancelled")]
    + [
        ("nvim", "true", None),
        ("nvim", "false", "success"),
        ("nvim", "", "skipped"),
        ("nvim", "unexpected", None),
        ("nvim", None, "skipped"),
    ]
    + [
        (job, None, result)
        for job in ("static", "super_linter")
        for result in ("skipped", "failure", "cancelled")
    ],
)
def test_gate_rejects_results_that_differ_from_the_plan(
    run_gate, job, decision, result
):
    returncode, summary = run_gate(job, decision, result)
    assert returncode != 0
    assert f"| {job} | {result} |" in summary


def test_super_linter_has_no_independent_trigger_or_write_permissions(
    github_yaml,
):
    workflow = github_yaml("workflows/github-super-linter.yml")
    assert set(workflow["on"]) == {"workflow_call"}
    assert workflow["permissions"] == {"contents": "read"}


def test_super_linter_leaves_checks_owned_by_static_validation_disabled(
    repo_root,
):
    disabled = {
        "MULTI_STATUS",
        "VALIDATE_ANSIBLE",
        "VALIDATE_BASH",
        "VALIDATE_GIT_COMMITLINT",
        "VALIDATE_GITHUB_ACTIONS",
        "VALIDATE_GITHUB_ACTIONS_ZIZMOR",
        "VALIDATE_MARKDOWN",
        "VALIDATE_PYTHON_RUFF",
        "VALIDATE_PYTHON_RUFF_FORMAT",
        "VALIDATE_SPELL_CODESPELL",
        "VALIDATE_YAML",
    }
    configuration = dict(
        line.split("=", 1)
        for line in (repo_root / ".github/super-linter.env")
        .read_text()
        .splitlines()
        if line and not line.startswith("#")
    )
    assert disabled <= {
        key for key, value in configuration.items() if value == "false"
    }


def test_title_edits_run_only_the_cheap_title_check(workflow, github_yaml):
    title = github_yaml("workflows/pr-title.yml")
    assert "edited" in title["on"]["pull_request"]["types"]
    assert "edited" not in (workflow["on"]["pull_request"] or {}).get(
        "types", []
    )
    action = "./.github/actions/pr-title"
    assert any(
        step.get("uses") == action
        for step in title["jobs"]["pr-title"]["steps"]
    )
    # A title that ci also validated would keep ci red after the edit.
    steps = workflow["jobs"]["static"]["steps"]
    assert all(step.get("uses") != action for step in steps)


def test_renovate_validation_always_gets_its_own_node_runtime(workflow):
    steps = workflow["jobs"]["static"]["steps"]
    index = next(
        i for i, step in enumerate(steps) if step.get("run") == "task renovate"
    )
    setup = steps[index - 1]
    assert setup["uses"].startswith("actions/setup-node@")
    assert setup["if"] == steps[index]["if"]
    assert setup["if"] == "steps.changes.outputs.renovate != 'false'"


@pytest.mark.parametrize("validator_status", [0, 1])
def test_title_action_preserves_untrusted_text_and_validator_exit_status(
    run_command, tmp_path, github_yaml, write_script, validator_status
):
    steps = github_yaml("actions/pr-title/action.yml")["runs"]["steps"]
    binaries = tmp_path / "bin"
    write_script(
        binaries / "gh",
        "#!/usr/bin/env python3\n"
        "import os, sys\n"
        "assert sys.argv[1:] == ['api', 'repos/example/repository/pulls/42', "
        "'--jq', '.title']\n"
        "print(os.environ['CURRENT_TITLE'])\n",
    )
    write_script(
        binaries / "npm",
        "#!/usr/bin/env python3\n"
        "import pathlib, sys\n"
        "assert sys.argv[1] == 'ci'\n"
        "assert set(sys.argv[2:]) == "
        "{'--ignore-scripts', '--no-audit', '--no-fund'}\n"
        "assert pathlib.Path.cwd().parts[-3:] == "
        "('.github', 'tools', 'commitlint')\n",
    )
    write_script(
        tmp_path / ".github/tools/commitlint/node_modules/.bin/commitlint",
        "#!/usr/bin/env python3\n"
        "import os, sys\n"
        "assert sys.argv[1:] == "
        "['--config', '.commitlintrc.yaml', '--strict']\n"
        "sys.stdout.write(sys.stdin.read())\n"
        "sys.exit(int(os.environ['VALIDATOR_STATUS']))\n",
    )
    title = 'fix: preserve $(touch "$MARKER") and `touch "$MARKER"` literally'
    environment = {
        "PATH": f"{binaries}{os.pathsep}{os.environ['PATH']}",
        "GITHUB_REPOSITORY": "example/repository",
        "GITHUB_WORKSPACE": str(tmp_path),
        "RUNNER_TEMP": str(tmp_path),
        "PR_NUMBER": "42",
        "PR_TITLE": "stale title from the original workflow event",
        "CURRENT_TITLE": title,
        "MARKER": str(tmp_path / "unexpected-command"),
        "VALIDATOR_STATUS": str(validator_status),
    }
    for step in steps:
        if "run" not in step:
            continue
        result = run_command(
            ["bash", "-euo", "pipefail", "-c", step["run"]],
            cwd=tmp_path / step.get("working-directory", "."),
            env=environment,
        )
        expected = validator_status if step is steps[-1] else 0
        assert result.returncode == expected, result.stdout + result.stderr
    assert title + "\n" == result.stdout
    assert not (tmp_path / "unexpected-command").exists()
