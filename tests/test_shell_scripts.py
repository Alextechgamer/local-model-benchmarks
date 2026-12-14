"""R172: every tracked shell script is stored with LF line endings and parses with bash -n.

The bytes checked are the ones Git stores (the index), so the test holds for a checkout with line-ending conversion
turned off, as well as for the files in the working tree.
"""
import shutil, subprocess

import pytest

from _load import REPO

if not shutil.which("git") or not shutil.which("bash"):
    pytest.skip("git and bash are needed", allow_module_level=True)


def tracked_scripts():
    out = subprocess.run(["git", "ls-files", "-z", "--", "*.sh"], cwd=REPO, capture_output=True, check=True).stdout
    return [p for p in out.decode().split("\0") if p]


SCRIPTS = tracked_scripts()


def test_scripts_found():
    assert SCRIPTS


@pytest.mark.parametrize("path", SCRIPTS)
def test_stored_bytes_are_lf_and_parse(path):
    blob = subprocess.run(["git", "show", f":{path}"], cwd=REPO, capture_output=True, check=True).stdout
    assert b"\r" not in blob, f"{path} is stored with CRLF line endings"
    r = subprocess.run(["bash", "-n"], input=blob, capture_output=True)
    assert r.returncode == 0, r.stderr.decode(errors="replace")


@pytest.mark.parametrize("path", SCRIPTS)
def test_working_tree_file_parses(path):
    assert b"\r" not in (REPO / path).read_bytes()
    r = subprocess.run(["bash", "-n", str(REPO / path)], capture_output=True)
    assert r.returncode == 0, r.stderr.decode(errors="replace")


def test_gitattributes_keeps_shell_scripts_lf():
    out = subprocess.run(["git", "check-attr", "text", "eol", "--", "scripts/run_round2.sh"], cwd=REPO,
                         capture_output=True, text=True, check=True).stdout
    assert "text: set" in out and "eol: lf" in out
