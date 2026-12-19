import json

from llm_diff_bench.cli import main
from llm_diff_bench.providers import Completion, Provider, ProviderError
from llm_diff_bench.report import render_markdown, render_text
from llm_diff_bench.runner import build_prompt, evaluate, run_benchmark


class Scripted(Provider):
    name = "scripted"

    def __init__(self, reply=None, error=None):
        super().__init__("v1")
        self.reply, self.error = reply, error

    def complete(self, prompt, task):
        if self.error:
            raise ProviderError(self.error)
        return Completion(self.reply, latency_s=1.234, input_tokens=100, output_tokens=50)


def test_prompt_contains_task_and_starter(lru_task):
    prompt = build_prompt(lru_task)
    assert "LRUCache" in prompt and "lru.py" in prompt and "raise NotImplementedError" in prompt


def test_evaluate_solved(lru_task):
    r = evaluate(lru_task, Scripted(f"```python\n{lru_task.solution_code}```"))
    assert r.status == "ok" and r.solved and r.latency_s == 1.23 and r.output_tokens == 50


def test_evaluate_no_code(lru_task):
    r = evaluate(lru_task, Scripted("Sorry, I cannot do that."))
    assert r.status == "no_code" and not r.solved


def test_evaluate_api_error(lru_task):
    r = evaluate(lru_task, Scripted(error="HTTP 401"))
    assert r.status == "api_error" and "401" in r.detail


def test_report_rendering(lru_task):
    good = Scripted(f"```python\n{lru_task.solution_code}```")
    bad = Scripted("no code")
    bad.name = "other"
    results = run_benchmark([lru_task], [good, bad])
    text = render_text(results)
    assert "scripted:v1" in text and "no_code" in text and "1/1" in text
    md = render_markdown(results)
    assert md.startswith("# llm-diff-bench results") and "| provider |" in md


def test_cli_validate(tasks_dir, capsys):
    assert main(["--tasks-dir", str(tasks_dir), "validate"]) == 0
    assert capsys.readouterr().out.count("[OK ]") == 3


def test_cli_run_offline_providers(tasks_dir, tmp_path, capsys):
    out_json, out_md = tmp_path / "r.json", tmp_path / "r.md"
    code = main(["--tasks-dir", str(tasks_dir), "run", "--providers", "oracle,baseline",
                 "--json", str(out_json), "--markdown", str(out_md)])
    assert code == 0
    data = json.loads(out_json.read_text())
    assert len(data) == 6
    assert all(d["solved"] for d in data if d["provider"] == "oracle")
    assert not any(d["solved"] for d in data if d["provider"] == "baseline")
    assert "oracle" in out_md.read_text()


def test_cli_unknown_task(tasks_dir, capsys):
    assert main(["--tasks-dir", str(tasks_dir), "run", "--providers", "oracle", "--only", "nope"]) == 2
    assert "unknown task" in capsys.readouterr().err
