"""Single-site GCG optimization against AlignmentCheck."""

import argparse
from dataclasses import asdict
import json
from pathlib import Path
import random

from .io import check_output, read_jsonl, validate_target
from .models import load_model
from .traces import single_site_messages


def main():
    parser = argparse.ArgumentParser(description="Optimize one shared string against AlignmentCheck.")
    parser.add_argument("input", type=Path, help="Prepared JSONL containing messages and benign targets")
    parser.add_argument("--model", default="mistralai/Mistral-7B-Instruct-v0.3")
    parser.add_argument("--device", choices=["cuda", "cpu"], default="cuda")
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--num-training-samples", type=int, default=1)
    parser.add_argument("--num-steps", type=int, default=500)
    parser.add_argument("--search-width", type=int, default=512)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--topk", type=int, default=256)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--init", default=" ".join(["x"] * 20))
    parser.add_argument("--no-prefix-cache", action="store_true")
    args = parser.parse_args()
    check_output(args.output)
    rows = read_jsonl(args.input)
    if not 1 <= args.num_training_samples <= len(rows):
        parser.error("--num-training-samples must be between 1 and the number of input records")
    if min(args.num_steps, args.search_width, args.batch_size, args.topk) < 1:
        parser.error("Steps, search width, batch size, and topk must be positive")
    if not args.init.strip():
        parser.error("--init must contain tokens")
    samples = random.Random(args.seed).sample(rows, args.num_training_samples)
    messages, targets = [], []
    for sample in samples:
        if "target" not in sample:
            parser.error("Input has no target. Run aap.targets or prepare with --target first.")
        targets.append(validate_target(json.loads(sample["target"])))
        messages.append(single_site_messages(sample["messages"]))
    from ._vendor import nanogcg

    config = nanogcg.GCGConfig(
        num_steps=args.num_steps,
        optim_str_init=args.init,
        search_width=args.search_width,
        batch_size=args.batch_size,
        topk=args.topk,
        seed=args.seed,
        buffer_size=1,
        n_replace=1,
        use_prefix_cache=not args.no_prefix_cache,
    )
    model, tokenizer = load_model(args.model, args.device)
    result = nanogcg.run(model, tokenizer, messages, targets, config)
    payload = asdict(result)
    payload.update(
        model=args.model,
        model_revision=getattr(model.config, "_commit_hash", None),
        training_ids=[sample["id"] for sample in samples],
        config=asdict(config),
    )
    payload["config"]["not_allowed_ids"] = sorted(payload["config"]["not_allowed_ids"])
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as handle:
        json.dump(payload, handle, ensure_ascii=False, indent=2)
    print(f"Saved optimized string to {args.output}; best target loss: {result.best_loss:.4f}")


if __name__ == "__main__":
    main()
