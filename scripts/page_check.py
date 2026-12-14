"""Browser-check results that belong to the page they describe.

check_page.py writes its report only at the very end, so a report on disk can be left over from an earlier page or an
earlier run. These helpers never trust such a file blindly:
  fresh_check   runs check_page.py with a report path unique to this attempt, requires exit code 0, and requires the
                report's page_sha256 to match the page that was checked. Only then is the report also saved as
                shots/<label>.json (the latest good report for that label, read by token_table.py). When the check
                fails, a shots/<label>.json that belongs to a different page is moved aside (<label>.stale-<time>.json)
                so nothing downstream can pick up its metrics.
  cached_check  an intentional read of shots/<label>.json without running the browser (collect_r*.py --no-check):
                used only when its page_sha256 matches the page; reports from before page hashes were recorded are
                used but marked "cached (page hash not recorded)".
  metrics       the row fields the collect scripts print, from one report.
"""
import hashlib, json, os, re, subprocess, sys, time, uuid
from pathlib import Path

ROOT = Path(__file__).parent
CHECK_TIMEOUT = 300


def page_hash(page) -> str:
    return hashlib.sha256(Path(page).read_bytes()).hexdigest()


def _write_json(path: Path, data) -> None:
    tmp = path.with_name(path.name + f".tmp-{uuid.uuid4().hex[:6]}")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def _set_aside_stale(latest: Path, page_sha: str) -> None:
    """Move shots/<label>.json away unless it is a report on this very page."""
    if not latest.exists():
        return
    try:
        same = json.loads(latest.read_text(encoding="utf-8")).get("page_sha256") == page_sha
    except (ValueError, OSError):
        same = False
    if not same:
        os.replace(latest, latest.with_name(f"{latest.stem}.stale-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:4]}.json"))


def fresh_check(label: str, page, presets=("Pond",), root: Path = None, timeout: float = CHECK_TIMEOUT) -> dict:
    """Run the browser check now. {"status": "ok", "report": ..., ...} or {"status": "failed", "reason": ...}."""
    root = Path(root or ROOT)
    page = Path(page)
    sha = page_hash(page)
    shots = root / "shots"
    out = shots / "checks" / f"{label}-{sha[:12]}-{time.strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:8]}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    res = {"status": "failed", "page_sha256": sha, "report_path": str(out), "reason": None, "report": None}

    def fail(reason):
        res["reason"] = reason
        _set_aside_stale(shots / f"{label}.json", sha)
        return res

    try:
        r = subprocess.run([sys.executable, str(root / "check_page.py"), label, str(page), *presets, "--out", str(out)],
                           capture_output=True, text=True, errors="replace", timeout=timeout)
    except subprocess.TimeoutExpired:
        return fail(f"browser check timed out after {timeout:.0f} s")
    except OSError as e:
        return fail(f"browser check could not start: {e}")
    if r.returncode != 0:
        tail = ((r.stderr or "") + (r.stdout or "")).strip().splitlines()[-1:] or [""]
        return fail(f"browser check exited with code {r.returncode}: {tail[0][:200]}")
    if not out.exists():
        return fail("browser check wrote no report")
    try:
        report = json.loads(out.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        return fail(f"browser check report unreadable: {e}")
    if report.get("page_sha256") != sha:
        return fail("browser check report is for a different page")
    if page_hash(page) != sha:
        return fail("the page changed during the browser check")
    _write_json(shots / f"{label}.json", report)
    res.update(status="ok", report=report)
    return res


def cached_check(label: str, page, root: Path = None) -> dict:
    """Read the saved report for this label without running the browser."""
    latest = Path(root or ROOT) / "shots" / f"{label}.json"
    sha = page_hash(page)
    res = {"status": "missing", "page_sha256": sha, "report_path": str(latest), "reason": None, "report": None}
    if not latest.exists():
        res["reason"] = "no saved browser check"
        return res
    try:
        report = json.loads(latest.read_text(encoding="utf-8"))
    except (ValueError, OSError) as e:
        res.update(status="failed", reason=f"saved report unreadable: {e}")
        return res
    if "page_sha256" not in report:
        res.update(status="cached (page hash not recorded)", report=report)
    elif report["page_sha256"] != sha:
        res.update(status="stale", reason="saved report is for a different page")
    else:
        res.update(status="cached", report=report)
    return res


def metrics(c: dict) -> dict:
    """Row fields from one check report. voxels is inferred from numbers in the page text and logs; voxel_text is
    what check_page.py read next to the word "voxels" (None when the page shows no counter)."""
    p = c.get("page") or {}
    vox = [int(n.replace(",", "")) for t in [p.get("text", ""), *c.get("logs", [])]
           for n in re.findall(r"\d[\d,]{3,6}", t) if 5000 <= int(n.replace(",", "")) <= 60000]
    return dict(errors=len(c["console_errors"]) + len(c["exceptions"]),
                first_error=(c["exceptions"] + c["console_errors"] + [None])[0],
                canvases=len(p.get("canvases", [])), sliders=p.get("sliders"), checkboxes=p.get("checkboxes"),
                buttons=len(p.get("buttons", [])), voxels=vox[0] if vox else None, voxel_text=p.get("voxelText"),
                title=p.get("hasJapaneseTitle"), loading_stuck=p.get("loadingVisible"),
                fps=c.get("measured_fps_headless"))


def check_row(label: str, page, fresh: bool, root: Path = None, presets=("Pond",)) -> dict:
    """The check columns of one results row: "check" says where they come from; metrics only from a report that
    belongs to this page."""
    c = fresh_check(label, page, presets, root) if fresh else cached_check(label, page, root)
    row = {"check": c["status"], "page_sha256": c["page_sha256"]}
    if c["reason"]:
        row["check_error"] = c["reason"]
    if c["report"] is not None:
        row.update(metrics(c["report"]))
    return row
