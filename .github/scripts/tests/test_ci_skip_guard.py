from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parents[1]


@pytest.fixture
def run_guarded(pytester):
    pytester.syspathinsert(SCRIPTS)

    def run(source):
        pytester.makepyfile(test_sample=source)
        return pytester.runpytest("-p", "ci_skip_guard")

    return run


def test_a_missing_dependency_skip_fails_the_run(run_guarded):
    result = run_guarded(
        """
        import pytest

        def test_needs_ros():
            pytest.skip("ROS launch deps missing: No module named 'launch'")
        """
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.stdout.fnmatch_lines(["*unexpected skips*", "*ROS launch deps missing*"])


def test_a_module_skipped_by_importorskip_fails_the_run(run_guarded):
    result = run_guarded(
        """
        import pytest

        rclpy = pytest.importorskip("rclpy_that_is_not_installed")

        def test_never_collected():
            pass
        """
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.stdout.fnmatch_lines(["*unexpected skips*", "*rclpy_that_is_not_installed*"])


def test_a_missing_file_skip_fails_the_run(run_guarded):
    result = run_guarded(
        """
        import pytest

        @pytest.mark.skipif(True, reason="robot_description.urdf.xacro missing")
        def test_needs_the_xacro():
            pass
        """
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED


def test_a_platform_skip_passes_the_run(run_guarded):
    result = run_guarded(
        """
        import pytest

        @pytest.mark.skipif(True, reason="Windows console groups")
        def test_windows_only():
            pass

        @pytest.mark.skipif(True, reason="prctl is linux only")
        def test_linux_only():
            pass
        """
    )
    assert result.ret == pytest.ExitCode.OK
    result.assert_outcomes(skipped=2)


def test_the_generated_source_copyright_skip_passes_the_run(run_guarded):
    result = run_guarded(
        """
        import pytest

        @pytest.mark.skip(reason="No copyright header has been placed in the generated source file.")
        def test_copyright():
            pass
        """
    )
    assert result.ret == pytest.ExitCode.OK


def test_an_expected_failure_is_not_counted_as_a_skip(run_guarded):
    result = run_guarded(
        """
        import pytest

        @pytest.mark.xfail(reason="known bug")
        def test_known_bug():
            assert False
        """
    )
    assert result.ret == pytest.ExitCode.OK


def test_a_failing_test_keeps_its_own_exit_code(run_guarded):
    result = run_guarded(
        """
        import pytest

        def test_fails():
            assert False

        def test_skipped():
            pytest.skip("deps missing")
        """
    )
    assert result.ret == pytest.ExitCode.TESTS_FAILED
    result.assert_outcomes(failed=1, skipped=1)
