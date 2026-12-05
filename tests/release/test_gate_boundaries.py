"""Additional fail-closed metadata controls; no actual release claim."""
import subprocess

from check_release import evaluate, valid_candidate
from test_checker import task


def test_real_git_exact_clean_candidate_and_dirty_refusal(tmp_path):
    def git(*args):
        return subprocess.check_output(["git", "-C", str(tmp_path), *args], text=True).strip()
    git("init", "-q")
    git("config", "user.email", "synthetic@test.invalid")
    git("config", "user.name", "Synthetic Test")
    (tmp_path / "app.py").write_text("original")
    git("add", "app.py")
    git("commit", "-qm", "first")
    first = git("rev-parse", "HEAD")
    assert valid_candidate(tmp_path, first)
    (tmp_path / "app.py").write_text("changed")
    assert not valid_candidate(tmp_path, first)
    git("add", "app.py")
    git("commit", "-qm", "second")
    second = git("rev-parse", "HEAD")
    assert valid_candidate(tmp_path, second)
    assert not valid_candidate(tmp_path, first)
    (tmp_path / "untracked").write_text("dirty")
    assert not valid_candidate(tmp_path, second)


def test_pass_receipt_cannot_bypass_unverified_dependency():
    rows = {"T01": task("T01", "BASE"), "T02": task("T02", "BASE", deps="T01")}
    result = evaluate(rows, "G1", lambda row: "STALE" if row["Task_ID"] == "T01" else "VERIFIED")
    assert result["metadata_eligibility"] == "NOT_RELEASED"
    assert result["results"]["T02"] == "DEPENDENCY_UNVERIFIED:T01"
