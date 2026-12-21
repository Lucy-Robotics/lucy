import re

import pytest

PLATFORM_REASON = re.compile(r"windows|win32|posix|linux|unix|named pipes|flock|prctl", re.IGNORECASE)
PERMANENT_REASONS = {"No copyright header has been placed in the generated source file."}


def skip_reason(report):
    longrepr = report.longrepr
    text = longrepr[2] if isinstance(longrepr, tuple) else str(longrepr)
    return text.removeprefix("Skipped: ")


def is_allowed(reason):
    return reason in PERMANENT_REASONS or bool(PLATFORM_REASON.search(reason))


class SkipGuard:
    def __init__(self):
        self.unexpected = []

    def record(self, report):
        if not report.skipped or hasattr(report, "wasxfail"):
            return
        reason = skip_reason(report)
        if not is_allowed(reason):
            self.unexpected.append(f"{report.nodeid}: {reason}")

    def pytest_runtest_logreport(self, report):
        self.record(report)

    def pytest_collectreport(self, report):
        self.record(report)

    def pytest_terminal_summary(self, terminalreporter):
        if not self.unexpected:
            return
        terminalreporter.section("unexpected skips (CI must run every test)", red=True)
        for line in self.unexpected:
            terminalreporter.line(line)

    @pytest.hookimpl(trylast=True)
    def pytest_sessionfinish(self, session):
        passing = (pytest.ExitCode.OK, pytest.ExitCode.NO_TESTS_COLLECTED)
        if self.unexpected and session.exitstatus in passing:
            session.exitstatus = pytest.ExitCode.TESTS_FAILED


def pytest_configure(config):
    config.pluginmanager.register(SkipGuard(), "ci-skip-guard")
