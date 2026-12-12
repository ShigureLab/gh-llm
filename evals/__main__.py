"""Run 'python -m evals --help' in the repository root."""

import argparse
import importlib
import json
import subprocess
import sys
import tempfile
from dataclasses import asdict
from pathlib import Path
from statistics import median

from . import sweep
from .runner import METRICS, Result, compare, measure
from .tasks import TASKS

ROOT = Path(__file__).resolve().parents[1]


def reference_results(args: argparse.Namespace) -> dict[str, Result]:
    """Run the same tasks in a separate interpreter so the two CLI versions cannot mix."""
    command = [sys.executable, "-m", "evals", "--ref", args.baseline, "--json"]
    if args.case:
        command.extend(["--case", args.case])
    if args.tokens:
        command.append("--tokens")
    if args.legacy:
        command.append("--legacy")
    if args.sweep:
        command.append("--sweep")
    payload = subprocess.check_output(command, cwd=ROOT)
    return {name: Result(**row) for name, row in json.loads(payload)["results"].items()}


def comparison_summary(results: dict[str, Result], baseline: dict[str, Result]) -> list[str]:
    complete = [name for name, value in results.items() if not value.errors]
    comparable = [name for name in complete if not baseline[name].errors]
    lines = [f"Comparable tasks: {len(comparable)}. Newly complete: {len(complete) - len(comparable)}."]
    if not comparable:
        return lines
    for metric in METRICS:
        costs = [(getattr(baseline[name], metric), getattr(results[name], metric)) for name in comparable]
        if any(old is None or new is None for old, new in costs):
            continue
        old_total = sum(old for old, _ in costs)
        new_total = sum(new for _, new in costs)
        lower = sum(new < old for old, new in costs)
        total_change = f"{new_total / old_total - 1:+6.1%}" if old_total else "   n/a"
        ratios = [new / old - 1 for old, new in costs if old]
        middle = f"{median(ratios):+6.1%}" if ratios else "   n/a"
        lines.append(
            f"{metric:10} {old_total:>6} → {new_total:>6}  {total_change}  median {middle}  lower on {lower}/{len(costs)}"
        )
    return lines


def main() -> int:
    parser = argparse.ArgumentParser(description="Replay agent reading tasks without GitHub access.")
    parser.add_argument("--ref", help="read CLI code from a trusted local Git ref instead of the checkout")
    parser.add_argument("--baseline", help="compare each task with the same suite run against this local Git ref")
    parser.add_argument(
        "--legacy", action="store_true", help="use original commands for the baseline or a standalone run"
    )
    parser.add_argument("--case", help="show one complete transcript by task name")
    parser.add_argument("--sweep", action="store_true", help="vary input sizes, pagination and review density")
    parser.add_argument("--tokens", action="store_true", help="measure o200k_base tokens using tiktoken")
    parser.add_argument("--json", action="store_true", help="write machine-readable measurements to stdout")
    parser.add_argument("--strict", action="store_true", help="require complete evidence on every task")
    args = parser.parse_args()
    counter = None
    if args.tokens:
        encoding = importlib.import_module("tiktoken").get_encoding("o200k_base")

        def counter(text: str) -> int:
            return len(encoding.encode_ordinary(text))

    results: dict[str, Result] = {}
    failed = False
    legacy = args.legacy and not args.baseline
    try:
        baseline = reference_results(args) if args.baseline else {}
    except subprocess.CalledProcessError as exc:
        # The reference process already reported why it failed.
        return exc.returncode
    with tempfile.TemporaryDirectory() as tmp:
        root = ROOT
        if args.ref:
            root = Path(tmp) / "source.zip"
            try:
                subprocess.run(
                    ["git", "archive", "--format=zip", f"--output={root}", "--", args.ref, "src/gh_llm"],
                    check=True,
                    cwd=ROOT,
                )
            except subprocess.CalledProcessError:
                parser.error(f"could not evaluate Git ref {args.ref!r}")
        sys.path.insert(0, str(root / "src"))
        from gh_llm import __file__ as origin, __version__

        if not Path(origin).is_relative_to(root / "src"):
            parser.error(f"unexpected import: {origin}")
        if not args.json:
            title = f"gh-llm {__version__} · {'legacy' if legacy else 'candidate'}"
            print(f"{title} vs {args.baseline}" if args.baseline else title)
            print(f"{'task':20} {'turns':>5} {'gh':>4} {'bytes':>8} {'tokens':>7}  evidence / cost")
        cases = sweep.examples() if args.sweep else ((task, None) for task in TASKS)
        for task, replay in cases:
            if args.case and task.name != args.case:
                continue
            if task.name in results:
                parser.error(f"duplicate task name {task.name}")
            result, trace = measure(task, legacy=legacy, replay=replay, count_tokens=counter)
            results[task.name] = result
            old = baseline.get(task.name)
            if old is not None:
                issues = compare(result, old, strict=args.strict)
            else:
                issues = result.errors if args.strict else []
            verdict = "missing evidence" if result.errors else "ok"
            if issues:
                failed = True
                verdict = "FAIL " + ", ".join(issues[:4])
                if args.json:
                    print(task.name, verdict, file=sys.stderr)
            elif old and not result.errors:
                if old.errors:
                    verdict = "fixed"
                elif result.tokens is not None and old.tokens:
                    verdict = f"ok {result.tokens / old.tokens - 1:+.1%} tokens"
            if not args.json:
                print(
                    f"{task.name:20} {result.turns:5} {result.gh_calls:4} {result.utf8:8} {result.tokens or '-':>7}  {verdict}"
                )
                if result.errors:
                    print("  " + ", ".join(result.errors[:5]))
                if args.case:
                    print(f"\n{task.question}\n\n{trace}")
    if not results:
        parser.error(f"unknown task: {args.case}")
    if args.baseline and results.keys() != baseline.keys():
        parser.error("baseline and candidate task names differ")
    if args.json:
        print(json.dumps({"version": __version__, "results": {k: asdict(v) for k, v in results.items()}}, indent=2))
    else:
        print(f"Evidence complete on {sum(not r.errors for r in results.values())}/{len(results)} tasks.")
        if baseline and not args.case:
            print("\n".join(comparison_summary(results, baseline)))
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
