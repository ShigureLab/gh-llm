# Reading efficiency

Each question in [tasks.py](tasks.py) specifies a fixture, a sequence of CLI commands and the evidence needed to answer it. Where an older CLI needs different commands, the task can also provide `legacy_commands`. Both routes must satisfy the same assertions.

## Run

Run from the repository root with Python 3.14 or later. [Replay](replay.py) simulates GitHub locally. The CLI runs normally, including its follow-up reads and pagination.

```sh
python -m evals
python -m evals --case history
python -m evals --baseline main --legacy
python -m evals --ref main --legacy --case history
```

`--baseline REF` runs the same suite against a trusted local Git ref in a separate interpreter. `--ref REF` selects the CLI under test. Only the CLI source comes from Git, so both runs always see the same fixtures and questions. Use `--legacy` for a baseline that predates the new commands, or for the selected CLI when running without a baseline. Use `--json` to export measurements if needed.

## Scoring

Evidence is checked only in command responses, including the expected exit status, required and forbidden text, and exactly-once matches. Cost covers the entire session, including commands, stdout and stderr. We count CLI turns, calls to `gh` and UTF-8 bytes. Add `--tokens` with `tiktoken` installed to count `o200k_base` tokens. The first tokenized run may download the vocabulary.

With a baseline, a new evidence failure or an increase in any cost on a previously complete task fails the run. A repaired task has no valid prior cost to beat. Add `--strict` to require complete evidence on every task, including those that the baseline cannot answer.
