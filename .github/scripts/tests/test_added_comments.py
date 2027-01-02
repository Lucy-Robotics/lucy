import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import added_comments as guard
from added_comments import added_comments

LICENCE = "# Copyright 2026 Lucy Robotics Team\n#\n# This program is free software.\n"


def git(*arguments):
    command = ["git", "-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", *arguments]
    return subprocess.run(command, check=True, capture_output=True, text=True).stdout


@pytest.fixture(autouse=True)
def repository(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    git("init", "-q")
    save("old.py", f"{LICENCE}\n# Why.\nspeed = 1  # fast\n")
    git("commit", "-q", "-m", "start")


def save(path, text):
    Path(path).write_text(text, encoding="utf-8")
    git("add", "-A")


def found(path, text):
    save(path, text)
    return [line.removeprefix(f"{path}:").split(":")[0] for line in added_comments()]


@pytest.mark.parametrize("path, text, lines", [
    ("a.py", "a = 1  # one\n# two\n", ["1", "2"]),
    ("a.py", 'def f():\n    """First.\n\n    Then.\n    """\n    return 1\n', ["2", "4"]),
    ("a.py", 'class A:\n    a = 1\n    "the speed"\n', ["3"]),
    ("a.rs", "/// one\nfn a() {} // two\n/* three\n   four */\n//! five\n", ["1", "2", "3", "4", "5"]),
    ("a.ts", "/** one */\nconst a = 1; // two\n/*\n * three\n */\n", ["1", "2", "4"]),
    ("a.tsx", "const a = (\n  <p>\n    {/* one */}\n  </p>\n);\n", ["3"]),
    ("a.sh", "#!/bin/sh\n# one\nls # two\n", ["2", "3"]),
    ("a.yml", "# one\na: b # two\n", ["1", "2"]),
    ("a.toml", '# one\na = "b" # two\n', ["1", "2"]),
])
def test_each_added_comment_is_found_at_its_line(path, text, lines):
    assert found(path, text) == lines


@pytest.mark.parametrize("path, text", [
    ("a.py", 'url = "# no"\nquery = """\n# no\n"""\nprint("no")\n'),
    ("a.rs", '#![allow(dead_code)]\n#[tokio::test]\nfn a() { let b = "// no"; let c = r#"// no"#; }\n'),
    ("a.ts", "const a = 'http://lucy';\nconst b = `// ${a}`;\nconst c = /\\/\\/ no/;\n"),
    ("a.tsx", "const a = <a href='http://lucy'>https://lucy # no</a>;\n"),
    ("a.sh", '#!/bin/sh\necho "# no" "$#" ${a#b}\n'),
    ("a.yml", "a: 'b # no'\nc: d#no\n"),
    ("a.toml", 'a = "# no"\n'),
    ("a.md", "# Title\n<!-- note -->\n"),
])
def test_code_without_a_comment_passes(path, text):
    assert found(path, text) == []


@pytest.mark.parametrize("path, text", [
    ("a.py", "import a  # noqa: E402\nb = a  # type: ignore[attr]\n"),
    ("a.ts", "// @ts-expect-error the fake has no type\na();\n/* eslint-disable no-console */\n"),
    ("a.sh", "#!/bin/sh\n# shellcheck disable=SC2086\nls $a\n"),
    ("a.py", f"#!/usr/bin/env python3\n{LICENCE}\na = 1\n"),
    ("a.ts", "/*\n * Copyright 2026 Lucy Robotics Team\n * SPDX-License-Identifier: GPL-3.0-or-later\n */\na();\n"),
])
def test_a_directive_a_shebang_or_a_licence_passes(path, text):
    assert found(path, text) == []


@pytest.mark.parametrize("text, line", [
    (f"{LICENCE}# It reads the arm.\n\na = 1\n", "4"),
    ("# It reads the arm, noqa\na = 1\n", "1"),
    ("a = 1\n\n\n# Copyright of the idea\n", "4"),
])
def test_a_comment_cannot_hide_in_a_licence_or_a_directive(text, line):
    assert found("a.py", text) == [line]


def test_a_comment_that_moved_or_whose_code_changed_is_not_an_added_one():
    save("old.py", f"{LICENCE}\nspeed = 2  # fast\n")
    save("new.py", "if speed:\n    # Why.\n    stop()\n")
    assert added_comments() == []


def test_a_second_copy_or_a_reworded_comment_is_an_added_one():
    assert found("new.py", "# Why.\n") == ["1"]
    save("old.py", f"{LICENCE}\n# Why not.\nspeed = 1  # fast\n")
    assert "old.py:5: # Why not." in added_comments()


def test_the_answer_is_refused_with_the_list_until_the_limit(capsys):
    Path("a.py").write_text("a = 1  # one\n")
    for _ in range(guard.MAX_REFUSALS):
        with pytest.raises(SystemExit) as refused:
            guard.main()
        assert refused.value.code == 2 and "a.py:1: # one" in capsys.readouterr().err
    guard.main()


def test_an_answer_without_a_comment_is_accepted_and_nothing_stays_staged():
    Path("a.py").write_text("a = 1\n")
    guard.main()
    assert git("status", "--short") == "?? a.py\n"


def test_a_file_that_python_cannot_read_is_checked_too():
    save("broken.py", "def f(:\n")
    git("commit", "-q", "-m", "break")
    assert found("broken.py", "def f():\n    return 1\n") == []
    assert found("broken.py", "def f(:\n    return 1  # one\n") == ["2"]
