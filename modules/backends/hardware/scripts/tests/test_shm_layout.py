"""Shared memory layout: the generated files, the version and the refused layouts."""

import copy
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import generate_shm_layout  # noqa: E402


@pytest.fixture
def layout():
    return copy.deepcopy(generate_shm_layout.read_layout())


def test_the_generated_files_are_fresh(layout):
    stale = generate_shm_layout.stale_files(layout)
    assert not stale, f"run {generate_shm_layout.COMMAND}: {list(stale)}"


def test_two_swapped_columns_change_the_version_and_make_every_file_stale(layout):
    version = generate_shm_layout.layout_version(layout)
    columns = layout["columns"]
    columns[0], columns[4] = columns[4], columns[0]
    assert generate_shm_layout.layout_version(layout) != version
    assert len(generate_shm_layout.stale_files(layout)) == 3


def test_a_moved_header_field_changes_the_version(layout):
    version = generate_shm_layout.layout_version(layout)
    layout["header"]["layout_version"]["offset"] = 12
    assert generate_shm_layout.layout_version(layout) != version


def test_the_order_of_the_header_entries_does_not_change_the_version(layout):
    version = generate_shm_layout.layout_version(layout)
    layout["header"] = dict(reversed(layout["header"].items()))
    assert generate_shm_layout.layout_version(layout) == version


@pytest.mark.parametrize(
    ("field", "offset", "message"),
    [
        ("state_seq", 60, "not aligned"),
        ("layout_version", 4, "overlaps"),
        ("link_state", 144, "payload overlaps"),
    ],
)
def test_a_misplaced_field_is_refused(layout, field, offset, message):
    layout["header"][field]["offset"] = offset
    with pytest.raises(ValueError, match=message):
        generate_shm_layout.check_layout(layout)


def test_a_header_without_version_is_refused(layout):
    del layout["header"]["layout_version"]
    with pytest.raises(ValueError, match="layout_version"):
        generate_shm_layout.check_layout(layout)


def test_a_repeated_column_is_refused(layout):
    layout["columns"].append("loads")
    with pytest.raises(ValueError, match="same name"):
        generate_shm_layout.check_layout(layout)
