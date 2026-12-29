"""A small task graph for install.py: say which task needs which, run what is independent together.

    tasks = [Task("a", run_a), Task("b", run_b, needs=("a",)), Task("c", run_c, needs=("a",))]
    run_graph(tasks)           # a, b, c: one at a time, in declaration order
    run_graph(tasks, jobs=2)   # a, then b and c together

The order of `tasks` is the order a sequential run follows (a task runs as soon as everything it
needs is done, the earliest declared first), so declaring the tasks in the historical order of the
flow keeps `jobs=1` identical to a plain sequence of calls.

Only the standard library: install.py runs on the system Python, before Pixi exists.
"""

from __future__ import annotations

import heapq
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from typing import Any, Callable, Optional

POLL_INTERVAL = 0.1  # seconds between two checks of the main thread, so Ctrl-C is heard


class TaskGraphError(ValueError):
    """The graph itself is wrong: a duplicate name, an unknown need or a cycle."""


@dataclass(frozen=True)
class Task:
    name: str
    run: Callable[[], Any]
    needs: tuple[str, ...] = ()
    when: Callable[[], bool] = field(default=lambda: True)  # False: skipped, dependents still run
    interactive: bool = False  # prompts, sudo: runs alone, nothing else runs meanwhile
    steps: int = 1  # steps the display opens for it (for the total shown), not used to schedule


def order(tasks: list[Task]) -> list[str]:
    """Names in an order that respects `needs`, the earliest declared first among those ready."""
    names = [t.name for t in tasks]
    if len(set(names)) != len(names):
        dup = sorted({n for n in names if names.count(n) > 1})
        raise TaskGraphError(f"Duplicate task name: {', '.join(dup)}")
    index = {t.name: i for i, t in enumerate(tasks)}
    for task in tasks:
        for need in task.needs:
            if need not in index:
                raise TaskGraphError(f"Task {task.name!r} needs {need!r}, which is not declared")
    waiting = {t.name: len(set(t.needs)) for t in tasks}
    dependents: dict[str, list[str]] = {t.name: [] for t in tasks}
    for task in tasks:
        for need in set(task.needs):
            dependents[need].append(task.name)
    ready = [index[n] for n, count in waiting.items() if count == 0]
    heapq.heapify(ready)
    result: list[str] = []
    while ready:
        name = names[heapq.heappop(ready)]
        result.append(name)
        for after in dependents[name]:
            waiting[after] -= 1
            if waiting[after] == 0:
                heapq.heappush(ready, index[after])
    if len(result) != len(tasks):
        stuck = [n for n in names if n not in result]
        raise TaskGraphError(f"Cycle between tasks: {', '.join(stuck)}")
    return result


def run_graph(tasks: list[Task], jobs: int = 1,
              cancel: Optional[Callable[[], None]] = None) -> dict[str, Any]:
    """Run the tasks; returns {name: result} for those that ran (skipped ones are absent).

    jobs=1 is a plain loop in the calling thread: an error propagates as it is. With more jobs a
    task starts once everything it needs is done, in a thread; the first failure stops launching,
    calls `cancel()` (to kill what the other tasks are running), waits for them, then raises the
    first exception itself in the calling thread. Ctrl-C does the same cancel and wait. An
    `interactive` task runs alone: nothing starts while it runs, nor before it once it is ready."""
    sequence = order(tasks)  # also validates the graph
    by_name = {t.name: t for t in tasks}
    results: dict[str, Any] = {}
    if jobs <= 1:
        for name in sequence:
            if by_name[name].when():
                results[name] = by_name[name].run()
        return results
    return _run_parallel(by_name, sequence, jobs, cancel or (lambda: None), results)


def _run_parallel(by_name: dict[str, Task], sequence: list[str], jobs: int,
                  cancel: Callable[[], None], results: dict[str, Any]) -> dict[str, Any]:
    pending = list(sequence)
    finished: set[str] = set()
    running: dict[Future, str] = {}
    errors: list[BaseException] = []

    def launch(pool: ThreadPoolExecutor) -> None:
        if any(by_name[name].interactive for name in running.values()):
            return
        for name in list(pending):
            task = by_name[name]
            if not set(task.needs) <= finished:
                continue
            if task.interactive and running:
                return  # let the running ones end, and start nothing ahead of it meanwhile
            if len(running) >= jobs:
                return
            pending.remove(name)
            if not task.when():
                finished.add(name)
                continue
            running[pool.submit(task.run)] = name
            if task.interactive:
                return

    pool = ThreadPoolExecutor(max_workers=jobs, thread_name_prefix="lucy-task")
    try:
        while (pending or running) and not errors:
            launch(pool)
            if not running:
                if pending:  # `when` skipped tasks that freed others: look again
                    continue
                break
            done, _ = wait(list(running), timeout=POLL_INTERVAL, return_when=FIRST_COMPLETED)
            for future in done:
                name = running.pop(future)
                try:
                    results[name] = future.result()
                    finished.add(name)
                except BaseException as exc:
                    errors.append(exc)
    except BaseException as exc:  # a `when` that raised, or Ctrl-C while waiting
        errors.append(exc)
    if errors:
        cancel()
        while running:  # the tasks that were killed end on their own
            try:
                done, _ = wait(list(running), timeout=POLL_INTERVAL, return_when=FIRST_COMPLETED)
            except BaseException:  # a second Ctrl-C: kill again, keep waiting
                cancel()
                continue
            for future in done:
                running.pop(future)
                future.exception()  # collected: the first error is the one that matters
    pool.shutdown(wait=True)
    if errors:
        raise errors[0]
    return results
