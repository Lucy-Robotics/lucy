import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import added_comments as hook
from added_comments import added_comments


def diff(path, *lines):
    return "\n".join([f"--- a/{path}", f"+++ b/{path}", "@@ -1 +1 @@", *lines])


@pytest.mark.parametrize("path, line", [
    ("a.ts", "+  // The user keeps the zoom."), ("a.ts", "+    /** Lucy was told to stop. */"), ("a.tsx", "+{/* The badge */}"),
    ("a.ts", "+ * closing: lucyd answers."), ("a.ts", "+stop(); // it does not come back"), ("a.py", "+    # Not SIG_IGN."),
    ("a.py", '+    """Windows does not delete it."""'), ("a.rs", "+/// Modules that left."), ("module.toml", "+# The files go there."),
])
def test_a_new_comment_is_found(path, line):
    assert added_comments(diff(path, line)) == [f"{path}: {line[1:].strip()}"]


@pytest.mark.parametrize("path, line", [
    ("a.ts", "+ * Copyright 2026 Lucy Robotics Team"), ("a.ts", "+/*"), ("a.ts", '+const url = "http://lucy";'),
    ("a.rs", "+#[tokio::test]"), ("a.cpp", "+#include <a.h>"), ("a.sh", "+#!/usr/bin/env bash"),
    ("a.py", "+import a  # noqa: E402"), ("a.md", "+# Title"), ("a.py", "-    # Old."),
])
def test_code_a_licence_or_a_document_is_not_a_comment(path, line):
    assert added_comments(diff(path, line)) == []


def test_a_comment_that_moved_is_not_new():
    assert added_comments(diff("a.py", "-# Why.", "+    # Why.")) == []


def test_the_answer_is_refused_once(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    subprocess.run(["git", "init", "-q"], check=True)
    commit = ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "--allow-empty", "-m", "a"]
    subprocess.run(["git", *commit], check=True)
    Path("a.py").write_text("# Why.\n")
    with pytest.raises(SystemExit) as refused:
        hook.main()
    assert refused.value.code == 2 and "a.py: # Why." in capsys.readouterr().err
    hook.main()
