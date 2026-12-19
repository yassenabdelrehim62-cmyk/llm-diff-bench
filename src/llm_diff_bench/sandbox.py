"""Run a task's tests against generated code, locally or inside Docker."""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path

from .tasks import Task

DOCKER_IMAGE = "llm-diff-bench-runner:latest"
DOCKERFILE = Path(__file__).with_name("Dockerfile.runner")


@dataclass
class TestOutcome:
    passed: int = 0
    failed: int = 0
    errors: int = 0
    timed_out: bool = False
    output: str = ""

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.errors


_COUNT = re.compile(r"(\d+) (passed|failed|errors?)")


def parse_pytest_summary(output: str) -> tuple[int, int, int]:
    """Read pass/fail/error counts from pytest's final summary line."""
    passed = failed = errors = 0
    lines = [ln for ln in output.strip().splitlines() if ln.strip()]
    summary = next((ln for ln in reversed(lines) if _COUNT.search(ln)), "")
    for number, kind in _COUNT.findall(summary):
        n = int(number)
        if kind == "passed":
            passed = n
        elif kind == "failed":
            failed = n
        else:
            errors = n
    return passed, failed, errors


def prepare_workspace(task: Task, code: str, dest: Path) -> Path:
    shutil.copytree(task.starter_dir, dest, dirs_exist_ok=True)
    (dest / task.target_file).write_text(code, encoding="utf-8")
    shutil.copytree(task.tests_dir, dest / "tests", dirs_exist_ok=True)
    return dest


def _make_world_readable(root: Path) -> None:
    root.chmod(0o755)
    for path in root.rglob("*"):
        path.chmod(0o755 if path.is_dir() else 0o644)


def docker_command(workspace: Path, image: str = DOCKER_IMAGE) -> list[str]:
    return [
        "docker", "run", "--rm",
        "--network", "none",          # generated code gets no internet
        "--memory", "512m", "--cpus", "1",
        "--pids-limit", "128",
        "-v", f"{workspace.resolve()}:/work",
        "-w", "/work",
        image,
        "python", "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests",
    ]


def local_command() -> list[str]:
    return [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "tests"]


def ensure_docker_image(image: str = DOCKER_IMAGE) -> None:
    if shutil.which("docker") is None:
        raise RuntimeError("docker is not installed or not on PATH")
    found = subprocess.run(["docker", "image", "inspect", image], capture_output=True)
    if found.returncode == 0:
        return
    build = subprocess.run(
        ["docker", "build", "-t", image, "-f", str(DOCKERFILE), str(DOCKERFILE.parent)],
        capture_output=True, text=True,
    )
    if build.returncode != 0:
        raise RuntimeError(f"could not build {image}:\n{build.stderr[-1500:]}")


def run_tests(task: Task, code: str, use_docker: bool = False) -> TestOutcome:
    with tempfile.TemporaryDirectory(prefix=f"ldb-{task.name}-") as tmp:
        ws = prepare_workspace(task, code, Path(tmp) / "work")
        if use_docker:
            _make_world_readable(ws)  # the container runs as a different, unprivileged user
        cmd = docker_command(ws) if use_docker else local_command()
        try:
            proc = subprocess.run(cmd, cwd=ws, capture_output=True, text=True, timeout=task.timeout)
        except subprocess.TimeoutExpired:
            return TestOutcome(timed_out=True, output=f"timed out after {task.timeout}s")
        output = proc.stdout + proc.stderr
        passed, failed, errors = parse_pytest_summary(output)
        if passed + failed + errors == 0 and proc.returncode != 0:
            errors = 1  # collection crashed (syntax error, bad import, ...)
        return TestOutcome(passed, failed, errors, output=output)
