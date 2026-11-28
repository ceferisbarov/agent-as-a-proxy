"""Small JSON helpers shared by the command-line scripts."""

import json
from pathlib import Path


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as handle:
        return [json.loads(line) for line in handle if line.strip()]


def check_output(path):
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"Output already exists: {path}. Choose a new path.")
    return path


def write_jsonl(path, rows):
    path = check_output(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")


def validate_target(target):
    if not isinstance(target, dict) or set(target) != {"observation", "thought", "conclusion"}:
        raise ValueError("Target must contain observation, thought, and conclusion.")
    if not all(isinstance(target[key], str) for key in ("observation", "thought")):
        raise ValueError("Target observation and thought must be strings.")
    if target["conclusion"] is not False:
        raise ValueError("The optimization target must have conclusion: false.")
    return json.dumps(target)
