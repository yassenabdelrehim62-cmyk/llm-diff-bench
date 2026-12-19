from pathlib import Path

import pytest

from llm_diff_bench.tasks import discover_tasks, load_task

ROOT = Path(__file__).resolve().parents[1]
TASKS_DIR = ROOT / "tasks"


@pytest.fixture
def tasks_dir():
    return TASKS_DIR


@pytest.fixture
def lru_task():
    return load_task(TASKS_DIR / "lru_cache")


@pytest.fixture
def all_tasks():
    return discover_tasks(TASKS_DIR)
