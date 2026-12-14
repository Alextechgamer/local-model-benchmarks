"""R258 / R268: the Git Bash fallback is a real path, built from components, and only used if it exists."""
import pathlib

from _load import REPO, load

r4 = load("scripts/r4.py", "r4_driver", "scripts")


def test_source_has_no_control_characters():
    raw = (REPO / "scripts" / "r4.py").read_bytes()
    assert not [b for b in raw if b < 0x20 and b not in (0x09, 0x0A, 0x0D)]


def test_standard_git_install_is_found_without_bash_on_path(tmp_path, monkeypatch):
    exe = tmp_path / "Program Files" / "Git" / "bin" / "bash.exe"
    exe.parent.mkdir(parents=True)
    exe.write_bytes(b"")
    monkeypatch.setattr(r4.shutil, "which", lambda name: None)
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "Program Files"))
    found = r4.find_bash()
    assert found is not None
    assert pathlib.Path(found).parts[-3:] == ("Git", "bin", "bash.exe")
    assert not any(ord(ch) < 0x20 for ch in found)
    assert pathlib.Path(found).is_file()


def test_missing_bash_is_reported_not_guessed(tmp_path, monkeypatch):
    monkeypatch.setattr(r4.shutil, "which", lambda name: None)
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "nothing here"))
    monkeypatch.setenv("ProgramW6432", str(tmp_path / "nothing here either"))
    assert r4.find_bash() is None


def test_bash_on_path_wins(monkeypatch):
    monkeypatch.setattr(r4.shutil, "which", lambda name: "/usr/bin/bash")
    assert r4.find_bash() == "/usr/bin/bash"
