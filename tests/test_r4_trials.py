"""R138 / R171: a rerun gets a clean folder, must exit 0 and must write its own page.

opencode is never run: r4.subprocess.run is a stub that plays a scripted sequence of attempts, and syntax_problem is
stubbed (no node needed).
"""
import json, pathlib, subprocess

import pytest

from _load import load

r4 = load("scripts/r4.py", "r4_trials", "scripts")
VALID = '<!DOCTYPE html><html><script type="module">console.log(1)</script></html>'
SPEC = ("pickle", "big-pickle", [], True)


@pytest.fixture
def root(tmp_path, monkeypatch):
    (tmp_path / "pagoda-luna").mkdir()
    (tmp_path / "pagoda-luna" / "opencode.json").write_text("{}", encoding="utf-8")
    (tmp_path / "pagoda-local-input.txt").write_text("build a pagoda", encoding="utf-8")
    monkeypatch.setattr(r4, "ROOT", tmp_path)
    monkeypatch.setattr(r4, "BASH", "bash")
    monkeypatch.setattr(r4, "syntax_problem", lambda page: None)
    return tmp_path


def script(monkeypatch, attempts):
    """attempts: list of (exit code, write page?, stream events) played in order."""
    seen = []

    def fake_run(cmd, cwd=None, stdout=None, **kw):
        rc, write_page, events = attempts[len(seen)]
        seen.append(cmd)
        if write_page:
            (pathlib.Path(cwd) / "pagoda.html").write_text(VALID, encoding="utf-8")
        for e in events:
            stdout.write((json.dumps(e) + "\n").encode())
        return subprocess.CompletedProcess(cmd, rc)

    monkeypatch.setattr(r4.subprocess, "run", fake_run)
    return seen


STEP = [{"type": "step_start"}, {"type": "step_finish", "part": {"tokens": {}}}]


def test_rerun_that_exits_1_without_writing_fails_and_old_result_survives(root, monkeypatch):
    old = root / "pagoda-pickle-r4"
    old.mkdir()
    (old / "pagoda.html").write_text(VALID, encoding="utf-8")                  # previous trial's valid page
    (root / "pagoda-pickle-r4-stream.jsonl").write_text('{"type":"step_finish","part":{}}\n', encoding="utf-8")

    seen = script(monkeypatch, [(1, False, [])] * r4.MAX_ATTEMPTS)          # launch fails, no stream at all
    res = r4.drive(SPEC)

    assert res["ok"] is False
    assert len(seen) == r4.MAX_ATTEMPTS
    assert all(a["exit"] == 1 for a in res["attempts"])
    assert res["page_sha256"] is None
    assert not (root / "pagoda-pickle-r4" / "pagoda.html").exists()          # nothing inherited
    kept = root / res["previous_trial_kept_as"]
    assert (kept / "pagoda.html").read_text(encoding="utf-8") == VALID         # prior result kept apart
    assert (kept / "stream.jsonl").exists()


def test_successful_run_with_its_own_page_is_ok(root, monkeypatch):
    script(monkeypatch, [(0, True, STEP)])
    res = r4.drive(SPEC)
    assert res["ok"] is True and len(res["attempts"]) == 1
    assert res["page_sha256"] and res["previous_trial_kept_as"] is None


def test_page_written_but_nonzero_exit_is_retried_until_a_clean_exit(root, monkeypatch):
    seen = script(monkeypatch, [(1, True, STEP), (0, False, STEP)])
    res = r4.drive(SPEC)
    assert res["ok"] is True and len(seen) == 2
    assert res["attempts"][0]["exit_problem"] == "opencode exited with code 1"
    assert "-c" in seen[1]                                                     # retry continues the same session


def test_nonzero_exit_on_every_attempt_is_not_ok_even_with_a_page(root, monkeypatch):
    script(monkeypatch, [(1, True, STEP)] * r4.MAX_ATTEMPTS)
    res = r4.drive(SPEC)
    assert res["ok"] is False


def test_each_trial_keeps_the_previous_one(root, monkeypatch):
    script(monkeypatch, [(0, True, STEP)])
    r4.drive(SPEC)
    script(monkeypatch, [(0, True, STEP)])
    res = r4.drive(SPEC)
    assert res["previous_trial_kept_as"] == "pagoda-pickle-r4.prev1"
    script(monkeypatch, [(0, True, STEP)])
    assert r4.drive(SPEC)["previous_trial_kept_as"] == "pagoda-pickle-r4.prev2"
