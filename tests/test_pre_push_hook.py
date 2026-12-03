"""Exercise the pre-push hook through real Git pushes to a disposable remote."""

import os
import subprocess
from pathlib import Path

import pytest

HOOK = Path(__file__).resolve().parents[1] / ".githooks" / "pre-push"


@pytest.fixture
def local_push(tmp_path):
    repo = tmp_path / "source"
    remote = tmp_path / "remote.git"
    repo.mkdir()
    bindir = tmp_path / "bin"
    bindir.mkdir()
    uv = bindir / "uv"
    uv.write_text(
        "#!/bin/sh\n"
        "set -eu\n"
        "test \"$*\" = 'run --locked --python >=3.14.2,<3.15 python -m pytest integration_tests'\n"
        'cat sample >> "$HOOK_LOG"\n'
        'test "$(cat sample)" != broken\n'
    )
    uv.chmod(0o755)
    log = tmp_path / "checks"
    env = {
        **{key: value for key, value in os.environ.items() if not key.startswith("GIT_")},
        "GIT_CONFIG_GLOBAL": os.devnull,
        "GIT_CONFIG_NOSYSTEM": "1",
        "PATH": f"{bindir}{os.pathsep}{os.environ['PATH']}",
        "HOOK_LOG": str(log),
    }

    def git(*args, check=True):
        return subprocess.run(
            ["git", *args], cwd=repo, env=env, capture_output=True, text=True, check=check
        )

    git("init", "--bare", str(remote))
    git("init", "-b", "main")
    git("config", "user.name", "Test")
    git("config", "user.email", "test@example.invalid")
    git("config", "core.hooksPath", str(HOOK.parent))
    git("remote", "add", "origin", str(remote))

    def commit(value):
        (repo / "sample").write_text(value + "\n")
        git("add", "sample")
        git("commit", "-m", value)
        return git("rev-parse", "HEAD").stdout.strip()

    return git, commit, log, repo


def test_push_checks_each_distinct_tip_and_ignores_worktree(local_push):
    git, commit, log, repo = local_push
    first = commit("first")
    git("branch", "older", first)
    git("tag", "-a", "v1", "-m", "annotated", first)
    commit("second")
    (repo / "sample").write_text("broken\n")
    git("push", "origin", "older", "main", "v1")
    assert sorted(log.read_text().splitlines()) == ["first", "second"]

    git("push", "origin", "--delete", "older", "v1")
    assert len(log.read_text().splitlines()) == 2


def test_failing_suite_blocks_real_push_despite_uncommitted_fix(local_push):
    git, commit, log, repo = local_push
    good = commit("working")
    git("push", "origin", "main")
    commit("broken")
    (repo / "sample").write_text("working\n")
    assert git("push", "origin", "main", check=False).returncode != 0
    assert git("ls-remote", "origin", "refs/heads/main").stdout.split()[0] == good
    assert log.read_text().splitlines() == ["working", "broken"]
