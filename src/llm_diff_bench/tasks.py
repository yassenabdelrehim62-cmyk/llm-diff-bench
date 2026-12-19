"""Loading benchmark tasks from disk.

A task is a folder with this layout::

    tasks/<name>/
        task.toml          # name, description, target_file, timeout
        prompt.md          # what the model is asked to do
        starter/<file>     # the code the model starts from
        tests/test_*.py    # hidden tests used to grade the answer
        solution/<file>    # a reference solution (used by `validate`)
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path


class TaskError(Exception):
    """Raised when a task folder is missing something it needs."""


@dataclass(frozen=True)
class Task:
    name: str
    description: str
    target_file: str
    timeout: int
    root: Path

    @property
    def prompt(self) -> str:
        return (self.root / "prompt.md").read_text(encoding="utf-8")

    @property
    def starter_code(self) -> str:
        return (self.root / "starter" / self.target_file).read_text(encoding="utf-8")

    @property
    def solution_code(self) -> str:
        return (self.root / "solution" / self.target_file).read_text(encoding="utf-8")

    @property
    def starter_dir(self) -> Path:
        return self.root / "starter"

    @property
    def tests_dir(self) -> Path:
        return self.root / "tests"


def load_task(path: Path) -> Task:
    path = Path(path)
    meta_file = path / "task.toml"
    if not meta_file.is_file():
        raise TaskError(f"{path}: missing task.toml")
    meta = tomllib.loads(meta_file.read_text(encoding="utf-8"))
    try:
        target = meta["target_file"]
    except KeyError:
        raise TaskError(f"{path}: task.toml needs a target_file") from None

    task = Task(
        name=meta.get("name", path.name),
        description=meta.get("description", ""),
        target_file=target,
        timeout=int(meta.get("timeout", 60)),
        root=path,
    )
    for required in (path / "prompt.md", path / "starter" / target, path / "tests"):
        if not required.exists():
            raise TaskError(f"{path}: missing {required.relative_to(path)}")
    return task


def discover_tasks(tasks_dir: Path, only: list[str] | None = None) -> list[Task]:
    tasks_dir = Path(tasks_dir)
    if not tasks_dir.is_dir():
        raise TaskError(f"tasks folder not found: {tasks_dir}")
    tasks = [load_task(p) for p in sorted(tasks_dir.iterdir()) if (p / "task.toml").is_file()]
    if only:
        wanted = set(only)
        unknown = wanted - {t.name for t in tasks}
        if unknown:
            raise TaskError(f"unknown task(s): {', '.join(sorted(unknown))}")
        tasks = [t for t in tasks if t.name in wanted]
    return tasks
