"""Fourth pass: re-run the free models that failed in pass 3, with a fix for each failure mode.

Fixes (applied per model):
  - "thinking ate the reply limit" (big-pickle, mimo, space-bunny): the prompt makes the model BUILD IN PARTS (skeleton, then
    appended chunks) and write straight away; space-bunny and step-5 also get --variant low (their lowest reasoning effort).
  - "504 idle timeout / cut-off turn" (step-5, nemotron-ultra): the turn is resumed in the same session (-c) with a note to
    inspect the file and continue, instead of starting over.
  - "page with a syntax error" (nemotron-lightning): node --check on the module script; the exact error goes back to the model.
  - after all runs, a browser check; console errors / exceptions / no canvas go back to the model once, then it is re-checked.
Each trial starts in a clean pagoda-<name>-r4 folder: a folder and stream left by an earlier trial are kept as
pagoda-<name>-r4.prev<N> (stream as stream.jsonl inside it) and never reused. Retries within one trial continue in the
same folder. A trial counts (ok = true) only when the last opencode run exited 0 without a stream error and left a
pagoda.html written during this trial that passes node --check; the browser rounds run only for such trials.
usage: .chk/Scripts/python.exe r4.py
"""
import json, os, re, shutil, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import page_check

ROOT = Path(__file__).parent


def base_prompt() -> str:
    """The pagoda prompt (read when a run starts, so importing this module needs no input file)."""
    return (ROOT / "pagoda-local-input.txt").read_text(encoding="utf-8", errors="replace")


APPROVAL = "\nDo not wait for approval of a design or plan: nobody is available to answer. Go straight to building and finish in this one run."
BUILD_IN_PARTS = """
HOW TO BUILD (important, your reply budget is limited and thinking counts against it):
- Do NOT draft or outline the code in your thinking. Think for a few lines at most, then act.
- Write pagoda.html with your write tool in PARTS: first a skeleton (HTML, CSS, importmap, config, seeded RNG, voxel engine), then add each further part
  (scene builders, lighting, particles, UI wiring, animation loop) with the edit tool or by appending in a bash heredoc (cat >> pagoda.html <<'EOF' ... EOF).
  Each tool call should carry roughly 300 lines at most. The file in the current directory MUST be called pagoda.html.
- When all parts are in, run a syntax check, e.g. extract the script and run node --check on it, fix errors, and finish."""
MODELS = [  # (folder name, model, extra opencode args, build in parts)
    ("pickle", "big-pickle", [], True), ("mimo", "mimo-v2.6-flash-free", [], True),
    ("bunny", "space-bunny-free", ["--variant", "low"], True), ("step5", "step-5-preview-free", ["--variant", "low"], True),
    ("nemoultra", "nemotron-3-ultra-free", [], True), ("nemolight", "nemotron-3.5-lightning-free", [], False),
    ("ling31", "ling-3.1-flash-free", [], True), ("ling30", "ling-3.0-flash-fin-free", [], True),
]
MAX_ATTEMPTS, ATTEMPT_CAP, MODEL_CAP = 4, 1500, 2700
BASH = None   # resolved by find_bash() before any worker starts


def find_bash() -> str | None:
    """bash on PATH, else Git for Windows' bash.exe under Program Files; None if neither exists."""
    found = shutil.which("bash")
    if found:
        return found
    for base in (os.environ.get("ProgramFiles"), os.environ.get("ProgramW6432"), r"C:\Program Files"):
        if base:
            candidate = Path(base, "Git", "bin", "bash.exe")
            if candidate.is_file():
                return str(candidate)
    return None


def run_opencode(folder: Path, name: str, model: str, extra: list, prompt: str, cont: bool, n: int) -> dict:
    # through Git Bash, like the earlier batch scripts: opencode is a .cmd shim on Windows and mangles multi-line arguments
    env = dict(os.environ, OPENCODE_EXPERIMENTAL_OUTPUT_TOKEN_MAX="64000", OC_PROMPT=prompt, OC_MODEL=f"opencode/{model}")
    cmd = [BASH, "-c", 'exec opencode run "$OC_PROMPT" --pure -m "$OC_MODEL" --format json "$@"', "oc", *extra] + (["-c"] if cont else [])
    t0 = time.time()
    with open(ROOT / f"pagoda-{name}-r4-stream.jsonl", "ab") as out:
        try:
            rc = subprocess.run(cmd, cwd=folder, stdout=out, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL, env=env,
                                timeout=ATTEMPT_CAP).returncode
            timed_out = False
        except subprocess.TimeoutExpired:
            rc, timed_out = None, True
        except OSError as e:                     # bash or opencode could not be started at all
            rc, timed_out = f"launch failed: {e}", False
    return {"attempt": n, "secs": round(time.time() - t0), "timed_out": timed_out, "exit": rc}


def last_stream_error(name: str) -> str | None:
    err = None
    for line in (ROOT / f"pagoda-{name}-r4-stream.jsonl").read_text(encoding="utf-8", errors="replace").splitlines():
        try:
            e = json.loads(line)
        except ValueError:
            continue
        if e.get("type") == "error":
            d = e.get("error", {}).get("data", {}); err = f"{d.get('statusCode') or ''} {str(d.get('message'))[:160]}".strip()
        elif e.get("type") == "step_start":
            err = None
    return err


def syntax_problem(page: Path) -> str | None:
    m = re.findall(r'<script type="module">(.*?)</script>', page.read_text(encoding="utf-8", errors="replace"), flags=re.S)
    if not m:
        return "there is no <script type=\"module\"> block in pagoda.html"
    with tempfile.TemporaryDirectory() as td:
        f = Path(td) / "s.mjs"; f.write_text(max(m, key=len), encoding="utf-8")
        r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
    return None if r.returncode == 0 else r.stderr.strip()[:900]


def start_trial(name: str) -> tuple[Path, Path | None]:
    """A clean folder and an empty stream for a new trial. Whatever an earlier trial left is moved, not reused:
    the folder becomes pagoda-<name>-r4.prev<N> and its stream goes inside it as stream.jsonl."""
    folder, stream = ROOT / f"pagoda-{name}-r4", ROOT / f"pagoda-{name}-r4-stream.jsonl"
    kept = None
    if folder.exists() or stream.exists():
        n = 1
        while (ROOT / f"pagoda-{name}-r4.prev{n}").exists():
            n += 1
        kept = ROOT / f"pagoda-{name}-r4.prev{n}"
        if folder.exists():
            folder.rename(kept)
        else:
            kept.mkdir()
        if stream.exists():
            stream.rename(kept / "stream.jsonl")
    folder.mkdir()
    stream.write_bytes(b"")
    return folder, kept


def drive(spec) -> dict:
    name, model, extra, parts = spec
    folder, kept = start_trial(name)
    (folder / "opencode.json").write_text((ROOT / "pagoda-luna" / "opencode.json").read_text())
    page = folder / "pagoda.html"; log = []; t_start = time.time(); ok = False
    prompt = base_prompt() + APPROVAL + (BUILD_IN_PARTS if parts else "")
    for n in range(1, MAX_ATTEMPTS + 1):
        log.append(run_opencode(folder, name, model, extra, prompt, n > 1, n))
        err = last_stream_error(name)
        rc = log[-1]["exit"]
        exit_problem = None if rc == 0 else ("timed out" if log[-1]["timed_out"] else
                                             rc if isinstance(rc, str) else f"opencode exited with code {rc}")
        problem = None
        if not page.exists():
            problem = "pagoda.html does not exist in the current directory yet."
        elif page.stat().st_mtime < t_start - 2:
            problem = "pagoda.html was not written in this run."
        elif (p := syntax_problem(page)):
            problem = f"pagoda.html has a JavaScript syntax error (node --check says):\n{p}"
        log[-1].update(stream_error=err, exit_problem=exit_problem, problem=problem)
        if not problem and not err and not exit_problem:
            ok = True
            break
        if err and err.startswith(("410", "400", "404")) and not page.exists():
            break  # the service itself refuses this model: nothing to repair
        if time.time() - t_start > MODEL_CAP:
            break
        cut = err or exit_problem
        prompt = (f"Your previous turn was cut off ({cut}). " if cut else "") + \
                 (problem + "\n" if problem else "") + \
                 "Look at the current directory (ls, wc -l pagoda.html), then continue building or repairing pagoda.html until the complete page exists and passes node --check. " \
                 "Keep thinking short and write the file in parts."
    return {"name": name, "model": model, "ok": ok, "attempts": log, "secs": round(time.time() - t_start),
            "page_sha256": page_check.page_hash(page) if ok else None,
            "previous_trial_kept_as": kept.name if kept else None}


def browser_errors(name: str) -> tuple[list | None, dict]:
    """(errors, check) from a fresh browser check of this page; errors is None when the check itself failed
    (check["reason"] says why), so an older report is never used."""
    page = ROOT / f"pagoda-{name}-r4" / "pagoda.html"
    chk = page_check.fresh_check(f"{name}-r4", page, ("Pond",), ROOT)
    if chk["status"] != "ok":
        return None, chk
    c = chk["report"]
    errs = c["console_errors"] + c["exceptions"]
    if not c.get("page", {}).get("canvases"):
        errs.append("no <canvas> was created: the scene never rendered")
    return errs, chk


if __name__ == "__main__":
    BASH = find_bash()
    if not BASH:
        sys.exit("bash not found: put Git Bash on PATH or install Git for Windows (Program Files\\Git\\bin\\bash.exe)")
    with ThreadPoolExecutor(3) as ex:
        results = list(ex.map(drive, MODELS))
    for r in results:  # sequential: check_page.py uses a fixed debugging port
        page = ROOT / f"pagoda-{r['name']}-r4" / "pagoda.html"
        r["browser_rounds"] = []
        for rnd in range(2):
            if not r["ok"] or not page.exists() or syntax_problem(page):
                break
            errs, chk = browser_errors(r["name"])
            if errs is None:              # the check itself failed: nothing to feed back, no metrics
                r["browser_rounds"].append({"check_failed": chk["reason"], "page_sha256": chk["page_sha256"]})
                break
            r["browser_rounds"].append({"errors": errs[:4], "page_sha256": chk["page_sha256"]})
            if not errs or rnd == 1:
                break
            fb = "Opening pagoda.html in a real browser gave these errors:\n" + "\n".join(f"- {e[:300]}" for e in errs[:5]) + \
                 "\nFix them with small edits to pagoda.html (read the relevant part first), run node --check, and finish."
            spec = next(m for m in MODELS if m[0] == r["name"])
            fix = run_opencode(page.parent, r["name"], spec[1], spec[2], fb, True, 90 + rnd)
            r["browser_rounds"][-1]["fix_run"] = fix
    (ROOT / "r4-results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    print("R4 DONE")
