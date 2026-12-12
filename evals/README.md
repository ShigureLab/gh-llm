# Reading efficiency

Each question in [tasks.py](tasks.py) specifies a fixture, a sequence of CLI commands and the evidence needed to answer it. Where an older CLI needs different commands, the task can also provide `legacy_commands`. Both routes must satisfy the same assertions.

## Run

Run from the repository root with Python 3.14 or later. [Replay](replay.py) simulates GitHub locally. The CLI runs normally, including its follow-up reads and pagination. Each task runs a scripted sequence of commands. Replay intercepts `gh` calls and returns fixtures. The checks use local text matches and tokenization, with no model requests or billable model tokens.

```sh
python -m evals --strict
python -m evals --case history
python -m evals --baseline main --legacy
python -m evals --ref main --legacy --case history
```

`--baseline REF` runs the same suite against a trusted local Git ref in a separate interpreter. `--ref REF` selects the CLI under test. Only the CLI source comes from Git, so both runs always see the same fixtures and questions. Use `--legacy` for a baseline that predates the new commands, or for the selected CLI when running without a baseline. Use `--json` to export measurements if needed.

Run `just eval` for strict evidence checks with token counting. Use `just eval --baseline REF` to check cost regressions as well. On a pull request, CI compares against its base commit using the same commands. To compare with a release that needs the older commands, run `just eval --baseline v0.1.20 --legacy` with the tag available locally.

## Vary the inputs

[The sweep](sweep.py) repeats reads as a third party, varying timeline length, edits, description size, reply depth and the proportion of unresolved threads. It includes inputs immediately before and after page boundaries. CI runs both suites on Python 3.14 only. A faster overview can still lose a reply on a later page. The sweep checks these cases against the same base commit.

```sh
just eval --sweep
just eval --sweep --baseline main
python -m evals --sweep --case full-101
```

## Scoring

Evidence is checked only in command responses, including the expected exit status, required and forbidden text, and exactly-once matches. Cost covers the entire session, including commands, stdout and stderr. We count CLI turns, calls to `gh` and UTF-8 bytes. Add `--tokens` with `tiktoken` installed to count `o200k_base` tokens. The first tokenized run may download the package and vocabulary. The counts estimate context size for an agent reading the transcript.

With a baseline, a new evidence failure or an increase in any cost on a previously complete task fails the run. A repaired task has no valid prior cost to beat. Add `--strict` to require complete evidence on every task, including those that the baseline cannot answer. Totals and median percentage changes cover only the tasks with complete answers on both sides.

The fixtures use synthetic bilingual content, fixed timestamps and known answers. These scripted reads measure what reaches the agent, excluding model reasoning, command discovery and network latency. One `gh` call can make several HTTP requests.
