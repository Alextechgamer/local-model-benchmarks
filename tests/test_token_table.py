"""R259 / R269: a canvas-only page without a voxel counter must not abort the results table."""
import json

from _load import load

tt = load("scripts/token_table.py", "token_table", "scripts")
TOKENS = dict(inp=1200, out=34000, cr=2_500_000, cw=0, cost=0.0)


def write_check(root, label, text, canvases=([1600, 900],)):
    (root / "shots").mkdir(exist_ok=True)
    (root / "shots" / f"{label}.json").write_text(json.dumps({
        "console_errors": [], "exceptions": [], "logs": [],
        "page": {"canvases": list(canvases), "text": text, "voxelText": None}}), encoding="utf-8")


def row(group, run, check):
    return dict(group=group, run=run, model=run, secs=120, tokens=dict(TOKENS), check=check, note="")


def test_canvas_only_check_gives_unavailable_count_and_a_complete_table(tmp_path):
    write_check(tmp_path, "nocount", "Sakura garden  [Pond] [Night]")
    write_check(tmp_path, "counted", "Voxels: 23,456")
    c1, c2 = tt.chk("nocount", str(tmp_path)), tt.chk("counted", str(tmp_path))
    assert c1["canvas"] is True and c1["voxels"] is None and c1["voxel_text"] is None
    assert c2["voxels"] == 23456

    lines = tt.table_lines([row("local", "first", c1), row("local", "second", c2)])
    assert len(lines) == 4                                   # header, rule, and both rows
    assert lines[2].endswith("| 0 | n/a |")
    assert lines[3].endswith("| 0 | 23,456 |")


def test_zero_is_kept_as_a_real_value():
    assert tt.count(0) == "0"
    assert tt.count(None) == "n/a"
    assert tt.count(12345) == "12,345"
