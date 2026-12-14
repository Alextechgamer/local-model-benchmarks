"""R134 / R169: only real test failures kill a mutant; a clean, complete baseline is required.

pytest itself is never run here: score.subprocess.run is replaced by a stub that writes the JUnit report (or not)
and returns the exit code each scenario needs.
"""
import pathlib, subprocess

import pytest

from _load import load

score = load("coding-bench/score.py", "cb_score")
MUTANTS = sorted(p.stem for p in (score.B / "reference" / "mutants" / "T6").glob("*.py"))
CASES = ["test_a", "test_b", "test_c"]


def junit_xml(cases):
    """cases: list of (name, kind) with kind passed / failure / error / skipped."""
    body = []
    for name, kind in cases:
        inner = {"passed": "", "failure": '<failure message="assert 1 == 2">AssertionError</failure>',
                 "error": '<error message="fixture boom">RuntimeError</error>',
                 "skipped": '<skipped message="skip"/>'}[kind]
        body.append(f'<testcase classname="tests.test_reports" name="{name}" time="0.01">{inner}</testcase>')
    return ('<?xml version="1.0" encoding="utf-8"?><testsuites><testsuite name="pytest">'
            + "".join(body) + "</testsuite></testsuites>")


def all_kind(kind, names=CASES):
    return [(n, kind) for n in names]


def one_failure():
    return [(CASES[0], "failure")] + [(n, "passed") for n in CASES[1:]]


@pytest.fixture
def model_dir(tmp_path):
    d = tmp_path / "model"
    (d / "tests").mkdir(parents=True)
    (d / "tests" / "test_reports.py").write_text("def test_a():\n    pass\n", encoding="utf-8")
    return d


def install(monkeypatch, scenarios):
    """scenarios: run folder name ("original" or a mutant stem) -> (returncode | "timeout", cases | None).
    Mutants not named get one failing test and exit 1 (a real kill)."""
    calls = []

    def fake_run(cmd, cwd=None, env=None, capture_output=None, text=None, timeout=None):
        name = pathlib.Path(cwd).name
        rc, cases = scenarios.get(name, (1, one_failure()))
        calls.append(name)
        junit = next(a.split("=", 1)[1] for a in cmd if str(a).startswith("--junitxml="))
        if cases is not None:
            pathlib.Path(junit).write_text(junit_xml(cases), encoding="utf-8")
        if rc == "timeout":
            raise subprocess.TimeoutExpired(cmd, timeout, output=b"")
        return subprocess.CompletedProcess(cmd, rc, stdout="", stderr="")

    monkeypatch.setattr(score.subprocess, "run", fake_run)
    return calls


def test_internal_error_with_no_tests_is_invalid_and_not_killed(monkeypatch, tmp_path, model_dir):
    m = MUTANTS[0]
    install(monkeypatch, {"original": (0, all_kind("passed")), m: (3, None)})
    res = score.score_mutation(model_dir, tmp_path / "work", timeout=30)
    assert res["mutants"][m]["outcome"] == "invalid"
    assert res["mutants"][m]["killed"] is False
    assert m in res["invalid_mutants"]
    assert res["killed"] == len(MUTANTS) - 1
    assert res["invalid"] == 1
    assert res["score"] == (len(MUTANTS) - 1) / len(MUTANTS)


@pytest.mark.parametrize("rc,cases,why", [
    (2, None, "interrupted / failed collection"),
    (4, None, "usage error"),
    (5, [], "no tests collected"),
    (1, all_kind("error"), "setup errors only, no failed test"),
    (1, [("test_a", "failure"), ("test_b", "passed")], "different set of test cases"),
    (0, [("test_a", "passed")], "exit 0 with a different set of test cases"),
])
def test_runner_problems_never_count_as_kills(monkeypatch, tmp_path, model_dir, rc, cases, why):
    m = MUTANTS[1]
    install(monkeypatch, {"original": (0, all_kind("passed")), m: (rc, cases)})
    res = score.score_mutation(model_dir, tmp_path / "work", timeout=30)
    assert res["mutants"][m]["outcome"] == "invalid", why
    assert res["killed"] == len(MUTANTS) - 1


def test_real_failure_kills_and_clean_pass_survives(monkeypatch, tmp_path, model_dir):
    install(monkeypatch, {"original": (0, all_kind("passed")), MUTANTS[2]: (0, all_kind("passed"))})
    res = score.score_mutation(model_dir, tmp_path / "work", timeout=30)
    assert res["mutants"][MUTANTS[2]]["outcome"] == "survived"
    assert res["mutants"][MUTANTS[3]]["outcome"] == "killed"
    assert res["killed"] == len(MUTANTS) - 1 and res["invalid"] == 0


@pytest.mark.parametrize("orig", [
    (2, all_kind("passed")),        # interrupted run whose partial report shows only passes
    (3, None),                      # internal error, no report
    (0, None),                      # exit 0 but no report
    (0, []),                        # no tests
    (0, all_kind("skipped")),       # nothing actually passed
    (1, one_failure()),
    (1, all_kind("error")),
    ("timeout", all_kind("passed")),
])
def test_baseline_must_be_clean_and_complete(monkeypatch, tmp_path, model_dir, orig):
    calls = install(monkeypatch, {"original": orig})
    res = score.score_mutation(model_dir, tmp_path / "work", timeout=30)
    assert res["score"] == 0.0
    assert res["killed"] == 0
    assert res["original"]["clean"] is False
    assert calls == ["original"]               # no mutant is run against a broken baseline


def test_timeout_policy_is_explicit(monkeypatch, tmp_path, model_dir):
    m = MUTANTS[4]
    scen = {"original": (0, all_kind("passed")), m: ("timeout", None)}
    install(monkeypatch, scen)
    res = score.score_mutation(model_dir, tmp_path / "w1", timeout=30)
    assert res["timeout_policy"] == "invalid"
    assert res["mutants"][m]["outcome"] == "invalid" and res["killed"] == len(MUTANTS) - 1
    install(monkeypatch, scen)
    res = score.score_mutation(model_dir, tmp_path / "w2", timeout=30, timeout_policy="killed")
    assert res["mutants"][m]["outcome"] == "killed" and res["killed"] == len(MUTANTS)


def test_stale_junit_is_not_reused(monkeypatch, tmp_path):
    junit = tmp_path / "j.xml"
    junit.write_text(junit_xml(one_failure()), encoding="utf-8")
    monkeypatch.setattr(score.subprocess, "run",
                        lambda cmd, **kw: subprocess.CompletedProcess(cmd, 3, stdout="", stderr=""))
    r = score.run_pytest(["x"], cwd=str(tmp_path), env_pythonpath="", junit=str(junit), timeout=5)
    assert r["total"] == 0 and r["junit"] is False
