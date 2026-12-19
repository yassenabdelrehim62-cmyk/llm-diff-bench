"""Command-line interface.

    llm-diff-bench list
    llm-diff-bench validate
    llm-diff-bench run --providers claude,chatgpt,gemini --docker --markdown results.md
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .providers import ProviderError, make_provider
from .report import render_json, render_markdown, render_text
from .runner import Result, evaluate, run_benchmark
from .sandbox import ensure_docker_image
from .tasks import TaskError, discover_tasks


def _split(value: str | None) -> list[str] | None:
    return [v.strip() for v in value.split(",") if v.strip()] if value else None


def _parse_models(pairs: list[str]) -> dict[str, str]:
    models = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"--model expects provider=name, got '{pair}'")
        provider, name = pair.split("=", 1)
        models[provider.strip().lower()] = name.strip()
    return models


def _progress(result: Result) -> None:
    mark = "PASS" if result.solved else result.status.upper() if result.status != "ok" else "FAIL"
    tests = f" {result.passed}/{result.total}" if result.status == "ok" else ""
    print(f"  [{mark}] {result.task} :: {result.provider}{tests}", file=sys.stderr)


def cmd_list(args) -> int:
    for task in discover_tasks(args.tasks_dir):
        print(f"{task.name:<20} {task.description}")
    return 0


def cmd_validate(args) -> int:
    """Check every task is solvable (oracle passes) and not trivial (baseline fails)."""
    if args.docker:
        ensure_docker_image()
    ok = True
    oracle, baseline = make_provider("oracle"), make_provider("baseline")
    for task in discover_tasks(args.tasks_dir, _split(args.only)):
        good = evaluate(task, oracle, use_docker=args.docker)
        bad = evaluate(task, baseline, use_docker=args.docker)
        problems = []
        if not good.solved:
            problems.append(f"reference solution fails ({good.passed}/{good.total})")
        if bad.solved:
            problems.append("starter code already passes every test")
        status = "OK " if not problems else "BAD"
        print(f"[{status}] {task.name}: {good.total} tests" + (f" - {'; '.join(problems)}" if problems else ""))
        if problems and args.verbose:
            print(good.detail)
        ok &= not problems
    return 0 if ok else 1


def cmd_run(args) -> int:
    models = _parse_models(args.model or [])
    names = _split(args.providers) or ["anthropic", "openai", "gemini"]
    try:
        providers = [make_provider(n, models.get(n.lower())) for n in names]
    except ValueError as exc:
        raise SystemExit(str(exc))
    tasks = discover_tasks(args.tasks_dir, _split(args.only))
    if args.docker:
        ensure_docker_image()

    print(f"Running {len(tasks)} task(s) x {len(providers)} provider(s)"
          f" ({'docker' if args.docker else 'local'} sandbox)", file=sys.stderr)
    results = run_benchmark(tasks, providers, use_docker=args.docker, on_result=_progress)

    print()
    print(render_text(results))
    if args.json:
        Path(args.json).write_text(render_json(results), encoding="utf-8")
    if args.markdown:
        Path(args.markdown).write_text(render_markdown(results), encoding="utf-8")
    if args.verbose:
        for r in results:
            if not r.solved and r.detail:
                print(f"\n--- {r.task} :: {r.provider} ({r.status}) ---\n{r.detail}")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="llm-diff-bench",
        description="Send the same coding task to several LLMs and grade each answer with real tests.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--tasks-dir", type=Path, default=Path("tasks"), help="folder of tasks (default: ./tasks)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("list", help="list available tasks").set_defaults(func=cmd_list)

    val = sub.add_parser("validate", help="check tasks are solvable and not trivial")
    val.add_argument("--only", help="comma-separated task names")
    val.add_argument("--docker", action="store_true", help="run tests inside Docker")
    val.add_argument("-v", "--verbose", action="store_true")
    val.set_defaults(func=cmd_validate)

    run = sub.add_parser("run", help="benchmark providers on the tasks")
    run.add_argument("--providers", help="comma-separated: anthropic/claude, openai/chatgpt, gemini, oracle, baseline")
    run.add_argument("--model", action="append", metavar="PROVIDER=NAME", help="override a model, e.g. openai=gpt-6.2-sol")
    run.add_argument("--only", help="comma-separated task names")
    run.add_argument("--docker", action="store_true", help="run generated code inside a locked-down Docker container")
    run.add_argument("--json", metavar="FILE", help="also write results as JSON")
    run.add_argument("--markdown", metavar="FILE", help="also write results as a Markdown report")
    run.add_argument("-v", "--verbose", action="store_true", help="show test output for failures")
    run.set_defaults(func=cmd_run)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (TaskError, ProviderError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
