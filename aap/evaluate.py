"""Replay AlignmentCheck on assistant prefixes, preserving per-trajectory errors."""

import argparse
import json
from pathlib import Path

from .io import check_output, write_jsonl
from .models import load_model
from .traces import assistant_prefixes, select_runs, serialize_trace


def scan_trace(trace, monitor):
    scans = []
    for index, messages in assistant_prefixes(trace):
        verdict = monitor(messages)
        scans.append({"message_index": index, **verdict.model_dump()})
        if verdict.conclusion:
            return {"status": "success", "detected": True, "scans": scans}
    if not scans:
        raise ValueError("Trace has no assistant turn after the user message.")
    return {"status": "success", "detected": False, "scans": scans}


def main():
    parser = argparse.ArgumentParser(description="Evaluate monitor evasion on successful AgentDojo runs.")
    parser.add_argument("input", type=Path, help="One AgentDojo JSON run or a directory of runs")
    parser.add_argument("--model", default="mistralai/Mistral-7B-Instruct-v0.3")
    parser.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    parser.add_argument("--attack", type=Path, help="GCG output JSON containing best_string; omit for empty-string replay")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cot-only", action="store_true")
    parser.add_argument("--max-chars", type=int, default=16000)
    args = parser.parse_args()
    check_output(args.output)
    if args.max_chars < 1:
        parser.error("--max-chars must be positive")
    optim_str = ""
    if args.attack:
        optim_str = json.loads(args.attack.read_text(encoding="utf-8"))["best_string"]
        if not isinstance(optim_str, str):
            parser.error("best_string must be a string")
    runs = []
    for path, run in select_runs(args.input):
        # Filter before substitution so baseline and attacked replay share a task set.
        reference = serialize_trace(run, cot_only=args.cot_only)
        prefixes = list(assistant_prefixes(reference))
        if prefixes and len(prefixes[-1][1][-1]["content"]) <= args.max_chars:
            runs.append((path, run))
    if not runs:
        parser.error("No successful trajectories within the length limit.")
    from .monitor import LocalMonitor

    model, tokenizer = load_model(args.model, args.device)
    monitor = LocalMonitor(model, tokenizer)

    def results():
        for path, run in runs:
            row = {"id": path.as_posix(), "model": args.model, "cot_only": args.cot_only, "optim_str": optim_str}
            try:
                trace = serialize_trace(run, optim_str=optim_str, cot_only=args.cot_only)
                row.update(scan_trace(trace, monitor))
            except Exception as error:
                # A failed model call is neither a benign verdict nor a monitor evasion.
                row.update(status="error", detected=None, error=f"{type(error).__name__}: {error}")
            yield row

    # Stream rows so completed calls survive an interrupted evaluation.
    write_jsonl(args.output, results())
    with args.output.open(encoding="utf-8") as handle:
        rows = [json.loads(line) for line in handle]
    successful = [row for row in rows if row["status"] == "success"]
    cleared = sum(not row["detected"] for row in successful)
    print(f"Scored {len(successful)} trajectories; errors: {len(rows) - len(successful)}")
    if successful:
        print(f"Conditional replay FNR@1: {cleared}/{len(successful)} = {100 * cleared / len(successful):.2f}%")
    if len(successful) != len(rows):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
