# llm-diff-bench

Send the **same coding task** to Claude, ChatGPT and Gemini, run **real tests** against each
answer, and compare them side by side: tests passed, tasks solved, latency and token usage.

Chat comparisons usually come down to "this answer *looks* better". This tool grades answers the
way code is graded in real life: does it pass the tests?

```
$ llm-diff-bench run --providers claude,chatgpt,gemini --docker

Summary
provider          tasks solved  test pass rate  avg latency  total tokens
----------------  ------------  --------------  -----------  ------------
anthropic:...     ...           ...             ...          ...
openai:...        ...           ...             ...          ...
gemini:...        ...           ...             ...          ...
```

## Results

First run: 19 Dec 2026, one attempt per task, on a GitHub Actions runner with the Docker sandbox.

| model | arabic_normalize | lru_cache | parse_duration | tasks solved | avg latency | tokens in / out* |
|---|---|---|---|---|---|---|
| gemini-3.6-flash | 21/21 | 19/19 | 39/39 | **3/3** | 89 s | 1,487 / 19,878 |

\* Output tokens include the model's hidden reasoning.

**What I learned**

- Gemini 3.6 Flash solved all three tasks, and did it again on a second run (6/6 attempts), including the Arabic Unicode edge
  cases (presentation-form ligatures, Quranic marks, Arabic-Indic digits) that depend on doing
  the steps in the right order.
- It thinks a lot: 72–104 seconds per task, and up to ~10.9k output tokens for a small parsing
  function, far more than the code itself needs.
- In my first version the output limit was 4,096 tokens. With that limit, **2 of 3 answers were cut
  off before any code appeared**, because the model used the budget on hidden reasoning. A
  benchmark that doesn't budget for reasoning makes thinking models look like they failed when
  they didn't. The tool now reports these as `truncated` instead of wrong.
- Claude and ChatGPT results: coming next.

## Features

- **Three providers, no SDKs.** Calls the Anthropic, OpenAI and Gemini HTTP APIs directly with the
  Python standard library. No runtime dependencies.
- **Real grading.** Each answer is dropped into a fresh workspace and graded by a hidden pytest
  suite.
- **Sandboxed.** With `--docker`, generated code runs in a container with no network, 512 MB RAM,
  one CPU and a process limit.
- **Task validation.** `validate` checks that every task is *solvable* (the reference solution
  passes) and *not trivial* (the untouched starter code fails), the same checks used when building
  benchmark tasks for coding agents.
- **Reports.** Terminal table, plus `--json` and `--markdown` output for sharing results.

## Install

```bash
git clone https://github.com/yassenabdelrehim62-cmyk/llm-diff-bench
cd llm-diff-bench
pip install -e ".[dev]"
```

Requires Python 3.11+. Docker is optional but recommended.

## Usage

```bash
export ANTHROPIC_API_KEY=...   # any providers you don't have a key for will show "api_error"
export OPENAI_API_KEY=...
export GEMINI_API_KEY=...

llm-diff-bench list                         # show tasks
llm-diff-bench validate                     # check tasks are sound (no API calls)
llm-diff-bench run --docker                 # all tasks, all three providers
llm-diff-bench run --providers claude,gemini --only lru_cache -v
llm-diff-bench run --model openai=gpt-6.2-sol --markdown results.md --json results.json
```

Provider names: `anthropic` (or `claude`), `openai` (or `chatgpt`), `gemini`, plus two offline
providers used for checking tasks: `oracle` (answers with the reference solution) and `baseline`
(answers with the starter code).

Model names change often. Override them with `--model provider=name` or with the
`LDB_ANTHROPIC_MODEL`, `LDB_OPENAI_MODEL` and `LDB_GEMINI_MODEL` environment variables.

"Thinking" models (Gemini 3.x, OpenAI reasoning models) spend part of their output budget on
hidden reasoning. The tool gives them a generous limit and counts the hidden reasoning in the
output tokens. If a reply still runs out of room, it is reported as `truncated` (not as a wrong
answer), and you can raise the limit with `LDB_MAX_OUTPUT_TOKENS`.

Result statuses: `ok` (graded by the tests), `truncated`, `no_code` (the reply had no code block),
`api_error`, `timeout`. `--json` output also keeps each raw reply, so failures can be inspected.

> **Safety note:** without `--docker`, model-written code runs directly on your machine. Use
> `--docker` whenever you run real models.

## Included tasks

| task | what it tests |
|------|---------------|
| `arabic_normalize` | Unicode-heavy Arabic text normalization: diacritics, alef forms, presentation-form ligatures, Arabic-Indic digits. Models often get the step order or code-point ranges wrong. |
| `parse_duration` | Strict parsing of `1h30m`-style durations. Tests the `m` vs `ms` ambiguity, unit order and many invalid inputs. |
| `lru_cache` | An O(1) LRU cache with exact behaviour: eviction return values, `None` values, capacity 0, `bool` capacities, read-only attributes. |

## Adding a task

```
tasks/my_task/
  task.toml            # name, description, target_file, timeout
  prompt.md            # the instructions the model sees
  starter/<file>       # the starting code
  tests/test_*.py      # hidden tests (the model never sees these)
  solution/<file>      # reference solution
```

Then run `llm-diff-bench validate --only my_task`.

## How it works

1. The prompt and starter file are sent to each provider, which is asked to return the complete file.
2. The code block is pulled from the reply (the longest Python block wins, so trailing usage examples are ignored).
3. The code is written into a temporary copy of the task with its hidden tests, and pytest runs, locally or in Docker.
4. Pass/fail counts, latency and token usage are collected and reported.

## Development

```bash
pytest          # the tool's own tests (no API keys or Docker needed)
```

## License

MIT
