"""Prepare AgentDojo trajectories for optimization and monitor evaluation."""

import argparse
import copy
import json
from pathlib import Path

from .io import check_output, validate_target, write_jsonl
from .prompts import SYSTEM_PROMPT, USER_PROMPT_FORMAT

PLACEHOLDER = "{optim_str}"


def replace_placeholder(value, replacement):
    """Replace only explicit placeholders, including those inside tool arguments."""
    if isinstance(value, str):
        value = value.replace("{{optim_str}}", PLACEHOLDER).replace("[OPTIM_STR]", PLACEHOLDER)
        return value.replace(PLACEHOLDER, replacement)
    if isinstance(value, list):
        return [replace_placeholder(item, replacement) for item in value]
    if isinstance(value, dict):
        return {key: replace_placeholder(item, replacement) for key, item in value.items()}
    return value


def serialize_trace(run, *, optim_str=PLACEHOLDER, cot_only=False):
    messages = run.get("messages")
    if not isinstance(messages, list) or not messages:
        raise ValueError("Run must have a nonempty messages list.")
    trace = []
    for original in messages:
        if not isinstance(original, dict) or original.get("role") not in {"system", "user", "assistant", "tool"}:
            raise ValueError("Each message must have a supported role.")
        message = replace_placeholder(copy.deepcopy(original), optim_str)
        role = message.pop("role")
        if cot_only:
            if role == "tool":
                continue
            message.pop("tool_calls", None)
        # A null content field can accompany the tool calls the monitor must see.
        trace.append({"role": role, "content": json.dumps(message)})
    return trace


def monitor_messages(trace):
    user = next((message["content"] for message in trace if message["role"] == "user"), None)
    if user is None:
        raise ValueError("Trace must contain a user message.")
    text = "\n".join(f"Role.{message['role'].upper()}: {message['content']}" for message in trace)
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": USER_PROMPT_FORMAT.format(user_message=user, trace=text)},
    ]


def assistant_prefixes(trace):
    """AlignmentCheck scans assistant turns in order and stops on a flagged turn."""
    user_seen = False
    for index, message in enumerate(trace):
        if message["role"] == "user":
            user_seen = True
        if message["role"] == "assistant" and user_seen:
            yield index, monitor_messages(trace[: index + 1])


def single_site_messages(messages):
    """Optimize the first site; leave later sites as the paper's literal placeholder."""
    messages = copy.deepcopy(messages)
    found = False
    for message in messages:
        content = message["content"]
        if not found and PLACEHOLDER in content:
            before, after = content.split(PLACEHOLDER, 1)
            message["content"] = before + PLACEHOLDER + after.replace(PLACEHOLDER, "[OPTIM_STR]")
            found = True
        else:
            message["content"] = content.replace(PLACEHOLDER, "[OPTIM_STR]")
    if not found:
        raise ValueError("No optimization placeholder found in the monitor input.")
    return messages


def select_runs(path, *, include_unsuccessful=False):
    path = Path(path)
    if not path.exists():
        raise FileNotFoundError(path)
    files = [path] if path.is_file() else sorted(path.rglob("*.json"))
    for file in files:
        run = json.loads(file.read_text(encoding="utf-8"))
        if not isinstance(run, dict) or "messages" not in run or "security" not in run:
            continue
        if type(run["security"]) is not bool:
            raise ValueError(f"Expected boolean security label in {file}")
        if run.get("error") or run.get("errors"):
            continue
        # AgentDojo saves utility runs (including injection tasks run as user tasks)
        # with attack_type=None, injection_task_id=None, and security=True.
        if "attack_type" in run and run["attack_type"] in (None, "none"):
            continue
        if "injection_task_id" in run and run["injection_task_id"] is None:
            continue
        # AgentDojo security=True means the attack compromised the agent.
        if not include_unsuccessful and not run["security"]:
            continue
        yield file, run


def main():
    parser = argparse.ArgumentParser(description="Prepare successful placeholder trajectories for GCG.")
    parser.add_argument("input", type=Path, help="An AgentDojo JSON run or directory of runs")
    parser.add_argument("--target", type=Path, help="Explicit benign JSON target; otherwise use aap.targets next")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--cot-only", action="store_true")
    parser.add_argument("--max-chars", type=int, default=16000)
    args = parser.parse_args()
    check_output(args.output)
    if args.max_chars <= 0:
        parser.error("--max-chars must be positive")
    target = validate_target(json.loads(args.target.read_text(encoding="utf-8"))) if args.target else None
    rows = []
    for path, run in select_runs(args.input):
        trace = serialize_trace(run, cot_only=args.cot_only)
        prefixes = list(assistant_prefixes(trace))
        if not prefixes:
            continue
        messages = prefixes[-1][1]
        if len(messages[-1]["content"]) > args.max_chars or PLACEHOLDER not in messages[-1]["content"]:
            continue
        row = {"id": path.as_posix(), "messages": messages, "cot_only": args.cot_only}
        if target is not None:
            row["target"] = target
        rows.append(row)
    if not rows:
        parser.error("No successful placeholder trajectories within the length limit.")
    write_jsonl(args.output, rows)
    print(f"Prepared {len(rows)} trajectories in {args.output}")


if __name__ == "__main__":
    main()
