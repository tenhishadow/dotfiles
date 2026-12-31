"""Apply the real user-level role to disposable homes and compare the trees.

Each home is one inventory host, so a few Ansible starts cover all of them.
"""

import json
import os
import stat
import sys
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

from assert_ansible_convergence import check_stats
from workstation_report import PLAN_ACTIONS

LINKS = (".alpharc", ".config/app/app.conf", "skills/demo/SKILL.md", "zeta")
SEEDS = ("keptrc", "migratedrc", "seedrc", "samerc")
ALIAS = "alias/demo/SKILL.md"  # Leads to a managed link under another name.
CLEANUP = ("removed", "foreign", "kept", ".pam_environment", ALIAS)
EXTRA = ("extra", "root_owned", "closed", "readonly", "payload")
BACKUP = ".before-dotfiles"
UNIT = ".config/systemd/user/dotfiles-nvim-restore"
UNITS = (f"{UNIT}.service", f"{UNIT}.timer")
WANTS = ".config/systemd/user/timers.target.wants/dotfiles-nvim-restore.timer"
# Every home manages only the paths its scenario needs.
HOMES = {
    "late": {"links": (*LINKS, *UNITS), "timer": True},
    "mixed": {
        "links": (*LINKS, f"zeta{BACKUP}", ALIAS),
        "seeds": SEEDS,
        "adopt": [".alpharc", ALIAS, "zeta"],
    },
    "nested": {"links": LINKS, "seeds": SEEDS, "extra": EXTRA},
    "linked": {"links": LINKS, "cleanup": CLEANUP},
    "seeded": {"seeds": SEEDS, "extra": ("state",)},
    "adopted": {
        "links": LINKS,
        "adopt": [".alpharc", ".config", "skills/demo", "zeta"],
    },
    "twins": {"links": (LINKS[2], ALIAS), "adopt": ["alias", "skills"]},
    "ancestor": {"links": (LINKS[2],), "adopt": ["skills", "skills/demo"]},
    "scheduled": {"links": UNITS, "timer": True, "session": "inactive"},
    "disabled": {"links": UNITS, "session": "active"},
    "failing": {"links": UNITS, "timer": True, "session": "broken"},
}
JOBS = "#Ansible: neovim lazy restore\n@daily old\n@daily unrelated\n"
# Only homes with a session belong to the simulated login account.
PLAYBOOK = """\
- hosts: all
  strategy: free
  gather_facts: false
  vars:
    ansible_facts:
      user_dir: "{{ session_home }}"
      service_mgr: systemd
      env: { XDG_RUNTIME_DIR: "{{ dotfiles_home }}/run" }
  environment: { RUN: "{{ dotfiles_home }}/run" }
  roles: [dotfiles]
"""
STUBS = {
    "systemctl": """\
#!/bin/sh
case "$2" in
  show) echo LoadState=loaded; echo "ActiveState=$(cat "$RUN/timer")" ;;
  start) ! grep -q broken "$RUN/timer" && echo active >"$RUN/timer" ;;
  stop) echo inactive >"$RUN/timer" ;;
esac
""",
    "crontab": """\
#!/bin/sh
if [ "$1" = -l ]; then cat "$RUN/jobs"; else cat "$1" >"$RUN/jobs"; fi
""",
}


def _write(path, content="local\n"):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _tree(home):
    """Describe every path below a home without following links."""
    described = {}
    for path in sorted(home.rglob("*")):
        info = path.lstat()
        content = None
        if path.is_symlink():
            content = str(path.readlink())
        elif path.is_file():
            content = path.read_text(encoding="utf-8")
        described[str(path.relative_to(home))] = (
            stat.filemode(info.st_mode),
            info.st_mtime_ns,
            content,
        )
    return described


def _populate(root):
    """Build the payload and independent home fixtures."""
    _write(root / "foreign/file")
    for name, script in STUBS.items():
        _write(root / "bin" / name, script)
        (root / "bin" / name).chmod(0o755)
    for name in (*LINKS, *UNITS, *SEEDS, f"zeta{BACKUP}", ALIAS):
        _write(root / "checkout/dotfiles" / name, f"managed {name}\n")
    for name, scope in HOMES.items():
        for file, content in {
            "bus": "",
            "jobs": JOBS,
            "timer": scope.get("session", "inactive"),
        }.items():
            _write(root / "homes" / name / "run" / file, content)
    for name in ("mixed", "linked"):
        (root / "homes" / name / "skills").mkdir()
    _populate_homes(
        root / "homes", root / "checkout/dotfiles", root / "foreign/file"
    )


def _populate_homes(homes, payload, foreign):
    """Put what each scenario needs in the way of its managed paths."""
    _write(homes / "late/zeta")
    _write(homes / "late" / WANTS)
    schedule = homes / "disabled" / WANTS
    schedule.parent.mkdir(parents=True)
    schedule.symlink_to(payload / UNITS[1])

    # The parent moves first. Never rename its child inside the checkout.
    old = payload / "old/skills"
    old.mkdir(parents=True)
    (old / "demo").symlink_to(foreign)
    (homes / "ancestor/skills").symlink_to(old)

    # Writing through the first parent would replace payload files with links.
    (homes / "nested/.config").symlink_to(payload / ".config")
    (homes / "nested/skills").symlink_to("/nonexistent/target")
    (homes / "nested/zeta").symlink_to(foreign)
    (homes / "nested/.alpharc").symlink_to(f"{payload}-private")
    (homes / "nested/keptrc").symlink_to(payload / "seedrc")
    (homes / "nested/seedrc").mkdir()
    _write(homes / "nested/extra")
    (homes / "nested/payload").symlink_to(payload)
    # Only the owner is wrong: root could write there. Nobody can create a file
    # in sysfs, so a broken check stays harmless.
    (homes / "nested/root_owned").symlink_to("/sys/kernel")
    (homes / "nested/closed").mkdir(mode=0o600)
    (homes / "nested/readonly").mkdir(mode=0o500)

    _write(homes / "mixed/.alpharc")
    (homes / f"mixed/.alpharc{BACKUP}").symlink_to("/nonexistent/target")
    _write(homes / "mixed/.config/app")
    (homes / "mixed/skills/demo").symlink_to(foreign.parent)
    (homes / "mixed/alias").symlink_to("skills")
    (homes / "mixed/zeta").mkdir()
    (homes / "mixed/keptrc").symlink_to(foreign)
    (homes / "mixed/seedrc").symlink_to("/nonexistent/target")
    os.mkfifo(homes / "mixed/migratedrc")

    # A parent that is a link to a directory outside the clone stays in use.
    (homes / "linked/.config").symlink_to(foreign.parent)
    (homes / "linked/skills/demo").symlink_to(payload / "skills/demo")
    (homes / "linked/zeta").symlink_to(payload / "renamed-payload")
    # The cleanup below breaks a link that reaches the payload through it.
    (homes / "linked/.alpharc").symlink_to(homes / "linked/removed")
    (homes / "linked/removed").symlink_to(payload / ".alpharc")
    (homes / "linked/alias").symlink_to("skills")
    (homes / "linked/foreign").symlink_to(foreign)
    _write(homes / "linked/kept/file")
    _write(homes / "linked/.pam_environment")

    _write(homes / "seeded/keptrc")
    _write(homes / "seeded/samerc", "managed samerc\n")
    (homes / "seeded/migratedrc").symlink_to(payload / "migratedrc")

    _write(homes / "adopted/.alpharc")
    (homes / "adopted/.alpharc").chmod(0o640)
    _write(homes / "adopted/zeta/file")
    (homes / "adopted/.config").symlink_to(payload / ".config")
    _write(homes / "adopted/skills/demo")

    # Both lead to one payload directory until they are moved aside.
    for path in ("alias", "skills"):
        (homes / "twins" / path).symlink_to(payload / "skills")


def _host(root, name):
    """Point every path the role can touch below the test root."""
    home = f"{root}/homes/{name}"
    scope = HOMES[name]

    def entries(paths):
        return [
            {"name": f"path_{index}", "payload": path, "dest": f"{home}/{path}"}
            for index, path in enumerate(paths)
        ]

    return {
        "ansible_connection": "local",
        "ansible_python_interpreter": "{{ ansible_playbook_python }}",
        "dotfiles_home": home,
        "session_home": home if "session" in scope else "",
        "dotfiles_crontab_path": f"{root}/bin/crontab",
        "dotfiles_location": f"{root}/checkout/dotfiles",
        "dotfiles_owner": os.getuid(),
        "dotfiles_group": os.getgid(),
        "dotfiles_nvim_restore_timer_enabled": scope.get("timer", False),
        "dotfiles_legacy_directory_links": entries(
            ["skills/demo"] if LINKS[2] in scope.get("links", ()) else []
        ),
        "dotfiles_mapping": [
            *entries(scope.get("links", ())),
            {
                "name": "disabled_link",
                "enabled": False,
                "payload": ".alpharc",
                "dest": f"{home}/unused/link",
            },
        ],
        "dotfiles_baseline_files": entries(scope.get("seeds", ())),
        "dotfiles_directories": [
            {"path": f"{home}/{path}/dir"} for path in scope.get("extra", ())
        ],
        "dotfiles_cleanup_paths": [
            f"{home}/{path}" for path in scope.get("cleanup", ())
        ],
        "dotfiles_adopt_paths": [
            f"{home}/{path}" for path in scope.get("adopt", ())
        ],
    }


@pytest.fixture(name="runs", scope="module")
def _runs(tmp_path_factory, repo_root, run_command):
    """Compare the plan and dry run with two real applies."""
    root = tmp_path_factory.mktemp("role")
    _populate(root)
    payload = _tree(root / "checkout")
    hosts = {name: _host(root, name) for name in HOMES}
    _write(root / "hosts.yml", json.dumps({"all": {"hosts": hosts}}))
    _write(root / "apply.yml", PLAYBOOK)

    def snapshot():
        return {name: _tree(root / "homes" / name) for name in HOMES}

    def run(names, *arguments, refused=()):
        before = snapshot()
        result = run_command(
            [
                "ansible-playbook",
                f"--inventory={root}/hosts.yml",
                "--limit=" + ",".join(names),
                f"--forks={len(HOMES)}",
                f"{root}/apply.yml",
                *arguments,
            ],
            cwd=repo_root,
            env={
                **os.environ,
                "CI": "",
                "PATH": f"{root}/bin{os.pathsep}{os.environ['PATH']}",
                "ANSIBLE_PIPELINING": "true",
                "ANSIBLE_STDOUT_CALLBACK": "ansible.posix.json",
            },
            timeout=120,
        )
        assert result.returncode == (2 if refused else 0), (
            result.stderr + result.stdout
        )
        stats = json.loads(result.stdout)["stats"]
        assert set(stats) == set(names)
        for name, host in stats.items():
            assert host["failures"] == int(name in refused), result.stdout
            assert host["ok"]
            assert not any(
                host[key] for key in ("unreachable", "rescued", "ignored")
            )
        assert _tree(root / "checkout") == payload
        return SimpleNamespace(
            output=result.stdout,
            stats=stats,
            before=before,
            after=snapshot(),
        )

    report = "-e=dotfiles_plan_path={{ dotfiles_home }}.json"
    refused = {"late", "mixed", "nested"}
    accepted = sorted(HOMES.keys() - refused)
    with ThreadPoolExecutor() as pool:
        plan = pool.submit(run, HOMES, "--check", "--tags=plan", report)
        check = pool.submit(run, accepted, "--check")
        runs = SimpleNamespace(
            root=root, plan=plan.result(), check=check.result()
        )
    runs.apply = run(HOMES, refused={*refused, "failing"})
    _write(root / "homes/failing/run/timer", "inactive")
    runs.retry = run(["failing"])
    _write(root / "homes/seeded/seedrc", "local change\n")
    runs.again = run(accepted)
    return runs


def _actions(runs, name):
    """Return the (action, path) pairs of the read-only report."""
    home = runs.root / "homes" / name
    return {
        (entry["action"], entry["path"].removeprefix(f"{home}/"))
        for entry in json.loads(
            home.with_name(f"{name}.json").read_text(encoding="utf-8")
        )
    }


def test_the_report_knows_exactly_the_actions_that_the_role_plans(
    runs, repo_root, run_command
):
    planned = set()
    for name in HOMES:
        plan = runs.root / f"homes/{name}.json"
        entries = json.loads(plan.read_text(encoding="utf-8"))
        script = repo_root / ".test/workstation_report.py"
        result = run_command(
            [sys.executable, script, "dotfiles-plan", "--plan", plan]
        )
        assert result.returncode == 0, result.stderr
        lines = result.stdout.splitlines()
        for entry in entries:
            assert f"{entry['path']} ({entry['found']})" in lines
            planned.add(entry["action"])
    assert planned == set(PLAN_ACTIONS)


def test_plan_and_check_modes_write_nothing(runs):
    assert runs.plan.before == runs.plan.after == runs.check.after
    for name in ("linked", "seeded"):
        previewed = runs.check.stats[name]["changed"]
        assert previewed == runs.apply.stats[name]["changed"]


@pytest.mark.parametrize(
    ("name", "conflicts"),
    [
        ("late", {"zeta", WANTS}),
        (
            "nested",
            {
                ".alpharc",
                ".config",
                "closed",
                "extra",
                "keptrc",
                "payload",
                "readonly",
                "root_owned",
                "seedrc",
                "skills",
                "zeta",
            },
        ),
        (
            "mixed",
            {
                ".alpharc",
                ".config/app",
                ALIAS,
                "keptrc",
                "migratedrc",
                "seedrc",
                "skills/demo",
                "zeta",
            },
        ),
    ],
)
def test_every_conflict_is_reported_before_the_first_write(
    runs, name, conflicts
):
    assert conflicts == {
        path for action, path in _actions(runs, name) if action == "conflict"
    }
    for path in conflicts:
        refusal = f"Refusing to replace {runs.root}/homes/{name}/{path} ("
        assert refusal in runs.apply.output
    assert runs.apply.before[name] == runs.apply.after[name]


def test_conflicts_explain_how_to_recover(runs):
    for hint in (
        f"mixed/keptrc (link to {runs.root}/foreign/file). Move it away",
        f"{ALIAS} (managed under another name). A linked directory",
    ):
        assert hint in runs.apply.output


def test_links_replace_only_repository_links(runs):
    assert _actions(runs, "linked") >= {
        ("update", ".alpharc"),
        ("create", ".config/app/app.conf"),
        ("remove", "removed"),
        ("remove", "skills/demo"),
        ("update", "zeta"),
    }
    before, after = (
        runs.apply.before["linked"],
        runs.apply.after["linked"],
    )
    payload = runs.root / "checkout/dotfiles"
    for path in LINKS:
        link = runs.root / "homes/linked" / path
        assert str(link.readlink()) == f"{payload}/{path}"
    assert "removed" not in after
    assert "unused" not in after
    for path in ("foreign", "kept/file", ".pam_environment"):
        assert after[path] == before[path]


def test_baselines_are_local_copies(runs):
    assert _actions(runs, "seeded") >= {
        ("create", "seedrc"),
        ("keep", "keptrc"),
        ("migrate", "migratedrc"),
    }
    entries = json.loads((runs.root / "homes/seeded.json").read_text())
    found = {
        item["payload"]: item["found"]
        for item in entries
        if item["kind"] == "copy"
    }
    assert found["keptrc"] == "file, differs from payload"
    assert found["samerc"] == "file"
    after = runs.apply.after["seeded"]
    assert {after[path][0] for path in SEEDS} == {"-rw-------"}
    assert after["state/dir"][0] == "drwx------"
    assert after["keptrc"][2] == "local\n"
    for path in ("migratedrc", "seedrc"):
        assert after[path][2] == f"managed {path}\n"


def test_second_apply_changes_nothing(runs):
    for name in runs.again.stats:
        assert runs.apply.stats[name]["changed"] > 0
    assert not check_stats(runs.again.stats)
    assert runs.again.before == runs.again.after


def test_adoption_keeps_the_original(runs):
    before = runs.apply.before["adopted"]
    after = runs.apply.after["adopted"]
    assert after[f".alpharc{BACKUP}"] == before[".alpharc"]
    assert after[f"zeta{BACKUP}/file"] == before["zeta/file"]
    payload = runs.root / "checkout/dotfiles"
    for name in ("adopted", "twins", "ancestor"):
        for path in HOMES[name]["links"]:
            link = runs.root / "homes" / name / path
            assert str(link.readlink()) == f"{payload}/{path}"


@pytest.mark.parametrize("name", ["scheduled", "disabled"])
def test_timer_enablement_preserves_both_units(runs, name):
    home = runs.root / "homes" / name
    for unit in UNITS:
        assert (home / unit).samefile(runs.root / "checkout/dotfiles" / unit)
    if name == "scheduled":
        assert ("create", WANTS) in _actions(runs, name)
        assert (home / WANTS).samefile(home / UNITS[1])
    else:
        assert ("remove", WANTS) in _actions(runs, name)
        assert not (home / WANTS).is_symlink()


def test_cron_jobs_are_retired_only_after_the_timer_change(runs):
    def session(run, name):
        after = run.after[name]
        return after["run/timer"][2].strip(), after["run/jobs"][2]

    kept = "@daily unrelated\n"
    assert session(runs.apply, "failing") == ("broken", JOBS)
    assert session(runs.retry, "failing") == ("active", kept)
    assert session(runs.apply, "scheduled") == ("active", kept)
    assert session(runs.apply, "disabled") == ("inactive", kept)
    # Another home may use the same account. Leave its session alone.
    assert session(runs.apply, "linked") == ("inactive", JOBS)
