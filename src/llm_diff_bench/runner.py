"""Glue: prompt each provider, grade the answer, collect results."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Callable, Iterable

from .extract import extract_code
from .providers import Provider, ProviderError
from .sandbox import run_tests
from .tasks import Task

PROMPT_TEMPLATE = """{task_prompt}

Here is the current content of `{target}`:

```python
{starter}```

Reply with the complete, final content of `{target}` in a single ```python code block.
Do not include the tests."""


@dataclass
class Result:
    task: str
    provider: str
    status: str            # ok | api_error | truncated | no_code | timeout
    passed: int = 0
    failed: int = 0
    errors: int = 0
    latency_s: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    reasoning_tokens: int | None = None
    finish_reason: str | None = None
    detail: str = ""
    reply: str = ""        # the raw model reply, kept for the JSON report

    @property
    def total(self) -> int:
        return self.passed + self.failed + self.errors

    @property
    def pass_rate(self) -> float:
        return self.passed / self.total if self.total else 0.0

    @property
    def solved(self) -> bool:
        return self.status == "ok" and self.total > 0 and self.passed == self.total

    def to_dict(self) -> dict:
        d = asdict(self)
        d.update(total=self.total, pass_rate=round(self.pass_rate, 4), solved=self.solved)
        return d


def build_prompt(task: Task) -> str:
    return PROMPT_TEMPLATE.format(
        task_prompt=task.prompt.strip(), target=task.target_file, starter=task.starter_code
    )


def evaluate(task: Task, provider: Provider, use_docker: bool = False) -> Result:
    label = provider.label
    try:
        completion = provider.complete(build_prompt(task), task)
    except ProviderError as exc:
        return Result(task.name, label, "api_error", detail=str(exc))

    base = dict(
        task=task.name,
        provider=label,
        latency_s=round(completion.latency_s, 2),
        input_tokens=completion.input_tokens,
        output_tokens=completion.output_tokens,
        reasoning_tokens=completion.reasoning_tokens,
        finish_reason=completion.finish_reason,
        reply=completion.text,
    )
    if completion.truncated:
        return Result(status="truncated", detail=(
            f"reply hit the output-token limit (finish reason {completion.finish_reason}, "
            f"{completion.output_tokens} output tokens, {completion.reasoning_tokens or 0} of them "
            "hidden reasoning) before the answer was complete; raise LDB_MAX_OUTPUT_TOKENS"), **base)
    code = extract_code(completion.text)
    if code is None:
        preview = completion.text.strip()[:300] or "(empty reply)"
        return Result(status="no_code", detail=(
            f"reply had no code block (finish reason {completion.finish_reason}). "
            f"Reply starts with: {preview}"), **base)

    outcome = run_tests(task, code, use_docker=use_docker)
    if outcome.timed_out:
        return Result(status="timeout", detail=outcome.output, **base)
    tail = "\n".join(outcome.output.strip().splitlines()[-15:])
    return Result(status="ok", passed=outcome.passed, failed=outcome.failed,
                  errors=outcome.errors, detail=tail, **base)


def run_benchmark(tasks: Iterable[Task], providers: Iterable[Provider], use_docker: bool = False,
                  on_result: Callable[[Result], None] | None = None) -> list[Result]:
    results = []
    providers = list(providers)
    for task in tasks:
        for provider in providers:
            result = evaluate(task, provider, use_docker=use_docker)
            results.append(result)
            if on_result:
                on_result(result)
    return results
