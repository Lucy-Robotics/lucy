#!/usr/bin/env python3
from __future__ import annotations

import ast
import io
import re
import subprocess
import sys
import tokenize
from collections import Counter
from collections.abc import Iterator
from pathlib import Path

MAX_REFUSALS = 3
CODE = re.compile(r"\.(py|rs|tsx?|jsx?|mjs|css|sh|bash|zsh|ya?ml|toml|cpp|hpp|c|h|ino|cs|ps1)$")
DELIMITERS = re.compile(r"[/*#!<>{}\"'\s]*")
LICENCE = re.compile(r"Copyright|SPDX-")
DIRECTIVE = re.compile(
    r"(#+|//+|/\*+)\s*(noqa|type:|fmt:|isort:|mypy:|pylint:|pyright:|ruff:|pragma:|eslint-|@ts-(expect-error|ignore|nocheck)"
    r"|<reference |prettier-ignore|shellcheck |yaml-language-server:|:schema )"
)


def git(*arguments: str) -> str:
    return subprocess.run(["git", *arguments], check=True, capture_output=True).stdout.decode(errors="replace")


def python_comments(source: str) -> Iterator[tuple[int, str]]:
    for token in tokenize.generate_tokens(io.StringIO(source).readline):
        if token.type == tokenize.COMMENT:
            yield token.start[0], token.string
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Expr) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
            yield node.lineno, ast.get_source_segment(source, node)


def other_comments(path: str, source: str) -> Iterator[tuple[int, str]]:
    from pygments.lexers import get_lexer_for_filename
    from pygments.token import Comment, String

    line, before = 1, ""
    for kind, text in get_lexer_for_filename(path, stripnl=False, ensurenl=False).get_tokens(source):
        is_comment = kind in Comment or kind in String.Doc
        if is_comment and kind not in Comment.Preproc and kind not in Comment.PreprocFile and not before.endswith(":"):
            yield line, text
        line += text.count("\n")
        before = text


def comments(path: str, source: str) -> list[tuple[int, str]]:
    if not CODE.search(path):
        return []
    try:
        found = list(python_comments(source) if path.endswith(".py") else other_comments(path, source))
    except (SyntaxError, tokenize.TokenError):
        found = list(other_comments(path, source))
    lines = [(start + offset, line.strip()) for start, text in found for offset, line in enumerate(text.splitlines())]
    return [(number, line) for number, line in sorted(set(lines)) if not DELIMITERS.fullmatch(line)]


def is_licence(source: str, line: int, text: str) -> bool:
    header = re.split(r"\n\s*\n", source)[0].splitlines()
    if line > len(header) or not LICENCE.search("\n".join(header)):
        return False
    return bool(LICENCE.search(text)) or is_in_head(header[line - 1])


def is_in_head(line: str) -> bool:
    lines = subprocess.run(["git", "grep", "-hF", "-e", line, "HEAD"], capture_output=True).stdout
    return line.encode() in lines.splitlines()


def is_allowed(source: str, line: int, text: str) -> bool:
    return bool(DIRECTIVE.match(text)) or (line == 1 and text.startswith("#!")) or is_licence(source, line, text)


def staged_files() -> list[str]:
    return list(filter(None, git("diff", "--cached", "--name-only", "--no-renames", "-z", "HEAD").split("\0")))


def content(revision: str, path: str) -> str:
    shown = subprocess.run(["git", "show", f"{revision}:{path}"], capture_output=True)
    return shown.stdout.decode(errors="replace") if shown.returncode == 0 else ""


def added_comments() -> list[str]:
    paths = staged_files()
    before = Counter(text for path in paths for _, text in comments(path, content("HEAD", path)))
    found = []
    for path in paths:
        source = content("", path)
        for line, text in comments(path, source):
            if before[text]:
                before[text] -= 1
            elif not is_allowed(source, line, text):
                found.append(f"{path}:{line}: {text}")
    return found


def main() -> None:
    refusals = Path(git("rev-parse", "--git-path", "comment-refusals").strip())
    count = len(refusals.read_text()) if refusals.exists() else 0
    git("add", "-A")
    found = added_comments()
    git("reset", "-q")
    if found and count < MAX_REFUSALS:
        refusals.write_text("x" * (count + 1))
        print("Your change adds comments, and it is not pushed with them. Remove these lines:", *found, sep="\n", file=sys.stderr)
        print("Put what they say in a name, a test or `details`. Leave an older comment as it was, or delete it.", file=sys.stderr)
        sys.exit(2)


if __name__ == "__main__":
    main()
