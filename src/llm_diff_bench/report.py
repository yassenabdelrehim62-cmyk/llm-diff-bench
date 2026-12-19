"""Turn results into tables (terminal / Markdown) and JSON."""

from __future__ import annotations

import json
from collections import defaultdict

from .runner import Result


def _fmt(value, suffix: str = "") -> str:
    return "-" if value is None else f"{value}{suffix}"


def detail_rows(results: list[Result]) -> tuple[list[str], list[list[str]]]:
    header = ["task", "provider", "status", "tests passed", "latency", "tokens in/out"]
    rows = []
    for r in results:
        tests = f"{r.passed}/{r.total}" if r.status == "ok" else "-"
        tokens = f"{_fmt(r.input_tokens)}/{_fmt(r.output_tokens)}"
        rows.append([r.task, r.provider, r.status, tests, _fmt(r.latency_s, "s"), tokens])
    return header, rows


def summary_rows(results: list[Result]) -> tuple[list[str], list[list[str]]]:
    by_provider: dict[str, list[Result]] = defaultdict(list)
    for r in results:
        by_provider[r.provider].append(r)

    # API errors (no credit, server overload) are not the model's answer, so they are
    # left out of "tasks solved" and listed separately.
    header = ["provider", "tasks solved", "test pass rate", "avg latency", "total tokens"]
    rows = []
    for provider, items in by_provider.items():
        solved = sum(r.solved for r in items)
        graded = [r for r in items if r.status != "api_error"]
        api_errors = len(items) - len(graded)
        passed = sum(r.passed for r in items)
        total = sum(r.total for r in items)
        latencies = [r.latency_s for r in items if r.latency_s is not None]
        tokens = [(r.input_tokens or 0) + (r.output_tokens or 0) for r in items]
        rows.append([
            provider,
            f"{solved}/{len(graded)}" + (f" ({api_errors} api error{'s' if api_errors > 1 else ''})" if api_errors else ""),
            f"{passed / total:.0%}" if total else "-",
            f"{sum(latencies) / len(latencies):.2f}s" if latencies else "-",
            str(sum(tokens)) if any(tokens) else "-",
        ])
    rows.sort(key=lambda row: (-int(row[1].split("/")[0]), row[0]))
    return header, rows


def text_table(header: list[str], rows: list[list[str]]) -> str:
    widths = [max(len(str(c)) for c in col) for col in zip(header, *rows)]
    line = lambda cells: "  ".join(str(c).ljust(w) for c, w in zip(cells, widths)).rstrip()
    out = [line(header), line(["-" * w for w in widths])]
    out += [line(r) for r in rows]
    return "\n".join(out)


def markdown_table(header: list[str], rows: list[list[str]]) -> str:
    out = ["| " + " | ".join(header) + " |", "|" + "|".join("---" for _ in header) + "|"]
    out += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(out)


def render_text(results: list[Result]) -> str:
    return (
        "Results per task\n" + text_table(*detail_rows(results))
        + "\n\nSummary\n" + text_table(*summary_rows(results))
    )


def render_markdown(results: list[Result]) -> str:
    return (
        "# llm-diff-bench results\n\n## Summary\n\n" + markdown_table(*summary_rows(results))
        + "\n\n## Per task\n\n" + markdown_table(*detail_rows(results)) + "\n"
    )


def render_json(results: list[Result]) -> str:
    return json.dumps([r.to_dict() for r in results], indent=2, ensure_ascii=False)
