"""R137 / R170: a failed browser check must never reuse an earlier run's report.

The browser is never started: page_check.subprocess.run is replaced by a fake check_page.py that either writes a
report for the page it was given or fails like a browser that cannot start.
"""
import hashlib, json, pathlib, subprocess

import pytest

from _load import load

page_check = load("scripts/page_check.py", "page_check", "scripts")
collect_r4 = load("scripts/collect_r4.py", "collect_r4", "scripts")
collect_r3 = load("scripts/collect_r3.py", "collect_r3", "scripts")
check_page = load("scripts/check_page.py", "check_page_mod", "scripts")


def report_for(page, fps=60, errors=(), text="Voxels: 12,345"):
    return {"label": "x", "page_sha256": hashlib.sha256(pathlib.Path(page).read_bytes()).hexdigest(),
            "console_errors": list(errors), "console_warnings": [], "exceptions": [], "logs": [],
            "page": {"canvases": [[1600, 900]], "sliders": 2, "checkboxes": 1, "buttons": ["Pond"], "text": text,
                     "voxelText": "Voxels: 12,345", "hasJapaneseTitle": True, "loadingVisible": False},
            "measured_fps_headless": fps}


@pytest.fixture
def browser(monkeypatch):
    """mode["now"]: "ok", "startup_error", "ok_wrong_page" or "ok_no_report"."""
    mode = {"now": "ok", "calls": 0}

    def fake_run(cmd, **kw):
        mode["calls"] += 1
        cmd = [str(c) for c in cmd]
        assert cmd[1].endswith("check_page.py")
        label, page, *rest = cmd[2:]
        out = pathlib.Path(rest[rest.index("--out") + 1])
        if mode["now"] == "startup_error":
            return subprocess.CompletedProcess(cmd, 1, stdout="", stderr="StopIteration: no page target (browser did not start)")
        if mode["now"] == "ok":
            out.write_text(json.dumps(report_for(page)), encoding="utf-8")
        elif mode["now"] == "ok_wrong_page":
            r = report_for(page); r["page_sha256"] = "0" * 64
            out.write_text(json.dumps(r), encoding="utf-8")
        return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

    monkeypatch.setattr(page_check.subprocess, "run", fake_run)
    return mode


def make_page(root, label, html):
    folder = root / f"pagoda-{label}"
    folder.mkdir(exist_ok=True)
    (folder / "pagoda.html").write_text(html, encoding="utf-8")
    return folder / "pagoda.html"


METRICS = ("errors", "first_error", "canvases", "sliders", "checkboxes", "buttons", "voxels", "title", "fps")


@pytest.mark.parametrize("mod,tag", [(collect_r4, "r4"), (collect_r3, "r3")])
def test_failed_check_after_page_change_has_no_old_metrics(tmp_path, browser, mod, tag):
    make_page(tmp_path, f"muse-{tag}", "<!DOCTYPE html><html>first</html>")
    row = mod.build_row("muse", "muse-spark", fresh=True, root=tmp_path)
    assert row["check"] == "ok" and row["fps"] == 60 and row["voxels"] == 12345
    assert (tmp_path / "shots" / f"muse-{tag}.json").exists()

    make_page(tmp_path, f"muse-{tag}", "<!DOCTYPE html><html>second, different</html>")
    browser["now"] = "startup_error"
    row = mod.build_row("muse", "muse-spark", fresh=True, root=tmp_path)
    assert row["check"] == "failed"
    assert "exited with code 1" in row["check_error"]
    assert not any(k in row for k in METRICS)
    # the old page's report is moved aside, so no later reader picks it up for the new page
    assert not (tmp_path / "shots" / f"muse-{tag}.json").exists()
    assert list((tmp_path / "shots").glob(f"muse-{tag}.stale-*.json"))


def test_report_for_another_page_or_no_report_is_rejected(tmp_path, browser):
    page = make_page(tmp_path, "exo-r4", "<html>a</html>")
    browser["now"] = "ok_wrong_page"
    assert page_check.fresh_check("exo-r4", page, root=tmp_path)["status"] == "failed"
    browser["now"] = "ok_no_report"
    c = page_check.fresh_check("exo-r4", page, root=tmp_path)
    assert c["status"] == "failed" and c["report"] is None and "no report" in c["reason"]


def test_each_attempt_gets_its_own_report_path(tmp_path, browser):
    page = make_page(tmp_path, "exo-r4", "<html>a</html>")
    a = page_check.fresh_check("exo-r4", page, root=tmp_path)
    b = page_check.fresh_check("exo-r4", page, root=tmp_path)
    assert a["status"] == b["status"] == "ok"
    assert a["report_path"] != b["report_path"]


def test_cached_read_is_separate_and_bound_to_the_page(tmp_path, browser):
    page = make_page(tmp_path, "pickle-r4", "<html>a</html>")
    assert page_check.fresh_check("pickle-r4", page, root=tmp_path)["status"] == "ok"
    calls = browser["calls"]
    row = collect_r4.build_row("pickle", "big-pickle", fresh=False, root=tmp_path)
    assert row["check"] == "cached" and row["fps"] == 60
    assert browser["calls"] == calls                       # --no-check never runs the browser

    page.write_text("<html>changed</html>", encoding="utf-8")
    row = collect_r4.build_row("pickle", "big-pickle", fresh=False, root=tmp_path)
    assert row["check"] == "stale" and not any(k in row for k in METRICS)

    legacy = report_for(page); del legacy["page_sha256"]   # saved before page hashes were recorded
    (tmp_path / "shots" / "pickle-r4.json").write_text(json.dumps(legacy), encoding="utf-8")
    row = collect_r4.build_row("pickle", "big-pickle", fresh=False, root=tmp_path)
    assert row["check"] == "cached (page hash not recorded)" and row["fps"] == 60


def test_check_page_out_flag_is_not_a_preset():
    label, html, presets, out = check_page.parse_args(["muse-r4", "p/pagoda.html", "Pond", "--out", "shots/x.json"])
    assert (label, html.name, presets, out.name) == ("muse-r4", "pagoda.html", ["Pond"], "x.json")
    assert check_page.parse_args(["a", "b.html"])[2:] == ([], None)
