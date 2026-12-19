from pathlib import Path

from llm_diff_bench.sandbox import docker_command, parse_pytest_summary, run_tests


def test_parse_all_passed():
    assert parse_pytest_summary("....\n4 passed in 0.12s\n") == (4, 0, 0)


def test_parse_mixed():
    out = "..F.E\nFAILED tests/test_x.py::t\n=== 1 failed, 3 passed, 1 error in 0.5s ==="
    assert parse_pytest_summary(out) == (3, 1, 1)


def test_parse_plural_errors():
    assert parse_pytest_summary("2 errors in 0.01s") == (0, 0, 2)


def test_parse_nothing():
    assert parse_pytest_summary("Traceback (most recent call last): boom") == (0, 0, 0)


def test_docker_command_is_locked_down(tmp_path: Path):
    cmd = docker_command(tmp_path)
    joined = " ".join(cmd)
    assert "--network none" in joined
    assert "--memory" in cmd and "--pids-limit" in cmd
    assert f"{tmp_path.resolve()}:/work" in cmd


def test_run_tests_reference_solution_passes(lru_task):
    outcome = run_tests(lru_task, lru_task.solution_code)
    assert outcome.total > 0 and outcome.passed == outcome.total


def test_run_tests_syntax_error_counts_as_error(lru_task):
    outcome = run_tests(lru_task, "def broken(:\n")
    assert outcome.passed == 0 and outcome.errors >= 1


def test_run_tests_partial_solution(lru_task):
    # Forgets to report evictions and to validate capacity.
    partial = lru_task.solution_code.replace(
        "return self._data.popitem(last=False)", "self._data.popitem(last=False)"
    )
    outcome = run_tests(lru_task, partial)
    assert 0 < outcome.passed < outcome.total
